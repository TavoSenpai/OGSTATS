"""Expected Cards (xCards) & Referee Discipline Engine."""

import math
from typing import Dict, Any, List
from ogstats.domain.entities import RefereeProfile, TeamTacticalProfile
from ogstats.core.config import LeagueMetadata


class CardsAnalyticsEngine:
    @staticmethod
    def _poisson_pmf(k: int, lmbda: float) -> float:
        if lmbda <= 0:
            return 1.0 if k == 0 else 0.0
        return (math.exp(-lmbda) * (lmbda ** k)) / math.factorial(k)

    def _prob_over(self, threshold: float, lmbda: float) -> float:
        cutoff = math.floor(threshold)
        cdf = sum(self._poisson_pmf(k, lmbda) for k in range(cutoff + 1))
        return max(0.0, min(1.0, 1.0 - cdf))

    @staticmethod
    def _fair_odd(prob: float) -> float | None:
        return round(1.0 / prob, 2) if prob > 0.005 else None

    def analyze_cards(
        self,
        home_profile: TeamTacticalProfile,
        away_profile: TeamTacticalProfile,
        referee: RefereeProfile,
        league_meta: LeagueMetadata,
        win_prob_gap: float = 0.20,
        is_derby_or_high_stakes: bool = False,
    ) -> Dict[str, Any]:
        # Referee rigor index relative to league baseline
        ref_factor = referee.avg_yellow_cards / max(2.5, league_meta.avg_yellow_cards)
        ref_factor = max(0.72, min(1.40, ref_factor))

        # Competitive tension: close matches (<18% win prob gap) and derbies/knockouts elevate cards
        closeness_boost = 1.08 if abs(win_prob_gap) < 0.18 else 1.00
        stakes_boost = 1.15 if is_derby_or_high_stakes else 1.00
        tension_mult = closeness_boost * stakes_boost

        # Home teams historically receive ~8% fewer bookings than away teams due to crowd/possession dynamics
        base_home_cards = 0.5 * (home_profile.cards_for_avg + away_profile.cards_drawn_avg) * 0.95
        base_away_cards = 0.5 * (away_profile.cards_for_avg + home_profile.cards_drawn_avg) * 1.06

        exp_yellow_home = max(0.6, base_home_cards * ref_factor * tension_mult)
        exp_yellow_away = max(0.7, base_away_cards * ref_factor * tension_mult)
        exp_yellow_total = exp_yellow_home + exp_yellow_away

        # Red card rate scales with referee red rate and match tension
        exp_red_total = max(0.05, referee.avg_red_cards * tension_mult)
        prob_red_card = 1.0 - math.exp(-exp_red_total)

        # Total disciplinary cards (counting red as 1 card in standard total cards, or 20/25 booking pts)
        total_cards_exp = exp_yellow_total + exp_red_total
        expected_booking_points = (exp_yellow_total * 10.0) + (exp_red_total * 25.0)

        lines: List[Dict[str, Any]] = []
        for line in (3.5, 4.5, 5.5):
            p_over = self._prob_over(line, total_cards_exp)
            p_under = 1.0 - p_over
            lines.append(
                {
                    "line": line,
                    "over_prob": round(p_over, 4),
                    "over_pct": f"{p_over * 100:.1f}%",
                    "under_prob": round(p_under, 4),
                    "under_pct": f"{p_under * 100:.1f}%",
                    "over_fair_odd": self._fair_odd(p_over),
                }
            )

        p_home_2plus = self._prob_over(1.5, exp_yellow_home + exp_red_total * 0.45)
        p_away_2plus = self._prob_over(1.5, exp_yellow_away + exp_red_total * 0.55)
        both_2plus = p_home_2plus * p_away_2plus

        return {
            "referee": {
                "name": referee.name,
                "strictness": referee.strictness_label,
                "avg_yellows": round(referee.avg_yellow_cards, 2),
                "avg_reds": round(referee.avg_red_cards, 2),
                "rigor_index": round(ref_factor, 2),
            },
            "expected_cards": {
                "home_yellows": round(exp_yellow_home, 2),
                "away_yellows": round(exp_yellow_away, 2),
                "total_yellows": round(exp_yellow_total, 2),
                "total_cards": round(total_cards_exp, 2),
                "booking_points": round(expected_booking_points, 1),
                "red_card_prob_pct": f"{prob_red_card * 100:.1f}%",
            },
            "tension_factors": {
                "is_high_stakes": is_derby_or_high_stakes,
                "tension_multiplier": round(tension_mult, 2),
            },
            "card_lines": lines,
            "team_markets": {
                "home_2plus_cards_pct": f"{p_home_2plus * 100:.1f}%",
                "away_2plus_cards_pct": f"{p_away_2plus * 100:.1f}%",
                "both_teams_2plus_pct": f"{both_2plus * 100:.1f}%",
            },
        }
