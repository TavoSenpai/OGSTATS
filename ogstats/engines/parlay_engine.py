"""Pure Mathematical Parlay Recommendation Engine (zero-correlation multi-leg builder)."""

from itertools import combinations
import math
from typing import Any, Dict, List, Optional, Tuple

from ogstats.core.config import settings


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
            "pick_key": pk.get("pick_key") or pk.get("id"),
            "spec": pk.get("spec"),
            "match_date": pk.get("match_date") or pk.get("date") or "",
            "risk_tier": pk.get("risk_tier"),
            "value_alternative": pk.get("value_alternative"),
            "conviction_tier": pk.get("conviction_tier"),
            "context_alert": pk.get("context_alert"),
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

    @staticmethod
    def _parse_trend_hits(trend_label: str) -> Optional[int]:
        import re
        m = re.search(r"(\d+)\s*/\s*\d+", str(trend_label or ""))
        return int(m.group(1)) if m else None

    @staticmethod
    def _matches_direction(leg: Dict[str, Any], direction: str) -> bool:
        d = direction.strip().lower()
        pk = str(leg.get("pick_key") or "").lower()
        sel = str(leg.get("selection") or "").lower()
        if d == "over":
            return "_o" in pk or "_over_" in pk or "más de" in sel or "mas de" in sel
        if d == "under":
            return "_u" in pk or "_under_" in pk or "menos de" in sel
        if d == "home":
            return "home" in pk or "1x" in pk or (leg.get("home_team") or "").lower() in sel
        if d == "away":
            return "away" in pk or "x2" in pk or (leg.get("away_team") or "").lower() in sel
        if d == "btts":
            return "btts" in pk or "ambos" in sel
        return True

    def build_custom_parlay(
        self,
        picks_pool: List[Dict[str, Any]],
        criteria: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Build a custom zero-correlation parlay strictly from existing picks_pool."""
        sport_filter = str(criteria.get("sport") or "all").lower()
        leagues_filter = {str(x).upper() for x in (criteria.get("leagues") or []) if str(x).strip()}
        legs_target = max(2, min(6, int(criteria.get("legs_count") or 3)))
        risk_profile = str(criteria.get("risk_profile") or "Equilibrado")
        include_mkts = {str(x).lower() for x in (criteria.get("include_markets") or []) if str(x).strip()}
        exclude_mkts = {str(x).lower() for x in (criteria.get("exclude_markets") or []) if str(x).strip()}
        include_teams = [str(x).strip().lower() for x in (criteria.get("include_teams") or []) if str(x).strip()]
        exclude_teams = [str(x).strip().lower() for x in (criteria.get("exclude_teams") or []) if str(x).strip()]
        min_total_odd = float(criteria["min_total_odd"]) if criteria.get("min_total_odd") is not None else None
        max_total_odd = float(criteria["max_total_odd"]) if criteria.get("max_total_odd") is not None else None
        min_leg_prob = float(criteria["min_leg_prob"]) if criteria.get("min_leg_prob") is not None else None
        direction = str(criteria.get("direction") or "").strip().lower() or None
        min_trend_hits = int(criteria["min_trend_hits"]) if criteria.get("min_trend_hits") is not None else None
        avoid_high_absences = bool(criteria.get("avoid_high_absences") or False)
        min_conviction = str(criteria.get("min_conviction") or "").strip() or None
        exclude_mids = {int(x) for x in (criteria.get("exclude_match_ids") or [])}
        locked_raw = list(criteria.get("locked_legs") or [])
        low_odd_thr = float(settings.LOW_ODD_THRESHOLD)
        prefer_higher_odds = bool(
            criteria.get("prefer_higher_odds")
            if criteria.get("prefer_higher_odds") is not None
            else (risk_profile == "Valor" or (min_total_odd is not None and min_total_odd >= 3.0))
        )

        def _promote_alt_if_needed(leg: Dict[str, Any]) -> Dict[str, Any]:
            if not prefer_higher_odds or float(leg.get("fair_odd") or 9.0) >= low_odd_thr:
                return leg
            alt = leg.get("value_alternative")
            if not isinstance(alt, dict):
                return leg
            alt_odd = float(alt.get("fair_odd") or 0.0)
            alt_prob = float(alt.get("probability") or 0.0)
            if alt_odd < low_odd_thr or alt_prob < 0.44:
                return leg
            return {
                **leg,
                "category": str(alt.get("category") or leg["category"]),
                "market_label": str(alt.get("market_label") or leg["market_label"]),
                "selection": str(alt.get("selection") or leg["selection"]),
                "probability": round(alt_prob, 4),
                "probability_pct": str(alt.get("probability_pct") or f"{alt_prob * 100:.1f}%"),
                "fair_odd": round(alt_odd, 2),
                "pick_key": alt.get("pick_key") or leg.get("pick_key"),
                "spec": alt.get("spec") if alt.get("spec") is not None else leg.get("spec"),
                "risk_tier": "alto" if alt_odd >= float(settings.HIGH_RISK_MIN_ODD) else "equilibrado",
                "value_alternative": None,
            }

        def _matches_market(leg: Dict[str, Any], targets: set) -> bool:
            cat = leg["category"].lower()
            mkt = leg["market_label"].lower()
            return any(t in cat or t in mkt for t in targets)

        drop_counts: Dict[str, int] = {}

        def _drop(reason: str) -> None:
            drop_counts[reason] = drop_counts.get(reason, 0) + 1

        eligible: List[Dict[str, Any]] = []
        for raw in picks_pool:
            leg = _promote_alt_if_needed(self._normalize_leg(raw))
            mid = leg.get("match_id")
            if mid is None or int(mid) in exclude_mids:
                _drop("exclude_match_ids")
                continue
            if sport_filter != "all" and leg["sport"].lower() != sport_filter:
                _drop("sport")
                continue
            if leagues_filter and leg["league_code"].upper() not in leagues_filter:
                _drop("leagues")
                continue
            matchup_txt = f"{leg['home_team']} {leg['away_team']}".lower()
            if include_teams and not any(t in matchup_txt for t in include_teams):
                _drop("include_teams")
                continue
            if exclude_teams and any(t in matchup_txt for t in exclude_teams):
                _drop("exclude_teams")
                continue
            if include_mkts and not _matches_market(leg, include_mkts):
                _drop("include_markets")
                continue
            if exclude_mkts and _matches_market(leg, exclude_mkts):
                _drop("exclude_markets")
                continue
            if direction and not self._matches_direction(leg, direction):
                _drop("direction")
                continue
            if min_leg_prob is not None and float(leg["probability"]) < min_leg_prob:
                _drop("min_leg_prob")
                continue
            if min_trend_hits is not None:
                hits = self._parse_trend_hits(leg.get("trend_label") or "")
                if hits is None or hits < min_trend_hits:
                    _drop("min_trend_hits")
                    continue
            if avoid_high_absences:
                ctx = leg.get("context_alert") or {}
                if isinstance(ctx, dict) and ctx.get("impacto_bajas") == "alto":
                    _drop("avoid_high_absences")
                    continue
            if min_conviction:
                tier = str(leg.get("conviction_tier") or "Estándar")
                if min_conviction == "Alta convicción" and tier != "Alta convicción":
                    _drop("min_conviction")
                    continue
                if min_conviction == "Estándar" and tier == "Cautela":
                    _drop("min_conviction")
                    continue
            leg["_quality_score"] = float(raw.get("value_score") or (leg["probability"] * 100.0))
            eligible.append(leg)

        def _rank_key(l: Dict[str, Any]) -> Tuple[float, float]:
            p = float(l["probability"])
            odd = float(l["fair_odd"])
            q = float(l.get("_quality_score", 60.0))
            if risk_profile == "Conservador":
                return (p * 100.0 + q * 0.2, -odd)
            if risk_profile == "Valor" or (min_total_odd is not None and min_total_odd >= 3.0):
                hr_bonus = 10.0 if l.get("risk_tier") == "alto" else 0.0
                return (q + min(30.0, (odd - 1.0) * 18.0) + p * 20.0 + hr_bonus, odd)
            if max_total_odd is not None:
                return (p * 100.0 + q * 0.3, -odd)
            return (q * 0.65 + p * 40.0, p)

        best_by_match: Dict[int, Dict[str, Any]] = {}
        for l in eligible:
            mid = int(l["match_id"])
            if mid not in best_by_match or _rank_key(l) > _rank_key(best_by_match[mid]):
                best_by_match[mid] = l

        unique_pool = sorted(best_by_match.values(), key=_rank_key, reverse=True)

        chosen: List[Dict[str, Any]] = []
        used_mids: set = set()

        for lk in locked_raw:
            lk_mid = lk.get("match_id")
            if lk_mid is None or int(lk_mid) in used_mids:
                continue
            lk_sel = str(lk.get("selection") or "").strip().lower()
            matched = next(
                (
                    l for l in eligible
                    if int(l["match_id"]) == int(lk_mid)
                    and (not lk_sel or l["selection"].strip().lower() == lk_sel)
                ),
                None,
            )
            if matched and len(chosen) < legs_target:
                chosen.append(matched)
                used_mids.add(int(matched["match_id"]))

        used_leagues = {l["league_code"] for l in chosen}
        used_cats = {l["category"] for l in chosen}

        for prefer_diverse in (True, False):
            for l in unique_pool:
                if len(chosen) >= legs_target:
                    break
                mid = int(l["match_id"])
                if mid in used_mids:
                    continue
                if prefer_diverse and (l["league_code"] in used_leagues and l["category"] in used_cats):
                    continue
                chosen.append(l)
                used_mids.add(mid)
                used_leagues.add(l["league_code"])
                used_cats.add(l["category"])

        # Adjust towards min_total_odd / max_total_odd using alternatives from remaining pool
        if chosen and min_total_odd is not None:
            for _ in range(len(chosen)):
                est_now = math.prod(float(l["fair_odd"]) for l in chosen) * (0.96 ** len(chosen))
                if est_now >= min_total_odd:
                    break
                rem_cands = [l for l in unique_pool if int(l["match_id"]) not in used_mids]
                if not rem_cands:
                    break
                rem_cands.sort(key=lambda x: float(x["fair_odd"]), reverse=True)
                lowest_idx = min(range(len(chosen)), key=lambda i: float(chosen[i]["fair_odd"]))
                if float(rem_cands[0]["fair_odd"]) > float(chosen[lowest_idx]["fair_odd"]):
                    old_mid = int(chosen[lowest_idx]["match_id"])
                    chosen[lowest_idx] = rem_cands[0]
                    used_mids.discard(old_mid)
                    used_mids.add(int(rem_cands[0]["match_id"]))
                else:
                    break
        elif chosen and max_total_odd is not None:
            for _ in range(len(chosen)):
                est_now = math.prod(float(l["fair_odd"]) for l in chosen) * (0.96 ** len(chosen))
                if est_now <= max_total_odd:
                    break
                rem_cands = [l for l in unique_pool if int(l["match_id"]) not in used_mids]
                if not rem_cands:
                    break
                rem_cands.sort(key=lambda x: float(x["fair_odd"]))
                highest_idx = max(range(len(chosen)), key=lambda i: float(chosen[i]["fair_odd"]))
                if float(rem_cands[0]["fair_odd"]) < float(chosen[highest_idx]["fair_odd"]):
                    old_mid = int(chosen[highest_idx]["match_id"])
                    chosen[highest_idx] = rem_cands[0]
                    used_mids.discard(old_mid)
                    used_mids.add(int(rem_cands[0]["match_id"]))
                else:
                    break

        alternatives = [
            {k: v for k, v in l.items() if k != "_quality_score"}
            for l in unique_pool
            if int(l["match_id"]) not in used_mids
        ][:8]
        clean_legs = [{k: v for k, v in l.items() if k != "_quality_score"} for l in chosen]

        shortfall_reason: Optional[str] = None
        bottleneck_filter: Optional[str] = None
        suggested_relaxation: Optional[Dict[str, Any]] = None
        _RELAX_LABELS = {
            "leagues": ("liga", {"leagues": []}),
            "include_teams": ("equipos incluidos", {"include_teams": []}),
            "exclude_teams": ("equipos excluidos", {"exclude_teams": []}),
            "include_markets": ("mercado incluido", {"include_markets": []}),
            "exclude_markets": ("mercados excluidos", {"exclude_markets": []}),
            "direction": ("dirección del pick", {"direction": None}),
            "min_leg_prob": ("probabilidad mínima", {"min_leg_prob": None}),
            "min_trend_hits": ("racha reciente", {"min_trend_hits": None}),
            "avoid_high_absences": ("filtro de bajas", {"avoid_high_absences": False}),
            "min_conviction": ("nivel de convicción", {"min_conviction": None}),
            "sport": ("deporte", {"sport": "all"}),
        }
        if len(clean_legs) < legs_target and drop_counts:
            top_key = max(drop_counts.items(), key=lambda kv: kv[1])[0]
            if top_key in _RELAX_LABELS:
                lbl, relax_patch = _RELAX_LABELS[top_key]
                bottleneck_filter = lbl
                suggested_relaxation = relax_patch

        if len(clean_legs) < 2:
            bn_txt = f" (filtro más restrictivo: {bottleneck_filter})" if bottleneck_filter else ""
            shortfall_reason = (
                f"Solo hay {len(clean_legs)} partido(s) vigente(s) que cumplen estos filtros{bn_txt}. "
                "Relaja los filtros para armar un parlay de al menos 2 selecciones."
            )
        elif len(clean_legs) < legs_target:
            bn_txt = f" El filtro más restrictivo fue '{bottleneck_filter}'." if bottleneck_filter else ""
            shortfall_reason = (
                f"Se encontraron {len(clean_legs)} de {legs_target} selecciones solicitadas "
                f"con los partidos vigentes y sin repetir encuentro.{bn_txt}"
            )

        if clean_legs:
            comb_prob = math.prod(float(l["probability"]) for l in clean_legs)
            comb_fair = math.prod(float(l["fair_odd"]) for l in clean_legs)
            est_odd = round(comb_fair * (0.96 ** len(clean_legs)), 2)
        else:
            comb_prob = 0.0
            comb_fair = 0.0
            est_odd = 0.0

        applied_filters: Dict[str, Any] = {
            "sport": sport_filter,
            "leagues": sorted(leagues_filter),
            "legs_count": legs_target,
            "risk_profile": risk_profile,
            "include_markets": sorted(include_mkts),
            "exclude_markets": sorted(exclude_mkts),
        }
        if include_teams:
            applied_filters["include_teams"] = include_teams
        if exclude_teams:
            applied_filters["exclude_teams"] = exclude_teams
        if min_total_odd is not None:
            applied_filters["min_total_odd"] = min_total_odd
        if max_total_odd is not None:
            applied_filters["max_total_odd"] = max_total_odd
        if min_leg_prob is not None:
            applied_filters["min_leg_prob"] = min_leg_prob
        if direction:
            applied_filters["direction"] = direction
        if min_trend_hits is not None:
            applied_filters["min_trend_hits"] = min_trend_hits
        if avoid_high_absences:
            applied_filters["avoid_high_absences"] = True
        if min_conviction:
            applied_filters["min_conviction"] = min_conviction
        if prefer_higher_odds:
            applied_filters["prefer_higher_odds"] = True

        return {
            "id": f"custom_parlay_{risk_profile.lower()}_{len(clean_legs)}",
            "profile": risk_profile,
            "title": f"Parlay {risk_profile} • {len(clean_legs)} selecciones",
            "legs": clean_legs,
            "alternatives": alternatives,
            "combined_probability": round(comb_prob, 4),
            "combined_probability_pct": f"{comb_prob * 100:.1f}%",
            "combined_fair_odd": round(comb_fair, 2),
            "estimated_odd": est_odd,
            "applied_filters": applied_filters,
            "explanation": (
                self._recommendation_copy(risk_profile, len(clean_legs), est_odd)
                if len(clean_legs) >= 2
                else "No hay suficientes selecciones independientes para combinar."
            ),
            "shortfall_reason": shortfall_reason,
            "bottleneck_filter": bottleneck_filter,
            "suggested_relaxation": suggested_relaxation,
        }
