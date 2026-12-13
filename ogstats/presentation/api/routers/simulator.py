"""Custom prediction and multi-market Monte Carlo simulation router."""

from fastapi import APIRouter, Request

from ogstats.core.config import settings
from ogstats.domain.schemas import PredictCustomRequest, SimulateCustomRequest
from ogstats.presentation.api.dependencies import analysis_service
from ogstats.presentation.api.limiter import limiter

router = APIRouter(prefix="/api", tags=["Simulación y Laboratorio"])


@router.post("/predict")
@limiter.limit(settings.RATE_LIMIT_HEAVY)
async def predict_custom_match(request: Request, req: PredictCustomRequest):
    _ = request
    full_report = analysis_service.predict_custom_matchup(
        home_team=req.home_team,
        away_team=req.away_team,
        league_code=req.league_code,
        lambda_home=req.lambda_home,
        mu_away=req.mu_away,
        include_absences=req.include_absences,
        unavailable_player_ids=req.unavailable_player_ids,
    )
    # Return backward-compatible top-level Poisson fields enriched with full multi-market report
    base_pred = dict(full_report["prediction"])
    base_pred["h2h"] = full_report["h2h"]
    base_pred["recommended_picks"] = full_report["recommended_picks"]
    base_pred["corners"] = full_report["corners"]
    base_pred["cards"] = full_report["cards"]
    base_pred["player_props"] = full_report["player_props"]
    base_pred["absences_impact"] = full_report["absences_impact"]
    return base_pred


@router.post("/simulate")
@limiter.limit(settings.RATE_LIMIT_SIMULATE)
async def simulate_custom_match(request: Request, req: SimulateCustomRequest):
    _ = request
    return analysis_service.mc_engine.simulate(
        home_team=req.home_team,
        away_team=req.away_team,
        lambda_home=req.lambda_home,
        mu_away=req.mu_away,
        corners_home=req.corners_home,
        corners_away=req.corners_away,
        cards_home=req.cards_home,
        cards_away=req.cards_away,
        n_sims=req.simulations,
    )
