"""Real-Time In-Play Match Progression Engine (Conditional Poisson & Negative Binomial)."""

import math
import re
from typing import Any, Dict, List, Optional

from ogstats.domain.entities import LiveMatchState


class LiveProgressionEngine:
    """
    Updates pre-match quantitative projections in real time for live ('in') matches:
    - Conditional final score distribution given current live score, minute, red cards, and shot momentum
    - Remaining expected goals (xG), live 1X2 probabilities, and shift vs pre-match
    - Conditional total corners & disciplinary cards given current live counts
    """

    @staticmethod
    def _poisson_pmf(k: int, lmbda: float) -> float:
        if lmbda <= 0:
            return 1.0 if k == 0 else 0.0
        return (math.exp(-lmbda) * (lmbda ** k)) / math.factorial(k)

    @staticmethod
    def _neg_binom_pmf(k: int, mu: float, r: float) -> float:
        if mu <= 0:
            return 1.0 if k == 0 else 0.0
        p = r / (r + mu)
        log_coeff = math.lgamma(k + r) - math.lgamma(k + 1) - math.lgamma(r)
        return math.exp(log_coeff + r * math.log(p) + k * math.log(1.0 - p))

    @staticmethod
    def _fair_odd(prob: float) -> float | None:
        return round(1.0 / prob, 2) if 0.005 < prob < 0.995 else None

    def compute_live_progression(
        self,
        home_team: str,
        away_team: str,
        live_state: LiveMatchState,
        pre_prediction: Dict[str, Any],
        pre_corners: Dict[str, Any],
        pre_cards: Dict[str, Any],
    ) -> Dict[str, Any]:
        eff_min = 45.0 if live_state.phase_label == "Descanso" else min(93.0, max(1.0, float(live_state.minute)))
        rem_frac = max(0.025, (94.0 - eff_min) / 94.0)
        elapsed_frac = 1.0 - rem_frac
        progress_90 = min(90, max(1, 45 if live_state.phase_label == "Descanso" else live_state.minute))

        pre_lh = float(pre_prediction["expected_goals"]["home"])
        pre_ma = float(pre_prediction["expected_goals"]["away"])

        # 1. Manpower adjustment (Red Cards)
        red_mult_h = (0.72 ** live_state.red_cards_home) * (1.28 ** live_state.red_cards_away)
        red_mult_a = (0.72 ** live_state.red_cards_away) * (1.28 ** live_state.red_cards_home)

        # 2. Empirical Bayes live shot/SOT momentum adjustment
        mom_weight = min(0.15, elapsed_frac * 0.18)
        exp_elapsed_h = max(0.18, pre_lh * elapsed_frac)
        exp_elapsed_a = max(0.15, pre_ma * elapsed_frac)
        obs_xg_proxy_h = 0.28 * live_state.sot_home + 0.055 * max(0, live_state.shots_home - live_state.sot_home)
        obs_xg_proxy_a = 0.28 * live_state.sot_away + 0.055 * max(0, live_state.shots_away - live_state.sot_away)

        ratio_h = max(0.75, min(1.30, obs_xg_proxy_h / exp_elapsed_h)) if live_state.shots_home > 0 else 0.92
        ratio_a = max(0.75, min(1.30, obs_xg_proxy_a / exp_elapsed_a)) if live_state.shots_away > 0 else 0.92
        mom_mult_h = (1.0 - mom_weight) + mom_weight * ratio_h
        mom_mult_a = (1.0 - mom_weight) + mom_weight * ratio_a

        rem_lh = max(0.02, pre_lh * rem_frac * red_mult_h * mom_mult_h)
        rem_ma = max(0.02, pre_ma * rem_frac * red_mult_a * mom_mult_a)

        proj_total_h = live_state.home_score + rem_lh
        proj_total_a = live_state.away_score + rem_ma

        # 3. Conditional Final Score Distribution (cur_score + remaining Poisson goals)
        max_rem_g = 7
        home_win = 0.0
        draw = 0.0
        away_win = 0.0
        over_1_5 = 0.0
        over_2_5 = 0.0
        over_3_5 = 0.0
        btts_yes = 0.0
        exact_scores: List[Dict[str, Any]] = []

        p_rem_h = [self._poisson_pmf(x, rem_lh) for x in range(max_rem_g + 1)]
        p_rem_a = [self._poisson_pmf(y, rem_ma) for y in range(max_rem_g + 1)]
        norm = sum(p_rem_h) * sum(p_rem_a)
        norm = norm if norm > 0 else 1.0

        for x in range(max_rem_g + 1):
            for y in range(max_rem_g + 1):
                prob = (p_rem_h[x] * p_rem_a[y]) / norm
                fh = live_state.home_score + x
                fa = live_state.away_score + y
                if fh > fa:
                    home_win += prob
                elif fh == fa:
                    draw += prob
                else:
                    away_win += prob

                tot = fh + fa
                if tot > 1.5:
                    over_1_5 += prob
                if tot > 2.5:
                    over_2_5 += prob
                if tot > 3.5:
                    over_3_5 += prob
                if fh > 0 and fa > 0:
                    btts_yes += prob

                exact_scores.append(
                    {
                        "score": f"{fh}-{fa}",
                        "home_goals": fh,
                        "away_goals": fa,
                        "probability": round(prob, 4),
                        "percentage": f"{prob * 100:.1f}%",
                    }
                )

        exact_scores.sort(key=lambda s: s["probability"], reverse=True)
        under_1_5 = max(0.0, 1.0 - over_1_5)
        under_2_5 = max(0.0, 1.0 - over_2_5)
        under_3_5 = max(0.0, 1.0 - over_3_5)
        btts_no = max(0.0, 1.0 - btts_yes)

        live_prediction = {
            "match": f"{home_team} vs {away_team}",
            "home_team": home_team,
            "away_team": away_team,
            "expected_goals": {
                "home": round(proj_total_h, 2),
                "away": round(proj_total_a, 2),
                "total": round(proj_total_h + proj_total_a, 2),
                "remaining_home": round(rem_lh, 2),
                "remaining_away": round(rem_ma, 2),
            },
            "probabilities_1x2": {
                "home_win": round(home_win, 4),
                "home_win_pct": f"{home_win * 100:.1f}%",
                "draw": round(draw, 4),
                "draw_pct": f"{draw * 100:.1f}%",
                "away_win": round(away_win, 4),
                "away_win_pct": f"{away_win * 100:.1f}%",
                "fair_odds": {
                    "1": self._fair_odd(home_win),
                    "X": self._fair_odd(draw),
                    "2": self._fair_odd(away_win),
                },
            },
            "goals_markets": {
                "over_1_5": round(over_1_5, 4),
                "over_1_5_pct": f"{over_1_5 * 100:.1f}%",
                "under_1_5": round(under_1_5, 4),
                "under_1_5_pct": f"{under_1_5 * 100:.1f}%",
                "over_2_5": round(over_2_5, 4),
                "over_2_5_pct": f"{over_2_5 * 100:.1f}%",
                "under_2_5": round(under_2_5, 4),
                "under_2_5_pct": f"{under_2_5 * 100:.1f}%",
                "over_3_5": round(over_3_5, 4),
                "over_3_5_pct": f"{over_3_5 * 100:.1f}%",
                "under_3_5": round(under_3_5, 4),
                "under_3_5_pct": f"{under_3_5 * 100:.1f}%",
                "btts_yes": round(btts_yes, 4),
                "btts_yes_pct": f"{btts_yes * 100:.1f}%",
                "btts_no": round(btts_no, 4),
                "btts_no_pct": f"{btts_no * 100:.1f}%",
            },
            "top_exact_scores": exact_scores[:6],
            "score_matrix": pre_prediction["score_matrix"],
            **({"first_half": pre_prediction["first_half"]} if "first_half" in pre_prediction else {}),
        }

        # 4. Conditional Live Corners
        pre_ch = float(pre_corners["expected"]["home"])
        pre_ca = float(pre_corners["expected"]["away"])
        trailing_h = 1.12 if live_state.home_score < live_state.away_score else 0.95 if live_state.home_score > live_state.away_score else 1.0
        trailing_a = 1.12 if live_state.away_score < live_state.home_score else 0.95 if live_state.away_score > live_state.home_score else 1.0

        rem_ch = max(0.15, pre_ch * rem_frac * trailing_h * (0.80 ** live_state.red_cards_home))
        rem_ca = max(0.15, pre_ca * rem_frac * trailing_a * (0.80 ** live_state.red_cards_away))
        rem_c_tot = rem_ch + rem_ca
        cur_c_tot = live_state.corners_home + live_state.corners_away
        proj_c_h = live_state.corners_home + rem_ch
        proj_c_a = live_state.corners_away + rem_ca
        proj_c_tot = proj_c_h + proj_c_a

        r_rem = max(4.0, 28.0 * rem_frac)
        base_c_lines = [8.5, 9.5, 10.5, 11.5] if cur_c_tot < 9 else [cur_c_tot + 0.5, cur_c_tot + 1.5, cur_c_tot + 2.5, cur_c_tot + 3.5]
        live_corner_lines = []
        for ln in base_c_lines:
            needed = math.floor(ln) + 1 - cur_c_tot
            if needed <= 0:
                p_ov = 0.995
            else:
                cdf_rem = sum(self._neg_binom_pmf(k, rem_c_tot, r_rem) for k in range(needed))
                p_ov = max(0.005, min(0.995, 1.0 - cdf_rem))
            p_un = 1.0 - p_ov
            live_corner_lines.append(
                {
                    "line": ln,
                    "over_prob": round(p_ov, 4),
                    "over_pct": f"{p_ov * 100:.1f}%",
                    "under_prob": round(p_un, 4),
                    "under_pct": f"{p_un * 100:.1f}%",
                    "over_fair_odd": self._fair_odd(p_ov),
                    "under_fair_odd": self._fair_odd(p_un),
                }
            )

        live_corners = {
            **pre_corners,
            "expected": {
                "home": round(proj_c_h, 2),
                "away": round(proj_c_a, 2),
                "total": round(proj_c_tot, 2),
                "first_half": pre_corners["expected"]["first_half"],
                "remaining_total": round(rem_c_tot, 2),
            },
            "total_lines": live_corner_lines,
        }

        # 5. Conditional Live Cards (late-half acceleration: rem_frac ** 0.82)
        card_rem_frac = rem_frac ** 0.82
        cur_y_h = live_state.yellow_cards_home
        cur_y_a = live_state.yellow_cards_away
        cur_cards_tot = cur_y_h + cur_y_a + live_state.red_cards_home + live_state.red_cards_away

        pre_yh = float(pre_cards["expected_cards"]["home_yellows"])
        pre_ya = float(pre_cards["expected_cards"]["away_yellows"])
        rem_yh = max(0.08, pre_yh * card_rem_frac)
        rem_ya = max(0.08, pre_ya * card_rem_frac)
        rem_cards_tot = rem_yh + rem_ya + (0.08 * card_rem_frac)
        proj_cards_tot = cur_cards_tot + rem_cards_tot

        base_y_lines = [3.5, 4.5, 5.5] if cur_cards_tot < 4 else [cur_cards_tot + 0.5, cur_cards_tot + 1.5, cur_cards_tot + 2.5]
        live_card_lines = []
        for ln in base_y_lines:
            needed = math.floor(ln) + 1 - cur_cards_tot
            if needed <= 0:
                p_ov = 0.995
            else:
                cdf_rem = sum(self._poisson_pmf(k, rem_cards_tot) for k in range(needed))
                p_ov = max(0.005, min(0.995, 1.0 - cdf_rem))
            p_un = 1.0 - p_ov
            live_card_lines.append(
                {
                    "line": ln,
                    "over_prob": round(p_ov, 4),
                    "over_pct": f"{p_ov * 100:.1f}%",
                    "under_prob": round(p_un, 4),
                    "under_pct": f"{p_un * 100:.1f}%",
                    "over_fair_odd": self._fair_odd(p_ov),
                }
            )

        live_cards = {
            **pre_cards,
            "expected_cards": {
                **pre_cards["expected_cards"],
                "home_yellows": round(cur_y_h + rem_yh, 2),
                "away_yellows": round(cur_y_a + rem_ya, 2),
                "total_yellows": round(cur_y_h + cur_y_a + rem_yh + rem_ya, 2),
                "total_cards": round(proj_cards_tot, 2),
                "booking_points": round((cur_y_h + cur_y_a + rem_yh + rem_ya) * 10.0 + (live_state.red_cards_home + live_state.red_cards_away) * 25.0, 1),
            },
            "card_lines": live_card_lines,
        }

        pre_1x2 = pre_prediction["probabilities_1x2"]
        progression_payload = {
            "is_live": True,
            "minute": live_state.minute,
            "progress_value_90": progress_90,
            "display_clock": live_state.display_clock,
            "period": live_state.period,
            "phase_label": live_state.phase_label,
            "score": {
                "home": live_state.home_score,
                "away": live_state.away_score,
                "display": f"{live_state.home_score} - {live_state.away_score}",
            },
            "live_stats": {
                "possession_home": round(live_state.possession_home, 1),
                "possession_away": round(live_state.possession_away, 1),
                "shots_home": live_state.shots_home,
                "shots_away": live_state.shots_away,
                "sot_home": live_state.sot_home,
                "sot_away": live_state.sot_away,
                "corners_home": live_state.corners_home,
                "corners_away": live_state.corners_away,
                "fouls_home": live_state.fouls_home,
                "fouls_away": live_state.fouls_away,
                "yellow_cards_home": live_state.yellow_cards_home,
                "yellow_cards_away": live_state.yellow_cards_away,
                "red_cards_home": live_state.red_cards_home,
                "red_cards_away": live_state.red_cards_away,
            },
            "remaining_projections": {
                "xg_home": round(rem_lh, 2),
                "xg_away": round(rem_ma, 2),
                "corners_total": round(rem_c_tot, 2),
                "cards_total": round(rem_cards_tot, 2),
            },
            "pre_match_1x2": pre_1x2,
            "live_shifts_pp": {
                "home_win_pp": round((home_win - float(pre_1x2["home_win"])) * 100.0, 1),
                "draw_pp": round((draw - float(pre_1x2["draw"])) * 100.0, 1),
                "away_win_pp": round((away_win - float(pre_1x2["away_win"])) * 100.0, 1),
            },
            "events": [ev.model_dump() for ev in live_state.events],
        }

        return {
            "live_progression": progression_payload,
            "prediction": live_prediction,
            "corners": live_corners,
            "cards": live_cards,
        }


_LINE_NUMBER_RE = re.compile(r"(\d+(?:\.\d+)?)")


def _extract_pick_line(pick: Dict[str, Any]) -> Optional[float]:
    sel = str(pick.get("selection") or "")
    m = _LINE_NUMBER_RE.search(sel)
    if m:
        try:
            return float(m.group(1))
        except ValueError:
            pass
    pid = str(pick.get("id") or "")
    tail = pid.split("_")[-1]
    try:
        return float(tail)
    except ValueError:
        return None


def is_live_pick_valid(
    pick: Dict[str, Any],
    live_progression: Optional[Dict[str, Any]],
    *,
    min_live_odd: float = 1.38,
    max_live_minute: int = 78,
) -> bool:
    """
    Strict validator for in-play ('in') football picks.
    Rejects already-hit/settled markets, lost under/BTTS markets, expired 1H markets,
    late-game locks (>= 78'), and low-value odds (< 1.38).
    """
    if not live_progression or not live_progression.get("is_live"):
        return False

    minute = int(live_progression.get("minute") or 0)
    period = int(live_progression.get("period") or 1)
    phase = str(live_progression.get("phase_label") or "").lower()
    score = live_progression.get("score") or {}
    home_score = int(score.get("home") or 0)
    away_score = int(score.get("away") or 0)
    total_goals = home_score + away_score
    live_stats = live_progression.get("live_stats") or {}

    if minute >= max_live_minute:
        return False

    fair_odd = pick.get("fair_odd")
    if fair_odd is not None and float(fair_odd) < min_live_odd:
        return False

    pid = str(pick.get("id") or "")
    cat = str(pick.get("category") or "")
    sel = str(pick.get("selection") or "")
    mkt_lbl = str(pick.get("market_label") or "")

    is_ht = cat == "1er Tiempo" or pid.startswith("ht_") or "1T " in sel
    if is_ht:
        if (
            period >= 2
            or minute >= 45
            or "descanso" in phase
            or "2ª" in phase
            or "2t" in phase
            or "final" in phase
        ):
            return False
        if pid in ("ht_goals_o05", "ht_goals_o15", "ht_goals_u15") or (
            "Más de" in sel or "Menos de" in sel
        ):
            ht_line = _extract_pick_line(pick)
            if ht_line is not None and total_goals > ht_line:
                return False

    if pid in ("goals_btts_yes", "goals_btts_no") or "Ambos" in mkt_lbl or "Ambos" in sel:
        if home_score > 0 and away_score > 0:
            return False

    if (
        pid in ("goals_o15", "goals_o25", "goals_o35", "goals_u25", "goals_u35")
        or (cat == "Goles" and ("Más de" in sel or "Menos de" in sel))
    ):
        line_map = {"goals_o15": 1.5, "goals_o25": 2.5, "goals_u25": 2.5, "goals_o35": 3.5, "goals_u35": 3.5}
        g_line = line_map.get(pid) if pid in line_map else _extract_pick_line(pick)
        if g_line is not None and total_goals > g_line:
            return False

    if cat == "Córners" or pid.startswith("corners_"):
        if "corners_home" in live_stats or "corners_away" in live_stats:
            cur_corners = int(live_stats.get("corners_home") or 0) + int(live_stats.get("corners_away") or 0)
            c_line = _extract_pick_line(pick)
            if c_line is not None and cur_corners > c_line:
                return False

    if cat == "Tarjetas" or pid.startswith("cards_"):
        if live_stats:
            cur_cards = (
                int(live_stats.get("yellow_cards_home") or 0)
                + int(live_stats.get("yellow_cards_away") or 0)
                + int(live_stats.get("red_cards_home") or 0)
                + int(live_stats.get("red_cards_away") or 0)
            )
            k_line = _extract_pick_line(pick)
            if k_line is not None and cur_cards > k_line:
                return False

    return True


def is_live_nba_pick_valid(
    pick: Dict[str, Any],
    live: Optional[Dict[str, Any]],
    *,
    min_live_odd: float = 1.38,
) -> bool:
    """Strict validator for in-play ('in') NBA picks."""
    if not live:
        return False

    fair_odd = pick.get("fair_odd")
    if fair_odd is not None and float(fair_odd) < min_live_odd:
        return False

    period = int(live.get("period") or 1)
    elapsed = float(live.get("elapsed_minutes") or 0.0)
    home_score = int(live.get("home_score") or 0)
    away_score = int(live.get("away_score") or 0)
    diff = abs(home_score - away_score)
    detail = str(live.get("detail") or live.get("display_clock") or "").lower()

    if period >= 4 and (elapsed >= 42.0 or diff >= 18):
        return False
    if period >= 4 and diff >= 12 and elapsed >= 39.0:
        return False

    pid = str(pick.get("id") or "")
    cat = str(pick.get("category") or "")
    sel = str(pick.get("selection") or "")
    if cat == "1ra Mitad" or pid == "nba_1h_ml" or sel.startswith("1H "):
        if period >= 3 or elapsed >= 24.0 or "halftime" in detail or "descanso" in detail:
            return False

    if pid == "nba_total" or "Más de" in sel or "Menos de" in sel:
        pts_line = _extract_pick_line(pick)
        if pts_line is not None and (home_score + away_score) > pts_line:
            return False

    return True
