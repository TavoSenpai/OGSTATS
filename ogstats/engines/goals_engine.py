"""Bivariate Poisson & Dixon-Coles match goals engine."""

import math
from typing import Dict, List, Any


class GoalsPoissonEngine:
    def __init__(self, rho: float = -0.055):
        self.rho = rho

    @staticmethod
    def poisson_pmf(k: int, lmbda: float) -> float:
        if lmbda <= 0:
            return 1.0 if k == 0 else 0.0
        return (math.exp(-lmbda) * (lmbda ** k)) / math.factorial(k)

    def _dixon_coles_tau(
        self, x: int, y: int, lambda_h: float, mu_a: float, rho: float | None = None
    ) -> float:
        r = self.rho if rho is None else rho
        if x == 0 and y == 0:
            return max(0.0, 1.0 - (lambda_h * mu_a * r))
        if x == 0 and y == 1:
            return max(0.0, 1.0 + (lambda_h * r))
        if x == 1 and y == 0:
            return max(0.0, 1.0 + (mu_a * r))
        if x == 1 and y == 1:
            return max(0.0, 1.0 - r)
        return 1.0

    def _build_dixon_coles_matrix(
        self,
        lambda_h: float,
        mu_a: float,
        max_goals: int,
        rho: float | None = None,
    ) -> List[List[float]]:
        raw_matrix: List[List[float]] = []
        total_mass = 0.0
        for h in range(max_goals + 1):
            row = []
            p_h = self.poisson_pmf(h, lambda_h)
            for a in range(max_goals + 1):
                p_a = self.poisson_pmf(a, mu_a)
                tau = self._dixon_coles_tau(h, a, lambda_h, mu_a, rho=rho)
                val = max(0.0, p_h * p_a * tau)
                row.append(val)
                total_mass += val
            raw_matrix.append(row)

        norm = total_mass if total_mass > 0 else 1.0
        return [[v / norm for v in row] for row in raw_matrix]

    @staticmethod
    def _fair_odd(prob: float) -> float | None:
        return round(1.0 / prob, 2) if prob > 0.002 else None

    def predict_match(
        self,
        home_team: str,
        away_team: str,
        lambda_home: float,
        mu_away: float,
        max_goals: int = 8,
        first_half_share: float = 0.44,
    ) -> Dict[str, Any]:
        lambda_home = max(0.15, float(lambda_home))
        mu_away = max(0.12, float(mu_away))

        matrix = self._build_dixon_coles_matrix(lambda_home, mu_away, max_goals=max_goals, rho=self.rho)

        home_win = 0.0
        draw = 0.0
        away_win = 0.0
        over_1_5 = 0.0
        over_2_5 = 0.0
        over_3_5 = 0.0
        btts_yes = 0.0
        entropy_sum = 0.0
        exact_scores: List[Dict[str, Any]] = []

        for h in range(max_goals + 1):
            for a in range(max_goals + 1):
                prob = matrix[h][a]
                if prob > 1e-12:
                    entropy_sum -= prob * math.log(prob)
                if h > a:
                    home_win += prob
                elif h == a:
                    draw += prob
                else:
                    away_win += prob

                tot = h + a
                if tot > 1.5:
                    over_1_5 += prob
                if tot > 2.5:
                    over_2_5 += prob
                if tot > 3.5:
                    over_3_5 += prob
                if h > 0 and a > 0:
                    btts_yes += prob

                exact_scores.append(
                    {
                        "score": f"{h}-{a}",
                        "home_goals": h,
                        "away_goals": a,
                        "probability": round(prob, 4),
                        "percentage": f"{prob * 100:.1f}%",
                    }
                )

        exact_scores.sort(key=lambda s: s["probability"], reverse=True)
        under_1_5 = max(0.0, 1.0 - over_1_5)
        under_2_5 = max(0.0, 1.0 - over_2_5)
        under_3_5 = max(0.0, 1.0 - over_3_5)
        btts_no = max(0.0, 1.0 - btts_yes)

        num_cells = (max_goals + 1) ** 2
        max_ent = math.log(num_cells) if num_cells > 1 else 1.0
        score_entropy = round(min(1.0, max(0.0, entropy_sum / max_ent)), 4)
        outcome_concentration = round(max(home_win, draw, away_win), 4)

        # First-half (1T) Dixon-Coles matrix
        share = max(0.35, min(0.55, float(first_half_share)))
        lambda_1h = max(0.08, lambda_home * share)
        mu_1h = max(0.06, mu_away * share)
        matrix_1h = self._build_dixon_coles_matrix(lambda_1h, mu_1h, max_goals=5, rho=self.rho * 0.85)

        ht_home = 0.0
        ht_draw = 0.0
        ht_away = 0.0
        ht_o05 = 0.0
        ht_o15 = 0.0
        for h in range(6):
            for a in range(6):
                p = matrix_1h[h][a]
                if h > a:
                    ht_home += p
                elif h == a:
                    ht_draw += p
                else:
                    ht_away += p
                if h + a > 0.5:
                    ht_o05 += p
                if h + a > 1.5:
                    ht_o15 += p

        ht_u05 = max(0.0, 1.0 - ht_o05)
        ht_u15 = max(0.0, 1.0 - ht_o15)
        ht_1x = min(1.0, ht_home + ht_draw)
        ht_x2 = min(1.0, ht_away + ht_draw)

        return {
            "match": f"{home_team} vs {away_team}",
            "home_team": home_team,
            "away_team": away_team,
            "expected_goals": {
                "home": round(lambda_home, 2),
                "away": round(mu_away, 2),
                "total": round(lambda_home + mu_away, 2),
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
            "first_half": {
                "goal_share": round(share, 3),
                "expected_goals": {
                    "home": round(lambda_1h, 2),
                    "away": round(mu_1h, 2),
                    "total": round(lambda_1h + mu_1h, 2),
                },
                "probabilities_1x2": {
                    "home_win": round(ht_home, 4),
                    "draw": round(ht_draw, 4),
                    "away_win": round(ht_away, 4),
                    "double_chance_1x": round(ht_1x, 4),
                    "double_chance_x2": round(ht_x2, 4),
                },
                "goals_markets": {
                    "over_0_5": round(ht_o05, 4),
                    "under_0_5": round(ht_u05, 4),
                    "over_1_5": round(ht_o15, 4),
                    "under_1_5": round(ht_u15, 4),
                },
            },
            "uncertainty": {
                "score_entropy": score_entropy,
                "outcome_concentration": outcome_concentration,
            },
            "top_exact_scores": exact_scores[:6],
            "score_matrix": [[round(val, 4) for val in row[:6]] for row in matrix[:6]],
        }
