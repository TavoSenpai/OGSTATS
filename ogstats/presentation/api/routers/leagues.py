"""Competitions, standings, and clubs router."""

from fastapi import APIRouter
from ogstats.presentation.api.dependencies import sports_gateway, knowledge_repo

router = APIRouter(prefix="/api", tags=["Competiciones y Clasificación"])


@router.get("/leagues")
async def get_leagues():
    return await sports_gateway.get_competitions()


@router.get("/standings/{league_code}")
async def get_standings(league_code: str):
    return await sports_gateway.get_standings(league_code.upper())


@router.get("/teams")
async def get_known_teams():
    return {"teams": knowledge_repo.list_known_teams()}
