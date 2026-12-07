# PLAN OGSTATS: Motion One CDN + Píldora Deslizante Raycast + Físicas Visibles (`±56px`)

## 1. Objetivo y Alcance
- **Deporte / Módulo:** UI Frontend (`ogstats/presentation/web/static/`) — Navegación superior (`Inicio [1]`..`Clasificación [7]`), contenedor principal de vistas, barras de probabilidad 1X2/picks, cajón `Ver Picks` e historial `3/5 recientes`.
- **Objetivo:** Hacer que los cambios entre apartados, tarjetas, barras de probabilidad y paneles desplegables se sientan vivos, físicos y claramente perceptibles integrando **Motion One vía CDN** (con respaldo CSS nativo para modo offline), una **píldora activa deslizante** en la barra superior, desplazamiento direccional amplio (`±56px`, `360ms`) y animaciones físicas de apertura.
- **Restricciones:**
  - **Sin bundler ni backend:** Integrar Motion One vía `<script>` CDN en `index.html` (sin `package.json` ni cambios en FastAPI/motores).
  - **Resiliencia PWA/Offline:** Detectar `window.Motion` con degradación elegante a animaciones CSS nativas si la app corre sin conexión.
  - **100% preservación de lógica y DOM:** Mantener intactos `id`, `data-*`, Custom Dropdown de Torneo, modo `"Todos"`, atajos `1–7` / `Ctrl+K`, Spotlight Glow y `<details class="trend-history-disclosure">`.
  - **Accesibilidad:** Respetar `@media (prefers-reduced-motion: reduce)` anulando desplazamientos amplios y rebotes.

## 2. Mapa de Capas y Contratos (Llenado por Arquitecto)
- `ogstats/domain/`: Sin cambios
- `ogstats/engines/`: Sin cambios
- `ogstats/infrastructure/`: Sin cambios
- `ogstats/services/`: Sin cambios
- `ogstats/presentation/`:
  - `web/static/index.html`: Cargar **Motion One CDN** (`motion@11/dist/motion.js`), añadir `<span id="topbar-active-pill" class="topbar-active-pill" aria-hidden="true"></span>` dentro de `<nav class="topbar-nav">`, y actualizar caché `?v=4.1` → `?v=4.2`.
  - `web/static/styles.css`: Estilos de `.topbar-active-pill` (`cubic-bezier(0.34, 1.56, 0.64, 1)`, `320ms`), keyframes direccionales pronunciados (`±56px`, `scale(0.985 → 1)`, `opacity 0 → 1`, `360ms cubic-bezier(0.16, 1, 0.3, 1)`), animación de crecimiento `scaleX(0 → 1)` en barras `.prob-bar-track` y `.pick-prob-bar-fill`, y animaciones suaves para `.picks-drawer` y `.trend-history-disclosure[open] .trend-history-panel`.
  - `web/static/app.js`: Helper `moveTopbarPill(tabName, immediate)` (posición `offsetLeft`/`offsetWidth` + `resize`), animación direccional pronunciada en `switchTab()` con `window.Motion.animate` (y fallback CSS + reflow), animación física al desplegar `Ver Picks` y revelación de barras `scaleX(0 → 1)`.
  - `web/static/sw.js`: Incrementar `SHELL_CACHE` (`ogstats-shell-v36` → `ogstats-shell-v37`) y actualizar `SHELL_ASSETS` a `?v=4.2`.

```javascript
// Contratos clave en ogstats/presentation/web/static/app.js y index.html

// 1. Motion One CDN (index.html <head> o defer antes de app.js):
// <script src="https://cdn.jsdelivr.net/npm/motion@11.11.13/dist/motion.js" defer></script>
// Acceso seguro en app.js: const MotionLib = window.Motion || null;

// 2. Píldora deslizante en <nav class="topbar-nav">:
// <span id="topbar-active-pill" class="topbar-active-pill" aria-hidden="true"></span>
// moveTopbarPill(tabName, immediate = false):
//   targetBtn = document.querySelector(`.topbar-nav .nav-tab-btn[data-tab="${tabName}"]`)
//   x = targetBtn.offsetLeft, w = targetBtn.offsetWidth
//   pill.style.width = `${w}px`; pill.style.transform = `translate3d(${x}px, 0, 0)`;

// 3. Curvas físicas:
// - Píldora deslizante: cubic-bezier(0.34, 1.56, 0.64, 1) (320ms)
// - Desplazamiento direccional de vista (±56px + scale 0.985->1): cubic-bezier(0.16, 1, 0.3, 1) (360ms)
// - Barras de probabilidad (scaleX 0->1): cubic-bezier(0.16, 1, 0.3, 1) (520ms)
```

---

## 3. Fases de Implementación

### Fase 1: CSS de Píldora Deslizante, Desplazamiento Amplio (`±56px`), Barras y Desplegables
*Archivos objetivo:* `ogstats/presentation/web/static/index.html`, `ogstats/presentation/web/static/styles.css`

1. **Píldora deslizante en la navegación superior (`index.html` + `styles.css`):**
   - Insertar `<span id="topbar-active-pill" class="topbar-active-pill" aria-hidden="true"></span>` como primer hijo dentro de `<nav class="topbar-nav">` en `index.html`.
   - En `styles.css`:
     - Configurar `.topbar-nav` con `position: relative;` y `.nav-tab-btn` con `position: relative; z-index: 1;`.
     - Estilizar `.topbar-active-pill`: `position: absolute; inset-block: 0; inset-inline-start: 0; z-index: 0; border-radius: 0.5rem; pointer-events: none;` con el relleno y borde de la pestaña activa (`light-dark(rgba(229, 72, 77, 0.12), rgba(255, 255, 255, 0.09))`, borde sutil `1px solid`, `box-shadow` interior), y transición física `transform 320ms cubic-bezier(0.34, 1.56, 0.64, 1), width 320ms cubic-bezier(0.34, 1.56, 0.64, 1), opacity 180ms ease`.
     - Cuando `.topbar-nav.has-sliding-pill` esté activa, hacer transparente el fondo/borde propio de `.nav-tab-btn.is-active` para que la píldora deslizante sea el único fondo activo.

2. **Desplazamiento direccional pronunciado (`±56px`, `360ms`) (`styles.css`):**
   - Actualizar `@keyframes view-slide-right` y `@keyframes view-slide-left`:
     - Derecha: `from { opacity: 0; transform: translate3d(56px, 0, 0) scale(0.985); }` → `to { opacity: 1; transform: translate3d(0, 0, 0) scale(1); }`.
     - Izquierda: `from { opacity: 0; transform: translate3d(-56px, 0, 0) scale(0.985); }` → `to { opacity: 1; transform: translate3d(0, 0, 0) scale(1); }`.
   - Configurar `.view-enter-right` y `.view-enter-left` con `360ms cubic-bezier(0.16, 1, 0.3, 1) both`.

3. **Animación de barras de probabilidad (`scaleX(0 → 1)`) y desplegables (`styles.css`):**
   - **Barras 1X2 y barras de picks:** Aplicar `transform-origin: left center` a `.prob-bar-track` (o sus segmentos `.prob-seg-home`, `.prob-seg-draw`, `.prob-seg-away`) y `.pick-prob-bar-fill`, animándolas desde `scaleX(0)` hasta `scaleX(1)` (`520ms cubic-bezier(0.16, 1, 0.3, 1)`) cuando su tarjeta padre reciba `.is-visible` (o en `@keyframes prob-grow-x` para el inspector).
   - **Cajón `Ver Picks (3)` (`.picks-drawer`) e historial `3/5 recientes` (`.trend-history-disclosure`):**
     - Definir `@keyframes drawer-slide-open` (`opacity: 0 → 1`, `transform: translateY(-8px) scaleY(0.97) → none`, `transform-origin: top`, `280ms cubic-bezier(0.16, 1, 0.3, 1)`) para `.picks-drawer.is-opening` y `.trend-history-disclosure[open] .trend-history-panel`, manteniendo el atributo `hidden` y `<details class="trend-history-disclosure">` 100% compatibles.
   - Asegurar que `@media (prefers-reduced-motion: reduce)` desactive los desplazamientos de `56px`, el rebote de la píldora y el escalado de barras.

---

### Fase 2: Motion One CDN, Posición de Píldora, Disparo Direccional en `app.js` y Caché PWA
*Archivos objetivo:* `ogstats/presentation/web/static/index.html`, `ogstats/presentation/web/static/app.js`, `ogstats/presentation/web/static/sw.js`

1. **Integración de Motion One vía CDN (`index.html` + `app.js`):**
   - Añadir `<script src="https://cdn.jsdelivr.net/npm/motion@11.11.13/dist/motion.js" defer></script>` en `index.html` antes de `app.js`.
   - En `app.js`, crear helper seguro `animateWithMotion(el, keyframes, options)` que utilice `window.Motion.animate` cuando esté cargado y no haya `prefers-reduced-motion`, con respaldo automático a clases CSS.

2. **Cálculo de posición de píldora y disparo direccional en `switchTab()` (`app.js`):**
   - Implementar `moveTopbarPill(tabName, { immediate = false } = {})`:
     - Mide `offsetLeft` y `offsetWidth` del botón activo dentro de `.topbar-nav` (añadiendo clase `.has-sliding-pill`).
     - Posiciona `#topbar-active-pill` sin transición en el primer pintado (`immediate: true`) y con resorte (`320ms cubic-bezier(0.34, 1.56, 0.64, 1)`) en cada cambio de pestaña (clic o atajos `1..7` / Command Palette).
     - Recalcular automáticamente al redimensionar la ventana (`window` `resize` con `requestAnimationFrame`).
   - En `switchTab(tabName)`:
     - Calcular dirección (`nextIdx > prevIdx` → `+56px`, `nextIdx < prevIdx` → `-56px`).
     - Aplicar el desplazamiento direccional pronunciado (`±56px`, `scale: [0.985, 1]`, `opacity: [0, 1]`, `360ms`, `[0.16, 1, 0.3, 1]`) sobre el contenedor de la vista activa (`#view-${tabName}` dentro de `<main>`) usando `Motion.animate` (y respaldo CSS con `void view.offsetWidth`), garantizando que se dispare en cada cambio de pestaña o atajo `1..7`.

3. **Animación física en `togglePicksDrawer()` y barras (`app.js`):**
   - Al abrir `.picks-drawer` en `togglePicksDrawer()`: remover `hidden` y animar suavemente la apertura de altura/opacidad (`height: [0, scrollHeight]`, `opacity: [0, 1]`, `y: [-8, 0]`, `280ms`, restaurando `height: 'auto'` al terminar) y escalar sus barras `.pick-prob-bar-fill` desde `scaleX(0)` → `1`.
   - Al cerrar `.picks-drawer`: animar cierre suave (`height → 0`, `opacity → 0`, `200ms`) antes de restaurar `hidden` (sin romper `state.expandedPickMatchIds` ni el texto del botón).
   - Al renderizar `#welcome-inspector-panel` y tarjetas visibles: disparar el crecimiento `scaleX(0 → 1)` en las barras de probabilidad (omitiéndolo en `isSilentRefresh`).

4. **Bump obligatorio de caché PWA (`index.html` + `sw.js`):**
   - En [index.html](file:///c:/Users/USUARIO/OneDrive/Documentos/OGSTATS/ogstats/presentation/web/static/index.html): actualizar `/static/styles.css?v=4.1` → `/static/styles.css?v=4.2` y `/static/app.js?v=4.1` → `/static/app.js?v=4.2`.
   - En [sw.js](file:///c:/Users/USUARIO/OneDrive/Documentos/OGSTATS/ogstats/presentation/web/static/sw.js): incrementar `SHELL_CACHE = 'ogstats-shell-v36'` → `'ogstats-shell-v37'` y actualizar `SHELL_ASSETS` a `?v=4.2`.

---

## 4. Criterios de Verificación (Post-Implementación)
- [ ] Al hacer clic en cualquier pestaña superior (`Inicio`..`Clasificación`) o pulsar `1`–`7`, la píldora activa (`#topbar-active-pill`) se desliza con efecto resorte (`320ms`) y se ajusta exactamente al ancho de la nueva pestaña incluso tras redimensionar la ventana.
- [ ] El contenido de cada apartado entra con un desplazamiento lateral claramente visible (`±56px`, `scale 0.985 → 1`, `360ms`) coherente con la dirección izquierda/derecha.
- [ ] Las barras de probabilidad (1X2 en tarjetas y barras en picks/inspector) crecen suavemente desde `scaleX(0)` hasta su valor real al aparecer en pantalla.
- [ ] Abrir/cerrar `Ver Picks (3)` y desplegar `3/5 recientes` (`<details class="trend-history-disclosure">`) ocurre con transición fluida sin cortes bruscos ni errores en consola.
- [ ] Si falla la carga de CDN (modo offline PWA), la app sigue funcionando con las animaciones CSS de respaldo sin romperse.
- [ ] `index.html` y `sw.js` quedan sincronizados en `?v=4.2` y `ogstats-shell-v37`.
