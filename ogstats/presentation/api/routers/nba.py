"""NBA games and predictions router."""

from datetime import date
from typing import Optional

from fastapi import APIRouter, Query

from ogstats.presentation.api.dependencies import nba_service

router = APIRouter(prefix="/api/nba", tags=["NBA"])


@router.get("/games")
async def get_nba_games(
    from_date: Optional[date] = Query(None, description="Fecha mínima YYYY-MM-DD"),
    to_date: Optional[date] = Query(None, description="Fecha máxima YYYY-MM-DD"),
    tz: Optional[str] = Query(None, description="Zona horaria IANA del usuario"),
    include_finished_today: bool = Query(False, description="Incluir partidos ya finalizados de hoy"),
):
    return await nba_service.get_games(
        from_date=from_date,
        to_date=to_date,
        tz=tz,
        include_finished_today=include_finished_today,
    )
