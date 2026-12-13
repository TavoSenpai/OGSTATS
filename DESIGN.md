---
name: OGSTATS
description: Laboratorio táctico y analítico de inteligencia cuantitativa para fútbol europeo y NBA.
colors:
  coral-signal-dark: "#FF6363"
  crimson-signal-light: "#C92A33"
  obsidian-canvas: "#07080A"
  slate-surface: "#111216"
  graphite-elevated: "#16181D"
  chalk-ink: "#F5F5F7"
  pewter-muted: "#8E929B"
  alabaster-canvas: "#F7F7F8"
  paper-surface: "#FFFFFF"
  stone-elevated: "#EFEFF1"
  carbon-ink: "#111113"
  ash-muted: "#63636E"
  emerald-edge-dark: "#34D399"
  emerald-edge-light: "#047857"
  sky-away-dark: "#38BDF8"
  sky-away-light: "#0369A1"
  amber-tension-dark: "#FBBF24"
  amber-tension-light: "#B45309"
  rose-risk-dark: "#FB7185"
  rose-risk-light: "#BE123C"
typography:
  headline:
    fontFamily: "'Inter Variable', -apple-system, BlinkMacSystemFont, sans-serif"
    fontSize: "1.25rem"
    fontWeight: 700
    lineHeight: 1.3
    letterSpacing: "-0.02em"
  title:
    fontFamily: "'Inter Variable', -apple-system, BlinkMacSystemFont, sans-serif"
    fontSize: "0.9375rem"
    fontWeight: 600
    lineHeight: 1.4
    letterSpacing: "-0.01em"
  body:
    fontFamily: "'Inter Variable', -apple-system, BlinkMacSystemFont, sans-serif"
    fontSize: "0.875rem"
    fontWeight: 400
    lineHeight: 1.5
  caption:
    fontFamily: "'Inter Variable', -apple-system, BlinkMacSystemFont, sans-serif"
    fontSize: "0.75rem"
    fontWeight: 500
    lineHeight: 1.4
  metric-hero:
    fontFamily: "'JetBrains Mono Variable', ui-monospace, SFMono-Regular, monospace"
    fontSize: "1.125rem"
    fontWeight: 700
    lineHeight: 1.2
    fontFeature: "'tnum' 1"
  metric-data:
    fontFamily: "'JetBrains Mono Variable', ui-monospace, SFMono-Regular, monospace"
    fontSize: "0.75rem"
    fontWeight: 600
    lineHeight: 1.35
    fontFeature: "'tnum' 1"
rounded:
  sm: "6px"
  md: "8px"
  lg: "12px"
  sheet: "16px"
  pill: "9999px"
spacing:
  xs: "4px"
  sm: "8px"
  md: "12px"
  lg: "16px"
  xl: "24px"
  2xl: "32px"
components:
  button-primary:
    backgroundColor: "{colors.coral-signal-dark}"
    textColor: "{colors.obsidian-canvas}"
    typography: "{typography.caption}"
    rounded: "{rounded.md}"
    padding: "10px 16px"
    height: "44px"
  button-secondary:
    backgroundColor: "{colors.graphite-elevated}"
    textColor: "{colors.chalk-ink}"
    typography: "{typography.caption}"
    rounded: "{rounded.md}"
    padding: "10px 14px"
    height: "44px"
  chip-filter:
    backgroundColor: "{colors.slate-surface}"
    textColor: "{colors.pewter-muted}"
    typography: "{typography.caption}"
    rounded: "{rounded.md}"
    padding: "8px 14px"
    height: "44px"
  chip-filter-selected:
    backgroundColor: "{colors.graphite-elevated}"
    textColor: "{colors.coral-signal-dark}"
    typography: "{typography.caption}"
    rounded: "{rounded.md}"
    padding: "8px 14px"
    height: "44px"
  card-analytical:
    backgroundColor: "{colors.slate-surface}"
    textColor: "{colors.chalk-ink}"
    rounded: "{rounded.lg}"
    padding: "16px"
  callout-pick:
    backgroundColor: "{colors.graphite-elevated}"
    textColor: "{colors.chalk-ink}"
    rounded: "{rounded.md}"
    padding: "12px 14px"
---

# Design System: OGSTATS

## Overview
**Creative North Star: "El Laboratorio Táctico"**

OGSTATS se diseña como un cuaderno de laboratorio cuantitativo llevado a pantalla: editorial en su respiración espacial, riguroso en su jerarquía matemática y sereno bajo presión en partidos en vivo. Cada superficie opera en modo **Operate / Read**: la interfaz desaparece detrás de la evidencia estadística (probabilidades Poisson/Dixon-Coles, simulaciones Monte Carlo, curvas Kelly/CLV y diferenciales de bajas WAR) para que el analista lea el valor real de un vistazo, tanto en un teléfono de 360px a una mano como en un monitor de escritorio.

Rechazamos explícitamente tres anti-referencias visuales: (1) la estética estridente de casas de apuestas y casinos (banners promocionales, verdes neón saturados, urgencia artificial o cuotas parpadeantes), (2) la compresión claustrofóbica de micro-texto por debajo de `12px` que obliga a hacer zoom para distinguir una probabilidad de una cuota justa, y (3) la fragmentación cromática por pantallas donde vistas secundarias adoptan acentos ajenos como `teal`. En OGSTATS existe una sola identidad visual coherente en las siete rutas.

**Key Characteristics:**
- **Respiración editorial-analítica:** Separación generosa entre bloques (`20px–24px`) para que las barras de probabilidad 1X2, los callouts de picks y las gráficas de calibración sean los protagonistas visuales.
- **Un solo acento de marca con cumplimiento WCAG AA:** Coral Cuantitativo en modo oscuro y Carmesí Táctico oscurecido en modo claro (`≥ 4.5:1` garantizado sobre superficies claras), eliminando acentos `teal` heredados.
- **Disciplina numérica estricta:** Toda probabilidad, cuota decimal/americana, marcador, ELO, ORtg, ROI, drawdown y porcentaje se compone en `JetBrains Mono Variable` con `tabular-nums`.
- **Ergonomía Mobile-First sin excepciones:** Diseño concebido desde `360px–430px` hacia `1152px` (`max-w-6xl`), objetivos táctiles reales de `44×44px`, cero scroll horizontal de página y desgloses profundos en `ResponsiveSheet`.
- **Voz de marca objetiva y transparente:** Micro-copy en español claro, preciso y estadístico ("Cuota justa", "Ventaja estimada", "Impacto de bajas", `Local vs Visita`), nunca jerga engañosa ni promesas de ganancia.

## Colors
La paleta es sobria y contenida (*Restrained*): superficies neutras profundas en modo oscuro por defecto y papel técnico limpio en modo claro, donde el color solo aparece cuando transporta significado cuantitativo o estado interactivo.

### Primary
- **Coral Signal Dark** (`#FF6363`): Acento principal en tema oscuro (`6.43:1` sobre superficie de tarjeta y `6.89:1` con texto oscuro encima). Reservado para la probabilidad principal del modelo, el indicador de navegación activa, controles primarios y anillos de foco.
- **Crimson Signal Light** (`#C92A33`): Equivalente calibrado para tema claro (`5.51:1` sobre tarjeta blanca, `4.80:1` sobre superficie elevada `#EFEFF1` y `5.51:1` con texto blanco), corrigiendo el déficit de contraste del coral claro anterior.

### Semantic Signals
- **Emerald Edge** (`#34D399` en oscuro / `#047857` en claro): Ventaja positiva (`EV+` / `edge > 0`), picks acertados (`won`), rachas favorables (`W`/`G`) y curva Kelly positiva (`≥ 5.48:1` en ambos temas).
- **Sky Away & Projection** (`#38BDF8` en oscuro / `#0369A1` en claro): Probabilidad del equipo visitante en barras 1X2, perfiles equilibrados (`sweet_spot`) y seguimiento de córners en vivo (`≥ 5.80:1` en ambos temas).
- **Amber Tension** (`#FBBF24` en oscuro / `#B45309` en claro): Partidos de alta tensión competitiva, perfiles de mayor cuota (`value_upside`), dudas médicas y disciplina/tarjetas (`≥ 5.02:1` en ambos temas).
- **Rose Risk & Live** (`#FB7185` en oscuro / `#BE123C` en claro): Estado `EN VIVO`, tarjetas rojas, picks errados (`lost`) y alertas de error o drawdown.

### Neutral
- **Obsidian Canvas & Slate Surface** (`#07080A`, `#111216`, `#16181D`): Три niveles tonales del laboratorio en modo oscuro (lienzo base, tarjeta analítica y callout/control elevado) con texto principal **Chalk Ink** (`#F5F5F7`, `18.4:1`) y secundario **Pewter Muted** (`#8E929B`, `5.70:1–6.43:1`).
- **Alabaster Canvas & Paper Surface** (`#F7F7F8`, `#FFFFFF`, `#EFEFF1`): Tres niveles equivalentes en modo claro con tinta **Carbon Ink** (`#111113`, `17.6:1`) y texto secundario **Ash Muted** (`#63636E`, `5.17:1–5.93:1`).

### Named Rules
**The One Brand Accent Rule.** Ninguna ruta ni componente introduce acentos `teal`, `indigo` o `purple` por cuenta propia; la identidad interactiva pertenece exclusivamente a Coral/Crimson Signal y las señales de datos usan únicamente los cuatro tokens semánticos (`positive`, `info/away`, `warning`, `live/risk`).

**The Dual-Theme Tooltip Rule.** Ninguna gráfica de Recharts ni tarjeta flotante incrusta colores hexadecimales oscuros fijos; todo tooltip, grilla y leyenda consume variables CSS semánticas (`--popover`, `--popover-foreground`, `--border`, `--chart-*`) para mantener legibilidad nativa tanto en modo oscuro como en modo claro.

**The Color-Never-Alone Rule.** Ningún resultado (`Cumplió` / `No cumplió`, `EV+`, `EN VIVO`, series de gráficas) depende únicamente de verde vs rojo; siempre va acompañado de signo (`+`/`-`), etiqueta textual, glifo semántico (`CheckCircle2`, `XCircle`, `Radio`) o diferenciación de trazo.

## Typography
**UI & Editorial Sans:** `'Inter Variable', -apple-system, BlinkMacSystemFont, sans-serif` aporta lectura limpia y neutral en nombres de clubes, encabezados de sección, filtros y explicaciones tácticas.
**Quantitative Mono:** `'JetBrains Mono Variable', ui-monospace, SFMono-Regular, monospace` con `font-variant-numeric: tabular-nums` garantiza alineación vertical exacta al comparar cuotas, probabilidades y proyecciones entre filas.

### Hierarchy
- **Headline** (`700`, `1.25rem` / `20px`, line-height `1.3`, tracking `-0.02em`): Títulos de vista (`Fútbol`, `NBA`, `Simulador Monte Carlo`, `Reportes y Calibración`). Escala fija en `rem`, nunca `clamp()` fluido.
- **Title** (`600–700`, `0.9375rem` / `15px`, line-height `1.4`, tracking `-0.01em`): Enfrentamientos (`Local vs Visita`), encabezados de `ResponsiveSheet` y títulos de bloques de gráficas.
- **Body** (`400–500`, `0.875rem` / `14px`, line-height `1.5`): Selecciones de mercado, nombres de jugadores, descripciones breves y controles de formulario (`16px` en `<input>` móvil para impedir auto-zoom en iOS Safari).
- **Caption & Label** (`500–600`, `0.75rem` / `12px`, line-height `1.4`): Piso tipográfico estándar para metadatos secundarios, etiquetas de ejes, filtros y contexto de liga. Los tamaños sub-12px (`11px` máximo) quedan restringidos exclusivamente a micro-badges no críticos (`+18`, abreviaturas `W/D/L`), jamás a probabilidades, cuotas o ventajas (`edge`).
- **Metric Hero & Metric Data** (`JetBrains Mono Variable`, `700` en `18px–22px` para probabilidad/KPI principal; `600` en `12px–13px` para cuotas justas, ELO, ORtg y líneas secundarias): Números protagonistas con aire suficiente a su alrededor.

## Layout
El contenedor maestro se centra en `max-w-6xl` (`1152px`) con `px-4` (`16px`) en móvil y `px-6` (`24px`) a partir de `md` (`768px`), manteniendo `overflow-x: hidden` en `html, body, #root`.

Siguiendo el espíritu de **El Laboratorio Táctico**, la arquitectura espacial prioriza claridad sobre hacinamiento:
- **Ritmo vertical:** `24px` (`space-y-6`) entre secciones mayores (cabecera → barra de filtros → bloque protagonista de probabilidades/KPIs → listado o gráficas) y `16px` (`gap-4`) entre tarjetas en grillas (`1` columna en `< 768px`, `2` columnas en `md`, `3` columnas solo en KPIs compactos en `lg`).
- **Protagonismo de probabilidades y gráficas:** Las barras `ProbabilityBar1X2` (`altura 10px–12px` con etiquetas despejadas) y los lienzos de Recharts (`240px–288px` de altura con márgenes limpios y grillas sutiles) reciben aire dedicado dentro de su tarjeta en lugar de comprimirse junto a textos accesorios.
- **Tablas densas en móvil:** En viewports `< 768px`, ninguna tabla multi-columna (como `Tablas y Promedios` o matrices de calibración) obliga a desplazar horizontalmente para entender la fila primaria; se transforma en tarjetas apiladas o filas resumidas con apertura en `ResponsiveSheet`.
- **Navegación estructural:** Cabecera superior fija (`56px`) con navegación completa en `≥ 768px`, y barra inferior fija (`64px` + `env(safe-area-inset-bottom)`) de 5 destinos (`Inicio`, `Fútbol`, `NBA`, `Reportes`, `Más`) en móvil.

## Elevation & Depth
OGSTATS emplea **capas tonales planas con bordes capilares** en lugar de sombras dramáticas o `backdrop-blur` pesado sobre listas de datos.

- **Nivel 0 — Lienzo (`--background`):** `#07080A` (oscuro) / `#F7F7F8` (claro).
- **Nivel 1 — Tarjeta de estudio (`--card`):** `#111216` con borde `rgba(255, 255, 255, 0.08)` (oscuro) / `#FFFFFF` con borde `#E4E4E7` (claro).
- **Nivel 2 — Callout cuantitativo (`--secondary` / `--muted`):** `#16181D` (oscuro) / `#EFEFF1` (claro), usado dentro de una tarjeta para enmarcar el pick recomendado, el marcador central o la tira de métricas esperadas (`O2.5`, `BTTS`, `Córners`, `Tarjetas`).
- **Nivel 3 — Superficie superpuesta (`--popover`):** `#16181D` (oscuro) / `#FFFFFF` (claro) para `ResponsiveSheet`, `Dialog`, `Select` y tooltips de gráficas.

**Shadow Vocabulary:**
- `shadow-card` (`0 1px 2px rgba(0, 0, 0, 0.06)`): Sombra mínima estructural en tarjetas sobre fondo claro; prácticamente imperceptible en oscuro donde manda el borde capilar.
- `shadow-overlay` (`0 12px 32px rgba(0, 0, 0, 0.28)`): Exclusiva para modales, bottom sheets y tooltips flotantes de gráficas.

**The Single-Nested Box Rule.** Dentro de una tarjeta (`--card`) solo se permite un nivel adicional de contenedor enmarcado (`callout`). Evitamos anidar cajas con borde dentro de cajas con borde dentro de otra tarjeta, sustituyendo sub-cajas por divisores horizontales sutiles (`border-border/60`) y espacio en blanco.

## Shapes
- **Tarjetas analíticas y contenedores de gráfica:** Esquinas suaves de `12px` (`rounded-xl`) con borde de `1px`.
- **Botones, inputs, chips de filtro y callouts internos:** Radio técnico de `8px` (`rounded-lg` / `--radius`).
- **Bottom Sheets móviles (`ResponsiveSheet`):** Esquinas superiores de `16px` (`rounded-t-2xl`) que comunican superficie deslizable desde el borde inferior.
- **Barras de probabilidad y píldoras de estado:** Cápsula completa (`9999px` / `rounded-full`) reservada para `ProbabilityBar1X2`, puntos de tendencia y etiquetas de perfil de riesgo (`Seguro`, `Equilibrado`, `Mejor pago`), diferenciándolas visualmente de los botones accionables (`8px`).

## Components

### Buttons
Acciones claras, sobrias y táctiles sin decoración superflua.
- **Forma y tamaño:** Radio de `8px`, altura mínima táctil de `44px` en móvil (`min-h-11`, relajable a `36px` en barra de herramientas de escritorio con cursor fino).
- **Estados:** Primario en Coral/Crimson Signal; secundario/outline sobre superficie con borde `--border`; hover mediante cambio tonal limpio (`150ms`); `:focus-visible` con anillo de `2px` en `--ring`; `:active` con compresión sutil (`scale(0.985)`); `:disabled` al `45%` de opacidad sin eventos de puntero.

### Filter Chips (`HorizontalChipBar`)
Tira horizontal deslizable de filtros rápidos por deporte, ventana temporal o liga.
- **Semántica y forma:** Cuando filtran una vista existente, operan como grupo de filtros (`role="group"` con botones `aria-pressed`), radio de `8px`, altura `44px` (`min-h-11`), contador opcional en `JetBrains Mono`.
- **Estados:** Inactivo en `--card` con texto `--muted-foreground`; activo con borde tintado (`border-primary/60`), fondo suave (`bg-primary/12`) y texto `--primary`.

### Analytical Match & Pick Cards (`MatchCard`, `NbaGameCard`, `CuratedPickCard`)
Unidad central del laboratorio táctico, estructurada en tres bandas con respiración clara: (1) contexto de competición y estado temporal, (2) duelo `Local vs Visita` con marcador/hora y barra de probabilidad protagonista, y (3) síntesis de mercados o pick recomendado.
- **Regla de affordance consistente:** Una tarjeta solo presenta animación de presión (`whileTap`) o elevación (`whileHover`) en toda su superficie si **toda la tarjeta es clicable** (con `role="button"`, `tabIndex={0}` y soporte `Enter`/`Space`). Si la acción vive únicamente en un botón inferior ("Ver desglose táctico"), la tarjeta permanece estática y solo el botón responde al tacto/hover.

### 1X2 & Win Probability Bars (`ProbabilityBar1X2`)
Visualización firma de OGSTATS que traduce distribuciones del modelo en proporción espacial inmediata.
- **Anatomía:** Encabezado de 3 columnas con porcentajes en `JetBrains Mono` (`tabular-nums`), barra segmentada en cápsula (`10px` de alto) usando Coral/Crimson (Local), Pizarra neutra (Empate) y Sky (Visita), seguida de cuotas justas sin margen (`1`, `X`, `2`).
- **Movimiento:** Transiciones suaves basadas en GPU o render directo sin recalcular layout costoso, respetando `prefers-reduced-motion`.

### Responsive Detail Sheets (`ResponsiveSheet`, `PickDetailSheet`)
Desglose táctico profundo sin abandonar el flujo de lectura.
- **Comportamiento:** `Bottom Sheet` (`max-h-[88dvh]`, padding seguro `env(safe-area-inset-bottom)`) en `< 768px` y `Dialog` centrado (`max-w-lg` / `max-w-2xl`) en `≥ 768px`, delegando siempre la trampa de foco y cierre con `Escape` al primitivo accesible de `@base-ui/react`.

### Charts & Calibration Visuals (Recharts)
Gráficas editoriales de rendimiento diario, acierto real vs probabilidad esperada y simulación de banca (Fijo vs Kelly).
- **Estilo:** Ejes limpios sin líneas de marco redundantes, grillas horizontales punteadas de baja opacidad (`border`), etiquetas numéricas en `JetBrains Mono` (`12px`), tooltips adaptables a tema claro/oscuro y leyendas explícitas que acompañen al color.

## Do's and Don'ts

### Do:
- **Do** mostrar siempre los enfrentamientos con el formato `Local vs Visita` (usando `formatMatchup` / `normalizeMatchup`).
- **Do** aplicar `font-mono` (`JetBrains Mono Variable`) y `tabular-nums` en toda cuota, probabilidad, marcador, ELO, ORtg, ROI, drawdown y porcentaje.
- **Do** garantizar un área táctil mínima de `44×44px` (`min-h-11 min-w-11`) en todos los botones, chips, filas clicables e inputs en viewports móviles (`< 768px`), y tamaño de fuente `16px` (`text-base sm:text-sm`) en `<input>` y `<select>` móviles para evitar auto-zoom en iOS.
- **Do** envolver la aplicación en `<MotionConfig reducedMotion="user">` y limitar las animaciones a `transform` y `opacity` con duraciones ágiles (`150ms–250ms`), propias de una herramienta en modo *Operate*.
- **Do** convertir tablas de 5+ columnas en tarjetas apiladas o listas compactas con `ResponsiveSheet` en pantallas `< 768px`.
- **Do** mantener contraste mínimo WCAG AA `4.5:1` en todo texto informativo tanto en modo oscuro como en modo claro (`#C92A33`, `#047857`, `#0369A1`, `#B45309` sobre fondos claros).

### Don't:
- **Don't** usar jamás el símbolo `@` para separar equipos (`Visita @ Local` está prohibido en toda la interfaz).
- **Don't** usar clases `teal-*` ni colores hexadecimales fijos (`bg-[#111216]`, `text-[#F5F5F7]`) dentro de componentes `.tsx` o tooltips de gráficas; usa siempre tokens semánticos de `index.css`.
- **Don't** aplicar `whileHover` o `whileTap` a contenedores `<article>` que no tengan manejador `onClick` y soporte de teclado completo.
- **Don't** usar tamaños inferiores a `12px` (`text-[10px]`) para probabilidades, ventajas (`edge_pct`), horas de partido o métricas esperadas (`xG`, córners, tarjetas).
- **Don't** usar `role="tablist"` / `role="tab"` en barras de chips que filtran listas sin paneles `tabpanel` ni navegación con flechas; usa `role="group"` con `aria-pressed`.
- **Don't** modificar contratos o nombres de propiedades JSON definidos en `frontend/src/types/api.ts` ni editar `ogstats/` durante tareas de diseño frontend.
