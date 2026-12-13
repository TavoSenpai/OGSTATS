"""Welcome Overview router: leagues directory, highest-confidence curated picks, and mobile LAN info."""

import os
from typing import Optional
from fastapi import APIRouter, Query
from ogstats.core.config import get_lan_ipv4, settings
from ogstats.presentation.api.dependencies import overview_service

router = APIRouter(prefix="/api/overview", tags=["Bienvenida y Destacados"])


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
