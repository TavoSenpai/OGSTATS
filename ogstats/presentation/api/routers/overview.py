"""Welcome Overview router: leagues directory, highest-confidence curated picks, and mobile LAN info."""

import os
from typing import Literal, Optional
from fastapi import APIRouter, Query, Request
from pydantic import BaseModel, Field
from ogstats.core.config import get_lan_ipv4, settings
from ogstats.presentation.api.dependencies import ai_pick_selector_service, overview_service
from ogstats.presentation.api.limiter import limiter

router = APIRouter(prefix="/api/overview", tags=["Bienvenida y Destacados"])
picks_ai_router = APIRouter(prefix="/api/picks", tags=["Selector IA"])


class AIPickSelectRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=240)
    sport: Optional[Literal["all", "football", "nba"]] = "all"
    max_picks: Optional[int] = Field(default=4, ge=1, le=6)
    tz: Optional[str] = None


@router.get("/welcome")
async def get_welcome_overview(
    refresh: bool = Query(False, description="Forzar actualización"),
    tz: Optional[str] = Query(None, description="Zona horaria IANA del usuario (ej. America/Mexico_City)"),
):
    return await overview_service.get_welcome_overview(force_refresh=refresh, tz=tz)


@router.get("/mobile-info")
async def get_mobile_connection_info():
    port = int(os.getenv("OGSTATS_PORT", "8000"))
    if settings.is_production:
        return {
            "lan_ip": "",
            "port": port,
            "lan_url": "",
            "is_lan_available": False,
        }
    ip = get_lan_ipv4()
    return {
        "lan_ip": ip,
        "port": port,
        "lan_url": f"http://{ip}:{port}",
        "is_lan_available": ip != "127.0.0.1",
    }


@picks_ai_router.post("/ai-select")
@limiter.limit(settings.RATE_LIMIT_HEAVY)
async def ai_select_picks(request: Request, payload: AIPickSelectRequest):
    return await ai_pick_selector_service.select_picks(
        query=payload.query,
        sport=payload.sport or "all",
        max_picks=payload.max_picks or 4,
        tz=payload.tz,
    )
