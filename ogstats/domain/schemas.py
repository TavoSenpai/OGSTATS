"""API request and DTO schemas for OGSTATS."""

from typing import List, Optional
from pydantic import BaseModel, Field


class PredictCustomRequest(BaseModel):
    home_team: str = Field(..., min_length=1, max_length=80)
    away_team: str = Field(..., min_length=1, max_length=80)
    league_code: str = Field("PL", min_length=1, max_length=16, description="Competition code for league priors")
    lambda_home: Optional[float] = Field(None, gt=0.05, le=8.0, description="Optional manual override for home xG")
    mu_away: Optional[float] = Field(None, gt=0.05, le=8.0, description="Optional manual override for away xG")
    unavailable_player_ids: Optional[List[str]] = Field(
        None,
        max_length=40,
        description="If provided, overrides the list of absent player IDs across both teams",
    )
    include_absences: bool = Field(
        True,
        description="Whether to adjust predictions for injured/suspended/doubtful players",
    )


class SimulateCustomRequest(BaseModel):
    home_team: str = Field(..., min_length=1, max_length=80)
    away_team: str = Field(..., min_length=1, max_length=80)
    lambda_home: float = Field(..., gt=0.05, le=8.0)
    mu_away: float = Field(..., gt=0.05, le=8.0)
    corners_home: float = Field(5.6, gt=0.5, le=16.0)
    corners_away: float = Field(4.5, gt=0.5, le=16.0)
    cards_home: float = Field(2.0, gt=0.1, le=8.0)
    cards_away: float = Field(2.2, gt=0.1, le=8.0)
    simulations: int = Field(10000, ge=100, le=100000)


class AbsenceOverrideRequest(BaseModel):
    unavailable_player_ids: List[str] = Field(
        default_factory=list,
        max_length=40,
        description="List of player IDs marked out/absent for live What-If recalculation",
    )
    is_high_stakes_override: Optional[bool] = None
