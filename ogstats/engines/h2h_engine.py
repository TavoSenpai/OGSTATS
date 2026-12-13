"""Head-to-Head (H2H) Historical Matchup Engine with Recency Decay & Empirical Bayes Shrinkage."""

import math
from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional

from ogstats.domain.entities import HistoricalH2HMatch


def _parse_date_safe(iso_str: str, fallback: date) -> date:
    try:
        cleaned = iso_str.strip()
        if cleaned.endswith("Z"):
            cleaned = cleaned[:-1] + "+00:00"
        if "T" in cleaned:
            dt = datetime.fromisoformat(cleaned)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.date()
        return date.fromisoformat(cleaned[:10])
    except Exception:
        return fallback


def _normalize_token(name: str) -> str:
    return "".join(ch.lower() for ch in name if ch.isalnum() or ch.isspace()).strip()


def _is_same_club(candidate: str, target_name: str, target_short: str = "") -> bool:
    c_norm = _normalize_token(candidate)
    t_norm = _normalize_token(target_name)
    s_norm = _normalize_token(target_short)
    if not c_norm or not t_norm:
        return False
    if c_norm == t_norm or (s_norm and c_norm == s_norm):
        return True
    if len(c_norm) >= 4 and (c_norm in t_norm or t_norm in c_norm):
        return True
    if s_norm and len(s_norm) >= 4 and (s_norm in c_norm or c_norm in s_norm):
        return True
    stop_words = {"fc", "cf", "sc", "ac", "as", "ss", "afc", "real", "club", "united", "city", "de", "ud", "cd"}
    c_tokens = {tok for tok in c_norm.split() if len(tok) >= 3 and tok not in stop_words}
    t_tokens = {tok for tok in t_norm.split() if len(tok) >= 3 and tok not in stop_words}
    return bool(c_tokens and t_tokens and (c_tokens & t_tokens))


class HeadToHeadEngine:
    """
    Evaluates historical direct meetings between two clubs when past records exist.
    Applies exponential time-decay (half-life ~2.8 years) and Empirical Bayes shrinkage
    so recent matchups meaningfully adjust xG & tactical Elo without overfitting small samples.
    When no past meetings exist, applies zero distortion (100% baseline model).
    """

    def __init__(self, decay_gamma: float = 0.247, max_blend_weight: float = 0.18):
        self.decay_gamma = decay_gamma
        self.max_blend_weight = max_blend_weight

    def analyze_h2h(
        self,
        home_team: str,
        away_team: str,
        home_short: str,
        away_short: str,
        h2h_matches: List[HistoricalH2HMatch],
        base_lambda_home: float,
        base_mu_away: float,
        reference_date: Optional[date] = None,
    ) -> Dict[str, Any]:
        ref_d = reference_date or date.today()

        if not h2h_matches:
            return {
                "has_history": False,
                "matches_count": 0,
                "home_team_wins": 0,
                "draws": 0,
                "away_team_wins": 0,
                "avg_total_goals": 0.0,
                "over_2_5_rate": 0.0,
                "btts_rate": 0.0,
                "dominance_index": 0.0,
                "blend_weight": 0.0,
                "blend_weight_pct": "0.0%",
                "adjusted_lambda_home": round(base_lambda_home, 4),
                "adjusted_mu_away": round(base_mu_away, 4),
                "xg_impact": {
                    "home_delta": 0.0,
                    "away_delta": 0.0,
                },
                "elo_h2h_delta": 0,
                "summary_short": "Sin duelos previos",
                "insight": "Sin enfrentamientos previos registrados; proyección basada al 100% en Elo, rendimiento actual y bajas WAR.",
                "recent_matches": [],
            }

        # Sort newest first
        sorted_matches = sorted(h2h_matches, key=lambda m: m.date, reverse=True)

        home_wins = 0
        draws = 0
        away_wins = 0
        over_25_cnt = 0
        btts_cnt = 0
        raw_total_goals_sum = 0

        weight_sum = 0.0
        weighted_home_goals = 0.0
        weighted_away_goals = 0.0
        weighted_dominance = 0.0
        formatted_recent: List[Dict[str, Any]] = []

        for m in sorted_matches:
            m_date = _parse_date_safe(m.date, ref_d)
            days_ago = max(0, (ref_d - m_date).days)
            years_ago = days_ago / 365.25

            # Identify orientation relative to today's home_team vs away_team
            home_is_m_home = _is_same_club(m.home_team, home_team, home_short)
            away_is_m_home = _is_same_club(m.home_team, away_team, away_short)

            if home_is_m_home or not away_is_m_home:
                same_venue = True
                g_cur_home = m.home_goals
                g_cur_away = m.away_goals
            else:
                same_venue = False
                g_cur_home = m.away_goals
                g_cur_away = m.home_goals

            if g_cur_home > g_cur_away:
                home_wins += 1
                dom_val = 1.0
                persp = "HOME"
            elif g_cur_home == g_cur_away:
                draws += 1
                dom_val = 0.0
                persp = "DRAW"
            else:
                away_wins += 1
                dom_val = -1.0
                persp = "AWAY"

            tot_g = m.home_goals + m.away_goals
            raw_total_goals_sum += tot_g
            if tot_g > 2.5:
                over_25_cnt += 1
            if m.home_goals > 0 and m.away_goals > 0:
                btts_cnt += 1

            venue_weight_mult = 1.15 if (same_venue and not m.neutral_site) else 1.0
            w = math.exp(-self.decay_gamma * years_ago) * venue_weight_mult

            # Normalize goals to today's venue orientation
            if same_venue or m.neutral_site:
                proj_gh = float(g_cur_home)
                proj_ga = float(g_cur_away)
            else:
                proj_gh = float(g_cur_home) * 1.10
                proj_ga = float(g_cur_away) * 0.91

            weight_sum += w
            weighted_home_goals += w * proj_gh
            weighted_away_goals += w * proj_ga
            weighted_dominance += w * dom_val

            if len(formatted_recent) < 5:
                formatted_recent.append(
                    {
                        "date": m_date.isoformat(),
                        "competition": m.competition,
                        "home_team": m.home_team,
                        "away_team": m.away_team,
                        "home_goals": m.home_goals,
                        "away_goals": m.away_goals,
                        "score": f"{m.home_goals}-{m.away_goals}",
                        "outcome_for_home": persp,
                    }
                )

        n = len(sorted_matches)
        avg_tot_goals = raw_total_goals_sum / n
        over_25_rate = over_25_cnt / n
        btts_rate = btts_cnt / n

        if weight_sum > 0:
            h2h_rate_h = max(0.35, min(3.30, weighted_home_goals / weight_sum))
            h2h_rate_a = max(0.30, min(3.00, weighted_away_goals / weight_sum))
            dom_idx = weighted_dominance / weight_sum
            alpha = min(self.max_blend_weight, weight_sum / (weight_sum + 4.2))
        else:
            h2h_rate_h = base_lambda_home
            h2h_rate_a = base_mu_away
            dom_idx = 0.0
            alpha = 0.0

        adj_lh = max(0.25, (1.0 - alpha) * base_lambda_home + alpha * h2h_rate_h)
        adj_ma = max(0.20, (1.0 - alpha) * base_mu_away + alpha * h2h_rate_a)
        elo_delta = int(round(dom_idx * alpha * 140.0))

        summary_short = f"{home_wins}V · {draws}E · {away_wins}D ({avg_tot_goals:.1f} gol/p)"
        insight = (
            f"{n} duelo(s) previo(s): {home_wins}V-{draws}E-{away_wins}D desde la óptica de {home_short} "
            f"• Media {avg_tot_goals:.1f} goles • Ponderación Historial {alpha * 100:.1f}%"
        )

        return {
            "has_history": True,
            "matches_count": n,
            "home_team_wins": home_wins,
            "draws": draws,
            "away_team_wins": away_wins,
            "avg_total_goals": round(avg_tot_goals, 2),
            "over_2_5_rate": round(over_25_rate, 3),
            "btts_rate": round(btts_rate, 3),
            "dominance_index": round(dom_idx, 3),
            "blend_weight": round(alpha, 4),
            "blend_weight_pct": f"{alpha * 100:.1f}%",
            "adjusted_lambda_home": round(adj_lh, 4),
            "adjusted_mu_away": round(adj_ma, 4),
            "xg_impact": {
                "home_delta": round(adj_lh - base_lambda_home, 2),
                "away_delta": round(adj_ma - base_mu_away, 2),
            },
            "elo_h2h_delta": elo_delta,
            "summary_short": summary_short,
            "insight": insight,
            "recent_matches": formatted_recent,
        }
