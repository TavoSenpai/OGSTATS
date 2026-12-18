# OGSTATS — Plan Maestro de Correcciones y Mejoras (Auditoría Integral)

> Ordenado por prioridad: **Estabilidad y Datos → Modelado → Capa IA → UX/UI y Rendimiento**.
> Sin alterar contratos JSON existentes de forma disruptiva.

## Prioridad 1 — Estabilidad, Seguridad e Integridad de Datos (F27)

- [x] **F27A — Integridad contable del tracker, deduplicación y encoding**
  - **Problema:** `get_user_tracker_summary()` suma `stake_units` y `profit_units` de cada pierna de parlay como si fueran apuestas individuales (distorsionando ROI/unidades). `add_user_bet()` no deduplica picks pendientes repetidos, `add_user_parlay()` inserta piernas en transacciones separadas (no atómico) y `build_report()` devuelve `"FÃºtbol"` (mojibake).
  - **Archivos:** `ogstats/infrastructure/repositories/picks_ledger.py`, `frontend/src/components/shared/TrackerSaveControl.tsx`.
  - **Cambios:** Excluir piernas con `parlay_group_id` del conteo de singles y consolidarlas a nivel parlay; volver atómico `add_user_parlay()` dentro de un solo `with self._tx()`; deduplicar `add_user_bet()` en singles pendientes `(user_id, sport, match_id, pick_key/selection)`; corregir `"FÃºtbol"` → `"Fútbol"`; filtrar `!b.parlay_group_id` en `TrackerSaveControl` para no borrar una pierna de parlay al pulsar "Quitar".

- [x] **F27B — Liquidación automática robusta, push NBA y caché ESPN**
  - **Problema:** `_grade_nba()` califica *push* exactos (`diff == 0` / total exacto) como `lost` en lugar de `void`. `_resolve_user_bet_pick_spec()` omite líneas `0.5`/`4.5` y asume `side="home"` ante abreviaturas NBA. `settle_due()`/`settle_due_user_bets()` no cachean `/summary` en `FixturesCache`, no vencen apuestas huérfanas (`>72h`) y solo extraen CLV en ML/1X2.
  - **Archivos:** `ogstats/services/picks_settlement_service.py`, `ogstats/infrastructure/repositories/fixtures_cache.py`.
  - **Cambios:** Tratar `diff == 0` y `total == line` como `void` ("Push"); ampliar regex de líneas y matching NBA; cachear `/summary` finalizado en `FixturesCache` para reducir 403 y latencia; marcar como `void` apuestas pendientes con `match_date` > 72h sin resolución; ampliar extracción de CLV a totales/spreads.

- [x] **F27C — Seguridad, ciclo de vida FastAPI y despliegue**
  - **Problema:** `verify_google_id_token()` ejecuta I/O HTTP síncrono dentro de ruta `async` bloqueando el event loop; falta verificación CSRF (`Origin`/header) en mutaciones autenticadas por cookie `SameSite=None`; `app.py` carece de `lifespan` para cerrar `picks_ledger.close()` en SIGTERM; `Dockerfile` fija `--forwarded-allow-ips='*'` permitiendo *spoofing* de `X-Forwarded-For` contra SlowAPI.
  - **Archivos:** `ogstats/core/auth.py`, `ogstats/presentation/api/routers/auth.py`, `ogstats/presentation/api/app.py`, `Dockerfile`.
  - **Cambios:** Envolver `verify_google_id_token()` con `asyncio.to_thread()`; agregar middleware/dependencia de verificación estricta de `Origin` (lista `ALLOWED_ORIGINS`) para `POST/PATCH/DELETE` con cookie de sesión; añadir `lifespan` cerrando pool de BD; parametrizar `FORWARDED_ALLOW_IPS` por env en `Dockerfile`.

## Prioridad 2 — Modelado Estadístico y Coherencia de Picks (F28)

- [x] **F28A — Eliminar tendencias sintéticas, activar kill-switch en Inicio y quitar tope de ligas**
  - **Problema:** `overview_service.py` fabrica `trend_dots` falsos (`[1,1,0,1,1]` / `"4/5 recientes"` y `round(pr * 5.2)` en NBA), no pasa `killed_categories` a `is_shadow_pick()` (filtrando segmentos en sombra a Inicio), omite `INSUFFICIENT_SAMPLE` en `_seg_health()` y recorta a `active_today_leagues[:8]` dejando fuera ligas en fines de semana activos.
  - **Archivos:** `ogstats/services/overview_service.py`, `ogstats/engines/statistical_guards.py`.
  - **Cambios:** Usar únicamente rachas reales (o `[]`/etiqueta honesta sin dato); pasar `killed_categories` a `is_shadow_pick()` en fútbol y NBA; homologar `INSUFFICIENT_SAMPLE` (`n < 30`) con `picks_ledger.py`; levantar el tope `[:8]` respetando concurrencia acotada.

- [x] **F28B — Eliminar train/serve skew en el meta-modelo de convicción**
  - **Problema:** `conviction_model.py` entrena con 10 variables ricas (`features_json`) + `recent_hit_rate`, pero `overview_service.py` solo pasa 6 campos básicos en inferencia, rellenando las 10 features con constantes.
  - **Archivos:** `ogstats/services/overview_service.py`, `ogstats/engines/conviction_model.py`, `ogstats/services/match_analysis_service.py`.
  - **Cambios:** Propagar `features_json` y `recent_hit_rate` reales en `predict_conviction()` para fútbol y NBA, y añadir test de paridad train/serve.

## Prioridad 3 — Endurecimiento de Capa IA y Asistente de Parlays (F29)

- [x] **F29A — Caché LLM, anti prompt-injection y correcciones del selector IA**
  - **Problema:** `ai_pick_selector_service.py` y `parlay_assistant_service.py` no cachean respuestas LLM, crean un `httpx.AsyncClient` nuevo por petición e insertan `query` directo sin `systemInstruction` ni delimitadores. Además, `reason_by_key` colisiona si dos partidos comparten `pick_key` (ej. `goals_o25`) y pedir `"mañana"` sin partidos devuelve silenciosamente picks de hoy.
  - **Archivos:** `ogstats/services/ai_pick_selector_service.py`, `ogstats/services/parlay_assistant_service.py`, `ogstats/services/ai_explainer_service.py`, `ogstats/services/ai_context_service.py`.
  - **Cambios:** Cachear respuestas en `FixturesCache` (TTL 10–15 min por hash de consulta+pool); compartir cliente `httpx` reutilizable; separar `systemInstruction` del texto de usuario; indexar `reason_by_key` por `sport:match_id:pick_key` (retrocompatible); devolver estado vacío claro cuando no haya picks para `"mañana"`.

## Prioridad 4 — UX/UI, Accesibilidad y Rendimiento Frontend (F30)

- [x] **F30A — Tokens de paleta, targets táctiles móviles y estabilidad de temas**
  - **Problema:** Varios componentes nuevos hardcodean `#0E141E`/`#17202F`/`#38BDF8` rompiendo contraste en modo claro, y múltiples botones interactivos usan `h-7` (28px < 44px recomendados en móvil).
  - **Archivos:** `frontend/src/components/shared/TrackerSaveControl.tsx`, `frontend/src/components/auth/AuthModal.tsx`, `frontend/src/components/home/ParlayAssistantPanel.tsx`, `frontend/src/components/reports/UserTrackerSection.tsx`, `frontend/src/components/layout/AppShell.tsx`.
  - **Cambios:** Migrar colores hardcodeados a tokens semánticos (`bg-background`, `bg-card`, `text-primary`, `border-primary/35`) que preservan Azul Acero & Glacial en oscuro y legibilidad en claro; elevar targets táctiles a `min-h-10`/`min-h-11` en móvil.

- [x] **F30B — ErrorBoundary, optimismo en tracker y optimización de bundle**
  - **Problema:** `App.tsx` no envuelve rutas en `ErrorBoundary`; guardar/borrar en `TrackerSaveControl` espera `invalidateQueries` completo; `recharts` genera un chunk pesado (~470 kB) y `bets` en tracker se trunca a 100 filas sin paginación.
  - **Archivos:** `frontend/src/App.tsx`, `frontend/src/components/shared/TrackerSaveControl.tsx`, `frontend/vite.config.ts`, `ogstats/infrastructure/repositories/picks_ledger.py`.
  - **Cambios:** Añadir `ErrorBoundary` con botón de recarga; aplicar actualización optimista en `useMutation` del tracker; separar `manualChunks` (`recharts`, `motion`) en Vite y soportar paginación básica en historial de tracker.

## Verificación al cierre de cada fase

```powershell
# Backend
.\.venv\Scripts\python.exe -m pytest tests\test_models.py tests\test_picks_ledger_dual.py tests\test_security_f4d.py tests\test_auth_tracker.py tests\test_parlay_assistant.py tests\test_ai_layer.py -q

# Frontend
cd frontend; npx tsc --noEmit; npm run build
```
