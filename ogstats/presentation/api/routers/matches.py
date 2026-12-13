"""Match predictions, deep multi-market analysis, and dynamic injury/absence override router."""

from datetime import date
from typing import Optional
from fastapi import APIRouter, HTTPException, Query, Request
from ogstats.core.config import settings
from ogstats.core.exceptions import MatchNotFoundError
from ogstats.domain.schemas import AbsenceOverrideRequest
from ogstats.presentation.api.dependencies import analysis_service
from ogstats.presentation.api.limiter import limiter

router = APIRouter(prefix="/api/matches", tags=["Partidos y Pronósticos"])


@router.get("/predictions")
async def get_matches_predictions(
    league_code: str = Query("PL", description="Código de competición (PL, EL, CL, PD, SA, BL1, FL1, ECL, DED, PPL, MX)"),
    include_absences: bool = Query(True, description="Ajustar modelos según bajas/sanciones/dudas de jugadores"),
    from_date: Optional[date] = Query(
        None,
        description="Fecha mínima YYYY-MM-DD (por defecto la fecha actual del sistema)",
    ),
    to_date: Optional[date] = Query(
        None,
        description="Fecha máxima YYYY-MM-DD (si coincide con from_date filtra exactamente ese día)",
    ),
    tz: Optional[str] = Query(None, description="Zona horaria IANA del usuario"),
    include_finished_today: bool = Query(False, description="Incluir partidos ya finalizados de hoy"),
):
    return await analysis_service.get_league_predictions(
        league_code=league_code.upper(),
        include_absences=include_absences,
        from_date=from_date,
        to_date=to_date,
        tz=tz,
        include_finished_today=include_finished_today,
    )


@router.get("/{match_id}/stats")
async def get_past_match_stats(
    match_id: str,
    league_code: Optional[str] = Query(None, description="Código de liga opcional para resolver boxscore en ESPN"),
):
    return await analysis_service.get_past_match_stats(match_id=match_id, league_code=league_code)


@router.get("/{match_id}")
async def get_single_match_analysis(
    match_id: int,
    include_absences: bool = Query(True),
):
    try:
        fixture, h_prof, a_prof = await analysis_service.find_hydrated_match_by_id(match_id)
        return analysis_service.build_full_match_report(
            fixture,
            include_absences=include_absences,
            home_profile_override=h_prof,
            away_profile_override=a_prof,
        )
    except MatchNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/{match_id}/recalculate-absences")
@limiter.limit(settings.RATE_LIMIT_HEAVY)
async def recalculate_match_absences(request: Request, match_id: int, req: AbsenceOverrideRequest):
    """Recalculates 1X2, xG, Corners, Cards, Goalscorers, and SOT live for custom player absences."""
    _ = request
    try:
        return await analysis_service.recalculate_match_with_overrides(
            match_id=match_id,
            unavailable_player_ids=req.unavailable_player_ids,
            is_high_stakes_override=req.is_high_stakes_override,
        )
    except MatchNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
