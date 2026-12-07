"""Multi-market Monte Carlo Football Simulator (Goals, Corners, and Cards)."""

import math
import random
from typing import Dict, Any, List


class MonteCarloEngine:
    def __init__(self, simulations: int = 10000, seed: int = 42):
        self.simulations = simulations
        self.seed = seed

    @staticmethod
    def _sample_poisson(lmbda: float, rng: random.Random) -> int:
        if lmbda <= 0:
            return 0
        limit = math.exp(-lmbda)
        k = 0
        p = 1.0
        while p > limit:
            k += 1
            p *= rng.random()
        return k - 1

    def _sample_neg_binom(self, mu: float, r: float, rng: random.Random) -> int:
        """Gamma-Poisson mixture sampling for overdispersed corners."""
        if mu <= 0:
            return 0
        scale = mu / r
        lam = rng.gammavariate(r, scale)
        return self._sample_poisson(lam, rng)

    def simulate(
        self,
        home_team: str,
        away_team: str,
        lambda_home: float,
        mu_away: float,
        corners_home: float = 5.6,
        corners_away: float = 4.5,
        cards_home: float = 2.0,
        cards_away: float = 2.2,
        n_sims: int = 10000,
    ) -> Dict[str, Any]:
        rng = random.Random(self.seed)

        home_wins = 0
        draws = 0
        away_wins = 0
        total_home_goals = 0
        total_away_goals = 0
        total_corners_sum = 0
        total_cards_sum = 0
        corners_over_9_5 = 0
        cards_over_4_5 = 0
        btts_hits = 0
        over_2_5_hits = 0

        goal_diffs: List[int] = []

        for _ in range(n_sims):
            hg = self._sample_poisson(lambda_home, rng)
            ag = self._sample_poisson(mu_away, rng)

            # Game state correlation: trailing team pushes and generates extra corners & late cards
            diff = hg - ag
            c_h_adj = corners_home * (1.10 if diff < 0 else 0.96 if diff > 1 else 1.0)
            c_a_adj = corners_away * (1.10 if diff > 0 else 0.96 if diff < -1 else 1.0)

            hc = self._sample_neg_binom(c_h_adj, 16.0, rng)
            ac = self._sample_neg_binom(c_a_adj, 16.0, rng)

            tight_factor = 1.08 if abs(diff) <= 1 else 0.94
            h_cards = self._sample_poisson(cards_home * tight_factor, rng)
            a_cards = self._sample_poisson(cards_away * tight_factor, rng)

            total_home_goals += hg
            total_away_goals += ag
            tot_c = hc + ac
            tot_cards = h_cards + a_cards
            total_corners_sum += tot_c
            total_cards_sum += tot_cards

            if tot_c > 9:
                corners_over_9_5 += 1
            if tot_cards > 4:
                cards_over_4_5 += 1
            if hg > 0 and ag > 0:
                btts_hits += 1
            if (hg + ag) > 2:
                over_2_5_hits += 1

            goal_diffs.append(diff)
            if diff > 0:
                home_wins += 1
            elif diff == 0:
                draws += 1
            else:
                away_wins += 1

        p_home = home_wins / n_sims
        p_draw = draws / n_sims
        p_away = away_wins / n_sims

        xpts_home = 3.0 * p_home + p_draw
        xpts_away = 3.0 * p_away + p_draw

        home_cover_minus_1 = sum(1 for d in goal_diffs if d > 1) / n_sims
        home_cover_plus_1 = sum(1 for d in goal_diffs if d >= 0) / n_sims

        return {
            "match": f"{home_team} vs {away_team}",
            "simulations_run": n_sims,
            "empirical_probabilities": {
                "home_win": round(p_home, 4),
                "home_win_pct": f"{p_home * 100:.1f}%",
                "draw": round(p_draw, 4),
                "draw_pct": f"{p_draw * 100:.1f}%",
                "away_win": round(p_away, 4),
                "away_win_pct": f"{p_away * 100:.1f}%",
            },
            "expected_points_xPTS": {
                "home": round(xpts_home, 2),
                "away": round(xpts_away, 2),
            },
            "average_goals_simulated": {
                "home": round(total_home_goals / n_sims, 2),
                "away": round(total_away_goals / n_sims, 2),
            },
            "simulated_secondary_markets": {
                "avg_total_corners": round(total_corners_sum / n_sims, 2),
                "corners_over_9_5_pct": f"{(corners_over_9_5 / n_sims) * 100:.1f}%",
                "avg_total_cards": round(total_cards_sum / n_sims, 2),
                "cards_over_4_5_pct": f"{(cards_over_4_5 / n_sims) * 100:.1f}%",
                "over_2_5_goals_pct": f"{(over_2_5_hits / n_sims) * 100:.1f}%",
                "btts_yes_pct": f"{(btts_hits / n_sims) * 100:.1f}%",
            },
            "handicap_spread_coverage": {
                "home_minus_1_5": round(home_cover_minus_1, 4),
                "home_plus_0_5": round(home_cover_plus_1, 4),
            },
        }
