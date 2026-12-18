"""Interactive Parlay Assistant API router."""

from typing import Any, Dict, List, Literal, Optional

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

from ogstats.core.config import settings
from ogstats.presentation.api.dependencies import parlay_assistant_service
from ogstats.presentation.api.limiter import limiter

router = APIRouter(prefix="/api/parlays", tags=["Asistente de Parlays"])


class LockedLegInput(BaseModel):
    match_id: int
    selection: Optional[str] = None


class ParlayBuildRequest(BaseModel):
    query: Optional[str] = Field(default=None, max_length=240)
    sport: Optional[Literal["all", "football", "nba"]] = None
    day: Optional[Literal["today", "tomorrow"]] = None
    leagues: Optional[List[str]] = None
    legs_count: Optional[int] = Field(default=None, ge=2, le=6)
    risk_profile: Optional[Literal["Conservador", "Equilibrado", "Valor"]] = None
    include_markets: Optional[List[str]] = None
    exclude_markets: Optional[List[str]] = None
    include_teams: Optional[List[str]] = None
    exclude_teams: Optional[List[str]] = None
    min_total_odd: Optional[float] = Field(default=None, ge=1.2, le=50.0)
    max_total_odd: Optional[float] = Field(default=None, ge=1.2, le=100.0)
    min_leg_prob: Optional[float] = Field(default=None, ge=0.05, le=0.95)
    direction: Optional[Literal["over", "under", "home", "away", "btts"]] = None
    min_trend_hits: Optional[int] = Field(default=None, ge=1, le=5)
    avoid_high_absences: Optional[bool] = None
    min_conviction: Optional[Literal["Alta convicción", "Estándar"]] = None
    exclude_match_ids: Optional[List[int]] = None
    locked_legs: Optional[List[LockedLegInput]] = None
    prefer_higher_odds: Optional[bool] = None
    current_legs: Optional[List[Dict[str, Any]]] = None
    previous_filters: Optional[Dict[str, Any]] = None
    tz: Optional[str] = None


@router.post("/build")
@limiter.limit(settings.RATE_LIMIT_HEAVY)
async def build_custom_parlay(request: Request, payload: ParlayBuildRequest):
    req_dict: Dict[str, Any] = payload.model_dump(exclude_none=True)
    tz = req_dict.pop("tz", None)
    return await parlay_assistant_service.build_parlay(req_dict, tz=tz)
