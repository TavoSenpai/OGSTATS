"""Dynamic Football Elo engine with competition-specific home advantage and goal margin."""

import math
from typing import Dict, Tuple


class FootballEloEngine:
    def __init__(self, base_rating: float = 1650.0, k_factor: float = 20.0, home_advantage: float = 64.0):
        self.base_rating = base_rating
        self.k_factor = k_factor
        self.home_advantage = home_advantage
        self.ratings: Dict[str, float] = {}

    def get_rating(self, team: str, fallback: float | None = None) -> float:
        if team not in self.ratings:
            self.ratings[team] = fallback if fallback is not None else self.base_rating
        return self.ratings[team]

    def set_rating(self, team: str, rating: float) -> None:
        self.ratings[team] = float(rating)

    def expected_outcome(
        self,
        home_team: str,
        away_team: str,
        home_advantage_override: float | None = None,
    ) -> Tuple[float, float]:
        adv = self.home_advantage if home_advantage_override is None else home_advantage_override
        home_rating = self.get_rating(home_team) + adv
        away_rating = self.get_rating(away_team)
        diff = away_rating - home_rating
        exp_home = 1.0 / (1.0 + math.pow(10.0, diff / 400.0))
        return exp_home, 1.0 - exp_home

    def update_match(self, home_team: str, away_team: str, home_goals: int, away_goals: int) -> Tuple[float, float]:
        home_r = self.get_rating(home_team)
        away_r = self.get_rating(away_team)
        exp_home, exp_away = self.expected_outcome(home_team, away_team)

        if home_goals > away_goals:
            actual_home, actual_away = 1.0, 0.0
        elif home_goals == away_goals:
            actual_home, actual_away = 0.5, 0.5
        else:
            actual_home, actual_away = 0.0, 1.0

        goal_diff = abs(home_goals - away_goals)
        if goal_diff <= 1:
            margin_mult = 1.0
        elif goal_diff == 2:
            margin_mult = 1.5
        else:
            margin_mult = (11.0 + goal_diff) / 8.0

        self.ratings[home_team] = home_r + self.k_factor * margin_mult * (actual_home - exp_home)
        self.ratings[away_team] = away_r + self.k_factor * margin_mult * (actual_away - exp_away)
        return self.ratings[home_team], self.ratings[away_team]
