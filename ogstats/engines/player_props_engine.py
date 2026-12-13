"""Player Goalscorers, Shots on Target (xSOT), and Player Booking Risk Engine."""

import math
from typing import Dict, Any, List, Set
from ogstats.domain.entities import TeamTacticalProfile, PlayerProfile


class PlayerPropsEngine:
    """
    Computes coherent individual player projections for:
    - Anytime Goalscorer, First Goalscorer, and 2+ Goals (Brace)
    - Expected Total Shots & Expected Shots on Target (1+ SOT, 2+ SOT, 3+ Shots)
    - Player Card probability
    Automatically transfers penalty-taking duties and shot share when teammates are absent.
    """

    POSITION_PRIORS: Dict[str, Dict[str, float]] = {
        "FWD": {"npxg": 0.42, "shots": 2.65, "sot": 1.05},
        "MID": {"npxg": 0.18, "shots": 1.55, "sot": 0.55},
        "DEF": {"npxg": 0.06, "shots": 0.65, "sot": 0.20},
        "GK": {"npxg": 0.01, "shots": 0.05, "sot": 0.02},
    }

    @classmethod
    def _shrink_rate(cls, observed: float, pos: str, metric: str, expected_minutes: float) -> float:
        """Empirical Bayes shrinkage toward positional prior to curb hot-streak selection bias."""
        prior = cls.POSITION_PRIORS.get(str(pos or "MID").upper(), cls.POSITION_PRIORS["MID"])[metric]
        w_obs = 0.65 if float(expected_minutes) >= 65.0 else 0.45
        return max(0.01, w_obs * float(observed) + (1.0 - w_obs) * prior)

    @staticmethod
    def _prob_at_least(k_min: int, lmbda: float) -> float:
        if lmbda <= 0:
            return 0.0
        cdf_below = sum((math.exp(-lmbda) * (lmbda ** k)) / math.factorial(k) for k in range(k_min))
        return max(0.0, min(0.995, 1.0 - cdf_below))

    @staticmethod
    def _fair_odd(prob: float) -> float | None:
        return round(1.0 / prob, 2) if prob > 0.01 else None

    def _project_team_players(
        self,
        team_profile: TeamTacticalProfile,
        opponent_profile: TeamTacticalProfile,
        team_expected_goals: float,
        total_match_goals: float,
        prob_no_goal: float,
        unavailable_ids: Set[str],
        ref_rigor_factor: float = 1.0,
    ) -> List[Dict[str, Any]]:
        available = [p for p in team_profile.squad if p.id not in unavailable_ids]
        if not available:
            return []

        # Identify active penalty taker (lowest penalty_order among available squad)
        pen_taker = min(available, key=lambda p: p.penalty_order)
        # Average penalty xG boost per match (~0.17 penalties/team * 0.78 conversion = ~0.13 xG)
        pen_xg_boost = 0.13 * max(0.8, min(1.35, team_expected_goals / 1.45))

        raw_player_xgs: List[float] = []
        for p in available:
            mins_ratio = p.expected_minutes / 90.0
            shrunk_npxg = self._shrink_rate(p.npxg_per_90, p.position, "npxg", p.expected_minutes)
            base_xg = shrunk_npxg * mins_ratio
            if p.id == pen_taker.id:
                base_xg += pen_xg_boost
            raw_player_xgs.append(max(0.01, base_xg))

        raw_sum = sum(raw_player_xgs)
        # Tracked key players account for ~84% of team goals (remaining ~16% comes from bench/CBs/own goals)
        target_tracked_xg = team_expected_goals * 0.84
        scale_factor = (target_tracked_xg / raw_sum) if raw_sum > 0 else 1.0
        # Cap usage redistribution so a lone striker doesn't absorb unrealistic 3x volume
        scale_factor = max(0.60, min(1.55, scale_factor))

        # Shot volume scales with matchup attacking environment & opponent shot concession
        env_shot_mult = max(0.70, min(1.45, (team_expected_goals / 1.45) * opponent_profile.shots_conceded_factor))

        projections: List[Dict[str, Any]] = []
        for idx, p in enumerate(available):
            mins_ratio = p.expected_minutes / 90.0
            lam_goal = raw_player_xgs[idx] * scale_factor
            anytime_prob = self._prob_at_least(1, lam_goal)
            brace_prob = self._prob_at_least(2, lam_goal)

            # First goalscorer probability
            goal_share_of_match = lam_goal / max(0.35, total_match_goals)
            starter_factor = 1.05 if p.expected_minutes >= 75 else 0.45
            first_scorer_prob = min(anytime_prob * 0.85, goal_share_of_match * (1.0 - prob_no_goal) * starter_factor)

            # Shots & Shots on Target (xSOT) with positional EB shrinkage & starter-minutes discount
            usage_shot_bump = 1.0 + max(0.0, (scale_factor - 1.0) * 0.55)
            starter_discount = 1.0 if p.expected_minutes >= 75.0 else max(0.45, p.expected_minutes / 78.0)
            shrunk_shots = self._shrink_rate(p.shots_per_90, p.position, "shots", p.expected_minutes)
            shrunk_sot = self._shrink_rate(p.sot_per_90, p.position, "sot", p.expected_minutes)
            exp_shots = max(0.15, shrunk_shots * mins_ratio * env_shot_mult * usage_shot_bump * starter_discount)
            exp_sot = max(0.06, shrunk_sot * mins_ratio * env_shot_mult * usage_shot_bump * starter_discount)
            if p.id == pen_taker.id:
                exp_sot += 0.12

            sot_1plus = self._prob_at_least(1, exp_sot)
            sot_2plus = self._prob_at_least(2, exp_sot)
            shots_3plus = self._prob_at_least(3, exp_shots)

            # Player booking probability
            lam_card = p.cards_per_90 * mins_ratio * ref_rigor_factor
            card_prob = self._prob_at_least(1, lam_card)

            projections.append(
                {
                    "id": p.id,
                    "name": p.name,
                    "team": team_profile.name,
                    "short_team": team_profile.short_name,
                    "position": p.position,
                    "expected_minutes": p.expected_minutes,
                    "is_active_penalty_taker": p.id == pen_taker.id,
                    "goalscoring": {
                        "xg": round(lam_goal, 2),
                        "anytime_prob": round(anytime_prob, 4),
                        "anytime_pct": f"{anytime_prob * 100:.1f}%",
                        "anytime_fair_odd": self._fair_odd(anytime_prob),
                        "first_scorer_pct": f"{first_scorer_prob * 100:.1f}%",
                        "brace_2plus_pct": f"{brace_prob * 100:.1f}%",
                    },
                    "shooting": {
                        "expected_shots": round(exp_shots, 2),
                        "expected_sot": round(exp_sot, 2),
                        "sot_1plus_prob": round(sot_1plus, 4),
                        "sot_1plus_pct": f"{sot_1plus * 100:.1f}%",
                        "sot_1plus_fair_odd": self._fair_odd(sot_1plus),
                        "sot_2plus_prob": round(sot_2plus, 4),
                        "sot_2plus_pct": f"{sot_2plus * 100:.1f}%",
                        "sot_2plus_fair_odd": self._fair_odd(sot_2plus),
                        "shots_3plus_pct": f"{shots_3plus * 100:.1f}%",
                    },
                    "discipline": {
                        "card_prob": round(card_prob, 4),
                        "card_pct": f"{card_prob * 100:.1f}%",
                    },
                }
            )

        return projections

    def analyze_match_players(
        self,
        home_profile: TeamTacticalProfile,
        away_profile: TeamTacticalProfile,
        lambda_home: float,
        mu_away: float,
        unavailable_ids: List[str],
        ref_rigor_factor: float = 1.0,
    ) -> Dict[str, Any]:
        total_goals = lambda_home + mu_away
        prob_0_0 = math.exp(-total_goals)
        unavail_set = set(unavailable_ids)

        home_players = self._project_team_players(
            home_profile, away_profile, lambda_home, total_goals, prob_0_0, unavail_set, ref_rigor_factor
        )
        away_players = self._project_team_players(
            away_profile, home_profile, mu_away, total_goals, prob_0_0, unavail_set, ref_rigor_factor
        )

        combined = home_players + away_players
        top_goalscorers = sorted(combined, key=lambda x: x["goalscoring"]["anytime_prob"], reverse=True)
        top_shooters_sot = sorted(combined, key=lambda x: x["shooting"]["expected_sot"], reverse=True)
        top_card_risks = sorted(combined, key=lambda x: x["discipline"]["card_prob"], reverse=True)

        return {
            "top_goalscorers": top_goalscorers[:8],
            "top_shots_on_target": top_shooters_sot[:8],
            "top_card_candidates": top_card_risks[:6],
            "home_players": home_players,
            "away_players": away_players,
        }
