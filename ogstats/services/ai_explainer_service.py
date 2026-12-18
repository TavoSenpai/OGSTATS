"""Cached lightweight LLM pick explainer with strict metric grounding and deterministic fallback."""

import hashlib
import json
from typing import Any, Dict, Optional

import httpx

from ogstats.core.config import settings
from ogstats.infrastructure.repositories.fixtures_cache import FixturesCache

_SYSTEM_PROMPT = (
    "Eres un analista deportivo cuantitativo para OGSTATS. "
    "Redacta exactamente 1 o 2 frases breves en español claro sobre el pick usando ÚNICAMENTE las métricas proporcionadas. "
    "PROHIBIDO inventar cifras, porcentajes, goles o nombres que no aparezcan en el JSON. "
    "Menciona primero la fortaleza principal del pick y luego el principal riesgo a vigilar."
)


_REAL_ASYNC_CLIENT = httpx.AsyncClient


class AIExplainerService:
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
        return {
            "sport": str(raw.get("sport") or "football"),
            "match_id": raw.get("match_id") or 0,
            "pick_key": str(raw.get("pick_key") or raw.get("id") or "pick"),
            "selection": str(raw.get("selection") or ""),
            "probability_pct": str(raw.get("probability_pct") or ""),
            "fair_odd": raw.get("fair_odd"),
            "league": str(raw.get("league") or ""),
            "expected_goals": raw.get("expected_goals"),
            "trend_label": str(raw.get("trend_label") or ""),
            "absences_summary": str(raw.get("absences_summary") or ""),
            "h2h_short": str(raw.get("h2h_short") or ""),
        }

    @staticmethod
    def _deterministic_summary(b: Dict[str, Any]) -> str:
        sel = b["selection"] or "Esta selección"
        prob = b["probability_pct"]
        odd = b.get("fair_odd")
        trend = b["trend_label"]
        abs_sum = b["absences_summary"]
        xg = b.get("expected_goals")

        strength_parts = [f"{sel} se respalda en {prob} de probabilidad"] if prob else [sel]
        if odd is not None:
            strength_parts.append(f"cuota justa {float(odd):.2f}")
        if trend:
            strength_parts.append(f"tendencia {trend}")
        if xg is not None:
            strength_parts.append(f"Goles esp. {xg}")

        risk = (
            f"A vigilar: {abs_sum}."
            if abs_sum
            else "A vigilar: la varianza propia del partido y posibles ajustes de última hora."
        )
        return f"{', '.join(strength_parts)}. {risk}"

    async def explain_pick(self, payload: Dict[str, Any]) -> str:
        bounded = self._bounded_payload(payload)
        if not bounded["selection"]:
            return ""

        data_hash = hashlib.sha256(
            json.dumps(bounded, sort_keys=True, ensure_ascii=False).encode("utf-8")
        ).hexdigest()[:12]
        cache_key = (
            f"ai_summary:{bounded['sport']}:{bounded['match_id']}:{bounded['pick_key']}:{data_hash}"
        )

        ttl = max(60, int(settings.AI_SUMMARY_TTL_SEC or 21600))
        cached = self.cache.get_fresh(cache_key, max_age_sec=ttl)
        if isinstance(cached, str) and cached.strip():
            return cached.strip()

        api_key = (settings.GEMINI_API_KEY or "").strip()
        if not settings.AI_FEATURES_ENABLED or not api_key:
            return self._deterministic_summary(bounded)

        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{settings.GEMINI_MODEL}:generateContent"
        )
        req_body = {
            "systemInstruction": {"parts": [{"text": _SYSTEM_PROMPT}]},
            "contents": [
                {
                    "role": "user",
                    "parts": [{"text": json.dumps(bounded, ensure_ascii=False)}],
                }
            ],
            "generationConfig": {
                "temperature": 0.2,
                "maxOutputTokens": 140,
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
                return self._deterministic_summary(bounded)
            data = resp.json()
            text = (
                data.get("candidates", [{}])[0]
                .get("content", {})
                .get("parts", [{}])[0]
                .get("text", "")
                .strip()
            )
            if not text:
                return self._deterministic_summary(bounded)
            cleaned = " ".join(text.replace("**", "").split())
            self.cache.put(cache_key, cleaned, ttl_sec=ttl)
            return cleaned
        except Exception:
            return self._deterministic_summary(bounded)
