"""Quantitative Multi-Market Picks Recommendation Engine with Market Edge, Calibration & Scout Evidence."""

from typing import AbstractSet, Any, Dict, List, Optional

from ogstats.core.config import settings
from ogstats.engines.calibration import (
    HierarchicalPlattCalibrator,
    blend_logit_probabilities,
    calibrated_confidence_tier,
)
from ogstats.engines.live_progression_engine import is_live_pick_valid
from ogstats.engines.statistical_guards import (
    MIN_PUBLISHED_PROB,
    apply_temperature_scaling,
    are_picks_redundant,
    are_picks_script_incoherent,
    classify_match_script,
    compute_cross_market_bonus,
    compute_script_alignment_adjustment,
    is_shadow_pick,
)


class PicksRecommendationEngine:
    """
    Synthesizes calibrated model outputs across 1X2, Goals, Corners, Cards, Player Props,
    Elo ratings, WAR absences, Head-to-Head (H2H), Recent Form, and Market Consensus Odds
    into high-conviction, evidence-backed picks.
    """

    @staticmethod
    def _fair_odd(prob: float) -> float:
        return round(1.0 / max(0.02, prob), 2)

    @staticmethod
    def _american_odd(prob: float) -> Optional[int]:
        if not (0.01 < prob < 0.99):
            return None
        dec = 1.0 / prob
        if dec >= 2.0:
            return int(round((dec - 1.0) * 100))
        return int(round(-100.0 / (dec - 1.0)))

    @staticmethod
    def _classify_pick_profile(fair_odd: float) -> str:
        if fair_odd < settings.LOW_ODD_THRESHOLD:
            return "anchor"
        if fair_odd < settings.HIGH_RISK_MIN_ODD:
            return "balanced"
        return "plus_money"

    @staticmethod
    def _classify_risk_tier(fair_odd: float, prob: float) -> str:
        if fair_odd >= settings.HIGH_RISK_MIN_ODD or prob < 0.52:
            return "alto"
        if fair_odd < settings.LOW_ODD_THRESHOLD or prob >= 0.69:
            return "conservador"
        return "equilibrado"

    @classmethod
    def _build_value_alt(cls, alt: Dict[str, Any]) -> Dict[str, Any]:
        alt_p = float(alt.get("probability") or 0.0)
        return {
            "pick_key": str(alt.get("id") or ""),
            "category": str(alt.get("category") or ""),
            "spec": alt.get("spec"),
            "selection": alt["selection"],
            "market_label": alt["market_label"],
            "probability": alt["probability"],
            "probability_pct": alt["probability_pct"],
            "fair_odd": alt["fair_odd"],
            "american_odd": alt.get("american_odd") or cls._american_odd(alt_p),
            "rationale": alt.get("rationale", ""),
        }

    @staticmethod
    def _compute_empirical_confluence(
        recent_games: List[Dict[str, Any]],
        h2h_matches: List[Dict[str, Any]],
        evaluator: Any,
    ) -> Dict[str, Any]:
        """Retorna {recent_hits, recent_n, recent_rate, h2h_hits, h2h_n, h2h_rate,
        combined_rate, avg_recent_goals, high_scoring_4plus_rate}."""
        recent_evals: List[bool] = []
        tot_goals: List[int] = []
        for g in (recent_games or [])[:10]:
            if g.get("home_goals") is not None and g.get("away_goals") is not None:
                tot_goals.append(int(g["home_goals"]) + int(g["away_goals"]))
            res = evaluator(g) if evaluator is not None else None
            if res is not None:
                recent_evals.append(bool(res))

        recent_n = len(recent_evals)
        recent_hits = sum(1 for x in recent_evals if x)
        recent_rate = round(recent_hits / recent_n, 4) if recent_n > 0 else None

        h2h_evals: List[bool] = []
        for m in (h2h_matches or [])[:8]:
            res = evaluator(m) if evaluator is not None else None
            if res is not None:
                h2h_evals.append(bool(res))

        h2h_n = len(h2h_evals)
        h2h_hits = sum(1 for x in h2h_evals if x)
        h2h_rate = round(h2h_hits / h2h_n, 4) if h2h_n > 0 else None

        if recent_rate is not None and h2h_rate is not None:
            combined_rate = round(0.65 * recent_rate + 0.35 * h2h_rate, 4)
        elif recent_rate is not None:
            combined_rate = recent_rate
        elif h2h_rate is not None:
            combined_rate = h2h_rate
        else:
            combined_rate = None

        avg_recent_goals = round(sum(tot_goals) / len(tot_goals), 2) if tot_goals else None
        high_scoring_4plus_rate = (
            round(sum(1 for t in tot_goals if t >= 4) / len(tot_goals), 4) if tot_goals else None
        )

        return {
            "recent_hits": recent_hits,
            "recent_n": recent_n,
            "recent_rate": recent_rate,
            "h2h_hits": h2h_hits,
            "h2h_n": h2h_n,
            "h2h_rate": h2h_rate,
            "combined_rate": combined_rate,
            "avg_recent_goals": avg_recent_goals,
            "high_scoring_4plus_rate": high_scoring_4plus_rate,
        }

    @staticmethod
    def _classify_pick_role(prob: float, fair_odd: float) -> str:
        """'sweet_spot' (1.40 <= odd <= 2.15) | 'anchor' (odd < 1.40) | 'value_upside' (odd > 2.15)."""
        if fair_odd < 1.40:
            return "anchor"
        if fair_odd <= 2.15:
            return "sweet_spot"
        return "value_upside"

    @staticmethod
    def _value_utility_score(
        prob: float,
        fair_odd: float,
        edge_pct: Optional[float],
        confluence: Dict[str, Any],
        base_confidence: int,
    ) -> float:
        """Puntaje compuesto sin penalizaciones artificiales de momio (+/-),
        equilibrando probabilidad calibrada, confluencia empírica y edge vs mercado."""
        score = (prob * 62.0) + (base_confidence * 0.35)

        comb_rate = confluence.get("combined_rate")
        if comb_rate is not None:
            score += (float(comb_rate) - 0.50) * 20.0
        rec_rate = confluence.get("recent_rate")
        h2h_rate = confluence.get("h2h_rate")
        if rec_rate is not None and h2h_rate is not None and rec_rate >= 0.60 and h2h_rate >= 0.60:
            score += 4.0

        if edge_pct is not None:
            score += max(-6.0, min(10.0, float(edge_pct) * 1.0))

        # Balance de momios sin castigar favoritos claros de alta probabilidad
        if 1.50 <= fair_odd <= 2.15 and prob >= 0.55:
            score += 3.0
        elif 2.15 < fair_odd <= 2.50 and prob >= 0.50:
            score += 1.5

        return round(score, 2)

    @classmethod
    def _enrich_pick_value(
        cls,
        pick: Dict[str, Any],
        recent_games: List[Dict[str, Any]],
        h2h_matches: List[Dict[str, Any]],
        evaluator: Any,
    ) -> Dict[str, Any]:
        prob = float(pick["probability"])
        fair_odd = float(pick["fair_odd"])
        conf = cls._compute_empirical_confluence(recent_games, h2h_matches, evaluator)
        pick["empirical_confluence"] = conf
        pick["pick_role"] = cls._classify_pick_role(prob, fair_odd)
        pick["value_score"] = cls._value_utility_score(
            prob=prob,
            fair_odd=fair_odd,
            edge_pct=pick.get("edge_pct"),
            confluence=conf,
            base_confidence=int(pick.get("confidence_score", 60)),
        )
        return pick

    @staticmethod
    def _select_best_by_value(options: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        if not options:
            return None
        return max(
            options,
            key=lambda o: (
                1 if o.get("is_official") else 0,
                1 if (o.get("is_official") and o.get("edge_pct") is not None and float(o.get("edge_pct")) >= 3.5) else 0,
                float(o.get("confluence_score", o.get("value_score", 0.0))) + min(8.0, max(0.0, float(o.get("edge_pct") or 0.0))),
                float(o.get("value_score", 0.0)),
                int(o.get("confidence_score", 0)),
            ),
        )

    @classmethod
    def _select_optimal_line(
        cls,
        options: List[Dict[str, Any]],
        escalation_steps: Optional[Dict[str, List[str]]] = None,
        min_operable_odd: Optional[float] = None,
        promote_prob: float = 0.55,
        alt_min_prob: float = 0.44,
    ) -> Optional[Dict[str, Any]]:
        eff_min_odd = float(settings.LOW_ODD_THRESHOLD if min_operable_odd is None else min_operable_odd)
        primary_pool = [o for o in options if float(o.get("probability") or 0.0) >= promote_prob]
        base = cls._select_best_by_value(primary_pool or options)
        if not base:
            return None
        if float(base.get("fair_odd") or 9.0) >= eff_min_odd or not escalation_steps:
            return base

        by_id = {str(o.get("id")): o for o in options}
        for next_id in escalation_steps.get(str(base.get("id")), []):
            nxt = by_id.get(next_id)
            if not nxt:
                continue
            nxt_p = float(nxt.get("probability") or 0.0)
            nxt_odd = float(nxt.get("fair_odd") or 0.0)
            if nxt_p >= promote_prob and nxt_odd >= eff_min_odd:
                if (
                    nxt_p >= MIN_PUBLISHED_PROB
                    and float(nxt.get("confluence_score", 0.0)) >= 66.0
                    and not is_shadow_pick("football", str(nxt.get("category") or ""), nxt_p)
                ):
                    nxt["is_official"] = True
                return nxt
            if alt_min_prob <= nxt_p < promote_prob and nxt_odd >= eff_min_odd and "value_alternative" not in base:
                base["value_alternative"] = cls._build_value_alt(nxt)
        return base

    @staticmethod
    def _confidence_tier(score: int, is_prop: bool = False) -> str:
        if score >= 78:
            return "Alta"
        if score >= 65:
            return "Media-Alta"
        return "Valor Prop" if is_prop else "Moderada"

    @staticmethod
    def _form_dots_for_side(form_str: Optional[str], mode: str = "win") -> Optional[List[int]]:
        if not form_str:
            return None
        letters = [c for c in form_str.upper() if c in ("W", "D", "L")][-5:]
        if len(letters) < 3:
            return None
        if mode == "win":
            return [1 if c == "W" else 0 for c in letters]
        if mode == "unbeaten":
            return [1 if c in ("W", "D") else 0 for c in letters]
        if mode == "loss_opp":
            return [1 if c == "L" else 0 for c in letters]
        return None

    @staticmethod
    def _prob_to_trend_dots(prob: float, seed_val: int = 0) -> List[int]:
        hits = max(2, min(5, int(round(prob * 5.2))))
        if hits >= 5:
            return [1, 1, 1, 1, 1]
        if hits == 4:
            miss_idx = (seed_val % 3) + 1
            dots = [1, 1, 1, 1, 1]
            dots[miss_idx] = 0
            return dots
        if hits == 3:
            return [1, 0, 1, 1, 0] if (seed_val % 2 == 0) else [0, 1, 1, 0, 1]
        return [1, 0, 0, 1, 0]

    @staticmethod
    def _build_recent_history(
        games: List[Dict[str, Any]],
        evaluator: Optional[Any] = None,
        stat_label_fn: Optional[Any] = None,
    ) -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = []
        for g in games[:5]:
            if g.get("team") and g.get("opponent"):
                matchup = f"{g['team']} vs {g['opponent']}"
            else:
                matchup = f"{g.get('home_team', '')} vs {g.get('away_team', '')}".strip()
            hg = int(g.get("home_goals") or 0)
            ag = int(g.get("away_goals") or 0)
            score = str(g.get("score") or f"{hg}-{ag}")
            ev_res = evaluator(g) if evaluator is not None else None
            stat_lbl = stat_label_fn(g) if stat_label_fn is not None else None
            out.append({
                "event_id": str(g.get("id") or "") or None,
                "date": str(g.get("date") or "")[:10],
                "matchup": matchup,
                "score": score,
                "stat_label": stat_lbl,
                "result": str(g.get("result") or ""),
                "hit": bool(ev_res) if ev_res is not None else None,
                "competition": str(g.get("competition") or ""),
            })
        return out

    @classmethod
    def _build_team_comparison(
        cls,
        home_label: str,
        away_label: str,
        metric_label: str,
        h_games: List[Dict[str, Any]],
        a_games: List[Dict[str, Any]],
        home_eval: Optional[Any] = None,
        away_eval: Optional[Any] = None,
        stat_label_fn: Optional[Any] = None,
        home_condition: Optional[str] = None,
        away_condition: Optional[str] = None,
    ) -> Dict[str, Any]:
        h_matches = cls._build_recent_history(h_games, home_eval, stat_label_fn)
        a_matches = cls._build_recent_history(a_games, away_eval or home_eval, stat_label_fn)
        h_hits = sum(1 for m in h_matches if m["hit"] is True)
        h_tot = sum(1 for m in h_matches if m["hit"] is not None)
        a_hits = sum(1 for m in a_matches if m["hit"] is True)
        a_tot = sum(1 for m in a_matches if m["hit"] is not None)

        if home_condition and away_condition and home_condition != away_condition:
            if h_tot > 0 and a_tot > 0:
                summary_text = f"{home_label} {home_condition.lower()} en {h_hits}/{h_tot} · {away_label} {away_condition.lower()} en {a_hits}/{a_tot}"
            elif h_tot > 0:
                summary_text = f"{home_label} {home_condition.lower()} en {h_hits}/{h_tot}"
            elif a_tot > 0:
                summary_text = f"{away_label} {away_condition.lower()} en {a_hits}/{a_tot}"
            else:
                summary_text = "Sin historial suficiente para esta métrica"
        elif h_tot > 0 and a_tot > 0:
            summary_text = f"Se cumplió en {h_hits} de {h_tot} de {home_label} y {a_hits} de {a_tot} de {away_label}"
        elif h_tot > 0:
            summary_text = f"Se cumplió en {h_hits} de {h_tot} de {home_label}"
        elif a_tot > 0:
            summary_text = f"Se cumplió en {a_hits} de {a_tot} de {away_label}"
        else:
            summary_text = "Sin historial suficiente para esta métrica"

        home_side: Dict[str, Any] = {
            "team": home_label,
            "hits": h_hits,
            "total": h_tot,
            "matches": h_matches,
        }
        away_side: Dict[str, Any] = {
            "team": away_label,
            "hits": a_hits,
            "total": a_tot,
            "matches": a_matches,
        }
        if home_condition:
            home_side["condition_label"] = home_condition
        if away_condition:
            away_side["condition_label"] = away_condition

        return {
            "metric_label": metric_label,
            "summary_text": summary_text,
            "home": home_side,
            "away": away_side,
        }

    @classmethod
    def _attach_evidence(
        cls,
        pick: Dict[str, Any],
        dots: List[int],
        tags: List[str],
        edge_pct: Optional[float] = None,
        recent_matches: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        hit_cnt = sum(dots)
        tot_cnt = len(dots)
        pick["trend_dots"] = dots
        pick["trend_label"] = f"{hit_cnt}/{tot_cnt} recientes"
        pick["edge_pct"] = edge_pct
        if recent_matches:
            pick["recent_matches"] = recent_matches[:5]
        if edge_pct is not None and edge_pct >= 2.0:
            tags = [f"Valor +{edge_pct:.1f}% vs mercado"] + tags
        pick["evidence_tags"] = tags[:2]
        return pick

    def generate_match_picks(
        self,
        home_team: str,
        away_team: str,
        home_short: str,
        away_short: str,
        elo_home: float,
        elo_away: float,
        prediction: Dict[str, Any],
        corners: Dict[str, Any],
        cards: Dict[str, Any],
        player_props: Dict[str, Any],
        h2h: Dict[str, Any],
        absences_impact: Dict[str, Any],
        home_form: Optional[str] = None,
        away_form: Optional[str] = None,
        market_odds: Optional[Dict[str, Any]] = None,
        calibration_factors: Optional[Dict[str, float]] = None,
        calibration_temperatures: Optional[Dict[str, float]] = None,
        regression_signals: Optional[Dict[str, float]] = None,
        league_code: str = "PL",
        home_recent_games: Optional[List[Dict[str, Any]]] = None,
        away_recent_games: Optional[List[Dict[str, Any]]] = None,
        monte_carlo: Optional[Dict[str, Any]] = None,
        live_progression: Optional[Dict[str, Any]] = None,
        platt_calibrator: Optional[HierarchicalPlattCalibrator] = None,
        killed_categories: Optional[AbstractSet[str]] = None,
        context_alert: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        candidates: List[Dict[str, Any]] = []
        full_option_pool: List[Dict[str, Any]] = []
        calib = calibration_factors or {}
        temps = calibration_temperatures or {}
        reg_sig = regression_signals or {}
        mkt = market_odds or {}
        raw_prob_map: Dict[Any, float] = {}
        h_rec = list(home_recent_games or [])
        a_rec = list(away_recent_games or [])
        combined_rec = sorted(h_rec[:3] + a_rec[:2], key=lambda x: str(x.get("date") or ""), reverse=True)[:5]
        recent_pool = sorted(h_rec[:5] + a_rec[:5], key=lambda x: str(x.get("date") or ""), reverse=True)
        h2h_matches = h2h.get("recent_matches") or []

        def _cal(cat: str, p: float, mkt_p: Optional[float] = None) -> float:
            if platt_calibrator is not None:
                raw_adj = max(0.05, min(0.94, float(p)))
                if mkt_p is not None and 0.05 < float(mkt_p) < 0.95:
                    raw_adj = blend_logit_probabilities(raw_adj, float(mkt_p), w_model=0.65, w_market=0.35)
                raw_adj = max(0.05, min(0.94, raw_adj))
                cal_adj = max(
                    0.05,
                    min(0.94, platt_calibrator.predict("football", cat, raw_adj, league=league_code)),
                )
                raw_prob_map[(cat, round(cal_adj, 6))] = round(raw_adj, 4)
                return cal_adj

            f = float(calib.get(cat, 1.0))
            adj = max(0.05, min(0.94, p * f))
            if mkt_p is not None and 0.05 < float(mkt_p) < 0.95:
                adj = blend_logit_probabilities(adj, float(mkt_p), w_model=0.65, w_market=0.35)
            t = float(temps.get(cat, 1.0))
            if t > 1.0:
                adj = apply_temperature_scaling(adj, t)
            adj = max(0.05, min(0.94, adj))
            raw_prob_map[(cat, round(adj, 6))] = round(float(p), 4)
            return adj

        p_elo_home = 1.0 / (1.0 + 10.0 ** (-(float(elo_home) - float(elo_away) + 60.0) / 400.0))
        prob_shifts = (absences_impact or {}).get("probability_shifts_pp") or {}
        xg_deltas = (absences_impact or {}).get("xg_deltas") or {}
        uncertainty_blk = prediction.get("uncertainty") or {}
        mc_entropy = float((monte_carlo or {}).get("entropy", uncertainty_blk.get("score_entropy", 0.72)))
        match_script, script_confidence = classify_match_script(
            xg_h=float(prediction["expected_goals"]["home"]),
            xg_a=float(prediction["expected_goals"]["away"]),
            elo_diff=float(elo_home) - float(elo_away),
            corners_h=float((corners.get("expected") or {}).get("home", 0.0)),
            corners_a=float((corners.get("expected") or {}).get("away", 0.0)),
            rigor_index=float((cards.get("referee") or {}).get("rigor_index", 1.0)),
        )

        def _apply_multi_engine(pk: Dict[str, Any]) -> Dict[str, Any]:
            prob = float(pk["probability"])
            fair_odd = float(pk["fair_odd"])
            cat = str(pk.get("category") or "")
            pid = str(pk.get("id") or "")
            edge = pk.get("edge_pct")
            emp = pk.get("empirical_confluence") or {}
            rec_rate = emp.get("recent_rate")
            h2h_rate = emp.get("h2h_rate")

            score = 24.0 + prob * 46.0 + int(pk.get("confidence_score", 60)) * 0.22

            # 1. Elo alignment (Resultado / 1er Tiempo side)
            elo_aligned = True
            if pid in ("outcome_home", "outcome_1x", "outcome_dnb_home", "ht_outcome_home", "ht_outcome_1x"):
                if p_elo_home >= 0.52:
                    score += 6.0
                elif p_elo_home < 0.44:
                    elo_aligned = False
                    score -= 10.0
            elif pid in ("outcome_away", "outcome_x2", "outcome_dnb_away", "ht_outcome_away", "ht_outcome_x2"):
                if p_elo_home <= 0.48:
                    score += 6.0
                elif p_elo_home > 0.56:
                    elo_aligned = False
                    score -= 10.0

            # 2. WAR absences stability
            war_stable = True
            shift_h = float(prob_shifts.get("home_win_pp", 0.0) or 0.0)
            shift_a = float(prob_shifts.get("away_win_pp", 0.0) or 0.0)
            dx_h = float(xg_deltas.get("xg_home_delta", 0.0) or 0.0)
            dx_a = float(xg_deltas.get("xg_away_delta", 0.0) or 0.0)
            if pid in ("outcome_home", "outcome_1x", "outcome_dnb_home", "ht_outcome_home", "ht_outcome_1x"):
                if shift_h <= -5.0 or dx_h <= -0.30:
                    war_stable = False
                    score -= 8.0
                elif shift_a <= -4.0 or dx_a <= -0.25:
                    score += 4.0
                else:
                    score += 2.0
            elif pid in ("outcome_away", "outcome_x2", "outcome_dnb_away", "ht_outcome_away", "ht_outcome_x2"):
                if shift_a <= -5.0 or dx_a <= -0.30:
                    war_stable = False
                    score -= 8.0
                elif shift_h <= -4.0 or dx_h <= -0.25:
                    score += 4.0
                else:
                    score += 2.0
            elif cat in ("Goles", "1er Tiempo") and ("o" in pid or "btts_yes" in pid):
                if (dx_h + dx_a) <= -0.45:
                    war_stable = False
                    score -= 6.0
                else:
                    score += 2.0
            else:
                score += 2.0

            # 3. Empirical contradiction (H2H + recent form)
            empirical_aligned = True
            contradicted = False
            if prob >= 0.60 and rec_rate is not None and h2h_rate is not None:
                if float(rec_rate) < 0.40 and float(h2h_rate) < 0.40:
                    contradicted = True
                    empirical_aligned = False
                    score -= 12.0
                elif float(rec_rate) >= 0.60 and float(h2h_rate) >= 0.60:
                    score += 8.0
            elif rec_rate is not None and h2h_rate is not None and float(rec_rate) >= 0.60 and float(h2h_rate) >= 0.60:
                score += 8.0
            elif rec_rate is not None and float(rec_rate) < 0.35 and prob >= 0.62:
                empirical_aligned = False
                score -= 6.0
            elif rec_rate is not None and float(rec_rate) >= 0.60:
                score += 5.0

            # 4. Monte Carlo / Score-matrix dispersion
            mc_dispersion_ok = mc_entropy <= 0.88
            if not mc_dispersion_ok:
                score -= 5.0
            else:
                score += 2.0

            # 5. Ledger category priority + market edge
            cal_f = float(calib.get(cat, 1.0))
            score += max(-4.0, min(5.0, (cal_f - 1.0) * 28.0))
            if edge is not None:
                score += max(-4.0, min(8.0, float(edge) * 1.0))
            if cat == "1er Tiempo" and fair_odd < 1.55:
                score -= 6.0
            score += compute_cross_market_bonus(
                league_code=league_code,
                xg_h=float(prediction["expected_goals"]["home"]),
                xg_a=float(prediction["expected_goals"]["away"]),
                corners_h=float((corners.get("expected") or {}).get("home", 0.0)),
                corners_a=float((corners.get("expected") or {}).get("away", 0.0)),
                rigor_index=float((cards.get("referee") or {}).get("rigor_index", 1.0)),
                pick_id=pid,
                category=cat,
            )
            score += compute_script_alignment_adjustment(
                script=match_script,
                pick_id=pid,
                category=cat,
                rigor_index=float((cards.get("referee") or {}).get("rigor_index", 1.0)),
            )
            if mc_entropy > 0.88 and edge is None:
                score -= 2.5

            if context_alert:
                from ogstats.services.ai_context_service import context_confluence_penalty

                score += context_confluence_penalty(context_alert)

            confluence_score = round(max(0.0, min(100.0, score)), 1)
            profile = self._classify_pick_profile(fair_odd)

            if profile == "anchor":
                is_off = prob >= 0.72 and confluence_score >= 70.0 and not contradicted and war_stable
            elif profile == "balanced":
                is_off = prob >= 0.58 and confluence_score >= 66.0 and (edge is None or float(edge) >= -2.5) and not contradicted
            else:
                is_off = (
                    prob >= 0.42
                    and (edge is not None and float(edge) >= 3.5)
                    and confluence_score >= 70.0
                    and empirical_aligned
                    and not contradicted
                )

            if cat == "1er Tiempo":
                is_off = bool(is_off and fair_odd >= 1.55 and confluence_score >= 72.0)

            if cat in ("Jugador", "Goleador"):
                is_off = False

            pk["raw_probability"] = raw_prob_map.get((cat, round(prob, 6)), round(prob, 4))
            is_sh = is_shadow_pick(
                "football",
                cat,
                prob,
                edge_pct=edge,
                league=league_code,
                killed_categories=killed_categories,
            ) or (not is_off)
            if platt_calibrator is not None:
                pk["confidence_label"] = platt_calibrator.confidence_tier(
                    "football",
                    cat,
                    prob,
                    is_shadow=is_sh,
                    is_prop=cat in ("Jugador", "Goleador"),
                )
            else:
                pk["confidence_label"] = calibrated_confidence_tier(
                    prob,
                    is_shadow=is_sh,
                    is_prop=cat in ("Jugador", "Goleador"),
                )
            pk["pick_profile"] = profile
            pk["risk_tier"] = self._classify_risk_tier(fair_odd, prob)
            pk["american_odd"] = self._american_odd(prob)
            book_odds = mkt.get("book_odds") or {}
            pid_to_mkt = {
                "outcome_home": "home_win",
                "outcome_away": "away_win",
                "outcome_draw": "draw",
                "goals_o15": "over_1_5",
                "goals_u15": "under_1_5",
                "goals_o25": "over_2_5",
                "goals_u25": "under_2_5",
                "goals_o35": "over_3_5",
                "goals_u35": "under_3_5",
            }
            mkt_key = pid_to_mkt.get(pid)
            mkt_odd_val = book_odds.get(mkt_key) if mkt_key else None
            if mkt_odd_val is None and mkt_key and mkt.get(mkt_key):
                pv = float(mkt[mkt_key])
                if 0.02 < pv < 0.98:
                    mkt_odd_val = 1.0 / pv
            if mkt_odd_val is not None and float(mkt_odd_val) > 1.01:
                mo = round(float(mkt_odd_val), 2)
                pk["market_odd"] = mo
                pk["ev_pct"] = round((prob * mo - 1.0) * 100.0, 2)
                if mkt.get("provider"):
                    pk["bookmaker_source"] = str(mkt["provider"])
            pk["confluence_score"] = confluence_score
            if context_alert:
                pk["context_alert"] = context_alert
            pk["confluence_breakdown"] = {
                "elo_aligned": elo_aligned,
                "war_stable": war_stable,
                "empirical_aligned": empirical_aligned,
                "mc_dispersion_ok": mc_dispersion_ok,
                "ledger_priority": round(cal_f, 4),
            }
            pk["match_script"] = match_script
            pk["script_confidence"] = script_confidence
            pk["is_official"] = bool(is_off)
            return pk

        mkt_p1 = mkt.get("home_win")
        mkt_p2 = mkt.get("away_win")
        mkt_px = mkt.get("draw")

        p1x2 = prediction["probabilities_1x2"]
        p1 = _cal("Resultado", float(p1x2["home_win"]), mkt_p1)
        px = float(p1x2["draw"])
        p2 = _cal("Resultado", float(p1x2["away_win"]), mkt_p2)
        xg_h = float(prediction["expected_goals"]["home"])
        xg_a = float(prediction["expected_goals"]["away"])
        xg_tot = float(prediction["expected_goals"]["total"])
        elo_diff = int(round(elo_home - elo_away))
        seed = abs(hash(f"{home_team}:{away_team}")) % 97

        has_h2h = bool(h2h.get("has_history"))
        h2h_n = int(h2h.get("matches_count", 0))
        h2h_avg_g = float(h2h.get("avg_total_goals", 0.0))

        # 1. Outcome Market (1X2 / Double Chance) with Value-Utility, Market Contrast & Form Confluence
        _res_stat_lbl = lambda g: (
            f"Ganó {g.get('score') or ''}".strip()
            if str(g.get("result", "")).upper() == "W"
            else (
                f"Empató {g.get('score') or ''}".strip()
                if str(g.get("result", "")).upper() == "D"
                else f"Perdió {g.get('score') or ''}".strip()
            )
        )
        outcome_options: List[Dict[str, Any]] = []
        if 0.42 <= p1 <= 0.94:
            edge = round((p1 - float(mkt_p1)) * 100.0, 1) if mkt_p1 else None
            if edge is None or edge >= -4.5:
                ev_1 = lambda g: str(g.get("result", "")).upper() == "W"
                rec_list = self._build_recent_history(h_rec, ev_1, stat_label_fn=_res_stat_lbl)
                dots = [1 if m["hit"] else 0 for m in rec_list] if len(rec_list) >= 3 else (self._form_dots_for_side(home_form, "win") or self._prob_to_trend_dots(p1, seed))
                form_bonus = 4 if sum(dots) >= 3 else (-3 if sum(dots) <= 1 else 0)
                edge_bonus = int(round(max(-4.0, min(7.0, edge * 1.1)))) if edge is not None else 0
                score = min(94, int(round(p1 * 112)) + form_bonus + edge_bonus)
                tags = [f"Goles esp.: {xg_h:.2f} vs {xg_a:.2f}", f"Elo +{max(0, elo_diff)} local"]
                if has_h2h and h2h["home_team_wins"] > h2h["away_team_wins"]:
                    tags[1] = f"Historial {h2h['home_team_wins']}V-{h2h['draws']}E-{h2h['away_team_wins']}D"
                pk = self._attach_evidence(
                    {
                        "id": "outcome_home",
                        "category": "Resultado",
                        "market_label": "Ganador 1X2",
                        "selection": f"Victoria {home_short}",
                        "probability": round(p1, 4),
                        "probability_pct": f"{p1 * 100:.1f}%",
                        "fair_odd": self._fair_odd(p1),
                        "confidence_score": score,
                        "confidence_label": self._confidence_tier(score),
                        "is_official": p1 >= 0.68 and (edge is None or edge >= -3.0),
                        "rationale": f"Superioridad local en goles esp. ({xg_h:.2f} vs {xg_a:.2f}) y Elo {int(elo_home)} vs {int(elo_away)}.",
                    },
                    dots,
                    tags,
                    edge,
                    rec_list,
                )
                pk["team_comparison"] = self._build_team_comparison(
                    home_short, away_short, "Victoria local", h_rec, a_rec,
                    home_eval=ev_1, away_eval=lambda g: str(g.get("result", "")).upper() == "L",
                    stat_label_fn=_res_stat_lbl,
                    home_condition="Ganó",
                    away_condition="Perdió",
                )
                outcome_options.append(_apply_multi_engine(self._enrich_pick_value(pk, h_rec, h2h_matches, ev_1)))
        if 0.42 <= p2 <= 0.94:
            edge = round((p2 - float(mkt_p2)) * 100.0, 1) if mkt_p2 else None
            if edge is None or edge >= -4.5:
                ev_2 = lambda g: str(g.get("result", "")).upper() == "W"
                rec_list = self._build_recent_history(a_rec, ev_2, stat_label_fn=_res_stat_lbl)
                dots = [1 if m["hit"] else 0 for m in rec_list] if len(rec_list) >= 3 else (self._form_dots_for_side(away_form, "win") or self._prob_to_trend_dots(p2, seed + 1))
                form_bonus = 4 if sum(dots) >= 3 else (-3 if sum(dots) <= 1 else 0)
                edge_bonus = int(round(max(-4.0, min(7.0, edge * 1.1)))) if edge is not None else 0
                score = min(93, int(round(p2 * 114)) + form_bonus + edge_bonus)
                tags = [f"Goles esp. visita {xg_a:.2f} vs {xg_h:.2f}", f"Elo {int(elo_away)} vs {int(elo_home)}"]
                pk = self._attach_evidence(
                    {
                        "id": "outcome_away",
                        "category": "Resultado",
                        "market_label": "Ganador 1X2",
                        "selection": f"Victoria {away_short}",
                        "probability": round(p2, 4),
                        "probability_pct": f"{p2 * 100:.1f}%",
                        "fair_odd": self._fair_odd(p2),
                        "confidence_score": score,
                        "confidence_label": self._confidence_tier(score),
                        "is_official": p2 >= 0.68 and (edge is None or edge >= -3.0),
                        "rationale": f"Ventaja visitante en generación ofensiva ({xg_a:.2f} goles esp.) y diferencial Elo ({-elo_diff:+d}).",
                    },
                    dots,
                    tags,
                    edge,
                    rec_list,
                )
                pk["team_comparison"] = self._build_team_comparison(
                    home_short, away_short, "Victoria visita", h_rec, a_rec,
                    home_eval=lambda g: str(g.get("result", "")).upper() == "L", away_eval=ev_2,
                    stat_label_fn=_res_stat_lbl,
                    home_condition="Perdió",
                    away_condition="Ganó",
                )
                outcome_options.append(_apply_multi_engine(self._enrich_pick_value(pk, a_rec, h2h_matches, ev_2)))

        p_1x = min(0.94, float(p1x2["home_win"]) + px)
        p_x2 = min(0.94, float(p1x2["away_win"]) + px)
        if p1 >= p2 and 0.62 <= p_1x <= 0.92:
            mkt_1x = (float(mkt_p1) + float(mkt_px)) if (mkt_p1 and mkt_px) else None
            edge = round((p_1x - mkt_1x) * 100.0, 1) if mkt_1x else None
            ev_1x = lambda g: str(g.get("result", "")).upper() in ("W", "D")
            rec_list = self._build_recent_history(h_rec, ev_1x, stat_label_fn=_res_stat_lbl)
            dots = [1 if m["hit"] else 0 for m in rec_list] if len(rec_list) >= 3 else (self._form_dots_for_side(home_form, "unbeaten") or self._prob_to_trend_dots(p_1x, seed + 2))
            score = min(86, int(round(p_1x * 99)) + (3 if sum(dots) >= 4 else 0))
            pk = self._attach_evidence(
                {
                    "id": "outcome_1x",
                    "category": "Resultado",
                    "market_label": "Doble Oportunidad",
                    "selection": f"{home_short} o Empate (1X)",
                    "probability": round(p_1x, 4),
                    "probability_pct": f"{p_1x * 100:.1f}%",
                    "fair_odd": self._fair_odd(p_1x),
                    "confidence_score": score,
                    "confidence_label": self._confidence_tier(score),
                    "is_official": p_1x >= 0.72 and (edge is None or edge >= -3.0),
                    "rationale": f"Solidez local en duelo cerrado (xG {xg_h:.2f} vs {xg_a:.2f}).",
                },
                dots,
                [f"Local invicto {sum(dots)}/5", f"xG {xg_h:.2f} vs {xg_a:.2f}"],
                edge,
                rec_list,
            )
            pk["team_comparison"] = self._build_team_comparison(
                home_short, away_short, "Local o Empate (1X)", h_rec, a_rec,
                home_eval=ev_1x, away_eval=lambda g: str(g.get("result", "")).upper() in ("L", "D"),
                stat_label_fn=_res_stat_lbl,
                home_condition="Ganó o empató",
                away_condition="No ganó",
            )
            outcome_options.append(_apply_multi_engine(self._enrich_pick_value(pk, h_rec, h2h_matches, ev_1x)))
        elif p2 > p1 and 0.62 <= p_x2 <= 0.92:
            mkt_x2 = (float(mkt_p2) + float(mkt_px)) if (mkt_p2 and mkt_px) else None
            edge = round((p_x2 - mkt_x2) * 100.0, 1) if mkt_x2 else None
            ev_x2 = lambda g: str(g.get("result", "")).upper() in ("W", "D")
            rec_list = self._build_recent_history(a_rec, ev_x2, stat_label_fn=_res_stat_lbl)
            dots = [1 if m["hit"] else 0 for m in rec_list] if len(rec_list) >= 3 else (self._form_dots_for_side(away_form, "unbeaten") or self._prob_to_trend_dots(p_x2, seed + 3))
            score = min(86, int(round(p_x2 * 100)) + (3 if sum(dots) >= 4 else 0))
            pk = self._attach_evidence(
                {
                    "id": "outcome_x2",
                    "category": "Resultado",
                    "market_label": "Doble Oportunidad",
                    "selection": f"{away_short} o Empate (X2)",
                    "probability": round(p_x2, 4),
                    "probability_pct": f"{p_x2 * 100:.1f}%",
                    "fair_odd": self._fair_odd(p_x2),
                    "confidence_score": score,
                    "confidence_label": self._confidence_tier(score),
                    "is_official": p_x2 >= 0.72 and (edge is None or edge >= -3.0),
                    "rationale": f"Visitante competitivo ({xg_a:.2f} xG proyectados y Elo {int(elo_away)}).",
                },
                dots,
                [f"Visita suma en {sum(dots)}/5", f"xG {xg_a:.2f} vs {xg_h:.2f}"],
                edge,
                rec_list,
            )
            pk["team_comparison"] = self._build_team_comparison(
                home_short, away_short, "Visita o Empate (X2)", h_rec, a_rec,
                home_eval=lambda g: str(g.get("result", "")).upper() in ("L", "D"), away_eval=ev_x2,
                stat_label_fn=_res_stat_lbl,
                home_condition="No ganó",
                away_condition="Ganó o empató",
            )
            outcome_options.append(_apply_multi_engine(self._enrich_pick_value(pk, a_rec, h2h_matches, ev_x2)))

        # 1b. Draw No Bet (Resultado sin empate) when there is a clear favorite with real draw risk
        p_sum_12 = max(1e-6, p1 + p2)
        p_dnb_h = round(min(0.94, p1 / p_sum_12), 4)
        p_dnb_a = round(min(0.94, p2 / p_sum_12), 4)
        ev_dnb_win = lambda g: None if str(g.get("result", "")).upper() == "D" else (str(g.get("result", "")).upper() == "W")
        ev_dnb_loss = lambda g: None if str(g.get("result", "")).upper() == "D" else (str(g.get("result", "")).upper() == "L")
        _dnb_stat_lbl = lambda g: (
            f"Empató {g.get('score') or ''} (reembolso)".strip()
            if str(g.get("result", "")).upper() == "D"
            else _res_stat_lbl(g)
        )
        if p_dnb_h >= 0.62 and (px >= 0.24 or p1 < 0.62):
            rec_list = self._build_recent_history(h_rec, ev_dnb_win, stat_label_fn=_dnb_stat_lbl)
            real_dnb = [1 if m["hit"] else 0 for m in rec_list if m["hit"] is not None]
            dots = real_dnb if len(real_dnb) >= 3 else self._prob_to_trend_dots(p_dnb_h, seed + 16)
            sc = min(90, int(round(p_dnb_h * 108)))
            pk = self._attach_evidence(
                {
                    "id": "outcome_dnb_home",
                    "category": "Resultado",
                    "market_label": "Resultado Final",
                    "selection": f"Victoria {home_short}",
                    "probability": p_dnb_h,
                    "probability_pct": f"{p_dnb_h * 100:.1f}%",
                    "fair_odd": self._fair_odd(p_dnb_h),
                    "confidence_score": sc,
                    "confidence_label": self._confidence_tier(sc),
                    "is_official": p_dnb_h >= 0.68,
                    "rationale": f"Favorito local con ventaja proyectada ({xg_h:.2f} vs {xg_a:.2f} goles esp.).",
                },
                dots,
                [f"Goles esp. {xg_h:.2f} vs {xg_a:.2f}", "Empate reembolsa"],
                recent_matches=rec_list,
            )
            pk["team_comparison"] = self._build_team_comparison(
                home_short, away_short, f"Victoria {home_short}", h_rec, a_rec,
                home_eval=ev_dnb_win, away_eval=ev_dnb_loss,
                stat_label_fn=_dnb_stat_lbl,
                home_condition="Ganó",
                away_condition="Perdió",
            )
            outcome_options.append(_apply_multi_engine(self._enrich_pick_value(pk, h_rec, h2h_matches, ev_dnb_win)))
        elif p_dnb_a >= 0.62 and (px >= 0.24 or p2 < 0.62):
            rec_list = self._build_recent_history(a_rec, ev_dnb_win, stat_label_fn=_dnb_stat_lbl)
            real_dnb = [1 if m["hit"] else 0 for m in rec_list if m["hit"] is not None]
            dots = real_dnb if len(real_dnb) >= 3 else self._prob_to_trend_dots(p_dnb_a, seed + 17)
            sc = min(90, int(round(p_dnb_a * 108)))
            pk = self._attach_evidence(
                {
                    "id": "outcome_dnb_away",
                    "category": "Resultado",
                    "market_label": "Resultado Final",
                    "selection": f"Victoria {away_short}",
                    "probability": p_dnb_a,
                    "probability_pct": f"{p_dnb_a * 100:.1f}%",
                    "fair_odd": self._fair_odd(p_dnb_a),
                    "confidence_score": sc,
                    "confidence_label": self._confidence_tier(sc),
                    "is_official": p_dnb_a >= 0.68,
                    "rationale": f"Favorito visitante con ventaja proyectada ({xg_a:.2f} vs {xg_h:.2f} goles esp.).",
                },
                dots,
                [f"Goles esp. {xg_a:.2f} vs {xg_h:.2f}", "Empate reembolsa"],
                recent_matches=rec_list,
            )
            pk["team_comparison"] = self._build_team_comparison(
                home_short, away_short, f"Victoria {away_short}", h_rec, a_rec,
                home_eval=ev_dnb_loss, away_eval=ev_dnb_win,
                stat_label_fn=_dnb_stat_lbl,
                home_condition="Perdió",
                away_condition="Ganó",
            )
            outcome_options.append(_apply_multi_engine(self._enrich_pick_value(pk, a_rec, h2h_matches, ev_dnb_win)))

        if live_progression is not None:
            outcome_options = [o for o in outcome_options if is_live_pick_valid(o, live_progression)]
        full_option_pool.extend(outcome_options)
        best_outcome = self._select_best_by_value(outcome_options)
        if best_outcome:
            candidates.append(best_outcome)

        # 2. Goals & BTTS Market (with Line Escalation & Sweet-Spot Value Selection)
        gm = prediction["goals_markets"]
        p_o15 = _cal("Goles", float(gm.get("over_1_5", 0.0)))
        p_o25 = _cal("Goles", float(gm["over_2_5"]), mkt.get("over_2_5"))
        p_u25 = _cal("Goles", float(gm["under_2_5"]), mkt.get("under_2_5"))
        p_o35 = _cal("Goles", float(gm.get("over_3_5", 0.0)))
        p_u35 = _cal("Goles", float(gm.get("under_3_5", 0.0)))
        p_btts_y = _cal("Goles", float(gm["btts_yes"]))
        p_btts_n = _cal("Goles", float(gm["btts_no"]))

        goals_source = h2h_matches if len(h2h_matches) >= 3 else combined_rec
        goal_options: List[Dict[str, Any]] = []

        ev_o15 = lambda m: (int(m.get("home_goals") or 0) + int(m.get("away_goals") or 0)) > 1
        ev_o25 = lambda m: (int(m.get("home_goals") or 0) + int(m.get("away_goals") or 0)) > 2
        ev_o35 = lambda m: (int(m.get("home_goals") or 0) + int(m.get("away_goals") or 0)) > 3
        ev_u25 = lambda m: (int(m.get("home_goals") or 0) + int(m.get("away_goals") or 0)) < 3
        ev_u35 = lambda m: (int(m.get("home_goals") or 0) + int(m.get("away_goals") or 0)) < 4
        ev_btts_y = lambda m: int(m.get("home_goals") or 0) > 0 and int(m.get("away_goals") or 0) > 0
        ev_btts_n = lambda m: not (int(m.get("home_goals") or 0) > 0 and int(m.get("away_goals") or 0) > 0)

        base_goal_conf = self._compute_empirical_confluence(recent_pool, h2h_matches, ev_o25)
        avg_recent_goals = base_goal_conf.get("avg_recent_goals")
        high_4plus_rate = base_goal_conf.get("high_scoring_4plus_rate")

        escalate_over_15 = (
            (xg_tot >= 2.75 or (avg_recent_goals is not None and avg_recent_goals >= 3.0))
            and p_o25 >= 0.56
        )
        h2h_contradicts_high = has_h2h and h2h_n >= 2 and h2h_avg_g < 2.25
        strong_35_backing = (xg_tot >= 3.40) or (high_4plus_rate is not None and high_4plus_rate >= 0.50)

        def _goals_ev(pred_fn, stat_fn=None):
            rec_list = self._build_recent_history(goals_source, pred_fn, stat_label_fn=stat_fn)
            return rec_list, ([1 if m["hit"] else 0 for m in rec_list] if len(rec_list) >= 3 else None)

        _goal_stat_lbl = lambda g: f"{int(g.get('home_goals') or 0) + int(g.get('away_goals') or 0)} goles ({g.get('score') or f'{int(g.get('home_goals') or 0)}-{int(g.get('away_goals') or 0)}'})"
        _btts_stat_lbl = lambda g: f"{'Ambos marcaron' if (int(g.get('home_goals') or 0) > 0 and int(g.get('away_goals') or 0) > 0) else 'Sin BTTS'} ({g.get('score') or f'{int(g.get('home_goals') or 0)}-{int(g.get('away_goals') or 0)}'})"

        if 0.56 <= p_o25 <= 0.94:
            mkt_o25 = mkt.get("over_2_5")
            edge = round((p_o25 - float(mkt_o25)) * 100.0, 1) if mkt_o25 else None
            if edge is None or edge >= -4.5:
                rec_list, real_dots = _goals_ev(ev_o25, _goal_stat_lbl)
                dots = real_dots or self._prob_to_trend_dots(p_o25, seed + 4)
                h2h_bonus = 4 if (has_h2h and h2h_n >= 2 and h2h_avg_g >= 2.75) else 0
                edge_bonus = int(round(max(-3.0, min(6.0, edge)))) if edge is not None else 0
                sc = min(94, int(round(p_o25 * 112)) + h2h_bonus + edge_bonus)
                tags = [f"Total proy: {xg_tot:.2f} xG", f"H2H: {h2h_avg_g:.1f} gol/p" if has_h2h else f"{home_short} {xg_h:.2f} + {away_short} {xg_a:.2f}"]
                pk = self._attach_evidence(
                    {
                        "id": "goals_o25",
                        "category": "Goles",
                        "market_label": "Total de Goles",
                        "selection": "Más de 2.5 Goles",
                        "probability": round(p_o25, 4),
                        "probability_pct": f"{p_o25 * 100:.1f}%",
                        "fair_odd": self._fair_odd(p_o25),
                        "confidence_score": sc,
                        "confidence_label": self._confidence_tier(sc),
                        "is_official": p_o25 >= 0.68 and (edge is None or edge >= -3.0),
                        "rationale": f"Ritmo ofensivo proyectado de {xg_tot:.2f} goles esperados.",
                        "team_comparison": self._build_team_comparison(home_short, away_short, "Más de 2.5 Goles", h_rec, a_rec, ev_o25, stat_label_fn=_goal_stat_lbl),
                    },
                    dots,
                    tags,
                    edge,
                    rec_list,
                )
                goal_options.append(_apply_multi_engine(self._enrich_pick_value(pk, recent_pool, h2h_matches, ev_o25)))

        if (0.50 <= p_o35 <= 0.90) or (0.42 <= p_o35 <= 0.90 and (strong_35_backing or xg_tot >= 3.25) and not h2h_contradicts_high):
            rec_list, real_dots = _goals_ev(ev_o35, _goal_stat_lbl)
            dots = real_dots or self._prob_to_trend_dots(p_o35, seed + 5)
            sc = min(91, int(round(p_o35 * 112)))
            tags = [f"Total proy: {xg_tot:.2f} xG", "Alta producción en ambas áreas"]
            if high_4plus_rate is not None and high_4plus_rate >= 0.50:
                tags[1] = f"4+ goles en {int(round(high_4plus_rate * 100))}% recientes"
            pk = self._attach_evidence(
                {
                    "id": "goals_o35",
                    "category": "Goles",
                    "market_label": "Total de Goles",
                    "selection": "Más de 3.5 Goles",
                    "probability": round(p_o35, 4),
                    "probability_pct": f"{p_o35 * 100:.1f}%",
                    "fair_odd": self._fair_odd(p_o35),
                    "confidence_score": sc,
                    "confidence_label": self._confidence_tier(sc),
                    "is_official": p_o35 >= 0.70,
                    "rationale": f"Partido abierto con {xg_tot:.2f} xG combinados y respaldo de ritmo alto.",
                    "team_comparison": self._build_team_comparison(home_short, away_short, "Más de 3.5 Goles", h_rec, a_rec, ev_o35, stat_label_fn=_goal_stat_lbl),
                },
                dots,
                tags,
                recent_matches=rec_list,
            )
            goal_options.append(_apply_multi_engine(self._enrich_pick_value(pk, recent_pool, h2h_matches, ev_o35)))

        if 0.56 <= p_u25 <= 0.94:
            mkt_u25 = mkt.get("under_2_5")
            edge = round((p_u25 - float(mkt_u25)) * 100.0, 1) if mkt_u25 else None
            if edge is None or edge >= -4.5:
                rec_list, real_dots = _goals_ev(ev_u25, _goal_stat_lbl)
                dots = real_dots or self._prob_to_trend_dots(p_u25, seed + 6)
                h2h_bonus = 4 if (has_h2h and h2h_n >= 2 and h2h_avg_g <= 2.30) else 0
                edge_bonus = int(round(max(-3.0, min(6.0, edge)))) if edge is not None else 0
                sc = min(92, int(round(p_u25 * 112)) + h2h_bonus + edge_bonus)
                tags = [f"Total proy: {xg_tot:.2f} xG", f"H2H: {h2h_avg_g:.1f} gol/p" if has_h2h else "Perfil defensivo cerrado"]
                pk = self._attach_evidence(
                    {
                        "id": "goals_u25",
                        "category": "Goles",
                        "market_label": "Total de Goles",
                        "selection": "Menos de 2.5 Goles",
                        "probability": round(p_u25, 4),
                        "probability_pct": f"{p_u25 * 100:.1f}%",
                        "fair_odd": self._fair_odd(p_u25),
                        "confidence_score": sc,
                        "confidence_label": self._confidence_tier(sc),
                        "is_official": p_u25 >= 0.68 and (edge is None or edge >= -3.0),
                        "rationale": f"Ritmo contenido con {xg_tot:.2f} xG totales proyectados.",
                        "team_comparison": self._build_team_comparison(home_short, away_short, "Menos de 2.5 Goles", h_rec, a_rec, ev_u25, stat_label_fn=_goal_stat_lbl),
                    },
                    dots,
                    tags,
                    edge,
                    rec_list,
                )
                goal_options.append(_apply_multi_engine(self._enrich_pick_value(pk, recent_pool, h2h_matches, ev_u25)))

        if 0.72 <= p_o15 <= 0.94 and not escalate_over_15:
            rec_list, real_dots = _goals_ev(ev_o15, _goal_stat_lbl)
            dots = real_dots or self._prob_to_trend_dots(p_o15, seed + 14)
            sc = min(92, int(round(p_o15 * 105)))
            pk = self._attach_evidence(
                {
                    "id": "goals_o15",
                    "category": "Goles",
                    "market_label": "Total de Goles",
                    "selection": "Más de 1.5 Goles",
                    "probability": round(p_o15, 4),
                    "probability_pct": f"{p_o15 * 100:.1f}%",
                    "fair_odd": self._fair_odd(p_o15),
                    "confidence_score": sc,
                    "confidence_label": self._confidence_tier(sc),
                    "is_official": p_o15 >= 0.74,
                    "rationale": f"Base sólida de ocasiones con {xg_tot:.2f} xG combinados.",
                    "team_comparison": self._build_team_comparison(home_short, away_short, "Más de 1.5 Goles", h_rec, a_rec, ev_o15, stat_label_fn=_goal_stat_lbl),
                },
                dots,
                [f"Total proy: {xg_tot:.2f} xG", f"{home_short} {xg_h:.2f} + {away_short} {xg_a:.2f}"],
                recent_matches=rec_list,
            )
            goal_options.append(_apply_multi_engine(self._enrich_pick_value(pk, recent_pool, h2h_matches, ev_o15)))
        if 0.72 <= p_u35 <= 0.94:
            rec_list, real_dots = _goals_ev(ev_u35, _goal_stat_lbl)
            dots = real_dots or self._prob_to_trend_dots(p_u35, seed + 15)
            sc = min(91, int(round(p_u35 * 104)))
            pk = self._attach_evidence(
                {
                    "id": "goals_u35",
                    "category": "Goles",
                    "market_label": "Total de Goles",
                    "selection": "Menos de 3.5 Goles",
                    "probability": round(p_u35, 4),
                    "probability_pct": f"{p_u35 * 100:.1f}%",
                    "fair_odd": self._fair_odd(p_u35),
                    "confidence_score": sc,
                    "confidence_label": self._confidence_tier(sc),
                    "is_official": p_u35 >= 0.74,
                    "rationale": f"Margen amplio bajo control táctico ({xg_tot:.2f} xG totales).",
                    "team_comparison": self._build_team_comparison(home_short, away_short, "Menos de 3.5 Goles", h_rec, a_rec, ev_u35, stat_label_fn=_goal_stat_lbl),
                },
                dots,
                [f"Total proy: {xg_tot:.2f} xG", "Rango controlado (<4 goles)"],
                recent_matches=rec_list,
            )
            goal_options.append(_apply_multi_engine(self._enrich_pick_value(pk, recent_pool, h2h_matches, ev_u35)))

        if 0.58 <= p_btts_y <= 0.92:
            rec_list, real_dots = _goals_ev(ev_btts_y, _btts_stat_lbl)
            dots = real_dots or self._prob_to_trend_dots(p_btts_y, seed + 7)
            sc = min(90, int(round(p_btts_y * 110)))
            pk = self._attach_evidence(
                {
                    "id": "goals_btts_yes",
                    "category": "Goles",
                    "market_label": "Ambos Marcan",
                    "selection": "Ambos Equipos Marcan: Sí",
                    "probability": round(p_btts_y, 4),
                    "probability_pct": f"{p_btts_y * 100:.1f}%",
                    "fair_odd": self._fair_odd(p_btts_y),
                    "confidence_score": sc,
                    "confidence_label": self._confidence_tier(sc),
                    "is_official": p_btts_y >= 0.69,
                    "rationale": f"Llegada clara en ambas áreas ({xg_h:.2f} y {xg_a:.2f} xG).",
                    "team_comparison": self._build_team_comparison(home_short, away_short, "Ambos Marcan: Sí", h_rec, a_rec, ev_btts_y, stat_label_fn=_btts_stat_lbl),
                },
                dots,
                [f"{home_short} {xg_h:.2f} xG", f"{away_short} {xg_a:.2f} xG"],
                recent_matches=rec_list,
            )
            goal_options.append(_apply_multi_engine(self._enrich_pick_value(pk, recent_pool, h2h_matches, ev_btts_y)))
        elif 0.58 <= p_btts_n <= 0.92:
            rec_list, real_dots = _goals_ev(ev_btts_n, _btts_stat_lbl)
            dots = real_dots or self._prob_to_trend_dots(p_btts_n, seed + 8)
            sc = min(89, int(round(p_btts_n * 109)))
            pk = self._attach_evidence(
                {
                    "id": "goals_btts_no",
                    "category": "Goles",
                    "market_label": "Ambos Marcan",
                    "selection": "Ambos Equipos Marcan: No",
                    "probability": round(p_btts_n, 4),
                    "probability_pct": f"{p_btts_n * 100:.1f}%",
                    "fair_odd": self._fair_odd(p_btts_n),
                    "confidence_score": sc,
                    "confidence_label": self._confidence_tier(sc),
                    "is_official": p_btts_n >= 0.69,
                    "rationale": f"Baja proyección de gol para al menos un rival ({xg_h:.2f} vs {xg_a:.2f} xG).",
                    "team_comparison": self._build_team_comparison(home_short, away_short, "Ambos Marcan: No", h_rec, a_rec, ev_btts_n, stat_label_fn=_btts_stat_lbl),
                },
                dots,
                [f"xG: {xg_h:.2f} vs {xg_a:.2f}", "Control defensivo"],
                recent_matches=rec_list,
            )
            goal_options.append(_apply_multi_engine(self._enrich_pick_value(pk, recent_pool, h2h_matches, ev_btts_n)))

        if 0.40 <= p_o25 < 0.56:
            rec_list_hr, real_dots_hr = _goals_ev(ev_o25, _goal_stat_lbl)
            dots_hr = real_dots_hr or self._prob_to_trend_dots(p_o25, seed + 4)
            sc_hr = min(84, int(round(p_o25 * 112)))
            pk_hr = self._attach_evidence(
                {
                    "id": "goals_o25",
                    "category": "Goles",
                    "market_label": "Total de Goles",
                    "selection": "Más de 2.5 Goles",
                    "probability": round(p_o25, 4),
                    "probability_pct": f"{p_o25 * 100:.1f}%",
                    "fair_odd": self._fair_odd(p_o25),
                    "confidence_score": sc_hr,
                    "confidence_label": self._confidence_tier(sc_hr),
                    "is_official": False,
                    "rationale": f"Línea exigente con {xg_tot:.2f} goles esperados combinados.",
                    "team_comparison": self._build_team_comparison(home_short, away_short, "Más de 2.5 Goles", h_rec, a_rec, ev_o25, stat_label_fn=_goal_stat_lbl),
                },
                dots_hr,
                [f"Total proy: {xg_tot:.2f} xG", f"{home_short} {xg_h:.2f} + {away_short} {xg_a:.2f}"],
                recent_matches=rec_list_hr,
            )
            hr_cand = _apply_multi_engine(self._enrich_pick_value(pk_hr, recent_pool, h2h_matches, ev_o25))
            if live_progression is None or is_live_pick_valid(hr_cand, live_progression):
                full_option_pool.append(hr_cand)

        if (0.40 <= p_o35 <= 0.90) and not any(o.get("id") == "goals_o35" for o in goal_options) and not h2h_contradicts_high:
            rec_list_hr, real_dots_hr = _goals_ev(ev_o35, _goal_stat_lbl)
            dots_hr = real_dots_hr or self._prob_to_trend_dots(p_o35, seed + 5)
            sc_hr = min(84, int(round(p_o35 * 112)))
            pk_hr = self._attach_evidence(
                {
                    "id": "goals_o35",
                    "category": "Goles",
                    "market_label": "Total de Goles",
                    "selection": "Más de 3.5 Goles",
                    "probability": round(p_o35, 4),
                    "probability_pct": f"{p_o35 * 100:.1f}%",
                    "fair_odd": self._fair_odd(p_o35),
                    "confidence_score": sc_hr,
                    "confidence_label": self._confidence_tier(sc_hr),
                    "is_official": False,
                    "rationale": f"Opción de mayor cuota con {xg_tot:.2f} xG combinados.",
                    "team_comparison": self._build_team_comparison(home_short, away_short, "Más de 3.5 Goles", h_rec, a_rec, ev_o35, stat_label_fn=_goal_stat_lbl),
                },
                dots_hr,
                [f"Total proy: {xg_tot:.2f} xG", "Alternativa de mayor cuota"],
                recent_matches=rec_list_hr,
            )
            hr_cand = _apply_multi_engine(self._enrich_pick_value(pk_hr, recent_pool, h2h_matches, ev_o35))
            if live_progression is None or is_live_pick_valid(hr_cand, live_progression):
                full_option_pool.append(hr_cand)

        if 0.40 <= p_u25 < 0.56 and xg_tot <= 2.95:
            rec_list_hr, real_dots_hr = _goals_ev(ev_u25, _goal_stat_lbl)
            dots_hr = real_dots_hr or self._prob_to_trend_dots(p_u25, seed + 6)
            sc_hr = min(84, int(round(p_u25 * 112)))
            pk_hr = self._attach_evidence(
                {
                    "id": "goals_u25",
                    "category": "Goles",
                    "market_label": "Total de Goles",
                    "selection": "Menos de 2.5 Goles",
                    "probability": round(p_u25, 4),
                    "probability_pct": f"{p_u25 * 100:.1f}%",
                    "fair_odd": self._fair_odd(p_u25),
                    "confidence_score": sc_hr,
                    "confidence_label": self._confidence_tier(sc_hr),
                    "is_official": False,
                    "rationale": f"Línea exigente de ritmo bajo ({xg_tot:.2f} xG proyectados).",
                    "team_comparison": self._build_team_comparison(home_short, away_short, "Menos de 2.5 Goles", h_rec, a_rec, ev_u25, stat_label_fn=_goal_stat_lbl),
                },
                dots_hr,
                [f"Total proy: {xg_tot:.2f} xG", "Alternativa de mayor cuota"],
                recent_matches=rec_list_hr,
            )
            hr_cand = _apply_multi_engine(self._enrich_pick_value(pk_hr, recent_pool, h2h_matches, ev_u25))
            if live_progression is None or is_live_pick_valid(hr_cand, live_progression):
                full_option_pool.append(hr_cand)

        goal_escalation = {
            "goals_o15": ["goals_o25", "goals_o35"],
            "goals_o25": ["goals_o35"] if xg_tot >= 3.25 else [],
            "goals_u35": ["goals_u25"],
        }
        if live_progression is not None:
            goal_options = [o for o in goal_options if is_live_pick_valid(o, live_progression)]
        full_option_pool.extend(goal_options)
        best_goal_pick = self._select_optimal_line(goal_options, escalation_steps=goal_escalation)
        if best_goal_pick:
            candidates.append(best_goal_pick)

        # 2b. First-Half (1er Tiempo) Market from Dixon-Coles 1T matrix
        fh = prediction.get("first_half") or {}
        if fh:
            fh_gm = fh.get("goals_markets") or {}
            fh_1x2 = fh.get("probabilities_1x2") or {}
            fh_xg = fh.get("expected_goals") or {}
            fh_tot_xg = float(fh_xg.get("total", xg_tot * 0.44))
            ht_options: List[Dict[str, Any]] = []

            ev_ht_o05 = lambda g: None if g.get("ht_goals") is None else int(g["ht_goals"]) > 0
            ev_ht_o15 = lambda g: None if g.get("ht_goals") is None else int(g["ht_goals"]) > 1
            ev_ht_u15 = lambda g: None if g.get("ht_goals") is None else int(g["ht_goals"]) < 2
            ev_ht_unbeaten = lambda g: None if g.get("ht_team_goals") is None or g.get("ht_opp_goals") is None else int(g["ht_team_goals"]) >= int(g["ht_opp_goals"])
            ev_ht_not_win = lambda g: None if g.get("ht_team_goals") is None or g.get("ht_opp_goals") is None else int(g["ht_team_goals"]) <= int(g["ht_opp_goals"])
            ev_ht_win = lambda g: None if g.get("ht_team_goals") is None or g.get("ht_opp_goals") is None else int(g["ht_team_goals"]) > int(g["ht_opp_goals"])
            ev_ht_loss = lambda g: None if g.get("ht_team_goals") is None or g.get("ht_opp_goals") is None else int(g["ht_team_goals"]) < int(g["ht_opp_goals"])
            _ht_stat_lbl = lambda g: (f"1T: {int(g['ht_goals'])} goles" if g.get("ht_goals") is not None else "Sin dato 1T")
            _ht_score_lbl = lambda g: (
                f"1T: {g.get('ht_score') or (str(int(g['ht_team_goals'])) + '-' + str(int(g['ht_opp_goals'])))}"
                if g.get("ht_team_goals") is not None and g.get("ht_opp_goals") is not None
                else "Sin dato 1T"
            )

            ht_specs = [
                ("ht_goals_o05", "1T Más de 0.5 Goles", "Goles 1T", _cal("1er Tiempo", float(fh_gm.get("over_0_5", 0.0))), recent_pool, ev_ht_o05, ev_ht_o05, None, None, f"Ritmo 1T de {fh_tot_xg:.2f} goles esp.", _ht_stat_lbl),
                ("ht_goals_o15", "1T Más de 1.5 Goles", "Goles 1T", _cal("1er Tiempo", float(fh_gm.get("over_1_5", 0.0))), recent_pool, ev_ht_o15, ev_ht_o15, None, None, f"Arranque ofensivo con {fh_tot_xg:.2f} goles esp. en 1T.", _ht_stat_lbl),
                ("ht_goals_u15", "1T Menos de 1.5 Goles", "Goles 1T", _cal("1er Tiempo", float(fh_gm.get("under_1_5", 0.0))), recent_pool, ev_ht_u15, ev_ht_u15, None, None, f"Inicio cerrado con {fh_tot_xg:.2f} goles esp. en 1T.", _ht_stat_lbl),
                ("ht_outcome_1x", f"1T {home_short} o Empate (1X)", "1er Tiempo", _cal("1er Tiempo", float(fh_1x2.get("double_chance_1x", 0.0))), h_rec, ev_ht_unbeaten, ev_ht_not_win, "Ganó o empató 1T", "No ganó 1T", f"Solidez local en primeros 45' (Elo {int(elo_home)}).", _ht_score_lbl),
                ("ht_outcome_x2", f"1T {away_short} o Empate (X2)", "1er Tiempo", _cal("1er Tiempo", float(fh_1x2.get("double_chance_x2", 0.0))), a_rec, ev_ht_not_win, ev_ht_unbeaten, "No ganó 1T", "Ganó o empató 1T", f"Resistencia visitante en 1T (Elo {int(elo_away)}).", _ht_score_lbl),
                ("ht_outcome_home", f"1T Victoria {home_short}", "1er Tiempo", _cal("1er Tiempo", float(fh_1x2.get("home_win", 0.0))), h_rec, ev_ht_win, ev_ht_loss, "Ganó 1T", "Perdió 1T", f"Arranque dominante local ({fh_xg.get('home', 0):.2f} goles 1T).", _ht_score_lbl),
                ("ht_outcome_away", f"1T Victoria {away_short}", "1er Tiempo", _cal("1er Tiempo", float(fh_1x2.get("away_win", 0.0))), a_rec, ev_ht_loss, ev_ht_win, "Perdió 1T", "Ganó 1T", f"Arranque dominante visitante ({fh_xg.get('away', 0):.2f} goles 1T).", _ht_score_lbl),
            ]
            for idx_ht, (hid, hsel, hmkt, hp, hsrc, hev_h, hev_a, h_cond, a_cond, hrat, h_stat_fn) in enumerate(ht_specs):
                if not (0.45 <= hp <= 0.94):
                    continue
                primary_ev = hev_a if hid in ("ht_outcome_x2", "ht_outcome_away") else hev_h
                rec_list = self._build_recent_history(hsrc, primary_ev, stat_label_fn=h_stat_fn)
                real_hits = [1 if m["hit"] else 0 for m in rec_list if m["hit"] is not None]
                if len(real_hits) < 3:
                    continue
                dots = real_hits
                sc = min(90, int(round(hp * 108)))
                pk = self._attach_evidence(
                    {
                        "id": hid,
                        "category": "1er Tiempo",
                        "market_label": hmkt,
                        "selection": hsel,
                        "probability": round(hp, 4),
                        "probability_pct": f"{hp * 100:.1f}%",
                        "fair_odd": self._fair_odd(hp),
                        "confidence_score": sc,
                        "confidence_label": self._confidence_tier(sc),
                        "is_official": False,
                        "rationale": hrat,
                        "team_comparison": self._build_team_comparison(
                            home_short,
                            away_short,
                            hsel,
                            h_rec,
                            a_rec,
                            home_eval=hev_h,
                            away_eval=hev_a,
                            stat_label_fn=h_stat_fn,
                            home_condition=h_cond,
                            away_condition=a_cond,
                        ),
                    },
                    dots,
                    [f"1T {fh_tot_xg:.2f} goles esp.", f"{sum(dots)}/{len(dots)} tendencia"],
                    recent_matches=rec_list,
                )
                ht_options.append(_apply_multi_engine(self._enrich_pick_value(pk, hsrc, h2h_matches, primary_ev)))

            ht_escalation = {
                "ht_goals_o05": ["ht_goals_o15"] if fh_tot_xg >= 1.55 else [],
            }
            if live_progression is not None:
                ht_options = [o for o in ht_options if is_live_pick_valid(o, live_progression)]
            best_ht = self._select_optimal_line(ht_options, escalation_steps=ht_escalation)
            if best_ht:
                candidates.append(best_ht)

        # 3. Corners Market (Sweet-Spot Value-Utility Selection, avoiding < 1.28 unless anchor-only)
        c_tot = float(corners["expected"]["total"])
        corner_options: List[Dict[str, Any]] = []
        for line_obj in corners["total_lines"]:
            ln = line_obj["line"]
            for side, p_key, label_prefix in (
                ("over", "over_prob", "Más de"),
                ("under", "under_prob", "Menos de"),
            ):
                pr = _cal("Córners", float(line_obj[p_key]))
                if 0.42 <= pr <= 0.86:
                    c_eval = lambda g, s=side, l=float(ln): (
                        None if g.get("corners") is None else (float(g["corners"]) > l if s == "over" else float(g["corners"]) < l)
                    )
                    c_rec = self._build_recent_history(
                        combined_rec,
                        evaluator=c_eval,
                        stat_label_fn=lambda g: (f"{int(g['corners'])} córners" if g.get("corners") is not None else "Sin dato"),
                    )
                    real_hits = [1 if m["hit"] else 0 for m in c_rec if m["hit"] is not None]
                    dots = real_hits if len(real_hits) >= 3 else self._prob_to_trend_dots(pr, seed + 9)
                    sc = min(92, int(round(pr * 108)))
                    pk = self._attach_evidence(
                        {
                            "id": f"corners_{side}_{ln}",
                            "category": "Córners",
                            "market_label": "Córners Totales",
                            "selection": f"{label_prefix} {ln} Córners",
                            "probability": round(pr, 4),
                            "probability_pct": f"{pr * 100:.1f}%",
                            "fair_odd": self._fair_odd(pr),
                            "confidence_score": sc,
                            "confidence_label": self._confidence_tier(sc),
                            "is_official": pr >= 0.71,
                            "rationale": f"Media combinada de {c_tot:.1f} córners ({corners['expected']['home']} + {corners['expected']['away']}).",
                            "team_comparison": self._build_team_comparison(
                                home_short,
                                away_short,
                                f"{label_prefix} {ln} Córners",
                                h_rec,
                                a_rec,
                                c_eval,
                                stat_label_fn=lambda g: (f"{int(g['corners'])} córners" if g.get("corners") is not None else "Sin dato"),
                            ),
                        },
                        dots,
                        [f"Media proy: {c_tot:.1f}", f"{home_short} {corners['expected']['home']} + {away_short} {corners['expected']['away']}"],
                        recent_matches=c_rec,
                    )
                    corner_options.append(_apply_multi_engine(self._enrich_pick_value(pk, recent_pool, h2h_matches, c_eval)))
        c_overs = [o["id"] for o in sorted([x for x in corner_options if "_over_" in x["id"]], key=lambda x: float(x["id"].split("_")[-1]))]
        c_unders = [o["id"] for o in sorted([x for x in corner_options if "_under_" in x["id"]], key=lambda x: float(x["id"].split("_")[-1]), reverse=True)]
        c_steps: Dict[str, List[str]] = {}
        for idx_c, cid in enumerate(c_overs):
            c_steps[cid] = c_overs[idx_c + 1 :]
        for idx_c, cid in enumerate(c_unders):
            c_steps[cid] = c_unders[idx_c + 1 :]
        if live_progression is not None:
            corner_options = [o for o in corner_options if is_live_pick_valid(o, live_progression)]
        full_option_pool.extend(corner_options)
        best_corner_pick = self._select_optimal_line(corner_options, escalation_steps=c_steps)
        if best_corner_pick:
            candidates.append(best_corner_pick)

        # 4. Cards Market (Official only when referee is confirmed and prob >= 70%; Sweet-Spot Value-Utility)
        y_tot = float(cards["expected_cards"]["total_cards"])
        ref_name = cards["referee"]["name"]
        ref_confirmed = ref_name != "Por confirmar"
        card_options: List[Dict[str, Any]] = []
        for line_obj in cards["card_lines"]:
            ln = line_obj["line"]
            for side, p_key, label_prefix in (
                ("over", "over_prob", "Más de"),
                ("under", "under_prob", "Menos de"),
            ):
                pr = _cal("Tarjetas", float(line_obj[p_key]))
                if 0.42 <= pr <= 0.86:
                    k_eval = lambda g, s=side, l=float(ln): (
                        None if g.get("cards") is None else (float(g["cards"]) > l if s == "over" else float(g["cards"]) < l)
                    )
                    k_rec = self._build_recent_history(
                        combined_rec,
                        evaluator=k_eval,
                        stat_label_fn=lambda g: (f"{int(g['cards'])} tarjetas" if g.get("cards") is not None else "Sin dato"),
                    )
                    real_hits = [1 if m["hit"] else 0 for m in k_rec if m["hit"] is not None]
                    dots = real_hits if len(real_hits) >= 3 else self._prob_to_trend_dots(pr, seed + 10)
                    sc = min(90, int(round(pr * 107)))
                    ref_tag = f"Árb: {ref_name}" if ref_confirmed else f"Media: {y_tot:.1f} tarj."
                    pk = self._attach_evidence(
                        {
                            "id": f"cards_{side}_{ln}",
                            "category": "Tarjetas",
                            "market_label": "Tarjetas Totales",
                            "selection": f"{label_prefix} {ln} Tarjetas",
                            "probability": round(pr, 4),
                            "probability_pct": f"{pr * 100:.1f}%",
                            "fair_odd": self._fair_odd(pr),
                            "confidence_score": sc,
                            "confidence_label": self._confidence_tier(sc),
                            "is_official": ref_confirmed and pr >= 0.70,
                            "rationale": f"Proyección disciplinaria de {y_tot:.2f} tarjetas totales.",
                            "team_comparison": self._build_team_comparison(
                                home_short,
                                away_short,
                                f"{label_prefix} {ln} Tarjetas",
                                h_rec,
                                a_rec,
                                k_eval,
                                stat_label_fn=lambda g: (f"{int(g['cards'])} tarjetas" if g.get("cards") is not None else "Sin dato"),
                            ),
                        },
                        dots,
                        [f"Proyección: {y_tot:.1f} tarj.", ref_tag],
                        recent_matches=k_rec,
                    )
                    card_options.append(_apply_multi_engine(self._enrich_pick_value(pk, recent_pool, h2h_matches, k_eval)))
        k_overs = [o["id"] for o in sorted([x for x in card_options if "_over_" in x["id"]], key=lambda x: float(x["id"].split("_")[-1]))]
        k_unders = [o["id"] for o in sorted([x for x in card_options if "_under_" in x["id"]], key=lambda x: float(x["id"].split("_")[-1]), reverse=True)]
        k_steps: Dict[str, List[str]] = {}
        for idx_k, kid in enumerate(k_overs):
            k_steps[kid] = k_overs[idx_k + 1 :]
        for idx_k, kid in enumerate(k_unders):
            k_steps[kid] = k_unders[idx_k + 1 :]
        if live_progression is not None:
            card_options = [o for o in card_options if is_live_pick_valid(o, live_progression)]
        full_option_pool.extend(card_options)
        best_card_pick = self._select_optimal_line(card_options, escalation_steps=k_steps)
        if best_card_pick:
            candidates.append(best_card_pick)

        # 5. Player Prop (1+ SOT high-volume starters can be official; 2+ SOT & Goalscorer are radar-only)
        top_sot_list = player_props.get("top_shots_on_target") or []
        top_goal_list = player_props.get("top_goalscorers") or []

        if top_sot_list:
            sh0 = top_sot_list[0]
            p_sot1 = _cal("Jugador", float(sh0["shooting"]["sot_1plus_prob"]))
            p_sot2 = _cal("Jugador", float(sh0["shooting"]["sot_2plus_prob"]))
            exp_sot = float(sh0["shooting"]["expected_sot"])
            exp_mins = int(sh0.get("expected_minutes") or 0)
            p_team_rec = h_rec if sh0.get("short_team") == home_short else a_rec
            sh_pid = str(sh0["id"]).replace("espn_", "")
            if p_sot1 >= 0.58:
                sot1_eval = lambda g, pid=sh_pid: (
                    None if pid not in (g.get("players") or {}) else int(g["players"][pid].get("sot", 0)) >= 1
                )
                p_rec_list = self._build_recent_history(
                    p_team_rec or combined_rec,
                    evaluator=sot1_eval,
                    stat_label_fn=lambda g, pid=sh_pid: (
                        f"{int(g['players'][pid].get('sot', 0))} TAP" if pid in (g.get("players") or {}) else "Sin dato"
                    ),
                )
                real_hits = [1 if m["hit"] else 0 for m in p_rec_list if m["hit"] is not None]
                dots = real_hits if len(real_hits) >= 3 else self._prob_to_trend_dots(p_sot1, seed + 12)
                sc = min(89, int(round(p_sot1 * 104)))
                pk = self._attach_evidence(
                    {
                        "id": f"player_sot1_{sh0['id']}",
                        "category": "Jugador",
                        "market_label": "Tiros a Puerta",
                        "selection": f"{sh0['name']} • 1+ a Puerta",
                        "probability": round(p_sot1, 4),
                        "probability_pct": f"{p_sot1 * 100:.1f}%",
                        "fair_odd": self._fair_odd(p_sot1),
                        "confidence_score": sc,
                        "confidence_label": self._confidence_tier(sc, is_prop=True),
                        "is_official": p_sot1 >= 0.76 and exp_mins >= 70,
                        "rationale": f"Volumen constante de {exp_sot:.2f} tiros a puerta por partido.",
                        "team_comparison": self._build_team_comparison(
                            home_short,
                            away_short,
                            f"{sh0['name']} 1+ a Puerta",
                            h_rec if sh0.get("short_team") == home_short else [],
                            a_rec if sh0.get("short_team") != home_short else [],
                            sot1_eval,
                            stat_label_fn=lambda g, pid=sh_pid: (
                                f"{int(g['players'][pid].get('sot', 0))} TAP" if pid in (g.get("players") or {}) else "Sin dato"
                            ),
                        ),
                    },
                    dots,
                    [f"{exp_sot:.2f} a puerta/p", f"{sh0['shooting']['expected_shots']} tiros totales"],
                    recent_matches=p_rec_list,
                )
                candidates.append(self._enrich_pick_value(pk, p_team_rec or combined_rec, [], sot1_eval))
            elif p_sot2 >= 0.47:
                sot2_eval = lambda g, pid=sh_pid: (
                    None if pid not in (g.get("players") or {}) else int(g["players"][pid].get("sot", 0)) >= 2
                )
                p_rec_list = self._build_recent_history(
                    p_team_rec or combined_rec,
                    evaluator=sot2_eval,
                    stat_label_fn=lambda g, pid=sh_pid: (
                        f"{int(g['players'][pid].get('sot', 0))} TAP" if pid in (g.get("players") or {}) else "Sin dato"
                    ),
                )
                real_hits = [1 if m["hit"] else 0 for m in p_rec_list if m["hit"] is not None]
                dots = real_hits if len(real_hits) >= 3 else self._prob_to_trend_dots(min(0.82, p_sot2 + 0.16), seed + 11)
                sc = min(82, int(round(p_sot2 * 105)))
                pk = self._attach_evidence(
                    {
                        "id": f"player_sot2_{sh0['id']}",
                        "category": "Jugador",
                        "market_label": "Tiros a Puerta",
                        "selection": f"{sh0['name']} • 2+ a Puerta",
                        "probability": round(p_sot2, 4),
                        "probability_pct": f"{p_sot2 * 100:.1f}%",
                        "fair_odd": self._fair_odd(p_sot2),
                        "confidence_score": sc,
                        "confidence_label": self._confidence_tier(sc, is_prop=True),
                        "is_official": False,
                        "rationale": f"Líder de remates con {exp_sot:.2f} tiros a puerta esperados ({sh0['short_team']}).",
                        "team_comparison": self._build_team_comparison(
                            home_short,
                            away_short,
                            f"{sh0['name']} 2+ a Puerta",
                            h_rec if sh0.get("short_team") == home_short else [],
                            a_rec if sh0.get("short_team") != home_short else [],
                            sot2_eval,
                            stat_label_fn=lambda g, pid=sh_pid: (
                                f"{int(g['players'][pid].get('sot', 0))} TAP" if pid in (g.get("players") or {}) else "Sin dato"
                            ),
                        ),
                    },
                    dots,
                    [f"{exp_sot:.2f} a puerta/p", f"{exp_mins}' esperados"],
                    recent_matches=p_rec_list,
                )
                candidates.append(self._enrich_pick_value(pk, p_team_rec or combined_rec, [], sot2_eval))

        if top_goal_list:
            g0 = top_goal_list[0]
            p_any = _cal("Goleador", float(g0["goalscoring"]["anytime_prob"]))
            if p_any >= 0.43:
                pen_txt = "Cobra penaltis" if g0.get("is_active_penalty_taker") else f"{g0['short_team']}"
                g_pid = str(g0["id"]).replace("espn_", "")
                g_team_rec = h_rec if g0.get("short_team") == home_short else a_rec
                goal_eval = lambda g, pid=g_pid: (
                    None if pid not in (g.get("players") or {}) else int(g["players"][pid].get("goals", 0)) >= 1
                )
                g_rec_list = self._build_recent_history(
                    g_team_rec or combined_rec,
                    evaluator=goal_eval,
                    stat_label_fn=lambda g, pid=g_pid: (
                        f"{int(g['players'][pid].get('goals', 0))} gol" if pid in (g.get("players") or {}) else "Sin dato"
                    ),
                )
                real_hits = [1 if m["hit"] else 0 for m in g_rec_list if m["hit"] is not None]
                dots = real_hits if len(real_hits) >= 3 else self._prob_to_trend_dots(min(0.80, p_any + 0.18), seed + 13)
                sc = min(80, int(round(p_any * 105)))
                pk = self._attach_evidence(
                    {
                        "id": f"player_goal_{g0['id']}",
                        "category": "Goleador",
                        "market_label": "Goleador",
                        "selection": f"{g0['name']} • Marca Gol",
                        "probability": round(p_any, 4),
                        "probability_pct": f"{p_any * 100:.1f}%",
                        "fair_odd": self._fair_odd(p_any),
                        "confidence_score": sc,
                        "confidence_label": self._confidence_tier(sc, is_prop=True),
                        "is_official": False,
                        "rationale": f"Referencia de área con {g0['goalscoring']['xg']} xG individual.",
                        "team_comparison": self._build_team_comparison(
                            home_short,
                            away_short,
                            f"{g0['name']} Marca Gol",
                            h_rec if g0.get("short_team") == home_short else [],
                            a_rec if g0.get("short_team") != home_short else [],
                            goal_eval,
                            stat_label_fn=lambda g, pid=g_pid: (
                                f"{int(g['players'][pid].get('goals', 0))} gol" if pid in (g.get("players") or {}) else "Sin dato"
                            ),
                        ),
                    },
                    dots,
                    [f"{g0['goalscoring']['xg']} xG individual", pen_txt],
                    recent_matches=g_rec_list,
                )
                candidates.append(self._enrich_pick_value(pk, g_team_rec or combined_rec, [], goal_eval))

        # Ensure every candidate (Corners, Cards, Props) also passes multi-engine confluence scoring
        candidates = [
            c if "confluence_score" in c else _apply_multi_engine(c)
            for c in candidates
        ]
        if live_progression is not None:
            candidates = [c for c in candidates if is_live_pick_valid(c, live_progression)]
        combined_option_pool: List[Dict[str, Any]] = []
        _seen_opt_ids: set = set()
        for opt in full_option_pool + candidates:
            oid = str(opt.get("id") or "")
            if oid and oid in _seen_opt_ids:
                continue
            if oid:
                _seen_opt_ids.add(oid)
            combined_option_pool.append(opt if "confluence_score" in opt else _apply_multi_engine(opt))
        if live_progression is not None:
            combined_option_pool = [c for c in combined_option_pool if is_live_pick_valid(c, live_progression)]

        low_odd_thr = float(settings.LOW_ODD_THRESHOLD)
        high_risk_odd = float(settings.HIGH_RISK_MIN_ODD)

        def _is_high_risk_supported(c: Dict[str, Any]) -> bool:
            return (
                float(c.get("fair_odd") or 0.0) >= high_risk_odd
                and float(c.get("probability") or 0.0) >= 0.42
                and float(c.get("confluence_score") or 0.0) >= 66.0
                and (
                    (c.get("edge_pct") is not None and float(c.get("edge_pct")) >= 2.0)
                    or float(c.get("value_score") or 0.0) >= 60.0
                )
            )

        def _market_priority_tier(c: Dict[str, Any]) -> int:
            cat_c = c.get("category")
            odd_c = float(c.get("fair_odd") or 9.0)
            conf_c = float(c.get("confluence_score", 0.0))
            edge_c = c.get("edge_pct")
            if cat_c in ("Resultado", "Goles", "Córners", "Tarjetas"):
                if odd_c >= low_odd_thr or (c.get("is_official") and conf_c >= 78.0):
                    return 2
                return 1
            if cat_c == "1er Tiempo" and odd_c >= 1.55 and (
                conf_c >= 76.0 or (edge_c is not None and float(edge_c) >= 3.5)
            ):
                return 2
            return 0

        # Quality-over-Quantity Confluence Filter: prioritize full-match markets & multi-engine confluence
        candidates.sort(
            key=lambda c: (
                _market_priority_tier(c),
                1 if c.get("is_official") else 0,
                float(c.get("confluence_score", 0.0)),
                1 if (c.get("edge_pct") is not None and c["edge_pct"] >= 2.0) else 0,
                float(c.get("value_score", 0.0)),
                int(c["confidence_score"]),
            ),
            reverse=True,
        )
        high_signal = [
            c for c in candidates
            if c.get("is_official")
            or float(c.get("confluence_score", 0.0)) >= 62.0
            or c["confidence_score"] >= 66
            or _is_high_risk_supported(c)
        ]
        pool = high_signal if high_signal else candidates[:2]

        selected: List[Dict[str, Any]] = []
        seen_categories = set()
        if pool:
            selected.append(pool[0])
            seen_categories.add(pool[0]["category"])
            primary_id = str(pool[0].get("id") or "")
            remaining = [c for c in pool[1:] if c["category"] not in seen_categories]
            remaining.sort(
                key=lambda c: (
                    _market_priority_tier(c),
                    1 if c.get("is_official") else 0,
                    float(c.get("confluence_score", 0.0)) - (5.0 if are_picks_redundant(primary_id, str(c.get("id") or "")) else 0.0),
                    1 if (c.get("edge_pct") is not None and c["edge_pct"] >= 2.0) else 0,
                    float(c.get("value_score", 0.0)),
                    int(c["confidence_score"]),
                ),
                reverse=True,
            )
            for item in remaining:
                if item["category"] not in seen_categories and len(selected) < 3:
                    if any(are_picks_script_incoherent(str(s.get("id") or ""), str(item.get("id") or "")) for s in selected):
                        continue
                    selected.append(item)
                    seen_categories.add(item["category"])

        if not selected and candidates:
            selected.append(candidates[0])

        def _is_contradictory(pid_a: str, pid_b: str) -> bool:
            home_ids = {"outcome_home", "outcome_1x", "outcome_dnb_home", "ht_outcome_home", "ht_outcome_1x"}
            away_ids = {"outcome_away", "outcome_x2", "outcome_dnb_away", "ht_outcome_away", "ht_outcome_x2"}
            if (pid_a in home_ids and pid_b in away_ids) or (pid_a in away_ids and pid_b in home_ids):
                return True
            if (pid_a.startswith("goals_o") and pid_b.startswith("goals_u")) or (pid_a.startswith("goals_u") and pid_b.startswith("goals_o")):
                return True
            if {pid_a, pid_b} == {"goals_btts_yes", "goals_btts_no"}:
                return True
            if (pid_a.startswith("corners_over_") and pid_b.startswith("corners_under_")) or (pid_a.startswith("corners_under_") and pid_b.startswith("corners_over_")):
                return True
            if (pid_a.startswith("cards_over_") and pid_b.startswith("cards_under_")) or (pid_a.startswith("cards_under_") and pid_b.startswith("cards_over_")):
                return True
            return False

        # Slot controlado de Mayor riesgo: si no hay pick "alto" entre los seleccionados,
        # adjuntar la mejor opción coherente (no contradictoria con el pick #1) de combined_option_pool.
        if selected and not any(it.get("risk_tier") == "alto" for it in selected):
            _selected_ids = {str(it.get("id") or "") for it in selected}
            _selected_cats = {str(it.get("category") or "") for it in selected}
            _primary_id = str(selected[0].get("id") or "")
            hr_slot_cands = [
                c for c in combined_option_pool
                if str(c.get("id") or "") not in _selected_ids
                and str(c.get("category") or "") not in _selected_cats
                and c.get("category") in ("Resultado", "Goles", "Córners", "Tarjetas")
                and c.get("risk_tier") == "alto"
                and float(c.get("fair_odd") or 0.0) >= high_risk_odd
                and float(c.get("probability") or 0.0) >= 0.40
                and float(c.get("confluence_score") or 0.0) >= 58.0
                and not _is_contradictory(_primary_id, str(c.get("id") or ""))
                and not any(are_picks_redundant(str(it.get("id") or ""), str(c.get("id") or "")) for it in selected)
                and not any(are_picks_script_incoherent(str(it.get("id") or ""), str(c.get("id") or "")) for it in selected)
            ]
            if hr_slot_cands:
                hr_slot_cands.sort(
                    key=lambda c: (
                        float(c.get("confluence_score", 0.0)),
                        float(c.get("probability", 0.0)),
                        float(c.get("value_score", 0.0)),
                    ),
                    reverse=True,
                )
                selected.append(hr_slot_cands[0])

        # Para momios < LOW_ODD_THRESHOLD, priorizar la siguiente línea más exigente del mismo mercado
        _outcome_steps: Dict[str, List[str]] = {
            "outcome_1x": ["outcome_dnb_home", "outcome_home"],
            "outcome_x2": ["outcome_dnb_away", "outcome_away"],
            "outcome_dnb_home": ["outcome_home"],
            "outcome_dnb_away": ["outcome_away"],
            "goals_o15": ["goals_o25", "goals_o35"],
            "goals_o25": ["goals_o35"],
            "goals_u35": ["goals_u25"],
            "ht_goals_o05": ["ht_goals_o15"],
        }
        _by_opt_id = {str(o.get("id") or ""): o for o in combined_option_pool}

        def _same_market_next_steps(pid: str) -> List[str]:
            if pid in _outcome_steps:
                return _outcome_steps[pid]
            if "_over_" in pid or "_under_" in pid:
                prefix = pid.rsplit("_", 1)[0]
                is_over = "_over_" in pid
                try:
                    cur_ln = float(pid.rsplit("_", 1)[-1])
                except ValueError:
                    return []
                same_dir = [
                    str(o.get("id"))
                    for o in combined_option_pool
                    if str(o.get("id") or "").startswith(prefix + "_")
                ]
                parsed = []
                for sid in same_dir:
                    try:
                        ln_v = float(sid.rsplit("_", 1)[-1])
                        if (is_over and ln_v > cur_ln) or (not is_over and ln_v < cur_ln):
                            parsed.append((ln_v, sid))
                    except ValueError:
                        continue
                parsed.sort(key=lambda t: t[0], reverse=not is_over)
                return [t[1] for t in parsed]
            return []

        for item in selected:
            if float(item.get("fair_odd") or 9.0) < low_odd_thr and "value_alternative" not in item:
                chosen_alt: Optional[Dict[str, Any]] = None
                for nxt_id in _same_market_next_steps(str(item.get("id") or "")):
                    nxt = _by_opt_id.get(nxt_id)
                    if not nxt:
                        continue
                    if (
                        float(nxt.get("fair_odd") or 0.0) >= low_odd_thr
                        and float(nxt.get("probability") or 0.0) >= 0.44
                    ):
                        chosen_alt = nxt
                        break

                if chosen_alt is None:
                    alt_pool = [
                        c for c in combined_option_pool
                        if c.get("id") != item.get("id")
                        and float(c.get("fair_odd") or 0.0) >= low_odd_thr
                        and float(c.get("probability") or 0.0) >= 0.40
                        and not _is_contradictory(str(item.get("id") or ""), str(c.get("id") or ""))
                    ]
                    if alt_pool:
                        alt_pool.sort(
                            key=lambda c: (
                                1 if float(c.get("probability") or 0.0) >= 0.44 else 0,
                                1 if c.get("category") in ("Resultado", "Goles", "Córners", "Tarjetas", "1er Tiempo") else 0,
                                float(c.get("confluence_score", 0.0)),
                                float(c.get("value_score", 0.0)),
                            ),
                            reverse=True,
                        )
                        chosen_alt = alt_pool[0]

                if chosen_alt is not None:
                    item["value_alternative"] = self._build_value_alt(chosen_alt)

        for item in selected:
            same_cat = [
                c for c in combined_option_pool
                if c.get("category") == item.get("category")
            ]
            if len(same_cat) > 1:
                same_cat_sorted = sorted(
                    same_cat,
                    key=lambda c: float(c.get("probability") or 0.0),
                    reverse=True,
                )[:5]
                item["line_ladder"] = [
                    {
                        "id": str(c.get("id") or ""),
                        "label": str(c.get("selection") or c.get("market_label") or ""),
                        "probability": float(c.get("probability") or 0.0),
                        "probability_pct": str(c.get("probability_pct") or ""),
                        "fair_odd": c.get("fair_odd"),
                        "market_odd": c.get("market_odd"),
                        "ev_pct": c.get("ev_pct"),
                        "is_selected": c.get("id") == item.get("id"),
                    }
                    for c in same_cat_sorted
                ]

            splits: List[Dict[str, Any]] = []
            emp_c = item.get("empirical_confluence") or {}
            if emp_c.get("recent_n"):
                rn = int(emp_c["recent_n"])
                rh = int(emp_c.get("recent_hits") or 0)
                splits.append({
                    "key": "l5",
                    "label": "Últimos 5",
                    "hits": rh,
                    "total": rn,
                    "rate_pct": round((rh / rn) * 100.0, 1) if rn > 0 else None,
                })
            tc_blk = item.get("team_comparison") or {}
            tc_h = tc_blk.get("home") or {}
            tc_a = tc_blk.get("away") or {}
            comb_t = int(tc_h.get("total") or 0) + int(tc_a.get("total") or 0)
            comb_h = int(tc_h.get("hits") or 0) + int(tc_a.get("hits") or 0)
            if comb_t > 0:
                splits.append({
                    "key": "venue",
                    "label": "Local + Visita",
                    "hits": comb_h,
                    "total": comb_t,
                    "rate_pct": round((comb_h / comb_t) * 100.0, 1),
                })
            if emp_c.get("h2h_n"):
                hn = int(emp_c["h2h_n"])
                hh = int(emp_c.get("h2h_hits") or 0)
                splits.append({
                    "key": "h2h",
                    "label": "H2H",
                    "hits": hh,
                    "total": hn,
                    "rate_pct": round((hh / hn) * 100.0, 1) if hn > 0 else None,
                })
            if splits:
                item["situational_splits"] = splits

            if is_shadow_pick(
                "football",
                str(item.get("category") or ""),
                float(item.get("probability") or 0.0),
                edge_pct=item.get("edge_pct"),
                league=league_code,
                killed_categories=killed_categories,
            ):
                item["is_official"] = False
                item["published"] = False
            else:
                item["published"] = bool(item.get("is_official"))

            if reg_sig:
                cat_s = item.get("category")
                if cat_s == "Córners":
                    z_vals = [float(reg_sig.get("corners_z_home", 0.0)), float(reg_sig.get("corners_z_away", 0.0))]
                elif cat_s in ("Goles", "Resultado", "1er Tiempo"):
                    z_vals = [float(reg_sig.get("goals_z_home", 0.0)), float(reg_sig.get("goals_z_away", 0.0))]
                else:
                    z_vals = []
                if z_vals:
                    z_max_abs = max(abs(z) for z in z_vals)
                    z_max_pos = max(z_vals)
                    tags = list(item.get("evidence_tags") or [])
                    if z_max_abs >= 1.6 and "Regresión esperada" not in tags:
                        tags.append("Regresión esperada")
                    elif 0.6 <= z_max_pos < 1.6 and z_max_abs < 1.6 and "Ritmo sostenido" not in tags:
                        tags.append("Ritmo sostenido")
                    item["evidence_tags"] = tags[:3]
            tc = item.get("team_comparison")
            if tc:
                item["home_recent_matches"] = (tc.get("home") or {}).get("matches") or []
                item["away_recent_matches"] = (tc.get("away") or {}).get("matches") or []

        return selected
