"""Comprehensive Match Analysis Service orchestrating Goals, Corners, Cards, Player Props, and Absences."""

from datetime import date, datetime, timezone
import re
import time
from typing import Dict, Any, List, Optional, Tuple

from fastapi import HTTPException

from ogstats.core.config import LEAGUE_CATALOG, get_current_local_date
from ogstats.core.timezone import canonical_tz_name, user_today, utc_iso_to_user_time
from ogstats.core.exceptions import MatchNotFoundError
from ogstats.domain.entities import MatchFixture, TeamTacticalProfile
from ogstats.engines import (
    FootballEloEngine,
    GoalsPoissonEngine,
    CornersAnalyticsEngine,
    CardsAnalyticsEngine,
    AbsenceImpactEngine,
    PlayerPropsEngine,
    MonteCarloEngine,
    HeadToHeadEngine,
    PicksRecommendationEngine,
    LiveProgressionEngine,
)
from ogstats.engines.statistical_guards import (
    blend_recent_vs_baseline,
    classify_match_script,
    compute_zscore_regression,
)
from ogstats.infrastructure.repositories.knowledge_base import StatisticalKnowledgeRepository
from ogstats.infrastructure.providers.open_sports_gateway import OpenSportsGateway
from ogstats.services.ai_context_service import AIContextService


class MatchAnalysisService:
    def __init__(
        self,
        gateway: Optional[OpenSportsGateway] = None,
        repo: Optional[StatisticalKnowledgeRepository] = None,
        ledger: Optional[Any] = None,
        ai_context_service: Optional[AIContextService] = None,
    ):
        self.ledger = ledger
        self.repo = repo or StatisticalKnowledgeRepository()
        self.gateway = gateway or OpenSportsGateway(knowledge_repo=self.repo)
        self.ai_context_service = ai_context_service
        self.elo_engine = FootballEloEngine()
        self.goals_engine = GoalsPoissonEngine()
        self.corners_engine = CornersAnalyticsEngine()
        self.cards_engine = CardsAnalyticsEngine()
        self.absence_engine = AbsenceImpactEngine()
        self.player_engine = PlayerPropsEngine()
        self.mc_engine = MonteCarloEngine()
        self.h2h_engine = HeadToHeadEngine()
        self.picks_engine = PicksRecommendationEngine()
        self.live_engine = LiveProgressionEngine()
        self._hydrated_matches: Dict[int, Tuple[MatchFixture, TeamTacticalProfile, TeamTacticalProfile]] = {}
        self._calib_cache: Optional[Tuple[float, Dict[str, float]]] = None
        self._temp_cache: Optional[Tuple[float, Dict[str, float]]] = None
        self._platt_cache: Optional[Tuple[float, Any]] = None
        self._killed_cache: Optional[Tuple[float, Any]] = None

    def _get_calibration_factors(self) -> Dict[str, float]:
        if self.ledger is None or not hasattr(self.ledger, "get_category_calibration"):
            return {}
        if self._calib_cache and (time.time() - self._calib_cache[0]) < 120:
            return self._calib_cache[1]
        try:
            factors = self.ledger.get_category_calibration("football")
            self._calib_cache = (time.time(), factors)
            return factors
        except Exception:
            return {}

    def _get_platt_calibrator(self) -> Any:
        if self.ledger is None or not hasattr(self.ledger, "get_platt_calibrator"):
            return None
        if self._platt_cache and (time.time() - self._platt_cache[0]) < 120:
            return self._platt_cache[1]
        try:
            cal = self.ledger.get_platt_calibrator("football")
            self._platt_cache = (time.time(), cal)
            return cal
        except Exception:
            return None

    def _get_killed_categories(self) -> Any:
        if self.ledger is None or not hasattr(self.ledger, "get_killed_categories"):
            return None
        if self._killed_cache and (time.time() - self._killed_cache[0]) < 120:
            return self._killed_cache[1]
        try:
            killed = self.ledger.get_killed_categories("football")
            self._killed_cache = (time.time(), killed)
            return killed
        except Exception:
            return None

    def _get_calibration_temperatures(self) -> Dict[str, float]:
        if self.ledger is None or not hasattr(self.ledger, "get_calibration_temperatures"):
            return {}
        if self._temp_cache and (time.time() - self._temp_cache[0]) < 120:
            return self._temp_cache[1]
        try:
            temps = self.ledger.get_calibration_temperatures("football")
            self._temp_cache = (time.time(), temps)
            return temps
        except Exception:
            return {}

    def _get_platt_calibrator(self) -> Any:
        if self.ledger is None or not hasattr(self.ledger, "get_platt_calibrator"):
            return None
        if self._platt_cache and (time.time() - self._platt_cache[0]) < 120:
            return self._platt_cache[1]
        try:
            cal = self.ledger.get_platt_calibrator("football")
            self._platt_cache = (time.time(), cal)
            return cal
        except Exception:
            return None

    def _get_killed_categories(self) -> Any:
        if self.ledger is None or not hasattr(self.ledger, "get_killed_categories"):
            return None
        if self._killed_cache and (time.time() - self._killed_cache[0]) < 120:
            return self._killed_cache[1]
        try:
            killed = self.ledger.get_killed_categories("football")
            self._killed_cache = (time.time(), killed)
            return killed
        except Exception:
            return None

    @staticmethod
    def _form_momentum_multiplier(form_str: Optional[str]) -> float:
        """Exponentially weighted recent 5-game form modifier in [0.92, 1.09]."""
        if not form_str:
            return 1.0
        chars = [c for c in form_str.upper() if c in ("W", "D", "L")][-5:]
        if not chars:
            return 1.0
        weights = [0.55 ** (len(chars) - 1 - i) for i in range(len(chars))]
        pts = [1.0 if c == "W" else 0.42 if c == "D" else 0.0 for c in chars]
        score = sum(w * p for w, p in zip(weights, pts)) / sum(weights)
        # Neutral score ~ 0.48 -> 1.00
        return max(0.92, min(1.09, 1.0 + (score - 0.48) * 0.18))

    @staticmethod
    def _grade_pick_from_live_state(pick_key: str, ls: Any) -> Tuple[str, str]:
        hg, ag = int(ls.home_score), int(ls.away_score)
        tot = hg + ag
        base = f"{hg}-{ag}"
        if pick_key in ("outcome_dnb_home", "outcome_dnb_away"):
            if hg == ag:
                return "void", f"Empate {base} (reembolsado)"
            won = (hg > ag) if pick_key == "outcome_dnb_home" else (ag > hg)
            return ("won" if won else "lost"), f"Final {base}"
        simple = {
            "outcome_home": hg > ag, "outcome_away": ag > hg,
            "outcome_1x": hg >= ag, "outcome_x2": ag >= hg,
            "goals_o15": tot > 1, "goals_u15": tot < 2,
            "goals_o25": tot > 2, "goals_u25": tot < 3,
            "goals_o35": tot > 3, "goals_u35": tot < 4,
            "goals_btts_yes": hg > 0 and ag > 0, "goals_btts_no": not (hg > 0 and ag > 0),
        }
        if pick_key in simple:
            return ("won" if simple[pick_key] else "lost"), f"Final {base}"
        m = re.match(r"(corners|cards)_(over|under)_([\d.]+)$", pick_key)
        if m:
            kind, side, line = m.group(1), m.group(2), float(m.group(3))
            corners_tot = int(ls.corners_home) + int(ls.corners_away)
            cards_tot = (
                int(ls.yellow_cards_home) + int(ls.yellow_cards_away)
                + int(ls.red_cards_home) + int(ls.red_cards_away)
            )
            val = corners_tot if kind == "corners" else cards_tot
            if val == 0 and int(ls.shots_home) == 0 and int(ls.shots_away) == 0:
                return "pending", f"Final {base} (sin boxscore)"
            ok = val > line if side == "over" else val < line
            return ("won" if ok else "lost"), f"{val} {'córners' if kind == 'corners' else 'tarjetas'} · Final {base}"
        return "pending", f"Final {base}"

    def _resolve_finished_picks(
        self,
        fixture_id: int,
        ls: Any,
        model_picks: List[Dict[str, Any]],
    ) -> Tuple[List[Dict[str, Any]], Dict[str, int]]:
        stored = self.ledger.get_match_picks("football", fixture_id) if self.ledger is not None else []
        resolved: List[Dict[str, Any]] = []

        if stored:
            for row in stored:
                status = row["status"]
                note = row.get("result_note") or ""
                if status == "pending":
                    new_status, new_note = self._grade_pick_from_live_state(row["pick_key"], ls)
                    if new_status != "pending":
                        status, note = new_status, new_note
                        if self.ledger is not None:
                            self.ledger.set_result(row["id"], status, note)
                    elif not note:
                        note = new_note
                prob = float(row.get("probability") or 0.0)
                resolved.append({
                    "id": row["pick_key"],
                    "category": row["category"],
                    "market_label": row["market"],
                    "selection": row["selection"],
                    "probability": prob,
                    "probability_pct": f"{round(prob * 100, 1)}%",
                    "fair_odd": row.get("fair_odd"),
                    "confidence_label": row.get("confidence") or "",
                    "status": status,
                    "result_note": note,
                    "source": "prematch_ledger",
                })
        else:
            for pk in model_picks:
                status, note = self._grade_pick_from_live_state(str(pk["id"]), ls)
                resolved.append({
                    "id": pk["id"],
                    "category": pk["category"],
                    "market_label": pk["market_label"],
                    "selection": pk["selection"],
                    "probability": pk["probability"],
                    "probability_pct": pk["probability_pct"],
                    "fair_odd": pk.get("fair_odd"),
                    "confidence_label": pk.get("confidence_label") or "",
                    "status": status,
                    "result_note": note,
                    "source": "model_eval",
                })

        won_c = sum(1 for r in resolved if r["status"] == "won")
        lost_c = sum(1 for r in resolved if r["status"] == "lost")
        pending_c = sum(1 for r in resolved if r["status"] == "pending")
        summary = {"won": won_c, "lost": lost_c, "pending": pending_c, "total": len(resolved)}
        return resolved, summary

    def build_full_match_report(
        self,
        fixture: MatchFixture,
        include_absences: bool = True,
        unavailable_override_ids: Optional[List[str]] = None,
        manual_lambda_home: Optional[float] = None,
        manual_mu_away: Optional[float] = None,
        home_profile_override: Optional[TeamTacticalProfile] = None,
        away_profile_override: Optional[TeamTacticalProfile] = None,
        tz: Optional[str] = None,
    ) -> Dict[str, Any]:
        code = fixture.league_code.upper()
        league_meta = LEAGUE_CATALOG.get(code, LEAGUE_CATALOG["PL"])

        home_prof = home_profile_override or self.repo.get_team_profile(fixture.home_team, code)
        away_prof = away_profile_override or self.repo.get_team_profile(fixture.away_team, code)

        # Sync Elo ratings
        self.elo_engine.set_rating(home_prof.name, home_prof.elo_rating)
        self.elo_engine.set_rating(away_prof.name, away_prof.elo_rating)

        # 0. Recent Form Momentum + Head-to-Head (H2H) historical analysis
        h_mom = self._form_momentum_multiplier(fixture.home_form)
        a_mom = self._form_momentum_multiplier(fixture.away_form)
        tactical_lh = (
            manual_lambda_home
            if manual_lambda_home is not None
            else league_meta.avg_home_goals * home_prof.attack_strength * away_prof.defense_weakness * h_mom
        )
        tactical_ma = (
            manual_mu_away
            if manual_mu_away is not None
            else league_meta.avg_away_goals * away_prof.attack_strength * home_prof.defense_weakness * a_mom
        )
        h_rec_goals = [
            float(g.get("home_goals") or 0) if g.get("was_home", True) else float(g.get("away_goals") or 0)
            for g in (fixture.home_recent_games or [])
        ]
        a_rec_goals = [
            float(g.get("home_goals") or 0) if g.get("was_home", True) else float(g.get("away_goals") or 0)
            for g in (fixture.away_recent_games or [])
        ]
        z_gh, damp_gh = compute_zscore_regression(h_rec_goals, tactical_lh, 0.85)
        z_ga, damp_ga = compute_zscore_regression(a_rec_goals, tactical_ma, 0.85)
        if manual_lambda_home is None:
            if h_rec_goals:
                tactical_lh = blend_recent_vs_baseline(sum(h_rec_goals) / len(h_rec_goals), tactical_lh, len(h_rec_goals), z_gh)
            tactical_lh *= damp_gh
        if manual_mu_away is None:
            if a_rec_goals:
                tactical_ma = blend_recent_vs_baseline(sum(a_rec_goals) / len(a_rec_goals), tactical_ma, len(a_rec_goals), z_ga)
            tactical_ma *= damp_ga
        h2h_records = (
            fixture.h2h_history
            if fixture.h2h_history
            else self.repo.get_h2h_history(home_prof.name, away_prof.name)
        )
        h2h_report = self.h2h_engine.analyze_h2h(
            home_team=home_prof.name,
            away_team=away_prof.name,
            home_short=home_prof.short_name,
            away_short=away_prof.short_name,
            h2h_matches=h2h_records,
            base_lambda_home=tactical_lh,
            base_mu_away=tactical_ma,
            reference_date=get_current_local_date(),
        )

        effective_base_lh = manual_lambda_home if manual_lambda_home is not None else h2h_report["adjusted_lambda_home"]
        effective_base_ma = manual_mu_away if manual_mu_away is not None else h2h_report["adjusted_mu_away"]

        # 1. Absence / Injury / Suspension WAR impact calculation
        absence_report = self.absence_engine.compute_adjusted_intensities(
            home_profile=home_prof,
            away_profile=away_prof,
            league_meta=league_meta,
            base_lambda_home=effective_base_lh,
            base_mu_away=effective_base_ma,
            unavailable_override_ids=unavailable_override_ids,
            include_absences=include_absences,
        )

        adj_lh = absence_report["adjusted"]["lambda_home"]
        adj_ma = absence_report["adjusted"]["mu_away"]
        full_lh = absence_report["full_strength"]["lambda_home"]
        full_ma = absence_report["full_strength"]["mu_away"]

        # 2. Primary Poisson Dixon-Coles Prediction (Adjusted vs Full-Strength comparison)
        prediction_adjusted = self.goals_engine.predict_match(
            home_prof.name,
            away_prof.name,
            adj_lh,
            adj_ma,
            first_half_share=league_meta.first_half_goal_share,
        )
        prediction_full = self.goals_engine.predict_match(
            home_prof.name,
            away_prof.name,
            full_lh,
            full_ma,
            first_half_share=league_meta.first_half_goal_share,
        )

        p1_adj = prediction_adjusted["probabilities_1x2"]["home_win"]
        px_adj = prediction_adjusted["probabilities_1x2"]["draw"]
        p2_adj = prediction_adjusted["probabilities_1x2"]["away_win"]

        p1_full = prediction_full["probabilities_1x2"]["home_win"]
        px_full = prediction_full["probabilities_1x2"]["draw"]
        p2_full = prediction_full["probabilities_1x2"]["away_win"]

        absence_comparison = {
            "include_absences": include_absences,
            "full_strength_1x2": prediction_full["probabilities_1x2"],
            "full_strength_xg": prediction_full["expected_goals"],
            "adjusted_1x2": prediction_adjusted["probabilities_1x2"],
            "adjusted_xg": prediction_adjusted["expected_goals"],
            "probability_shifts_pp": {
                "home_win_pp": round((p1_adj - p1_full) * 100, 1),
                "draw_pp": round((px_adj - px_full) * 100, 1),
                "away_win_pp": round((p2_adj - p2_full) * 100, 1),
            },
            "xg_deltas": absence_report["deltas"],
            "home_absences": absence_report["home_absences"],
            "away_absences": absence_report["away_absences"],
            "active_unavailable_ids": absence_report["unavailable_ids"],
        }

        # 3. Corners Analytics (Negative Binomial) with Z-score mean reversion
        base_ch = absence_report["adjusted"]["corners_home"]
        base_ca = absence_report["adjusted"]["corners_away"]
        h_rec_corners = [float(g["corners"]) for g in (fixture.home_recent_games or []) if g.get("corners") is not None]
        a_rec_corners = [float(g["corners"]) for g in (fixture.away_recent_games or []) if g.get("corners") is not None]
        z_ch, damp_ch = compute_zscore_regression(h_rec_corners, base_ch + base_ca, 2.2)
        z_ca, damp_ca = compute_zscore_regression(a_rec_corners, base_ch + base_ca, 2.2)
        corners_analysis = self.corners_engine.analyze_corners(
            home_corners_exp=base_ch * damp_ch,
            away_corners_exp=base_ca * damp_ca,
            home_win_prob=p1_adj,
            away_win_prob=p2_adj,
        )

        # 4. Expected Cards (xCards) & Referee Rigor
        cards_analysis = self.cards_engine.analyze_cards(
            home_profile=home_prof,
            away_profile=away_prof,
            referee=fixture.referee,
            league_meta=league_meta,
            win_prob_gap=(p1_adj - p2_adj),
            is_derby_or_high_stakes=fixture.is_derby_or_high_stakes,
        )

        # 5. Live Match Progression Conditional Update (when match is currently in play)
        live_progression_payload: Optional[Dict[str, Any]] = None
        active_prediction = prediction_adjusted
        active_corners = corners_analysis
        active_cards = cards_analysis
        props_lh = adj_lh
        props_ma = adj_ma

        if fixture.status_state == "in" and fixture.live_state is not None:
            live_bundle = self.live_engine.compute_live_progression(
                home_team=home_prof.name,
                away_team=away_prof.name,
                live_state=fixture.live_state,
                pre_prediction=prediction_adjusted,
                pre_corners=corners_analysis,
                pre_cards=cards_analysis,
            )
            live_progression_payload = live_bundle["live_progression"]
            active_prediction = live_bundle["prediction"]
            active_corners = live_bundle["corners"]
            active_cards = live_bundle["cards"]
            props_lh = max(0.18, float(active_prediction["expected_goals"]["remaining_home"]))
            props_ma = max(0.15, float(active_prediction["expected_goals"]["remaining_away"]))

        # 6. Player Props: Goalscorers, Shots on Target (xSOT), Booking Risk
        ref_rigor = active_cards["referee"]["rigor_index"]
        player_props = self.player_engine.analyze_match_players(
            home_profile=home_prof,
            away_profile=away_prof,
            lambda_home=props_lh,
            mu_away=props_ma,
            unavailable_ids=absence_report["unavailable_ids"],
            ref_rigor_factor=ref_rigor,
        )

        # 7. Actionable Quantitative Picks Recommendation Engine (with Market Edge & Calibration)
        ctx_signal_dict: Optional[Dict[str, Any]] = None
        if self.ai_context_service is not None and fixture.status_state == "pre":
            try:
                ctx_sig = self.ai_context_service.deterministic_signal(
                    {
                        "sport": "football",
                        "match_id": fixture.match_id,
                        "absences_impact": absence_comparison,
                        "is_high_stakes": fixture.is_high_stakes,
                        "is_b2b": False,
                    }
                )
                ctx_signal_dict = ctx_sig.model_dump()
            except Exception:
                ctx_signal_dict = None

        recommended_picks = self.picks_engine.generate_match_picks(
            home_team=home_prof.name,
            away_team=away_prof.name,
            home_short=home_prof.short_name,
            away_short=away_prof.short_name,
            elo_home=home_prof.elo_rating,
            elo_away=away_prof.elo_rating,
            prediction=active_prediction,
            corners=active_corners,
            cards=active_cards,
            player_props=player_props,
            h2h=h2h_report,
            absences_impact=absence_comparison,
            home_form=fixture.home_form,
            away_form=fixture.away_form,
            market_odds=fixture.market_odds,
            calibration_factors=self._get_calibration_factors(),
            calibration_temperatures=self._get_calibration_temperatures(),
            platt_calibrator=self._get_platt_calibrator(),
            killed_categories=self._get_killed_categories(),
            regression_signals={
                "goals_z_home": z_gh,
                "goals_z_away": z_ga,
                "corners_z_home": z_ch,
                "corners_z_away": z_ca,
            },
            league_code=code,
            home_recent_games=fixture.home_recent_games,
            away_recent_games=fixture.away_recent_games,
            live_progression=live_progression_payload,
            context_alert=ctx_signal_dict,
        )

        local_d_str = fixture.local_date
        if not local_d_str:
            try:
                cleaned = fixture.utc_date.strip()
                if cleaned.endswith("Z"):
                    cleaned = cleaned[:-1] + "+00:00"
                dt = datetime.fromisoformat(cleaned)
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                local_d_str = dt.astimezone().date().isoformat()
            except Exception:
                local_d_str = fixture.utc_date[:10]

        final_score_payload = None
        final_stats_payload = None
        settled_picks_payload: Optional[List[Dict[str, Any]]] = None
        picks_summary_payload: Optional[Dict[str, int]] = None

        if fixture.status_state == "post" and fixture.live_state is not None:
            ls = fixture.live_state
            final_score_payload = {
                "home": ls.home_score,
                "away": ls.away_score,
                "display": f"{ls.home_score} - {ls.away_score}",
            }
            final_stats_payload = {
                "possession": {"home": round(ls.possession_home, 1), "away": round(ls.possession_away, 1)},
                "shots": {"home": ls.shots_home, "away": ls.shots_away},
                "sot": {"home": ls.sot_home, "away": ls.sot_away},
                "corners": {"home": ls.corners_home, "away": ls.corners_away},
                "yellow_cards": {"home": ls.yellow_cards_home, "away": ls.yellow_cards_away},
                "red_cards": {"home": ls.red_cards_home, "away": ls.red_cards_away},
                "events": [ev.model_dump() for ev in ls.events],
            }
            settled_picks_payload, picks_summary_payload = self._resolve_finished_picks(
                fixture_id=fixture.id,
                ls=ls,
                model_picks=recommended_picks,
            )

        match_script, script_confidence = classify_match_script(
            xg_h=float(active_prediction["expected_goals"]["home"]),
            xg_a=float(active_prediction["expected_goals"]["away"]),
            elo_diff=float(home_prof.elo_rating) - float(away_prof.elo_rating),
            corners_h=float((active_corners.get("expected") or {}).get("home", 0.0)),
            corners_a=float((active_corners.get("expected") or {}).get("away", 0.0)),
            rigor_index=float((active_cards.get("referee") or {}).get("rigor_index", 1.0)),
        )

        return {
            "id": fixture.id,
            "league_code": code,
            "league_name": league_meta.name,
            "league_logo": fixture.league_logo,
            "stage": fixture.stage,
            "status_state": fixture.status_state,
            "match_script": match_script,
            "script_confidence": script_confidence,
            "final_score": final_score_payload,
            "final_stats": final_stats_payload,
            "settled_picks": settled_picks_payload,
            "picks_summary": picks_summary_payload,
            "venue": fixture.venue,
            "referee_is_official": fixture.referee_is_official,
            "date": fixture.utc_date,
            "local_date": local_d_str,
            "local_time": (utc_iso_to_user_time(fixture.utc_date, tz) or None) if fixture.time_valid else None,
            "time_valid": fixture.time_valid,
            "is_high_stakes": fixture.is_derby_or_high_stakes,
            "home_team": home_prof.name,
            "away_team": away_prof.name,
            "home_logo": fixture.home_logo,
            "away_logo": fixture.away_logo,
            "short_names": {
                "home": home_prof.short_name,
                "away": away_prof.short_name,
            },
            "team_forms": {
                "home": fixture.home_form,
                "away": fixture.away_form,
            },
            "market_odds": fixture.market_odds,
            "elo_ratings": {
                "home": round(home_prof.elo_rating, 0),
                "away": round(away_prof.elo_rating, 0),
                "h2h_delta_home": h2h_report["elo_h2h_delta"],
            },
            "live_progression": live_progression_payload,
            "h2h": h2h_report,
            "recommended_picks": recommended_picks,
            "prediction": active_prediction,
            "corners": active_corners,
            "cards": active_cards,
            "player_props": player_props,
            "absences_impact": absence_comparison,
            "squads": {
                "home": [p.model_dump() for p in home_prof.squad],
                "away": [p.model_dump() for p in away_prof.squad],
            },
        }

    async def get_league_predictions(
        self,
        league_code: str = "PL",
        include_absences: bool = True,
        from_date: Optional[date] = None,
        to_date: Optional[date] = None,
        tz: Optional[str] = None,
        include_finished_today: bool = False,
    ) -> Dict[str, Any]:
        code = league_code.upper()
        tz_key = canonical_tz_name(tz)
        today_user = user_today(tz_key)
        effective_from = from_date or today_user
        if to_date is not None and to_date < effective_from:
            raise HTTPException(
                status_code=422,
                detail="Rango de fechas inválido: to_date no puede ser menor que from_date.",
            )
        effective_to = to_date
        league_meta = LEAGUE_CATALOG.get(code, LEAGUE_CATALOG["PL"])

        fixtures, is_demo, source = await self.gateway.get_fixtures(
            code,
            from_date=effective_from,
            to_date=effective_to,
            tz=tz_key,
            include_finished_today=include_finished_today,
        )
        profiles_map = await self.gateway.hydrate_profiles_for_fixtures(fixtures, code)

        reports = []
        for f in fixtures:
            h_prof = profiles_map.get(f.home_team)
            a_prof = profiles_map.get(f.away_team)
            if h_prof and a_prof:
                self._hydrated_matches[f.id] = (f, h_prof, a_prof)
            reports.append(
                self.build_full_match_report(
                    fixture=f,
                    include_absences=include_absences,
                    home_profile_override=h_prof,
                    away_profile_override=a_prof,
                    tz=tz_key,
                )
            )

        if self.ledger is not None and include_absences and not is_demo:
            for r in reports:
                if r["status_state"] != "pre":
                    continue
                mkt_o = r.get("market_odds") or {}
                book_o = mkt_o.get("book_odds") or {}
                odds_map: Dict[str, float] = {}
                for k_pick, mkt_key in (
                    ("outcome_home", "home_win"),
                    ("outcome_away", "away_win"),
                    ("outcome_draw", "draw"),
                    ("goals_o15", "over_1_5"),
                    ("goals_o25", "over_2_5"),
                    ("goals_u25", "under_2_5"),
                    ("goals_o35", "over_3_5"),
                ):
                    bv = book_o.get(mkt_key)
                    if bv is not None and float(bv) > 1.01:
                        odds_map[k_pick] = round(float(bv), 4)
                    else:
                        pv = mkt_o.get(mkt_key)
                        if pv is not None and 0.01 < float(pv) < 0.99:
                            odds_map[k_pick] = round(1.0 / float(pv), 4)
                if mkt_o.get("home_win") and mkt_o.get("draw"):
                    p1x = float(mkt_o["home_win"]) + float(mkt_o["draw"])
                    if 0.01 < p1x < 0.99:
                        odds_map["outcome_1x"] = round(1.0 / p1x, 4)
                if mkt_o.get("away_win") and mkt_o.get("draw"):
                    px2 = float(mkt_o["away_win"]) + float(mkt_o["draw"])
                    if 0.01 < px2 < 0.99:
                        odds_map["outcome_x2"] = round(1.0 / px2, 4)

                mid = int(r["id"])
                if self.ledger.has_match("football", mid):
                    if odds_map and hasattr(self.ledger, "update_closing_odds"):
                        self.ledger.update_closing_odds("football", mid, odds_map)
                    continue
                def _build_fb_features(pk_obj: Dict[str, Any]) -> Dict[str, Any]:
                    elo_blk = r.get("elo_ratings") or {}
                    pred_blk = r.get("prediction") or {}
                    xg_blk = pred_blk.get("expected_goals") or {}
                    unc_blk = pred_blk.get("uncertainty") or {}
                    corn_exp = (r.get("corners") or {}).get("expected") or {}
                    card_ref = (r.get("cards") or {}).get("referee") or {}
                    abs_sh = (r.get("absences_impact") or {}).get("probability_shifts_pp") or {}
                    emp_c = pk_obj.get("empirical_confluence") or {}
                    return {
                        "elo_diff": round(float(elo_blk.get("home") or 0.0) - float(elo_blk.get("away") or 0.0), 1),
                        "xg_total": round(float(xg_blk.get("total") or 2.6), 3),
                        "mc_entropy": round(float(unc_blk.get("score_entropy") or 0.72), 3),
                        "corners_total": round(float(corn_exp.get("total") or 9.5), 2),
                        "ref_rigor": round(float(card_ref.get("rigor_index") or 1.0), 2),
                        "absences_shift_pp": round(max(abs(float(abs_sh.get("home_win_pp") or 0.0)), abs(float(abs_sh.get("away_win_pp") or 0.0))), 2),
                        "recent_hits_rate": round(float(emp_c["recent_rate"]), 4) if emp_c.get("recent_rate") is not None else 0.55,
                        "h2h_rate": round(float(emp_c["h2h_rate"]), 4) if emp_c.get("h2h_rate") is not None else 0.5,
                        "zscore_max": round(float(r.get("script_confidence") or 0.0), 3),
                        "market_edge": round(float(pk_obj.get("edge_pct") or 0.0), 2),
                    }

                official_picks = [
                    {
                        "id": pk["id"], "category": pk["category"], "market": pk["market_label"],
                        "selection": pk["selection"], "probability": pk["probability"],
                        "raw_probability": pk.get("raw_probability", pk["probability"]),
                        "fair_odd": pk["fair_odd"], "confidence": pk["confidence_label"],
                        "published": True,
                        "opening_market_odds": odds_map.get(str(pk["id"])),
                        "features_json": _build_fb_features(pk),
                    }
                    for pk in r["recommended_picks"]
                    if pk.get("is_official")
                ][:2]
                shadow_picks = [
                    {
                        "id": pk["id"], "category": pk["category"], "market": pk["market_label"],
                        "selection": pk["selection"], "probability": pk["probability"],
                        "raw_probability": pk.get("raw_probability", pk["probability"]),
                        "fair_odd": pk["fair_odd"], "confidence": pk["confidence_label"],
                        "published": False,
                        "opening_market_odds": odds_map.get(str(pk["id"])),
                        "features_json": _build_fb_features(pk),
                    }
                    for pk in r["recommended_picks"]
                    if not pk.get("is_official")
                ][:2]
                picks_to_record = official_picks + shadow_picks
                if picks_to_record:
                    self.ledger.record_match_picks(
                        "football", code, mid, r["home_team"], r["away_team"], r["date"],
                        picks_to_record,
                    )

        # If exact/bounded date returned 0 active (pre/in) matches, hint when the next upcoming match is
        has_active = any(r["status_state"] in ("pre", "in") for r in reports)
        next_match_date: Optional[str] = None
        if not has_active and effective_to is not None:
            upcoming, _, _ = await self.gateway.get_fixtures(
                code, from_date=max(effective_from, today_user), to_date=None, tz=tz_key
            )
            if upcoming:
                next_match_date = upcoming[0].local_date or upcoming[0].utc_date[:10]

        live_count = sum(1 for r in reports if r.get("live_progression") is not None)
        return {
            "competition": {
                "code": code,
                "name": league_meta.name,
                "region": league_meta.region,
                "tier_type": league_meta.tier_type,
            },
            "timezone": tz_key,
            "from_date": effective_from.isoformat(),
            "to_date": effective_to.isoformat() if effective_to else None,
            "next_available_date": next_match_date,
            "total_matches": len(reports),
            "live_matches_count": live_count,
            "include_absences": include_absences,
            "provider_source": source,
            "is_demo_data": is_demo,
            "matches": reports,
        }

    async def find_hydrated_match_by_id(
        self, match_id: int
    ) -> Tuple[MatchFixture, Optional[TeamTacticalProfile], Optional[TeamTacticalProfile]]:
        if match_id in self._hydrated_matches:
            return self._hydrated_matches[match_id]

        # Search across leagues from current date onward and hydrate
        for code in LEAGUE_CATALOG:
            fixtures, _, _ = await self.gateway.get_fixtures(code, from_date=get_current_local_date())
            for f in fixtures:
                if f.id == match_id:
                    profiles = await self.gateway.hydrate_profiles_for_fixtures([f], code)
                    h_prof = profiles.get(f.home_team)
                    a_prof = profiles.get(f.away_team)
                    if h_prof and a_prof:
                        self._hydrated_matches[f.id] = (f, h_prof, a_prof)
                    return f, h_prof, a_prof

        # Also check curated fallback IDs (e.g. for deterministic unit tests)
        for code in LEAGUE_CATALOG:
            for f in self.repo.get_curated_fixtures(code):
                if f.id == match_id:
                    return f, None, None

        raise MatchNotFoundError(f"Partido con ID {match_id} no encontrado.")

    async def recalculate_match_with_overrides(
        self,
        match_id: int,
        unavailable_player_ids: List[str],
        is_high_stakes_override: Optional[bool] = None,
    ) -> Dict[str, Any]:
        fixture, h_prof, a_prof = await self.find_hydrated_match_by_id(match_id)
        if is_high_stakes_override is not None:
            fixture = fixture.model_copy(update={"is_derby_or_high_stakes": is_high_stakes_override})
        return self.build_full_match_report(
            fixture=fixture,
            include_absences=True,
            unavailable_override_ids=unavailable_player_ids,
            home_profile_override=h_prof,
            away_profile_override=a_prof,
        )

    def predict_custom_matchup(
        self,
        home_team: str,
        away_team: str,
        league_code: str = "PL",
        lambda_home: Optional[float] = None,
        mu_away: Optional[float] = None,
        include_absences: bool = True,
        unavailable_player_ids: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        code = league_code.upper()
        ref = self.repo.get_default_referee_for_league(code, 0)
        today_iso = get_current_local_date().isoformat()
        synthetic_fixture = MatchFixture(
            id=9999,
            league_code=code,
            utc_date=f"{today_iso}T20:00:00Z",
            stage="Análisis Personalizado",
            is_derby_or_high_stakes=(code in ("CL", "EL", "ECL")),
            referee=ref,
            home_team=home_team,
            away_team=away_team,
        )
        return self.build_full_match_report(
            fixture=synthetic_fixture,
            include_absences=include_absences,
            unavailable_override_ids=unavailable_player_ids,
            manual_lambda_home=lambda_home,
            manual_mu_away=mu_away,
        )

    async def get_past_match_stats(
        self,
        match_id: str,
        league_code: Optional[str] = None,
    ) -> Dict[str, Any]:
        return await self.gateway.get_past_match_stats(match_id, league_code=league_code)
