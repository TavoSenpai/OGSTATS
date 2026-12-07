"""Health and metadata router."""

from fastapi import APIRouter

from ogstats.core.config import LEAGUE_CATALOG, settings
from ogstats.presentation.api.dependencies import sports_gateway
from ogstats.presentation.api.limiter import limiter

router = APIRouter(prefix="/api", tags=["Sistema"])


@router.get("/health")
@limiter.exempt
async def health_check():
    return {
        "status": "online",
        "app": settings.APP_NAME,
        "version": settings.VERSION,
        "architecture": "Clean Layered Quantitative Architecture",
        "leagues_supported": len(LEAGUE_CATALOG),
        "engines": [
            "GoalsPoissonDixonColes",
            "CornersNegativeBinomial",
            "ExpectedCardsRefereeModel",
            "PlayerGoalscorersAndSOT",
            "SquadAbsenceImpactWAR",
            "MonteCarloMultiMarket",
        ],
        "api_configured": sports_gateway.is_football_data_configured(),
        "provider": "football-data.org + TheSportsDB Open API + OGSTATS Knowledge Base",
    }
