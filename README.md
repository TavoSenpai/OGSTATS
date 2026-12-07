# OGSTATS v2.0 — Inteligencia Cuantitativa de Fútbol ⚽📊

Plataforma analítica y predictiva multi-mercado para fútbol europeo organizada bajo **Clean Architecture (Arquitectura Limpia por Capas)**, combinando modelos estadísticos rigurosos con conectores de APIs abiertas.

---

## 🚀 Inicio Rápido

```powershell
.\.venv\Scripts\python run_server.py
```

* 🖥️ **Dashboard Analítico v2.0:** [http://localhost:8000](http://localhost:8000)
* 📖 **Documentación Interactiva API (Swagger):** [http://localhost:8000/docs](http://localhost:8000/docs)

---

## 🏆 10 Competiciones Soportadas

* **Competiciones UEFA:** UEFA Champions League (`CL`), **UEFA Europa League (`EL`)**, UEFA Conference League (`ECL`).
* **Ligas Domésticas:** Premier League (`PL`), La Liga EA Sports (`PD`), Serie A (`SA`), Bundesliga (`BL1`), Ligue 1 (`FL1`), Eredivisie (`DED`), Primeira Liga (`PPL`).

---

## 🧠 Motores Cuantitativos Implementados (`ogstats/engines/`)

1. **Goles & Resultados (`goals_engine.py`):** Modelo Bivariado Poisson con corrección **Dixon-Coles** ($\tau$) para probabilidades 1X2, cuotas justas sin margen, Over/Under 1.5/2.5/3.5, Ambos Marcan (BTTS) y matriz de marcadores exactos.
2. **Análisis de Córners (`corners_engine.py`):** Modelo sobredisperso **Binomial Negativa (Gamma-Poisson)** ajustado por estado de partido (*Game-State dominance*), proyectando córners totales, 1ª mitad, carrera de córners, hándicap `-1.5` y líneas `Over/Under 8.5, 9.5, 10.5, 11.5`.
3. **Tarjetas Esperadas — xCards (`cards_engine.py`):** Combina propensión disciplinaria de ambos clubes, **índice de rigor del árbitro asignado** y multiplicador de tensión competitiva (derbis, eliminatorias y paridad Elo) para estimar amarillas, probabilidad de tarjeta roja, *Booking Points* y líneas `Over/Under 3.5, 4.5, 5.5`.
4. **Impacto de Bajas de Jugadores — WAR (`absence_impact_engine.py`):** Calcula el diferencial exacto entre **Plantilla Completa (100%)** y **Plantilla con Bajas** (lesionados, sancionados y dudas) sobre ataque (`-xG`), vulnerabilidad defensiva (`+xGA` rival) y generación de córners, además de permitir simulaciones *What-If* en vivo marcando/desmarcando jugadores en el dashboard.
5. **Goleadores y Tiros a Puerta por Jugador — xSOT (`player_props_engine.py`):** Proyecta probabilidad de marcar gol (*Anytime*, *1er Gol*, *2+ Goles*) y volumen de remates (`Tiros Totales`, `xSOT`, `1+ SOT`, `2+ SOT`, `3+ Tiros`), transfiriendo automáticamente la responsabilidad de penaltis y cuota de tiros cuando una estrella ofensiva causa baja.
6. **Simulador Monte Carlo Multi-Mercado (`monte_carlo_engine.py`):** Ejecuta 10,000 simulaciones conjuntas correlacionadas de goles, córners y tarjetas.

---

## 🏛️ Arquitectura del Proyecto (Clean Layered Architecture)

```text
OGSTATS/
├── run_server.py                        # Lanzador ASGI (Uvicorn)
├── requirements.txt                     # Dependencias Python
├── .env.example                         # Variables de entorno opcionales
│
├── ogstats/
│   ├── core/                            # Configuración global, catálogo de 10 ligas y excepciones
│   │   ├── config.py
│   │   └── exceptions.py
│   ├── domain/                          # Entidades puras (Club, Jugador, Árbitro, Partido) y DTOs
│   │   ├── entities.py
│   │   └── schemas.py
│   ├── engines/                         # Capa cuantitativa pura (sin acoplamiento HTTP ni BD)
│   │   ├── elo_engine.py
│   │   ├── goals_engine.py
│   │   ├── corners_engine.py
│   │   ├── cards_engine.py
│   │   ├── absence_impact_engine.py
│   │   ├── player_props_engine.py
│   │   └── monte_carlo_engine.py
│   ├── infrastructure/                  # Adaptadores de APIs Open + Repositorio Estadístico
│   │   ├── providers/
│   │   │   └── open_sports_gateway.py   # football-data.org + TheSportsDB Open API + Caché TTL
│   │   └── repositories/
│   │       └── knowledge_base.py        # Perfiles tácticos, plantillas, árbitros y sintetizador dinámico
│   ├── services/                        # Casos de uso y orquestación multi-mercado
│   │   └── match_analysis_service.py
│   └── presentation/                    # Capa de entrega (FastAPI Routers + Web UI)
│       ├── api/
│       │   ├── app.py
│       │   ├── dependencies.py
│       │   └── routers/                 # health, leagues, matches, players, simulator
│       └── web/
│           └── static/                  # index.html, styles.css, app.js
│
└── tests/
    ├── test_models.py                   # Pruebas unitarias de los 6 motores matemáticos
    └── test_api.py                      # Pruebas de integración de API REST y Dashboard
```

---

## 🧪 Pruebas Automatizadas

```powershell
$env:PYTHONPATH="."
.\.venv\Scripts\python tests\test_models.py
.\.venv\Scripts\python tests\test_api.py
```
