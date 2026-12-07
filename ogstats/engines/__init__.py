"""Quantitative engines package for OGSTATS."""

from .elo_engine import FootballEloEngine
from .goals_engine import GoalsPoissonEngine
from .corners_engine import CornersAnalyticsEngine
from .cards_engine import CardsAnalyticsEngine
from .absence_impact_engine import AbsenceImpactEngine
from .player_props_engine import PlayerPropsEngine
from .monte_carlo_engine import MonteCarloEngine
from .h2h_engine import HeadToHeadEngine
from .picks_engine import PicksRecommendationEngine
from .live_progression_engine import LiveProgressionEngine
from .parlay_engine import ParlayRecommendationEngine

__all__ = [
    "FootballEloEngine",
    "GoalsPoissonEngine",
    "CornersAnalyticsEngine",
    "CardsAnalyticsEngine",
    "AbsenceImpactEngine",
    "PlayerPropsEngine",
    "MonteCarloEngine",
    "HeadToHeadEngine",
    "PicksRecommendationEngine",
    "LiveProgressionEngine",
    "ParlayRecommendationEngine",
]
