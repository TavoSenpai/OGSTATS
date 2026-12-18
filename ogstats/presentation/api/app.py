"""Application factory for OGSTATS FastAPI server and Web Dashboard."""

from contextlib import asynccontextmanager
import logging
from pathlib import Path
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware

from ogstats.core.config import settings
from ogstats.presentation.api.limiter import limiter
from ogstats.presentation.api.routers import auth, health, leagues, matches, nba, overview, parlays, players, reports, simulator

logger = logging.getLogger("ogstats.api")

WEB_STATIC_DIR = Path(__file__).resolve().parent.parent / "web" / "static"
WEB_DIST_DIR = Path(__file__).resolve().parent.parent / "web" / "dist"

CSP_POLICY = (
    "default-src 'self'; "
    "img-src 'self' data: https://a.espncdn.com https://crests.football-data.org https://lh3.googleusercontent.com; "
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com https://accounts.google.com; "
    "font-src 'self' https://fonts.gstatic.com; "
    "script-src 'self' https://accounts.google.com/gsi/client; "
    "frame-src https://accounts.google.com; "
    "connect-src 'self' https://accounts.google.com; "
    "frame-ancestors 'none'"
)


class _PayloadTooLargeError(Exception):
    pass


class MaxBodySizeMiddleware:
    """Reject HTTP requests whose Content-Length or streamed body exceeds MAX_REQUEST_BODY_BYTES."""

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        max_bytes = int(settings.MAX_REQUEST_BODY_BYTES)
        for header_name, header_val in scope.get("headers", []):
            if header_name.lower() == b"content-length":
                try:
                    if int(header_val.decode("latin-1").strip()) > max_bytes:
                        resp = JSONResponse(status_code=413, content={"detail": "Payload Too Large"})
                        await resp(scope, receive, send)
                        return
                except ValueError:
                    resp = JSONResponse(status_code=400, content={"detail": "Invalid Content-Length"})
                    await resp(scope, receive, send)
                    return

        seen_bytes = 0
        response_started = False

        async def wrapped_receive():
            nonlocal seen_bytes
            message = await receive()
            if message["type"] == "http.request":
                body_chunk = message.get("body", b"") or b""
                seen_bytes += len(body_chunk)
                if seen_bytes > max_bytes:
                    raise _PayloadTooLargeError()
            return message

        async def wrapped_send(message):
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
            await send(message)

        try:
            await self.app(scope, wrapped_receive, wrapped_send)
        except _PayloadTooLargeError:
            if not response_started:
                resp = JSONResponse(status_code=413, content={"detail": "Payload Too Large"})
                await resp(scope, receive, send)
            else:
                raise


class SecurityHeadersMiddleware:
    """Inject standard HTTP security headers (CSP, HSTS, XFO, nosniff, Referrer & Permissions-Policy)."""

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "") or ""
        is_prod = settings.is_production
        is_https = scope.get("scheme") == "https"
        if not is_https:
            for header_name, header_val in scope.get("headers", []):
                if header_name.lower() == b"x-forwarded-proto":
                    if header_val.decode("latin-1").split(",")[0].strip().lower() == "https":
                        is_https = True
                    break

        is_dev_docs = not is_prod and (
            path in ("/docs", "/redoc", "/openapi.json")
            or path.startswith("/docs/")
            or path.startswith("/redoc/")
        )

        async def send_with_security_headers(message):
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                existing = {k.lower() for k, _ in headers}

                def _add(name: bytes, val: bytes) -> None:
                    if name not in existing:
                        headers.append((name, val))
                        existing.add(name)

                _add(b"x-content-type-options", b"nosniff")
                _add(b"x-frame-options", b"DENY")
                _add(b"referrer-policy", b"strict-origin-when-cross-origin")
                _add(b"permissions-policy", b"camera=(), microphone=(), geolocation=()")
                if is_prod or is_https:
                    _add(b"strict-transport-security", b"max-age=31536000; includeSubDomains")
                if not is_dev_docs:
                    _add(b"content-security-policy", CSP_POLICY.encode("latin-1"))

                message = {**message, "headers": headers}
            await send(message)

        await self.app(scope, receive, send_with_security_headers)


class CSRFOriginMiddleware:
    """Block cross-site mutating requests carrying a session cookie when Origin does not match ALLOWED_ORIGINS."""

    _MUTATING_METHODS = {"POST", "PATCH", "PUT", "DELETE"}

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        method = str(scope.get("method") or "").upper()
        if method in self._MUTATING_METHODS:
            headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}
            cookie_hdr = headers.get("cookie", "")
            origin = headers.get("origin", "").strip()
            if "ogstats_session=" in cookie_hdr and origin:
                allowed = {o.rstrip("/").lower() for o in settings.allowed_origins_list if o}
                if allowed and "*" not in allowed and origin.rstrip("/").lower() not in allowed:
                    resp = JSONResponse(status_code=403, content={"detail": "CSRF origin rejected"})
                    await resp(scope, receive, send)
                    return

        await self.app(scope, receive, send)


@asynccontextmanager
async def _app_lifespan(_app: FastAPI):
    try:
        yield
    finally:
        try:
            from ogstats.presentation.api.dependencies import picks_ledger

            if hasattr(picks_ledger, "close"):
                picks_ledger.close()
        except Exception:
            pass


def create_app() -> FastAPI:
    is_prod = settings.is_production
    application = FastAPI(
        title=settings.APP_NAME,
        version=settings.VERSION,
        description=(
            "Plataforma cuantitativa de análisis y predicción de fútbol europeo: "
            "1X2 Dixon-Coles, Córners Binomial Negativa, Tarjetas Esperadas (xCards), "
            "Goleadores, Tiros a Puerta por Jugador (xSOT), Impacto de Bajas (WAR) y Monte Carlo."
        ),
        docs_url=None if is_prod else "/docs",
        redoc_url=None if is_prod else "/redoc",
        openapi_url=None if is_prod else "/openapi.json",
        lifespan=_app_lifespan,
    )

    application.state.limiter = limiter
    application.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

    @application.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled exception on %s %s", request.method, request.url.path, exc_info=exc)
        return JSONResponse(status_code=500, content={"detail": "Internal server error"})

    application.add_middleware(SlowAPIMiddleware)
    application.add_middleware(CSRFOriginMiddleware)
    application.add_middleware(MaxBodySizeMiddleware)

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "Authorization", "X-Admin-Token"],
    )
    application.add_middleware(SecurityHeadersMiddleware)

    # 1. Include modular domain routers first (/api/*)
    application.include_router(health.router)
    application.include_router(auth.router)
    application.include_router(overview.router)
    application.include_router(overview.picks_ai_router)
    application.include_router(parlays.router)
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
            if (
                full_path == "api"
                or full_path.startswith("api/")
                or (
                    is_prod
                    and (
                        full_path in ("docs", "redoc", "openapi.json")
                        or full_path.startswith("docs/")
                        or full_path.startswith("redoc/")
                    )
                )
            ):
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
