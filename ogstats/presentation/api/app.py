"""Application factory for OGSTATS FastAPI server and Web Dashboard."""

from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware

from ogstats.core.config import settings
from ogstats.presentation.api.limiter import limiter
from ogstats.presentation.api.routers import health, leagues, matches, nba, overview, players, reports, simulator

WEB_STATIC_DIR = Path(__file__).resolve().parent.parent / "web" / "static"
WEB_DIST_DIR = Path(__file__).resolve().parent.parent / "web" / "dist"


def create_app() -> FastAPI:
    application = FastAPI(
        title=settings.APP_NAME,
        version=settings.VERSION,
        description=(
            "Plataforma cuantitativa de análisis y predicción de fútbol europeo: "
            "1X2 Dixon-Coles, Córners Binomial Negativa, Tarjetas Esperadas (xCards), "
            "Goleadores, Tiros a Puerta por Jugador (xSOT), Impacto de Bajas (WAR) y Monte Carlo."
        ),
    )

    application.state.limiter = limiter
    application.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
    application.add_middleware(SlowAPIMiddleware)

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", "Authorization", "X-Admin-Token"],
    )

    # 1. Include modular domain routers first (/api/*)
    application.include_router(health.router)
    application.include_router(overview.router)
    application.include_router(leagues.router)
    application.include_router(matches.router)
    application.include_router(players.router)
    application.include_router(simulator.router)
    application.include_router(nba.router)
    application.include_router(reports.router)

    # 2. Keep legacy /static mounted
    WEB_STATIC_DIR.mkdir(parents=True, exist_ok=True)
    application.mount("/static", StaticFiles(directory=str(WEB_STATIC_DIR)), name="static")

    # 3. Detect embedded React SPA build
    has_embedded_spa = (WEB_DIST_DIR / "index.html").is_file()

    if has_embedded_spa:
        dist_root = WEB_DIST_DIR.resolve()
        assets_dir = dist_root / "assets"
        if assets_dir.is_dir():
            application.mount("/assets", StaticFiles(directory=str(assets_dir)), name="spa-assets")

        @application.get("/", response_class=FileResponse, include_in_schema=False)
        async def serve_spa_index():
            return FileResponse(dist_root / "index.html", headers={"Cache-Control": "no-cache"})

        @application.get("/{full_path:path}", include_in_schema=False)
        async def serve_spa_fallback(full_path: str):
            if full_path == "api" or full_path.startswith("api/"):
                raise HTTPException(status_code=404, detail="Not Found")

            candidate = (dist_root / full_path).resolve()
            if candidate.is_relative_to(dist_root) and candidate.is_file():
                if full_path == "manifest.webmanifest":
                    return FileResponse(
                        candidate,
                        media_type="application/manifest+json",
                        headers={"Cache-Control": "no-cache"},
                    )
                if full_path == "sw.js":
                    return FileResponse(
                        candidate,
                        media_type="application/javascript",
                        headers={"Cache-Control": "no-cache", "Service-Worker-Allowed": "/"},
                    )
                if full_path == "registerSW.js" or (
                    full_path.startswith("workbox-") and full_path.endswith(".js")
                ):
                    return FileResponse(
                        candidate,
                        media_type="application/javascript",
                        headers={"Cache-Control": "no-cache"},
                    )
                return FileResponse(candidate)

            return FileResponse(dist_root / "index.html", headers={"Cache-Control": "no-cache"})
    else:
        @application.get("/", response_class=FileResponse, include_in_schema=False)
        async def serve_dashboard():
            return FileResponse(WEB_STATIC_DIR / "index.html", headers={"Cache-Control": "no-cache"})

        @application.get("/manifest.webmanifest", response_class=FileResponse, include_in_schema=False)
        async def serve_manifest():
            return FileResponse(
                WEB_STATIC_DIR / "manifest.webmanifest",
                media_type="application/manifest+json",
                headers={"Cache-Control": "no-cache"},
            )

        @application.get("/sw.js", response_class=FileResponse, include_in_schema=False)
        async def serve_service_worker():
            return FileResponse(
                WEB_STATIC_DIR / "sw.js",
                media_type="application/javascript",
                headers={"Cache-Control": "no-cache", "Service-Worker-Allowed": "/"},
            )

    return application


app = create_app()
