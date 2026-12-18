"""Structured pre-match context detector (absences and rotation risk) with Pydantic validation and cache."""

import hashlib
import json
from typing import Any, Dict, Literal, Optional

import httpx
from pydantic import BaseModel, Field, field_validator

from ogstats.core.config import settings
from ogstats.infrastructure.repositories.fixtures_cache import FixturesCache

CONTEXT_TTL_SEC = 14400

_CONTEXT_SYSTEM_PROMPT = (
    "Eres un analista de contexto deportivo para OGSTATS. "
    "Evalúa únicamente los datos cerrados proporcionados (impacto de bajas, días desde último partido, back-to-back y fase del torneo) "
    "y devuelve EXCLUSIVAMENTE un JSON válido con las claves: "
    '{"impacto_bajas": "bajo|medio|alto", "riesgo_rotacion": "bajo|medio|alto", "nota_breve": "texto <= 140 chars"}.'
)


class PreMatchContextSignal(BaseModel):
    impacto_bajas: Literal["bajo", "medio", "alto"] = "bajo"
    riesgo_rotacion: Literal["bajo", "medio", "alto"] = "bajo"
    nota_breve: str = Field(default="Sin alertas relevantes de bajas o rotación.", max_length=140)

    @field_validator("nota_breve", mode="before")
    @classmethod
    def _clip_note(cls, val: Any) -> str:
        text = " ".join(str(val or "").split()).strip()
        if not text:
            return "Sin alertas relevantes de bajas o rotación."
        return text[:137] + "..." if len(text) > 140 else text


def context_confluence_penalty(signal: Optional[Dict[str, Any]]) -> float:
    """Bounded penalty (0.0 to -6.0 pts) on confluence_score; never alters Poisson/Elo probabilities."""
    if not signal:
        return 0.0
    bajas = str(signal.get("impacto_bajas") or "bajo").lower()
    rot = str(signal.get("riesgo_rotacion") or "bajo").lower()
    if bajas == "alto" or rot == "alto":
        return -6.0
    if bajas == "medio" or rot == "medio":
        return -2.5
    return 0.0


_REAL_ASYNC_CLIENT = httpx.AsyncClient


class AIContextService:
    def __init__(self, cache: Optional[FixturesCache] = None) -> None:
        self.cache = cache or FixturesCache()
        self._shared_client: Optional[httpx.AsyncClient] = None

    async def _post_gemini(self, url: str, headers: Dict[str, str], req_body: Dict[str, Any]) -> Optional[httpx.Response]:
        if httpx.AsyncClient is _REAL_ASYNC_CLIENT:
            if self._shared_client is None or self._shared_client.is_closed:
                self._shared_client = _REAL_ASYNC_CLIENT(timeout=4.0)
            return await self._shared_client.post(url, headers=headers, json=req_body)
        async with httpx.AsyncClient(timeout=4.0) as client:
            return await client.post(url, headers=headers, json=req_body)

    @staticmethod
    def _bounded_payload(raw: Dict[str, Any]) -> Dict[str, Any]:
        abs_imp = raw.get("absences_impact") or {}
        shifts = abs_imp.get("probability_shifts_pp") or {}
        max_shift = 0.0
        for v in shifts.values():
            try:
                max_shift = max(max_shift, abs(float(v)))
            except (TypeError, ValueError):
                continue
        return {
            "sport": str(raw.get("sport") or "football"),
            "match_id": raw.get("match_id") or 0,
            "max_shift_pp": round(max_shift, 2),
            "absences_summary": str(abs_imp.get("summary") or raw.get("absences_summary") or "")[:180],
            "is_high_stakes": bool(raw.get("is_high_stakes", False)),
            "is_b2b": bool(raw.get("is_b2b", False)),
            "days_since_last_match": raw.get("days_since_last_match"),
        }

    @staticmethod
    def deterministic_signal(raw: Dict[str, Any]) -> PreMatchContextSignal:
        b = AIContextService._bounded_payload(raw)
        max_shift = float(b["max_shift_pp"])
        days = b.get("days_since_last_match")
        is_b2b = bool(b["is_b2b"])
        high_stakes = bool(b["is_high_stakes"])

        if max_shift >= 6.0:
            impacto = "alto"
        elif max_shift >= 3.0:
            impacto = "medio"
        else:
            impacto = "bajo"

        if is_b2b or (days is not None and int(days) <= 2 and not high_stakes):
            rotacion = "alto"
        elif days is not None and int(days) <= 3:
            rotacion = "medio"
        else:
            rotacion = "bajo"

        notes = []
        if impacto != "bajo":
            notes.append(f"Bajas con impacto {impacto} ({max_shift:.1f} pp)")
        if rotacion != "bajo":
            notes.append(f"riesgo de rotación {rotacion} por calendario")
        nota = "; ".join(notes).capitalize() + "." if notes else "Sin alertas relevantes de bajas o rotación."
        return PreMatchContextSignal(
            impacto_bajas=impacto,  # type: ignore[arg-type]
            riesgo_rotacion=rotacion,  # type: ignore[arg-type]
            nota_breve=nota,
        )

    async def evaluate_context(self, payload: Dict[str, Any]) -> PreMatchContextSignal:
        bounded = self._bounded_payload(payload)
        data_hash = hashlib.sha256(
            json.dumps(bounded, sort_keys=True, ensure_ascii=False).encode("utf-8")
        ).hexdigest()[:12]
        cache_key = f"ai_ctx:{bounded['sport']}:{bounded['match_id']}:{data_hash}"

        cached = self.cache.get_fresh(cache_key, max_age_sec=CONTEXT_TTL_SEC)
        if isinstance(cached, dict):
            try:
                return PreMatchContextSignal.model_validate(cached)
            except Exception:
                pass

        api_key = (settings.GEMINI_API_KEY or "").strip()
        if not settings.AI_FEATURES_ENABLED or not api_key:
            return self.deterministic_signal(payload)

        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{settings.GEMINI_MODEL}:generateContent"
        )
        req_body = {
            "systemInstruction": {"parts": [{"text": _CONTEXT_SYSTEM_PROMPT}]},
            "contents": [
                {
                    "role": "user",
                    "parts": [{"text": json.dumps(bounded, ensure_ascii=False)}],
                }
            ],
            "generationConfig": {
                "temperature": 0.1,
                "maxOutputTokens": 120,
                "responseMimeType": "application/json",
            },
        }
        try:
            resp = await self._post_gemini(
                url,
                headers={
                    "Content-Type": "application/json",
                    "x-goog-api-key": api_key,
                },
                req_body=req_body,
            )
            if resp is None or resp.status_code != 200:
                return self.deterministic_signal(payload)
            data = resp.json()
            raw_text = (
                data.get("candidates", [{}])[0]
                .get("content", {})
                .get("parts", [{}])[0]
                .get("text", "")
                .strip()
            )
            parsed = PreMatchContextSignal.model_validate_json(raw_text)
            self.cache.put(cache_key, parsed.model_dump(), ttl_sec=CONTEXT_TTL_SEC)
            return parsed
        except Exception:
            return self.deterministic_signal(payload)
