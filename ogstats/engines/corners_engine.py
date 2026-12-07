"""Overdispersed Negative Binomial (Gamma-Poisson) engine for Corner Kicks analytics."""

import math
from typing import Dict, Any, List


class CornersAnalyticsEngine:
    def __init__(self, dispersion_r: float = 28.0):
        """
        dispersion_r controls variance = mu + (mu^2 / r).
        For mu ~ 10.2 corners, r = 28 gives variance ~ 13.9 (empirical European football dispersion).
        """
        self.dispersion_r = dispersion_r

    @staticmethod
    def _neg_binom_pmf(k: int, mu: float, r: float) -> float:
        """Negative Binomial PMF parameterized by mean (mu) and dispersion (r)."""
        if mu <= 0:
            return 1.0 if k == 0 else 0.0
        p = r / (r + mu)
        log_coeff = math.lgamma(k + r) - math.lgamma(k + 1) - math.lgamma(r)
        log_prob = log_coeff + r * math.log(p) + k * math.log(1.0 - p)
        return math.exp(log_prob)

    def _prob_over(self, threshold: float, mu: float, r: float, max_k: int = 35) -> float:
        cutoff = math.floor(threshold)
        cdf = sum(self._neg_binom_pmf(k, mu, r) for k in range(cutoff + 1))
        return max(0.0, min(1.0, 1.0 - cdf))

    @staticmethod
    def _fair_odd(prob: float) -> float | None:
        return round(1.0 / prob, 2) if prob > 0.005 else None

    def analyze_corners(
        self,
        home_corners_exp: float,
        away_corners_exp: float,
        home_win_prob: float = 0.45,
        away_win_prob: float = 0.30,
    ) -> Dict[str, Any]:
        # Game-state adjustment: heavy favorites facing low blocks generate slightly more corners
        dominance = home_win_prob - away_win_prob
        adj_home = max(2.0, home_corners_exp * (1.0 + 0.06 * dominance))
        adj_away = max(1.5, away_corners_exp * (1.0 - 0.05 * dominance))
        total_exp = adj_home + adj_away
        first_half_exp = total_exp * 0.465

        r_team = self.dispersion_r * 0.6
        r_total = self.dispersion_r

        # Build joint grid (0..20) for 1X2 corners & Asian handicap
        max_c = 22
        home_probs = [self._neg_binom_pmf(k, adj_home, r_team) for k in range(max_c + 1)]
        away_probs = [self._neg_binom_pmf(k, adj_away, r_team) for k in range(max_c + 1)]

        home_more = 0.0
        tie_corners = 0.0
        away_more = 0.0
        home_minus_1_5 = 0.0

        for hc in range(max_c + 1):
            for ac in range(max_c + 1):
                jp = home_probs[hc] * away_probs[ac]
                if hc > ac:
                    home_more += jp
                elif hc == ac:
                    tie_corners += jp
                else:
                    away_more += jp
                if (hc - ac) > 1.5:
                    home_minus_1_5 += jp

        norm = home_more + tie_corners + away_more
        if norm > 0:
            home_more /= norm
            tie_corners /= norm
            away_more /= norm

        total_lines: List[Dict[str, Any]] = []
        for line in (8.5, 9.5, 10.5, 11.5):
            p_over = self._prob_over(line, total_exp, r_total)
            p_under = 1.0 - p_over
            total_lines.append(
                {
                    "line": line,
                    "over_prob": round(p_over, 4),
                    "over_pct": f"{p_over * 100:.1f}%",
                    "under_prob": round(p_under, 4),
                    "under_pct": f"{p_under * 100:.1f}%",
                    "over_fair_odd": self._fair_odd(p_over),
                    "under_fair_odd": self._fair_odd(p_under),
                }
            )

        p_home_o45 = self._prob_over(4.5, adj_home, r_team)
        p_home_o55 = self._prob_over(5.5, adj_home, r_team)
        p_away_o35 = self._prob_over(3.5, adj_away, r_team)
        p_away_o45 = self._prob_over(4.5, adj_away, r_team)

        return {
            "expected": {
                "home": round(adj_home, 2),
                "away": round(adj_away, 2),
                "total": round(total_exp, 2),
                "first_half": round(first_half_exp, 2),
            },
            "race_1x2": {
                "home_more_pct": f"{home_more * 100:.1f}%",
                "tie_pct": f"{tie_corners * 100:.1f}%",
                "away_more_pct": f"{away_more * 100:.1f}%",
                "home_minus_1_5_pct": f"{home_minus_1_5 * 100:.1f}%",
            },
            "total_lines": total_lines,
            "team_lines": {
                "home_over_4_5_pct": f"{p_home_o45 * 100:.1f}%",
                "home_over_5_5_pct": f"{p_home_o55 * 100:.1f}%",
                "away_over_3_5_pct": f"{p_away_o35 * 100:.1f}%",
                "away_over_4_5_pct": f"{p_away_o45 * 100:.1f}%",
            },
        }
