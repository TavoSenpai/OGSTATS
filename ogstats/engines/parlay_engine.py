"""Pure Mathematical Parlay Recommendation Engine (zero-correlation multi-leg builder)."""

from itertools import combinations
import math
from typing import Any, Dict, List, Optional, Tuple


class ParlayRecommendationEngine:
    """
    Construye hasta 3 parleys curados (Conservador, Equilibrado, Valor) a partir de
    picks pre-partido, garantizando cero correlación (máximo 1 pick por match_id)
    y priorizando diversificación de ligas y categorías.
    """

    PROFILES: List[Dict[str, Any]] = [
        {
            "id": "parlay_conservador",
            "profile": "Conservador",
            "title": "Parlay Conservador • Alta Probabilidad",
            "min_prob": 0.63,
            "max_prob": 0.90,
            "min_odd": 1.12,
            "max_odd": 1.58,
            "target_odd_low": 2.10,
            "target_odd_high": 3.10,
            "target_odd_mid": 2.55,
            "preferred_roles": ("anchor", "sweet_spot"),
            "confidence_label": "Alta",
        },
        {
            "id": "parlay_equilibrado",
            "profile": "Equilibrado",
            "title": "Parlay Equilibrado • Punto Medio",
            "min_prob": 0.53,
            "max_prob": 0.75,
            "min_odd": 1.33,
            "max_odd": 1.92,
            "target_odd_low": 2.80,
            "target_odd_high": 4.80,
            "target_odd_mid": 3.65,
            "preferred_roles": ("sweet_spot", "anchor"),
            "confidence_label": "Media-Alta",
        },
        {
            "id": "parlay_valor",
            "profile": "Valor",
            "title": "Parlay de Valor • Alto Retorno",
            "min_prob": 0.43,
            "max_prob": 0.68,
            "min_odd": 1.47,
            "max_odd": 2.40,
            "target_odd_low": 4.50,
            "target_odd_high": 8.50,
            "target_odd_mid": 5.80,
            "preferred_roles": ("value_upside", "sweet_spot"),
            "confidence_label": "Moderada",
        },
    ]

    @staticmethod
    def _normalize_leg(pk: Dict[str, Any]) -> Dict[str, Any]:
        prob = float(pk.get("probability") or 0.0)
        fair_odd = float(pk.get("fair_odd") or (round(1.0 / max(0.02, prob), 2)))
        role = pk.get("pick_role")
        if not role:
            role = "anchor" if fair_odd < 1.40 else ("sweet_spot" if fair_odd <= 2.15 else "value_upside")
        return {
            "sport": str(pk.get("sport") or "football"),
            "league_code": str(pk.get("league_code") or ""),
            "league_name": str(pk.get("league_name") or pk.get("league_code") or ""),
            "match_id": pk.get("match_id"),
            "home_team": str(pk.get("home_team") or ""),
            "away_team": str(pk.get("away_team") or ""),
            "category": str(pk.get("category") or ""),
            "market_label": str(pk.get("market_label") or ""),
            "selection": str(pk.get("selection") or ""),
            "probability": round(prob, 4),
            "probability_pct": str(pk.get("probability_pct") or f"{prob * 100:.1f}%"),
            "fair_odd": round(fair_odd, 2),
            "pick_role": role,
            "trend_label": str(pk.get("trend_label") or ""),
        }

    @staticmethod
    def _recommendation_copy(profile: str, legs_count: int, est_odd: float) -> str:
        if profile == "Conservador":
            return f"Combina estos {legs_count} picks de alta probabilidad para elevar el momio a ~{est_odd:.2f}x."
        if profile == "Equilibrado":
            return f"Punto medio valor–probabilidad: {legs_count} selecciones de distintos partidos para buscar ~{est_odd:.2f}x."
        return f"Combinación de alto valor con {legs_count} selecciones para un retorno estimado de ~{est_odd:.2f}x."

    @staticmethod
    def _combo_score(
        legs: Tuple[Dict[str, Any], ...],
        spec: Dict[str, Any],
        used_match_ids: set,
        allow_reuse_penalty: bool,
    ) -> float:
        n = len(legs)
        comb_fair = math.prod(float(l["fair_odd"]) for l in legs)
        est_odd = comb_fair * (0.96 ** n)
        comb_prob = math.prod(float(l["probability"]) for l in legs)

        # Distance from profile target odd window
        low, high, mid = spec["target_odd_low"], spec["target_odd_high"], spec["target_odd_mid"]
        if low <= est_odd <= high:
            odd_score = 24.0 - abs(est_odd - mid) * 2.5
        elif est_odd < low:
            odd_score = 10.0 - (low - est_odd) * 14.0
        else:
            odd_score = 10.0 - (est_odd - high) * 4.0

        # Quality of individual legs
        quality = sum(
            float(l.get("_quality_score", 60.0)) for l in legs
        ) / n

        # Diversification across leagues and categories
        unique_leagues = len({l["league_code"] for l in legs})
        unique_cats = len({l["category"] for l in legs})
        div_bonus = (unique_leagues - 1) * 4.5 + (unique_cats - 1) * 3.0

        # Role alignment bonus
        pref_roles = spec["preferred_roles"]
        role_bonus = sum(4.0 if l["pick_role"] == pref_roles[0] else (1.5 if l["pick_role"] in pref_roles else -2.0) for l in legs)

        # Prefer 3 legs slightly when target odd fits, otherwise 2 legs is fine
        leg_bonus = 3.0 if n == 3 and est_odd >= low * 0.9 else 0.0

        reuse_pen = 0.0
        if allow_reuse_penalty:
            reuse_pen = sum(12.0 for l in legs if l["match_id"] in used_match_ids)

        return odd_score + (quality * 0.45) + (comb_prob * 20.0) + div_bonus + role_bonus + leg_bonus - reuse_pen

    def build_parlays(
        self,
        picks_pool: List[Dict[str, Any]],
        max_parlays: int = 3,
    ) -> List[Dict[str, Any]]:
        if not picks_pool or max_parlays <= 0:
            return []

        # Filter strictly pre-match picks with valid match_id and probability
        pre_picks: List[Dict[str, Any]] = []
        for raw in picks_pool:
            if raw.get("status_state") != "pre":
                continue
            if raw.get("match_id") is None:
                continue
            prob = float(raw.get("probability") or 0.0)
            fair_odd = float(raw.get("fair_odd") or 0.0)
            if prob <= 0.05 or fair_odd <= 1.01:
                continue
            norm = self._normalize_leg(raw)
            norm["_quality_score"] = float(raw.get("value_score") or raw.get("curator_score") or (prob * 100.0))
            pre_picks.append(norm)

        unique_matches = {p["match_id"] for p in pre_picks}
        if len(unique_matches) < 2:
            return []

        allow_reuse_penalty = len(unique_matches) >= 5
        parlays: List[Dict[str, Any]] = []
        used_signatures: set = set()
        used_match_ids: set = set()

        for spec in self.PROFILES:
            if len(parlays) >= max_parlays:
                break

            # Filter eligible legs for this profile, keeping at most top 1 pick per match_id
            by_match: Dict[Any, Dict[str, Any]] = {}
            for p in pre_picks:
                if not (spec["min_prob"] <= p["probability"] <= spec["max_prob"]):
                    continue
                if not (spec["min_odd"] <= p["fair_odd"] <= spec["max_odd"]):
                    continue
                mid = p["match_id"]
                cur = by_match.get(mid)
                if cur is None or p["_quality_score"] > cur["_quality_score"]:
                    by_match[mid] = p

            eligible = sorted(by_match.values(), key=lambda x: x["_quality_score"], reverse=True)[:10]
            if len(eligible) < 2:
                continue

            best_combo: Optional[Tuple[Dict[str, Any], ...]] = None
            best_score = -1e9
            for k in (2, 3):
                if len(eligible) < k:
                    continue
                for combo in combinations(eligible, k):
                    sig = tuple(sorted((str(l["match_id"]), l["selection"]) for l in combo))
                    if sig in used_signatures:
                        continue
                    sc = self._combo_score(combo, spec, used_match_ids, allow_reuse_penalty)
                    if sc > best_score:
                        best_score = sc
                        best_combo = combo

            if not best_combo:
                continue

            sig = tuple(sorted((str(l["match_id"]), l["selection"]) for l in best_combo))
            used_signatures.add(sig)
            for l in best_combo:
                used_match_ids.add(l["match_id"])

            legs_count = len(best_combo)
            comb_prob = round(math.prod(float(l["probability"]) for l in best_combo), 4)
            comb_fair = round(math.prod(float(l["fair_odd"]) for l in best_combo), 2)
            est_odd = round(comb_fair * (0.96 ** legs_count), 2)

            clean_legs = [
                {k: v for k, v in l.items() if not k.startswith("_")}
                for l in best_combo
            ]

            parlays.append({
                "id": spec["id"],
                "profile": spec["profile"],
                "title": spec["title"],
                "recommendation_copy": self._recommendation_copy(spec["profile"], legs_count, est_odd),
                "legs_count": legs_count,
                "combined_probability": comb_prob,
                "combined_probability_pct": f"{comb_prob * 100:.1f}%",
                "combined_fair_odd": comb_fair,
                "estimated_odd": est_odd,
                "confidence_label": spec["confidence_label"],
                "legs": clean_legs,
            })

        return parlays
