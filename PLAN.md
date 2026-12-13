# PLAN — Fase F15: Blindaje y Seguridad Integral (Production Hardening)

> **Estado auditado:** Ya existen `require_admin_token` (`hmac.compare_digest` en `reports.py`), `SlowAPIMiddleware` (Redis/memoria) y filtro de `*` en `ALLOWED_ORIGINS`. F15 cierra las brechas reales detectadas para producción.

## Checklist de Ejecución
- [x] **F15A** — Blindaje de API, `ENV=production`, límites Pydantic/payload, rate limits y ocultamiento de errores
- [x] **F15B** — Auditoría SQL parametrizada, middleware de cabeceras HTTP/CSP e higiene de secretos/dependencias
- [x] **F15C** — Endurecimiento de `EntityLogo.tsx` (solo `https://`), auditoría `VITE_*`/XSS y tests de seguridad

---

## F15A — Blindaje de API, Autenticación y Anti-DoS (`ogstats/`)
1. **Entorno y CORS estricto (`ogstats/core/config.py` + `ogstats/presentation/api/app.py`):**
   - Añadir `ENV: str = os.getenv("ENV", "development").lower()`, propiedad `is_production` (`ENV == "production"`), `RATE_LIMIT_HEAVY: str = os.getenv("RATE_LIMIT_HEAVY", "20/minute")` y `MAX_REQUEST_BODY_BYTES: int = int(os.getenv("MAX_REQUEST_BODY_BYTES", "65536"))`.
   - En `create_app()`: cuando `settings.is_production`, pasar `docs_url=None, redoc_url=None, openapi_url=None` y no usar orígenes `localhost` por defecto si `ALLOWED_ORIGINS` está vacío.
   - En `overview.py` (`GET /api/overview/mobile-info`): en `is_production`, no exponer IP LAN interna (`is_lan_available: False`, `lan_ip: ""`).
2. **Auth administrativa dual (`ogstats/presentation/api/routers/reports.py`):**
   - Extender `require_admin_token` para aceptar `X-Admin-Token` o `Authorization: Bearer <token>`, siempre validado con `hmac.compare_digest` y fallando cerrado (`503` si `ADMIN_TOKEN` no está definido, `401` si falta o no coincide).
3. **Rate limiting en rutas pesadas (`matches.py`, `simulator.py`):**
   - Añadir `@limiter.limit(settings.RATE_LIMIT_HEAVY)` en `POST /api/predict` y `POST /api/matches/{match_id}/recalculate-absences` (manteniendo `RATE_LIMIT_SIMULATE` en `POST /api/simulate`).
4. **Límites Pydantic, tamaño de payload y errores sanitizados (`schemas.py`, `app.py`):**
   - En `ogstats/domain/schemas.py`: añadir `min_length=1, max_length=80` a `home_team`/`away_team`, `max_length=16` a `league_code`, `gt=0.05, le=8.0` a `lambda_home`/`mu_away` opcionales en `PredictCustomRequest`, y `max_length=40` a `unavailable_player_ids`.
   - En `app.py`: middleware `MaxBodySizeMiddleware` (`Content-Length` / body `> MAX_REQUEST_BODY_BYTES` → `413 Payload Too Large`) y `@application.exception_handler(Exception)` global que registre el traceback solo en logs del servidor y devuelva `{"detail": "Internal server error"}` (500), sin filtrar stack traces, rutas ni errores SQL.
- **Archivos F15A:** `ogstats/core/config.py`, `ogstats/domain/schemas.py`, `ogstats/presentation/api/app.py`, `ogstats/presentation/api/routers/reports.py`, `ogstats/presentation/api/routers/simulator.py`, `ogstats/presentation/api/routers/matches.py`, `ogstats/presentation/api/routers/overview.py`.

---

## F15B — Base de Datos, Cabeceras HTTP y Secretos (`ogstats/` + config)
1. **Auditoría cero SQL Injection:**
   - Revisar `picks_ledger.py` y `fixtures_cache.py`: confirmar 100% de parámetros vinculados (`?`/`%s`) y que las únicas plantillas `f""` correspondan a constantes internas (`INSERT_COLUMNS` / migración `_ensure_clv_columns` con whitelist estática).
2. **Middleware de cabeceras HTTP (`ogstats/presentation/api/app.py`):**
   - Agregar `SecurityHeadersMiddleware` inyectando en todas las respuestas:
     - `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy: camera=(), microphone=(), geolocation=()`.
     - `Strict-Transport-Security: max-age=31536000; includeSubDomains` cuando `settings.is_production` o `x-forwarded-proto == "https"`.
     - `Content-Security-Policy`: `default-src 'self'; img-src 'self' data: https://a.espncdn.com https://crests.football-data.org; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src 'self' https://fonts.gstatic.com; script-src 'self'; connect-src 'self'; frame-ancestors 'none'` (exceptuando `/docs`/`/redoc` en desarrollo).
3. **Secretos y configuración:**
   - Endurecer `.gitignore` añadiendo `.env.*`, `!.env.example`, `*.pem`, `*.key`.
   - Actualizar `.env.example` con las nuevas variables (sin secretos reales).
- **Archivos F15B:** `ogstats/presentation/api/app.py`, `ogstats/infrastructure/repositories/picks_ledger.py` (auditoría), `ogstats/infrastructure/repositories/fixtures_cache.py` (auditoría), `.gitignore`, `.env.example`, `tests/test_security_f4d.py` (ampliar con tests de Bearer auth, CSP/HSTS, `/docs` desactivado en prod, `413` payload y error 500 sanitizado).

---

## F15C — Endurecimiento del Frontend (`frontend/src/`)
1. **Validación estricta de URLs (`frontend/src/components/ui/EntityLogo.tsx`):**
   - Añadir helper `isSafeHttpsUrl(raw?: string | null): boolean` usando `new URL(raw)` que acepte **únicamente** `url.protocol === "https:"`; rechazar `http://`, `javascript:`, `data:` y activar el fallback circular automático.
2. **Auditoría XSS y secretos:**
   - Confirmado en auditoría: cero `dangerouslySetInnerHTML`/`innerHTML` y único `VITE_*` permitido es `VITE_API_BASE_URL` (ningún token admin en el bundle). Verificar `rel="noopener noreferrer"` si existieran enlaces externos `target="_blank"`.
- **Archivos F15C:** `frontend/src/components/ui/EntityLogo.tsx`.

---

## Variables de entorno nuevas
- `ENV=development` (`production` en despliegue: desactiva `/docs`/`/redoc`/`/openapi.json`, activa HSTS y oculta IP LAN)
- `RATE_LIMIT_HEAVY=20/minute`
- `MAX_REQUEST_BODY_BYTES=65536`

## Verificación
```bash
pytest
cd frontend && npx tsc --noEmit && npm run build
# Auditoría de dependencias (opcional en CI/pre-deploy):
# pip-audit && cd frontend && npm audit --omit=dev
```
