# OGSTATS React Migration
- [x] F0: `vite.config.ts` (proxy + PWA), `types/api.ts`, `lib/apiClient.ts`, `lib/formatters.ts`

### F0 — Contratos API Exactos (FastAPI caja negra, sin renombrar claves)

#### Tipos compartidos
- `PlayerStatus`: `"AVAILABLE" | "INJURED" | "SUSPENDED" | "DOUBTFUL"`
- `PlayerPosition`: `"GK" | "DEF" | "MID" | "FWD"`
- `CompetitionMeta`: `{ code: string; name: string; region: string; tier_type: string }`
- `RecentMatchItem`: `{ date: string; matchup: string; score: string; stat_label: string | null; result: string; hit: boolean | null; competition: string }`
- `EmpiricalConfluence`: `{ recent_hits: number; recent_n: number; recent_rate: number | null; h2h_hits: number; h2h_n: number; h2h_rate: number | null; combined_rate: number | null; avg_recent_goals: number | null; high_scoring_4plus_rate: number | null }`
- `LiveMatchEvent`: `{ minute_display: string; minute: number; event_type: "GOAL" | "PENALTY_GOAL" | "OWN_GOAL" | "RED_CARD" | "YELLOW_CARD"; team_side: "HOME" | "AWAY"; player_name: string }`
- `Probabilities1X2`: `{ home_win: number; home_win_pct: string; draw: number; draw_pct: string; away_win: number; away_win_pct: string; fair_odds: { "1": number | null; X: number | null; "2": number | null } }`
- `PlayerProfile`: `{ id: string; name: string; team: string; position: PlayerPosition; expected_minutes: number; npxg_per_90: number; shots_per_90: number; sot_per_90: number; cards_per_90: number; penalty_order: number; offensive_war_xg: number; defensive_war_xga: number; corners_war: number; status: PlayerStatus; absence_reason: string | null }`
- `PlayerPropProjection`:
  - `id: string; name: string; team: string; short_team: string; position: PlayerPosition; expected_minutes: number; is_active_penalty_taker: boolean`
  - `goalscoring: { xg: number; anytime_prob: number; anytime_pct: string; anytime_fair_odd: number | null; first_scorer_pct: string; brace_2plus_pct: string }`
  - `shooting: { expected_shots: number; expected_sot: number; sot_1plus_prob: number; sot_1plus_pct: string; sot_1plus_fair_odd: number | null; sot_2plus_prob: number; sot_2plus_pct: string; sot_2plus_fair_odd: number | null; shots_3plus_pct: string }`
  - `discipline: { card_prob: number; card_pct: string }`

#### 1. `GET /api/health`
- **Query**: ninguno.
- **Response (`HealthResponse`)**:
  - `status: string` (`"online"`)
  - `app: string`
  - `version: string`
  - `architecture: string`
  - `leagues_supported: number`
  - `engines: string[]`
  - `api_configured: boolean`
  - `provider: string`

#### 2. `GET /api/leagues`
- **Query**: ninguno.
- **Response (`LeagueItem[]`)**: array de objetos:
  - `code: string` (`"PL" | "CL" | "PD" | "SA" | "BL1" | "EL" | "FL1" | "ECL" | "DED" | "PPL" | "MX"`)
  - `name: string`
  - `region: string`
  - `tier_type: string`
  - `avg_goals: number`
  - `avg_corners: number`
  - `avg_cards: number`

#### 3. `GET /api/overview/welcome`
- **Query (`WelcomeOverviewParams`)**:
  - `refresh?: boolean` (default `false`)
  - `tz?: string` (IANA, ej. `"America/Mexico_City"`)
- **Response (`WelcomeOverviewResponse`)**:
  - `today: string` (`YYYY-MM-DD`)
  - `tomorrow: string` (`YYYY-MM-DD`)
  - `timezone: string`
  - `leagues: OverviewLeagueSummary[]`
  - `nba: OverviewLeagueSummary`
  - `top_picks: CuratedPick[]`
  - `tomorrow_picks: CuratedPick[]`
  - `recommended_parlays: RecommendedParlay[]`
  - `stats: { leagues_playing_today: number; live_now: number; curated_picks_count: number }`
- **Subtipos**:
  - `OverviewLeagueSummary`: `{ code: string; name: string; full_name: string; region: string; sport: "football" | "nba"; tier_type: string; today_count: number; today_finished_count: number; live_count: number; upcoming_count: number; next_date: string | null }`
  - `CuratedPick`: `{ sport: "football" | "nba"; league_code: string; league_name: string; match_id: number; home_team: string; away_team: string; date: string; local_date: string; status_state: "pre" | "in" | "post" | string; category: string; market_label: string; selection: string; probability: number; probability_pct: string; fair_odd: number | null; confidence_label: string; curator_score: number; rationale: string; trend_dots: number[]; trend_label: string; recent_matches: RecentMatchItem[]; edge_pct: number | null; pick_role: "anchor" | "sweet_spot" | "value_upside" | string | null; value_score: number | null; empirical_confluence?: EmpiricalConfluence | null; evidence_tags: string[]; context_tag: string }`
  - `RecommendedParlay`: `{ id: string; profile: "Conservador" | "Equilibrado" | "Valor" | string; title: string; recommendation_copy: string; legs_count: number; combined_probability: number; combined_probability_pct: string; combined_fair_odd: number; estimated_odd: number; confidence_label: string; legs: ParlayLeg[] }`
  - `ParlayLeg`: `{ sport: "football" | "nba" | string; league_code: string; league_name: string; match_id: number; home_team: string; away_team: string; category: string; market_label: string; selection: string; probability: number; probability_pct: string; fair_odd: number; pick_role: "anchor" | "sweet_spot" | "value_upside" | string; trend_label: string }`

#### 4. `GET /api/matches/predictions`
- **Query (`MatchPredictionsParams`)**:
  - `league_code?: string` (default `"PL"`)
  - `include_absences?: boolean` (default `true`)
  - `from_date?: string` (`YYYY-MM-DD`)
  - `to_date?: string` (`YYYY-MM-DD`)
  - `tz?: string` (IANA)
  - `include_finished_today?: boolean` (default `false`)
- **Response (`MatchPredictionsResponse`)**:
  - `competition: CompetitionMeta`
  - `timezone: string`
  - `from_date: string`
  - `to_date: string | null`
  - `next_available_date: string | null`
  - `total_matches: number`
  - `live_matches_count: number`
  - `include_absences: boolean`
  - `provider_source: string`
  - `is_demo_data: boolean`
  - `matches: MatchReport[]`
- **Subtipo `MatchReport`**:
  - `id: number; league_code: string; league_name: string; stage: string; status_state: "pre" | "in" | "post" | string`
  - `final_score: { home: number; away: number; display: string } | null`
  - `final_stats: { possession: { home: number; away: number }; shots: { home: number; away: number }; sot: { home: number; away: number }; corners: { home: number; away: number }; yellow_cards: { home: number; away: number }; red_cards: { home: number; away: number }; events: LiveMatchEvent[] } | null`
  - `settled_picks: Array<{ id: string; category: string; market_label: string; selection: string; probability: number; probability_pct: string; fair_odd: number | null; confidence_label: string; status: "won" | "lost" | "pending" | "void" | string; result_note: string; source: "prematch_ledger" | "model_eval" }> | null`
  - `picks_summary: { won: number; lost: number; pending: number; total: number } | null`
  - `venue: string | null; referee_is_official: boolean; date: string; local_date: string; time_valid: boolean; is_high_stakes: boolean`
  - `home_team: string; away_team: string; short_names: { home: string; away: string }; team_forms: { home: string | null; away: string | null }`
  - `market_odds: { provider: string; home_win?: number; draw?: number; away_win?: number; over_2_5?: number; under_2_5?: number } | null`
  - `elo_ratings: { home: number; away: number; h2h_delta_home: number }`
  - `live_progression: { is_live: boolean; minute: number; progress_value_90: number; display_clock: string; period: number; phase_label: string; score: { home: number; away: number; display: string }; live_stats: { possession_home: number; possession_away: number; shots_home: number; shots_away: number; sot_home: number; sot_away: number; corners_home: number; corners_away: number; fouls_home: number; fouls_away: number; yellow_cards_home: number; yellow_cards_away: number; red_cards_home: number; red_cards_away: number }; remaining_projections: { xg_home: number; xg_away: number; corners_total: number; cards_total: number }; pre_match_1x2: Probabilities1X2; live_shifts_pp: { home_win_pp: number; draw_pp: number; away_win_pp: number }; events: LiveMatchEvent[] } | null`
  - `h2h: { has_history: boolean; matches_count: number; home_team_wins: number; draws: number; away_team_wins: number; avg_total_goals: number; over_2_5_rate: number; btts_rate: number; dominance_index: number; blend_weight: number; blend_weight_pct: string; adjusted_lambda_home: number; adjusted_mu_away: number; xg_impact: { home_delta: number; away_delta: number }; elo_h2h_delta: number; summary_short: string; insight: string; recent_matches: Array<{ date: string; competition: string; home_team: string; away_team: string; home_goals: number; away_goals: number; score: string; outcome_for_home: "HOME" | "DRAW" | "AWAY" }> }`
  - `recommended_picks: Array<{ id: string; category: string; market_label: string; selection: string; probability: number; probability_pct: string; fair_odd: number; american_odd: number | null; confidence_score: number; confidence_label: string; is_official: boolean; rationale: string; trend_dots: number[]; trend_label: string; edge_pct: number | null; recent_matches?: RecentMatchItem[]; evidence_tags: string[]; empirical_confluence: EmpiricalConfluence; pick_role: "anchor" | "sweet_spot" | "value_upside" | string; pick_profile: "anchor" | "balanced" | "plus_money" | string; value_score: number; confluence_score: number; confluence_breakdown: { elo_aligned: boolean; war_stable: boolean; empirical_aligned: boolean; mc_dispersion_ok: boolean; ledger_priority: number } }>`
  - `prediction: { match: string; home_team: string; away_team: string; expected_goals: { home: number; away: number; total: number; remaining_home?: number; remaining_away?: number }; probabilities_1x2: Probabilities1X2; goals_markets: { over_1_5: number; over_1_5_pct: string; under_1_5?: number; under_1_5_pct?: string; over_2_5: number; over_2_5_pct: string; under_2_5: number; under_2_5_pct: string; over_3_5: number; over_3_5_pct: string; under_3_5?: number; under_3_5_pct?: string; btts_yes: number; btts_yes_pct: string; btts_no: number; btts_no_pct: string }; first_half?: { goal_share: number; expected_goals: { home: number; away: number; total: number }; probabilities_1x2: { home_win: number; draw: number; away_win: number; double_chance_1x: number; double_chance_x2: number }; goals_markets: { over_0_5: number; under_0_5: number; over_1_5: number; under_1_5: number } }; uncertainty?: { score_entropy: number; outcome_concentration: number }; top_exact_scores: Array<{ score: string; home_goals: number; away_goals: number; probability: number; percentage: string }>; score_matrix: number[][] }` (nota: en partidos `status_state === "in"`, `remaining_home`/`remaining_away` están presentes y `under_1_5`/`under_3_5`/`first_half`/`uncertainty` se omiten)
  - `corners: { expected: { home: number; away: number; total: number; first_half: number; remaining_total?: number }; race_1x2: { home_more_pct: string; tie_pct: string; away_more_pct: string; home_minus_1_5_pct: string }; total_lines: Array<{ line: number; over_prob: number; over_pct: string; under_prob: number; under_pct: string; over_fair_odd: number | null; under_fair_odd: number | null }>; team_lines: { home_over_4_5_pct: string; home_over_5_5_pct: string; away_over_3_5_pct: string; away_over_4_5_pct: string } }`
  - `cards: { referee: { name: string; strictness: string; avg_yellows: number; avg_reds: number; rigor_index: number }; expected_cards: { home_yellows: number; away_yellows: number; total_yellows: number; total_cards: number; booking_points: number; red_card_prob_pct: string }; tension_factors: { is_high_stakes: boolean; tension_multiplier: number }; card_lines: Array<{ line: number; over_prob: number; over_pct: string; under_prob: number; under_pct: string; over_fair_odd: number | null }>; team_markets: { home_2plus_cards_pct: string; away_2plus_cards_pct: string; both_teams_2plus_pct: string } }`
  - `player_props: { top_goalscorers: PlayerPropProjection[]; top_shots_on_target: PlayerPropProjection[]; top_card_candidates: PlayerPropProjection[]; home_players: PlayerPropProjection[]; away_players: PlayerPropProjection[] }`
  - `absences_impact: { include_absences: boolean; full_strength_1x2: Probabilities1X2; full_strength_xg: { home: number; away: number; total: number }; adjusted_1x2: Probabilities1X2; adjusted_xg: { home: number; away: number; total: number }; probability_shifts_pp: { home_win_pp: number; draw_pp: number; away_win_pp: number }; xg_deltas: { xg_home_delta: number; xg_away_delta: number; corners_home_delta: number; corners_away_delta: number }; home_absences: Array<{ id: string; name: string; position: PlayerPosition; status: PlayerStatus | "BAJA SIMULADA"; reason: string; weight: number; xg_attack_impact: number; xga_defense_impact: number }>; away_absences: Array<{ id: string; name: string; position: PlayerPosition; status: PlayerStatus | "BAJA SIMULADA"; reason: string; weight: number; xg_attack_impact: number; xga_defense_impact: number }>; active_unavailable_ids: string[] }`
  - `squads: { home: PlayerProfile[]; away: PlayerProfile[] }`

#### 5. `GET /api/nba/games`
- **Query (`NbaGamesParams`)**:
  - `from_date?: string` (`YYYY-MM-DD`)
  - `to_date?: string` (`YYYY-MM-DD`)
  - `tz?: string` (IANA)
  - `include_finished_today?: boolean` (default `false`)
- **Response (`NbaGamesResponse`)**:
  - `timezone: string`
  - `from_date: string`
  - `to_date: string | null`
  - `total_games: number`
  - `live_games_count: number`
  - `league_avg_points: number`
  - `source: string`
  - `games: NbaGame[]`
- **Subtipo `NbaGame`**:
  - `id: number; date: string; local_date: string; state: "pre" | "in" | "post" | string; venue: string | null`
  - `home: { name: string | null; short: string | null; record: string }`
  - `away: { name: string | null; short: string | null; record: string }`
  - `ratings: { home_off: number; home_def: number; away_off: number; away_def: number }`
  - `live: { home_score: number; away_score: number; period: number; display_clock: string; elapsed_minutes: number; detail: string } | null`
  - `analysis`:
    - `projected_score: { home: number; away: number; total: number }`
    - `expected_margin: number`
    - `win_probability: { home: number; home_pct: string; home_odd: number | null; away: number; away_pct: string; away_odd: number | null }`
    - `spread: { home_line: number; home_cover_pct: string; away_cover_pct: string }`
    - `total: { line: number; over_pct: string; under_pct: string; over_odd: number | null; under_odd: number | null }`
    - `first_half: { expected_margin: number; expected_total: number; win_probability: { home: number; away: number }; spread: { home_line: number; home_cover: number }; total: { line: number; over: number; under: number } }`
    - `picks: Array<{ id: string; category: string; spec: { kind: "ml" | "spread" | "total"; side: "home" | "away" | "over" | "under"; line?: number; period?: "1h" }; market: string; selection: string; probability: number; probability_pct: string; fair_odd: number | null; american_odd: number | null; pick_profile: "anchor" | "balanced" | "plus_money"; confluence_score: number; is_official: boolean; confidence_label: string; trend_dots: number[] | null; trend_label: string | null; recent_matches: RecentMatchItem[] }>`

#### 6. `GET /api/players/leaders`
- **Query (`PlayerLeadersParams`)**:
  - `league_code?: string` (default `"PL"`)
  - `include_absences?: boolean` (default `true`)
  - `from_date?: string` (`YYYY-MM-DD`)
  - `to_date?: string` (`YYYY-MM-DD`)
  - `tz?: string` (IANA)
- **Response (`PlayerLeadersResponse`)**:
  - `competition: CompetitionMeta`
  - `from_date: string`
  - `include_absences: boolean`
  - `goalscorers: PlayerLeaderItem[]` (top 18)
  - `shots_on_target: PlayerLeaderItem[]` (top 18)
  - `card_candidates: PlayerLeaderItem[]` (top 12)
- **Subtipo `PlayerLeaderItem`**: `PlayerPropProjection & { matchup: string; match_id: number }`

#### 7. `POST /api/simulate`
- **Request (`SimulateCustomRequest`)**:
  - `home_team: string` (requerido)
  - `away_team: string` (requerido)
  - `lambda_home: number` (requerido, `> 0.05` y `<= 8.0`)
  - `mu_away: number` (requerido, `> 0.05` y `<= 8.0`)
  - `corners_home?: number` (default `5.6`, `> 0.5` y `<= 16.0`)
  - `corners_away?: number` (default `4.5`, `> 0.5` y `<= 16.0`)
  - `cards_home?: number` (default `2.0`, `> 0.1` y `<= 8.0`)
  - `cards_away?: number` (default `2.2`, `> 0.1` y `<= 8.0`)
  - `simulations?: number` (default `10000`, `100..100000`)
- **Response (`SimulateCustomResponse`)**:
  - `match: string`
  - `simulations_run: number`
  - `empirical_probabilities: { home_win: number; home_win_pct: string; draw: number; draw_pct: string; away_win: number; away_win_pct: string }`
  - `expected_points_xPTS: { home: number; away: number }`
  - `average_goals_simulated: { home: number; away: number }`
  - `simulated_secondary_markets: { avg_total_corners: number; corners_over_9_5_pct: string; avg_total_cards: number; cards_over_4_5_pct: string; over_2_5_goals_pct: string; btts_yes_pct: string }`
  - `handicap_spread_coverage: { home_minus_1_5: number; home_plus_0_5: number }`

#### 8. `GET /api/reports/picks`
- **Query (`PicksReportParams`)**:
  - `sport?: "football" | "nba"`
  - `league?: string`
  - `days?: number` (`1..3650`)
  - `auto_settle?: boolean` (default `true`)
- **Response (`PicksReportResponse`)**:
  - `summary: { total: number; won: number; lost: number; void: number; pending: number; graded: number; hit_rate: number | null; avg_predicted_probability: number | null; net_units: number; roi_pct: number | null; streak: string; matches: number }`
  - `won_picks: Array<{ sport: string; league: string; match_id: number; home: string; away: string; date: string; category: string; market: string; selection: string; probability_pct: string; fair_odd: number | null; result_note: string | null; settled_at: string | null }>` (top 30)
  - `by_category: ReportAggregateRow[]`
  - `by_league: ReportAggregateRow[]`
  - `by_sport: ReportAggregateRow[]`
  - `by_confidence: ReportAggregateRow[]`
  - `trend: Array<{ date: string; won: number; lost: number }>`
  - `matches: Array<{ sport: string; league: string; match_id: number; home: string; away: string; date: string; won: number; lost: number; pending: number; void: number; picks: Array<{ category: string; market: string; selection: string; probability_pct: string; fair_odd: number | null; status: "won" | "lost" | "pending" | "void" | string; result_note: string | null }> }>`
  - `settlement: { checked: number; won: number; lost: number; void: number; still_pending: number; failed: number; provider_blocked: boolean } | null`
- **Subtipo `ReportAggregateRow`**: `{ key: string; won: number; lost: number; pending: number; hit_rate: number | null; avg_probability: number }`

### F0 — Especificación de Archivos Base

1. **`frontend/src/types/api.ts`**
   - Exportar todos los tipos/interfaces estrictos (`strict: true`) listados arriba conservando los nombres de clave exactos en `snake_case` (y `expected_points_xPTS`, `X`, `"1"`, `"2"`).
   - Exportar también los tipos de parámetros de consulta (`WelcomeOverviewParams`, `MatchPredictionsParams`, `NbaGamesParams`, `PlayerLeadersParams`, `PicksReportParams`) y el body `SimulateCustomRequest`.
   - Cero transformaciones ni renombrado de claves.

2. **`frontend/src/lib/apiClient.ts`**
   - Base URL configurable vía `import.meta.env.VITE_API_BASE_URL ?? ""` (normalizando `/` final), de modo que en dev usa `/api/*` contra el proxy de Vite y en producción desacoplada apunta al dominio de FastAPI.
   - Helper `getUserTimeZone()` con `Intl.DateTimeFormat().resolvedOptions().timeZone` (fallback `"UTC"`).
   - Inyección automática del query param `tz` cuando el endpoint lo soporta (`withTz: true` en `/api/overview/welcome`, `/api/matches/predictions`, `/api/nba/games`, `/api/players/leaders`) salvo que el llamador pase `tz` explícito.
   - Wrapper tipado `apiFetch<T>(path, { method, params, body, signal, withTz })` con manejo de `ApiError` (status + `detail` de FastAPI), serialización limpia de `URLSearchParams` (omitiendo `undefined`/`null`), y funciones tipadas por endpoint (`getHealth`, `getLeagues`, `getWelcomeOverview`, `getMatchPredictions`, `getNbaGames`, `getPlayerLeaders`, `simulateMatch`, `getPicksReport`).

3. **`frontend/src/lib/formatters.ts`**
   - Probabilidades `%`: `formatProbability(prob: number | null | undefined, decimals = 1): string` (acepta `0..1` o `0..100` según convención clara, preferiblemente `0..1` -> `"68.4%"`, fallback `"--"`).
   - Momios decimales: `formatDecimalOdd(odd: number | null | undefined): string` (ej. `1.85` -> `"1.85"`, fallback `"--"`).
   - Momios americanos `+/-`: `formatAmericanOdd(americanOrDecimal)` y conversor `decimalToAmericanOdd(odd: number): number | null` formateado con signo explícito (`"+120"`, `"-145"`, fallback `"--"`).
   - Matchups: `normalizeMatchup(text: string): string` y `formatMatchup(home: string, away: string): string` que reemplazan cualquier separador `@` (ej. `"LAL @ BOS"`, `"@ BOS"`) por `vs` (`"LAL vs BOS"`), cumpliendo la regla de nunca mostrar `@`.

4. **`frontend/vite.config.ts`**
   - Conservar plugins existentes (`react()`, `tailwindcss()`) y alias `"@" -> path.resolve(__dirname, "./src")`.
   - Agregar `server.proxy`: `"/api": { target: "http://127.0.0.1:8000", changeOrigin: true }`.
   - Integrar `VitePWA` (`vite-plugin-pwa@^2.0.0`) con `registerType: "autoUpdate"`, `manifest` (nombre `"OGSTATS"`, `short_name: "OGSTATS"`, `display: "standalone"`, `lang: "es"`, `theme_color: "#0F766E"`, iconos PWA) y `workbox` excluyendo `/api/*` del precache / usando `NetworkOnly` para `/api/`.
   - Configurar code-splitting para Vite 8 (Rolldown) vía `build.rolldownOptions.output.codeSplitting.groups` separando chunks dedicados para `recharts` (`/node_modules[\\/]recharts/`) y `motion` (`/node_modules[\\/]motion/`).
- [x] F1: `AppShell` (Bottom Tab Bar + Drawer Más), `ResponsiveSheet`, `HorizontalChipBar`, `RecentMatchesAccordion`, `ProbabilityBar1X2`, `SkeletonCard`, router lazy

### F1 — Base Mobile-First, Tema y Primitivas Compartidas

#### Reglas globales y setup base (`index.html`, `src/index.css`, `src/hooks/`)
- **Viewport y PWA safe-area (`frontend/index.html`)**: `lang="es"`, `<meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover" />`, clase inicial `dark` (o inline script leyendo `localStorage["ogstats-theme"]` con default `"dark"` antes del primer paint para evitar FOUC).
- **Tema y overflow (`frontend/src/index.css`)**:
  - Dark mode por defecto (`.dark`) + soporte light mode (`:root` sin `.dark`), usando los tokens semánticos ya presentes (`bg-background`, `text-foreground`, `bg-card`, `border-border`, `text-muted-foreground`, `bg-primary`).
  - `html, body, #root { overflow-x: hidden; }` para garantizar cero overflow horizontal en `360px–430px`.
  - Tipografía numérica: aplicar `font-mono tabular-nums` en probabilidades, momios, marcadores, ROI y porcentajes.
  - Matchups: sanitizar siempre con `normalizeMatchup()` / `formatMatchup()` de `@/lib/formatters` (siempre `vs`, **nunca** `@`).
  - Targets táctiles: todos los botones, tabs, chips y links interactivos con `min-h-11 min-w-11` (≥ `44x44px`).
- **Hooks auxiliares**:
  - `frontend/src/hooks/useMediaQuery.ts`: `useMediaQuery(query: string): boolean` basado en `window.matchMedia` con suscripción `change` (usado por `ResponsiveSheet` con `"(min-width: 768px)"`).
  - `frontend/src/hooks/useTheme.ts`: `useTheme(): { theme: "dark" | "light"; toggleTheme: () => void; setTheme: (t: "dark" | "light") => void }` sincronizando `document.documentElement.classList.toggle("dark", ...)` y `localStorage["ogstats-theme"]` (default `"dark"`).
- **Nota técnica `@base-ui/react`**: los primitives existentes en `components/ui/sheet.tsx` y `components/ui/dialog.tsx` usan `@base-ui/react/dialog` (soportan `open`, `onOpenChange`, y prop `render={<Element />}` en triggers/close en lugar de `asChild`).

#### 1. `frontend/src/components/layout/AppShell.tsx`
- **Props**:
  - `children?: React.ReactNode` (opcional; si se omite, renderiza `<Outlet />` de `react-router-dom`).
- **Mapa de navegación**:
  - Primarias (4 tabs + top nav): `/` (`Inicio`, `Home`), `/football` (`Fútbol`, `Trophy`), `/nba` (`NBA`, `Flame` o `Dribbble`), `/reports` (`Reportes`, `BarChart3`).
  - Secundarias (Drawer `Más` en móvil + top nav en desktop): `/players` (`Jugadores`, `Users`), `/simulator` (`Simulador`, `SlidersHorizontal`), `/standings` (`Clasificación`, `ListOrdered`).
- **Estructura y clases clave Mobile-First**:
  - Raíz: `min-h-dvh w-full max-w-full overflow-x-hidden bg-background text-foreground flex flex-col`.
  - Top Header móvil (`md:hidden`): `sticky top-0 z-30 h-14 border-b border-border/80 bg-background/90 backdrop-blur-md px-3 flex items-center justify-between` con branding `OGSTATS` + botón toggle tema (`Sun`/`Moon`, `min-h-11 min-w-11`).
  - Top Nav desktop (`hidden md:flex`): `sticky top-0 z-30 h-16 border-b border-border bg-background/90 backdrop-blur-md` con contenedor `mx-auto w-full max-w-6xl px-6 flex items-center justify-between gap-4`, marca + `<nav>` con `NavLink` para las 7 rutas (`min-h-11 px-3 inline-flex items-center gap-2 rounded-lg text-sm font-medium`) + botón toggle tema (`min-h-11 min-w-11`).
  - `<main>`: `flex-1 w-full mx-auto max-w-6xl px-3 sm:px-4 md:px-6 pt-3 pb-[calc(4.75rem+env(safe-area-inset-bottom))] md:pb-8` (espacio reservado para la Bottom Tab Bar + `safe-area-inset-bottom`).
  - Bottom Tab Bar móvil (`md:hidden`):
    - `<nav aria-label="Navegación principal" className="fixed inset-x-0 bottom-0 z-40 border-t border-border bg-background/95 backdrop-blur-md pb-[env(safe-area-inset-bottom)]">`.
    - Grid interno: `grid grid-cols-5 h-16 max-w-lg mx-auto px-1`.
    - 4 `NavLink` primarios + 5to `<button type="button">` (`Más`, `Menu`/`Ellipsis`), cada ítem con `min-h-11 min-w-11 flex flex-col items-center justify-center gap-0.5 rounded-lg text-[11px] font-medium transition-colors`; activo `text-primary` (el botón `Más` se marca activo cuando `pathname` ∈ `{/players, /simulator, /standings}`), inactivo `text-muted-foreground`.
  - Drawer `Más`: usa `<Sheet open={moreOpen} onOpenChange={setMoreOpen}>` con `<SheetContent side="bottom" className="rounded-t-2xl pb-[calc(1rem+env(safe-area-inset-bottom))]">`, handle superior visual, lista vertical de los 3 módulos secundarios (`min-h-12 px-4 flex items-center gap-3 rounded-xl hover:bg-muted`, cierra el drawer al hacer clic) + fila de cambio de tema Dark/Light.

#### 2. `frontend/src/components/ui/ResponsiveSheet.tsx`
- **Props**:
  - `open: boolean`
  - `onOpenChange: (open: boolean) => void`
  - `title: React.ReactNode`
  - `description?: React.ReactNode`
  - `children: React.ReactNode`
  - `footer?: React.ReactNode`
  - `trigger?: React.ReactElement` (opcional, montado vía prop `render` de Base UI)
  - `className?: string`
  - `desktopMaxWidthClass?: string` (default `"sm:max-w-lg"`)
- **Estructura y clases clave**:
  - Detecta viewport con `useMediaQuery("(min-width: 768px)")`.
  - **Móvil (`< 768px`)**: `<Sheet open={open} onOpenChange={onOpenChange}>` + `<SheetContent side="bottom" className="max-h-[88dvh] rounded-t-2xl p-0 flex flex-col gap-0 pb-[env(safe-area-inset-bottom)]">`:
    - Handle superior `mx-auto mt-2.5 mb-1 h-1.5 w-10 shrink-0 rounded-full bg-muted-foreground/30`.
    - `SheetHeader` (`px-4 pt-2 pb-3 border-b border-border/70 pr-12`), cuerpo `flex-1 overflow-y-auto overscroll-contain px-4 py-3`, `SheetFooter` opcional (`border-t border-border/70 px-4 py-3`).
    - Botón de cierre con target `min-h-11 min-w-11`.
  - **Desktop (`>= 768px`)**: `<Dialog open={open} onOpenChange={onOpenChange}>` + `<DialogContent className={cn("max-h-[85dvh] flex flex-col gap-0 p-0 overflow-hidden", desktopMaxWidthClass, className)}>`:
    - `DialogHeader` (`px-5 pt-5 pb-3 border-b border-border/70 pr-12`), cuerpo `flex-1 overflow-y-auto px-5 py-4`, `DialogFooter` opcional.

#### 3. `frontend/src/components/sports/HorizontalChipBar.tsx`
- **Props (`ChipOption<T>` y `HorizontalChipBarProps<T>`)**:
  - `ChipOption<T extends string = string>`: `{ value: T; label: string; count?: number; liveCount?: number; disabled?: boolean }`
  - `items: ReadonlyArray<ChipOption<T>>`
  - `value: T`
  - `onChange: (value: T) => void`
  - `ariaLabel: string`
  - `className?: string`
- **Estructura y clases clave**:
  - Contenedor `w-full min-w-0` con carril horizontal `flex items-center gap-2 overflow-x-auto snap-x snap-mandatory scroll-px-3 py-1 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden` (`role="tablist"`, `aria-label={ariaLabel}`).
  - Cada chip (`<button type="button" role="tab" aria-selected={active}>`): `snap-start shrink-0 inline-flex items-center gap-1.5 min-h-11 px-3.5 rounded-full border text-xs sm:text-sm font-medium whitespace-nowrap transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:opacity-50`.
  - Activo: `bg-primary text-primary-foreground border-primary`; inactivo: `bg-card text-muted-foreground border-border hover:bg-muted/70 hover:text-foreground`.
  - Badges numéricos (`count`, `liveCount`): `font-mono tabular-nums text-[11px]` + punto live `size-1.5 rounded-full bg-emerald-500` cuando `(liveCount ?? 0) > 0`.

#### 4. `frontend/src/components/sports/RecentMatchesAccordion.tsx`
- **Props**:
  - `recentMatches: ReadonlyArray<RecentMatchItem>` (de `@/types/api`)
  - `trendDots?: ReadonlyArray<number> | null`
  - `trendLabel?: string | null`
  - `marketLabel?: string` (etiqueta del mercado evaluado, ej. `"Total de Goles"`, `"Córners Totales"`, `"Tiros a Puerta"`)
  - `defaultOpen?: boolean` (default `false`)
  - `className?: string`
- **Estructura, datos y clases clave**:
  - Si `recentMatches.length === 0` y no hay `trendDots?.length`, retorna `null`.
  - Calcula el badge `X/5 recientes`: usa `trendLabel` si viene informado, si no deriva `hits/total` desde `trendDots` o `recentMatches.filter(m => m.hit !== null)`.
  - Trigger (`<button type="button" aria-expanded={open}>`): `w-full min-h-11 px-3 py-2 flex items-center justify-between gap-2 rounded-lg border border-border/70 bg-muted/30 hover:bg-muted/50 transition-colors text-left`.
    - Badge `X/5 recientes`: `inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-mono tabular-nums font-semibold` (verde si hit-rate ≥ 60%, ámbar si 40–59%, neutro si < 40%).
    - Puntos de tendencia (`trendDots`): `flex items-center gap-1` con `size-2 rounded-full` (`bg-emerald-500` para `1`, `bg-rose-500/80` para `0`).
    - `marketLabel` opcional en `text-xs text-muted-foreground truncate`.
    - `ChevronDown` rotado con `motion` (`animate={{ rotate: open ? 180 : 0 }}`, `transition={{ duration: reducedMotion ? 0 : 0.18 }}`).
  - Contenido colapsable con `motion/react` (`AnimatePresence` + `useReducedMotion()`):
    - Anima únicamente `opacity` y `transform` (`y: -4 -> 0`, `scaleY` o wrapper sin reflow costoso) respetando `prefers-reduced-motion` (`duration: 0` cuando `reducedMotion` es `true`).
    - Lista de hasta 5 partidos (`divide-y divide-border/60 rounded-lg border border-border/60 bg-card/60 mt-1.5`): cada fila (`px-3 py-2 flex items-center justify-between gap-2 text-xs`) muestra:
      - Fecha (`item.date`, `font-mono tabular-nums text-[11px] text-muted-foreground`) y enfrentamiento pasado por `normalizeMatchup(item.matchup)` (**siempre `vs`, nunca `@`**).
      - Marcador (`item.score`, `font-mono tabular-nums font-semibold`), **métrica exacta del mercado** (`item.stat_label`, pill `rounded bg-muted px-1.5 py-0.5 font-mono tabular-nums text-[11px] text-foreground` cuando no es `null`) e icono de acierto (`Check` verde si `hit === true`, `X` rojo si `hit === false`).

#### 5. `frontend/src/components/sports/ProbabilityBar1X2.tsx`
- **Props**:
  - `probabilities: Probabilities1X2` (de `@/types/api`)
  - `homeLabel?: string` (default `"1"`)
  - `drawLabel?: string` (default `"X"`)
  - `awayLabel?: string` (default `"2"`)
  - `showFairOdds?: boolean` (default `true`)
  - `oddFormat?: "decimal" | "american"` (default `"decimal"`)
  - `compact?: boolean` (default `false`)
  - `className?: string`
- **Estructura y clases clave**:
  - Cabecera `grid grid-cols-3 gap-1.5 text-xs` (izq `1`, centro `X`, der `2`): etiqueta corta (`truncate text-muted-foreground`), porcentaje (`probabilities.home_win_pct` / `draw_pct` / `away_win_pct` en `font-mono tabular-nums font-semibold text-foreground`) y momio justo opcional (`formatDecimalOdd` o `formatAmericanOdd(null, odd)` en `font-mono tabular-nums text-[11px] text-muted-foreground`).
  - Barra segmentada (`flex h-2.5 w-full overflow-hidden rounded-full bg-muted gap-0.5`, `role="img"`, `aria-label` con los 3 porcentajes):
    - `1`: `bg-emerald-500 dark:bg-emerald-400`, ancho `${Math.max(0, probabilities.home_win * 100)}%`.
    - `X`: `bg-slate-400 dark:bg-slate-500`, ancho `${Math.max(0, probabilities.draw * 100)}%`.
    - `2`: `bg-sky-500 dark:bg-sky-400`, ancho `${Math.max(0, probabilities.away_win * 100)}%`.
  - Transición `transition-[width] duration-300 motion-reduce:transition-none`.

#### 6. `frontend/src/components/ui/SkeletonCard.tsx`
- **Props**:
  - `variant?: "match" | "pick" | "kpi" | "list-row"` (default `"match"`)
  - `count?: number` (default `1`)
  - `className?: string`
- **Estructura y clases clave**:
  - Envuelve `Skeleton` (`@/components/ui/skeleton`) en cards `rounded-xl border border-border bg-card p-3.5 sm:p-4 space-y-3` con `aria-busy="true"` y `aria-label="Cargando"`.
  - Variantes con alturas fijas anti-CLS para 360px–430px:
    - `"match"`: barra meta (`h-3.5 w-28` + `h-3.5 w-14`), 2 filas equipo/score (`h-5`), barra 1X2 (`h-2.5 w-full rounded-full`) y 2 pills inferiores (`h-7 w-24 rounded-full`).
    - `"pick"`: badge superior (`h-5 w-20 rounded-full`), selección (`h-5 w-3/4`), fila prob/momio (`h-4 w-32`) y bloque tendencia (`h-11 w-full rounded-lg`).
    - `"kpi"`: label (`h-3 w-20`) + valor (`h-7 w-24`) + detalle (`h-3 w-28`).
    - `"list-row"`: fila compacta `flex items-center justify-between gap-3` con avatar `size-9 rounded-full`, 2 líneas texto y métrica derecha `h-5 w-14`.

#### 7. `frontend/src/App.tsx` (QueryClientProvider + Router Lazy + Suspense)
- **Providers raíz**:
  - `<MotionConfig reducedMotion="user">` (`motion/react`).
  - `<QueryClientProvider client={queryClient}>` (`@tanstack/react-query`) con `defaultOptions.queries`: `{ staleTime: 30_000, gcTime: 5 * 60_000, retry: 1, refetchOnWindowFocus: false }`.
  - `<BrowserRouter>` (`react-router-dom`).
- **Rutas `React.lazy` + `<Suspense>`**:
  - Layout padre `<Route element={<AppShell />}>` envolviendo `<Suspense fallback={<div className="space-y-3"><SkeletonCard variant="match" count={3} /></div>}>`:
    - `/` → `lazy(() => import("@/pages/HomePage"))`
    - `/football` → `lazy(() => import("@/pages/FootballPage"))`
    - `/nba` → `lazy(() => import("@/pages/NbaPage"))`
    - `/reports` → `lazy(() => import("@/pages/ReportsPage"))`
    - `/players` → `lazy(() => import("@/pages/PlayersPage"))`
    - `/simulator` → `lazy(() => import("@/pages/SimulatorPage"))`
    - `/standings` → `lazy(() => import("@/pages/StandingsPage"))`
    - `*` → `<Navigate to="/" replace />`
  - En la ejecución de F1 se crean stubs mínimos de cada página en `frontend/src/pages/*.tsx` para validar navegación, lazy chunks y `npx tsc --noEmit` antes de construir F2A–F2E.
- [x] F2A: `HomePage` (`/api/overview/welcome`, `/api/leagues`)

### F2A — `frontend/src/pages/HomePage.tsx` (Hub de Inicio)
- **Queries (`@tanstack/react-query`)**:
  - `["overview-welcome"]` → `getWelcomeOverview()` (`WelcomeOverviewResponse`, `tz` automático).
  - `["leagues"]` → `getLeagues()` (`LeagueItem[]`, `staleTime: 10 * 60_000`).
- **Componentes F1 reutilizados**:
  - `HorizontalChipBar` (`@/components/shared/HorizontalChipBar`): props `{ items, selectedId, onSelect, ariaLabel }`.
  - `RecentMatchesAccordion` (`@/components/shared/RecentMatchesAccordion`): props `{ matches, title }`.
  - `SkeletonCard` (`@/components/shared/SkeletonCard`) para estado `isPending`.
- **Estructura y mapeo exacto a `types/api.ts`**:
  - **KPIs rápidos (`overview.stats`)**: tira compacta 3 columnas (`leagues_playing_today`, `live_now`, `curated_picks_count`) en `font-mono tabular-nums`, más fecha local `overview.today` y botón refrescar (`min-h-11`, ejecuta `getWelcomeOverview({ refresh: true })`).
  - **Carril de ligas activas (`HorizontalChipBar`)**: construido a partir de `overview.leagues` + `overview.nba` (ordenados priorizando `live_count > 0`, luego `today_count > 0`, luego `upcoming_count > 0`, cruzando metadata de `LeagueItem` cuando aplica):
    - `ChipItem`: `{ id: lg.code, label: lg.name, badge: lg.live_count > 0 ? "LIVE" : lg.today_count || lg.upcoming_count }`, prefijado por chip `"ALL"` (`Todas`) para filtrar localmente o acción directa de salto a `/football?league={code}` / `/nba`.
  - **Filtros de Top Picks (estado local)**:
    - **Deporte**: `HorizontalChipBar` con `all` (`Todos`), `football` (`Fútbol`), `nba` (`NBA`) filtrando `pick.sport`.
    - **Perfil**: chips `all` (`Todos`), `anchor` (`Base`), `sweet_spot` (`Equilibrado`), `value_upside` (`Valor`) filtrando `pick.pick_role`.
    - **Mercado**: chips dinámicos construidos desde `Set(picks.map(p => p.category))` (`Resultado`, `Goles`, `Córners`, `Tarjetas`, `1er Tiempo`, `Moneyline`, `Hándicap`, `Total`, `1ra Mitad`).
  - **Tarjetas apilables de `CuratedPick`** (`grid grid-cols-1 gap-3 md:grid-cols-2`):
    - Cabecera: `Badge` de `league_name` + `category`, estado (`status_state === "in"` badge LIVE) y `confidence_label`.
    - Enfrentamiento: `formatMatchup(pick.home_team, pick.away_team)` (siempre `vs`, nunca `@`).
    - Bloque principal: `pick.selection`, `pick.market_label`, probabilidad `pick.probability_pct`, momio decimal `formatDecimalOdd(pick.fair_odd)`, momio americano `formatAmericanOdd(null, pick.fair_odd)` y `edge_pct` (si `!== null`) en `font-mono tabular-nums`.
    - Contexto: `pick.rationale`, chips `pick.evidence_tags` y `pick.context_tag`.
    - Evidencia reciente: `<RecentMatchesAccordion matches={pick.recent_matches} title={pick.trend_label} />`.
  - **Bloques secundarios opcionales**: si `overview.tomorrow_picks.length > 0`, sección `Adelanto de mañana`; si `overview.recommended_parlays.length > 0`, tarjetas compactas de `RecommendedParlay` (`title`, `profile`, `combined_probability_pct`, `estimated_odd`, `legs` con `formatMatchup(leg.home_team, leg.away_team)`).

- [x] F2B: `FootballPage` (`/api/matches/predictions`)

### F2B — `frontend/src/pages/FootballPage.tsx` + `frontend/src/components/football/MatchCard.tsx`
- **Queries (`@tanstack/react-query`)**:
  - `["leagues"]` → `getLeagues()` (`LeagueItem[]`) para las 11 ligas (`PL, CL, PD, SA, BL1, EL, FL1, ECL, DED, PPL, MX`).
  - `["football-predictions", leagueCode, fromDate, toDate, includeAbsences, includeFinishedToday]` → `getMatchPredictions(params)` (`MatchPredictionsResponse`) con `placeholderData: keepPreviousData` (evita parpadeos al cambiar liga o fecha).
  - Lee/sincroniza `?league=` vía `useSearchParams()` para soportar deep-links desde `HomePage` y `StandingsPage`.
- **Controles superiores Mobile-First (`FootballPage.tsx`)**:
  - `HorizontalChipBar` de las 11 ligas (`items` desde `LeagueItem[]`, `selectedId={leagueCode}`, `onSelect`).
  - Selector de fecha en fila compacta: chips rápidos (`Hoy`, `Mañana`, `Próximos`) + botón táctil `Calendario` (`min-h-11 min-w-11`) que abre `ResponsiveSheet` con:
    - Inputs nativos `<input type="date" className="min-h-11 ...">` para `from_date` y `to_date`.
    - Toggles `include_absences` (default `true`) e `include_finished_today` (default `false`).
  - Estado vacío inteligente: si `data.matches.length === 0` y `data.next_available_date`, tarjeta con botón `min-h-11` `"Ver jornada del {next_available_date}"` que aplica esa fecha.
  - Estado cargando: grid de `SkeletonCard` (solo en primera carga; al cambiar filtros con `isPlaceholderData`, indicador sutil sin vaciar tarjetas).
- **Componente `frontend/src/components/football/MatchCard.tsx`**:
  - **Props**: `{ match: MatchReport; onOpenDetails: (match: MatchReport) => void }`.
  - **Cabecera**: `match.stage`, hora/fecha (`match.local_date` / `match.date`), estado (`status_state === "in"` con `live_progression.display_clock` + marcador `live_progression.score.display`; `status_state === "post"` con `final_score.display`), enfrentamiento `formatMatchup(match.home_team, match.away_team)` (`vs`), `elo_ratings.home`/`away` (`tabular-nums`) y rachas `team_forms.home`/`away`.
  - **Probabilidades 1X2**: `<ProbabilityBar1X2 probabilities={match.prediction.probabilities_1x2} homeLabel={match.short_names.home} awayLabel={match.short_names.away} showFairOdds />` + `expected_goals` (`home`, `away`, `total`) en `font-mono tabular-nums`.
  - **Pick Destacado (`match.recommended_picks[0]`)**: tarjeta interna resaltada con `selection`, `market_label`, `probability_pct`, `formatDecimalOdd(fair_odd)`, `formatAmericanOdd(american_odd, fair_odd)`, `confluence_score`, badge `Oficial` si `is_official` y `evidence_tags`.
  - **Acordeón `Ver Picks`**: botón desplegable `min-h-11` que lista todos los `match.recommended_picks` (y si `status_state === "post"` con `settled_picks`, muestra `settled_picks` + resumen `picks_summary` won/lost/pending). Cada pick incluye `<RecentMatchesAccordion matches={pk.recent_matches ?? []} title={pk.trend_label} />`.
  - **Botón `Detalles` (`min-h-11`)**: dispara `onOpenDetails(match)`.
- **`ResponsiveSheet` de Detalles (`FootballPage.tsx`, controlado por `selectedMatch: MatchReport | null`)**:
  - Título: `formatMatchup(selectedMatch.home_team, selectedMatch.away_team)`; subtítulo: `selectedMatch.league_name` + `selectedMatch.venue`.
  - `<Tabs>` (`@/components/ui/tabs`) con:
    - **Tab `Bajas WAR` (`absences_impact`)**: comparativa `full_strength_xg` vs `adjusted_xg`, deltas `xg_deltas` (`xg_home_delta`, `xg_away_delta`, `corners_home_delta`, `corners_away_delta`), `probability_shifts_pp` (`home_win_pp`, `draw_pp`, `away_win_pp`) y listas `home_absences` / `away_absences` (`name`, `position`, `status`, `reason`, `xg_attack_impact`, `xga_defense_impact`).
    - **Tab `H2H` (`h2h`)**: `summary_short`, `insight`, balance `home_team_wins`/`draws`/`away_team_wins`, `avg_total_goals`, `over_2_5_rate`, `btts_rate`, `blend_weight_pct`, `xg_impact`, y lista `h2h.recent_matches` usando `formatMatchup(m.home_team, m.away_team)` + `m.score` + `m.date`.
    - **Tab `Mercados`** (compacto opcional): líneas `corners.total_lines`, `cards.card_lines` + `cards.referee` (`name`, `strictness`, `rigor_index`), y `prediction.goals_markets` (`over_2_5_pct`, `btts_yes_pct`).

- [x] F2C: `NbaPage` (`/api/nba/games`)

### F2C — `frontend/src/pages/NbaPage.tsx` + `frontend/src/components/nba/NbaGameCard.tsx`
- **Query (`@tanstack/react-query`)**:
  - `["nba-games", fromDate, toDate, includeFinishedToday]` → `getNbaGames(params)` (`NbaGamesResponse`, `tz` automático) con `placeholderData: keepPreviousData`.
- **Controles superiores (`NbaPage.tsx`)**:
  - Filtro de fecha con `HorizontalChipBar` (`Hoy`, `Mañana`, `Próximos`) + botón `Calendario` (`min-h-11`) abriendo `ResponsiveSheet` con `<input type="date">` (`from_date`, `to_date`) y toggle `include_finished_today`.
  - Tira meta compacta: `total_games`, `live_games_count` y `league_avg_points` (`font-mono tabular-nums`).
  - Grid de tarjetas: `grid grid-cols-1 gap-3 md:grid-cols-2` (`SkeletonCard` durante carga).
- **Componente `frontend/src/components/nba/NbaGameCard.tsx`**:
  - **Props**: `{ game: NbaGame; leagueAvgPoints: number; isHomeB2B?: boolean; isAwayB2B?: boolean; onOpenSplits: (game: NbaGame) => void }`.
  - **Nota de contrato inmutable (B2B y splits)**: FastAPI no expone un booleano `is_b2b` directo en `NbaGame`; `NbaPage` lo infiere de forma determinista comparando `game.local_date` contra el día anterior en `game.analysis.picks[].recent_matches` (o partidos de la ventana consultada) para mostrar badge `B2B` en el equipo fatigado sin tocar el backend.
  - **Cabecera y enfrentamiento**: estado (`pre` / `in` con `live.detail`, `live.display_clock`, `live.home_score - live.away_score` / `post`), enfrentamiento `formatMatchup(game.home.name ?? game.home.short ?? "Local", game.away.name ?? game.away.short ?? "Visita")` (**siempre `vs`, nunca `@`**), récords `home.record` / `away.record`, badges `B2B` y chips de splits ofensivo/defensivo (`ratings.home_off` / `home_def`, `away_off` / `away_def` vs `leagueAvgPoints`).
  - **Proyección marcador / total**: `analysis.projected_score` (`home`, `away`, `total`) y `analysis.expected_margin` en `font-mono tabular-nums`.
  - **Mercados clave**:
    - **Moneyline**: `analysis.win_probability` (`home_pct`, `away_pct`, `formatDecimalOdd`/`formatAmericanOdd` sobre `home_odd`/`away_odd`) con barra bicomponente Home vs Away.
    - **Hándicap y Total**: `analysis.spread` (`home_line`, `home_cover_pct`, `away_cover_pct`) y `analysis.total` (`line`, `over_pct`, `under_pct`, `over_odd`, `under_odd`).
  - **Picks + Evidencia reciente**: picks en `game.analysis.picks` (`selection`, `market`, `probability_pct`, `formatDecimalOdd(fair_odd)`, `formatAmericanOdd(american_odd, fair_odd)`, `confluence_score`, `is_official`) con `<RecentMatchesAccordion matches={pick.recent_matches} title={pick.trend_label ?? pick.market} />`.
  - **Botón `Splits y 1H` (`min-h-11`)**: dispara `onOpenSplits(game)`.
- **`ResponsiveSheet` de Splits (`NbaPage.tsx`, controlado por `selectedGame: NbaGame | null`)**:
  - Comparativa de ratings (`home_off`, `home_def`, `away_off`, `away_def`, diferencial neto frente a `league_avg_points`), récords y `venue`.
  - Proyecciones de **1ra Mitad (`analysis.first_half`)**: `expected_margin`, `expected_total`, `win_probability` (`home`/`away` formateados con `formatProbability`), `spread` (`home_line`, `home_cover`) y `total` (`line`, `over`, `under`).
  - Detalle completo de todos los `analysis.picks` con `spec`, `pick_profile` y `RecentMatchesAccordion`.

- [x] F2D: `ReportsPage` (`/api/reports/picks` + Recharts)

### F2D — `frontend/src/pages/ReportsPage.tsx` (Rendimiento, Calibración e Historial)
- **Queries y extensión menor de `apiClient.ts` / `types/api.ts`**:
  - `["reports-picks", sport, league, days]` → `getPicksReport({ sport, league, days, auto_settle: true })` (`PicksReportResponse`).
  - Agregar soporte opcional `headers?: Record<string, string>` a `ApiFetchOptions` en `apiClient.ts`, más tipos `CapturePicksResponse` (`{ football_matches_seen: number; nba_games_seen: number; ledger_total: number }`) y mutaciones `captureTodayPicks(token)` (`POST /api/reports/capture`) y `settlePendingPicks(token)` (`POST /api/reports/settle`) enviando `Authorization: Bearer ${token}`.
- **Controles de filtro**:
  - `HorizontalChipBar` de deporte (`all`, `football`, `nba`), selector de ventana (`days`: `7`, `30`, `90`, `all`) y filtro de liga derivado de `data.by_league`.
- **KPIs (`data.summary`)**:
  - Grid `grid-cols-2 gap-3 md:grid-cols-4`, todos los números en `font-mono tabular-nums`:
    1. **Acierto (`hit_rate`)**: `{hit_rate}%` + `{won}W - {lost}L` (`graded` resueltos, `pending` pendientes).
    2. **ROI (`roi_pct`)**: signo explícito `+/-` + `net_units` (`u`).
    3. **Racha (`streak`)**: `summary.streak` + `summary.matches` partidos.
    4. **Prob. Media (`avg_predicted_probability`)**: contraste rápido contra `hit_rate`.
- **2 Gráficas Recharts (`recharts`, siempre dentro de `<ResponsiveContainer width="100%" height={220}>` en contenedores `min-w-0 w-full`)**:
  1. **ROI / Balance Acumulado** (`AreaChart` / `LineChart`): serie diaria derivada de `data.trend` (`date`, `won`, `lost`) computando acierto y evolución acumulada día a día (con tooltip estilizado dark/light y ejes `tabular-nums`).
  2. **Calibración del Modelo** (`BarChart` agrupado): serie derivada de `data.by_confidence` (`ReportAggregateRow[]`) comparando `avg_probability` (esperado %) vs `hit_rate` (real %).
- **Desglose por segmento**:
  - `<Tabs>` (`Deporte` → `by_sport`, `Categoría` → `by_category`, `Confianza` → `by_confidence`, `Liga` → `by_league`) renderizando filas compactas (`key`, `won`/`lost`/`pending`, `hit_rate`, `avg_probability` en `tabular-nums`).
- **Historial filtrable (`data.matches` + filtro por estado `all | won | lost | pending | void`)**:
  - **Móvil (`md:hidden`)**: tarjetas apilables por partido (`formatMatchup(m.home, m.away)`, `m.league`, `m.date`, badges `won`/`lost`/`pending`, y lista de `m.picks` con `selection`, `probability_pct`, `formatDecimalOdd(fair_odd)`, `status`, `result_note`).
  - **Desktop (`hidden md:block`)**: tabla estructurada sin scroll horizontal con las mismas columnas y `tabular-nums`.
- **Controles administrativos ocultos por seguridad**:
  - Evaluar `const adminEnabled = import.meta.env.VITE_ENABLE_ADMIN_CONTROLS === "true"`.
  - Si `adminEnabled` es `false` (por defecto), **NO renderizar** botones ni sección de `capture` / `settle`.
  - Si `adminEnabled` es `true`, mostrar barra colapsada que solicita/verifica un Bearer token (`sessionStorage` o input controlado, nunca hardcodeado en el bundle); los botones `Capturar Hoy` (`POST /api/reports/capture`) y `Liquidar Pendientes` (`POST /api/reports/settle`) solo se habilitan con token no vacío e invalidan `["reports-picks"]` al completar.

- [x] F2E: `PlayersPage`, `SimulatorPage`, `StandingsPage`

### F2E — Páginas Secundarias Lazy (`Drawer Más` + Desktop Nav)

#### 1. `frontend/src/pages/PlayersPage.tsx` (`/api/players/leaders`)
- **Queries**:
  - `["leagues"]` → `getLeagues()` (`LeagueItem[]`).
  - `["player-leaders", leagueCode, includeAbsences]` → `getPlayerLeaders({ league_code: leagueCode, include_absences: includeAbsences })` (`PlayerLeadersResponse`, `tz` automático) con `placeholderData: keepPreviousData`.
- **UI Mobile-First**:
  - `HorizontalChipBar` para seleccionar liga + toggle `include_absences` (`min-h-11`).
  - `<Tabs>` para los 3 rankings: `Goleadores` (`data.goalscorers`), `Tiros a Puerta` (`data.shots_on_target`), `Tarjetas` (`data.card_candidates`).
  - Cada `PlayerLeaderItem` renderizado como tarjeta compacta en móvil / fila tabular en desktop (`min-h-11` clicable): `name`, `short_team`, `position`, badge `Pen.` si `is_active_penalty_taker`, `normalizeMatchup(item.matchup)` (`vs`), y métrica principal según tab en `font-mono tabular-nums`:
    - Goleadores: `goalscoring.anytime_pct`, `xg`, `formatDecimalOdd(anytime_fair_odd)`.
    - Tiros a Puerta: `shooting.expected_sot`, `sot_1plus_pct`, `sot_2plus_pct`.
    - Tarjetas: `discipline.card_pct`.
  - Tap en jugador abre `ResponsiveSheet` con el desglose completo de `goalscoring` (`xg`, `anytime_pct`, `first_scorer_pct`, `brace_2plus_pct`), `shooting` (`expected_shots`, `expected_sot`, `sot_1plus_pct`/`fair_odd`, `sot_2plus_pct`/`fair_odd`, `shots_3plus_pct`), `discipline` y `expected_minutes`.

#### 2. `frontend/src/pages/SimulatorPage.tsx` (`POST /api/simulate`)
- **Mutación (`@tanstack/react-query`)**:
  - `useMutation({ mutationFn: (payload: SimulateCustomRequest) => simulateMatch(payload) })` retornando `SimulateCustomResponse`.
- **Formulario Mobile-First (targets táctiles `>= 44x44px`)**:
  - Inputs con `min-h-11` (`grid grid-cols-1 sm:grid-cols-2 gap-3`):
    - `home_team`, `away_team` (texto requerido; opcionalmente presets rápidos).
    - `lambda_home`, `mu_away` (`number`, `step="0.05"`, rango `0.06..8.0`, defaults `1.65` / `1.15`).
    - Sección avanzada colapsable/expandible: `corners_home` (`5.6`, `0.6..16.0`), `corners_away` (`4.5`, `0.6..16.0`), `cards_home` (`2.0`, `0.2..8.0`), `cards_away` (`2.2`, `0.2..8.0`), `simulations` (chips rápidos `1000`, `10000`, `50000` o input `100..100000`, default `10000`).
  - Botón submit ancho completo en móvil (`min-h-11 w-full sm:w-auto`).
- **Resultados Monte Carlo (`SimulateCustomResponse`)**:
  - Título `normalizeMatchup(result.match)` + badge `simulations_run` simulaciones (`tabular-nums`).
  - `<ProbabilityBar1X2>` mapeando `empirical_probabilities` (`home_win`, `home_win_pct`, `draw`, `draw_pct`, `away_win`, `away_win_pct`, `fair_odds` calculados o `showFairOdds={false}`).
  - Tarjetas KPI (`grid-cols-2 gap-3`): `expected_points_xPTS` (`home`/`away`) y `average_goals_simulated` (`home`/`away`).
  - Mercados secundarios (`simulated_secondary_markets`): `avg_total_corners`, `corners_over_9_5_pct`, `avg_total_cards`, `cards_over_4_5_pct`, `over_2_5_goals_pct`, `btts_yes_pct`.
  - Cobertura de hándicap (`handicap_spread_coverage`): `formatProbability(home_minus_1_5)` y `formatProbability(home_plus_0_5)` en `font-mono tabular-nums`.

#### 3. `frontend/src/pages/StandingsPage.tsx` (`GET /api/standings/{league_code}`)
- **Extensión de contrato en `types/api.ts` y `apiClient.ts`** (sin renombrar claves del router `leagues.py` → `open_sports_gateway.get_standings`):
  - `StandingsRow`: `{ position: number; team: { name: string; shortName?: string }; playedGames: number; won: number; draw: number; lost: number; points: number; goalsFor: number; goalsAgainst: number; goalDifference: number; form: string | null }`.
  - `StandingsResponse`: `{ competition: { code: string; name: string }; season: string; standings: Array<{ stage: string; type: string; table: StandingsRow[] }>; is_demo_data: boolean; source: string }`.
  - `getStandings(leagueCode: string, signal?: AbortSignal): Promise<StandingsResponse>` → `GET /api/standings/${encodeURIComponent(leagueCode)}`.
- **UI Mobile-First**:
  - `HorizontalChipBar` de las 11 ligas (`getLeagues()`) + cabecera con `competition.name`, `season` y `source`.
  - **Tabla compacta móvil (`< 768px`, cero overflow horizontal)**: columnas `Pos`, `Equipo` (`team.shortName ?? team.name`, `truncate`), `PJ` (`playedGames`), `DG` (`goalDifference` con `+/-`), `Pts` (`points`, negrita); cada fila es un botón/row interactivo `min-h-11` con `font-mono tabular-nums`.
  - **Tabla completa desktop (`>= 768px`)**: agrega columnas `G` (`won`), `E` (`draw`), `P` (`lost`), `GF` (`goalsFor`), `GC` (`goalsAgainst`) y pills `Forma` (`form` partido en W/D/L).
  - **Tap a `ResponsiveSheet`**: al pulsar cualquier club (`selectedRow: StandingsRow | null`), abre `ResponsiveSheet` con ficha completa (`position`, `team.name`, `playedGames`, `won`/`draw`/`lost`, `goalsFor`/`goalsAgainst`/`goalDifference`, `points`, pills visuales de `form`, y link directo `min-h-11` a `/football?league={leagueCode}`).
- [x] F3: Build embebido/desacoplado + footer legal +18 + auditoría PWA

### F3 — Integración Build Embebido/Desacoplado, Footer Legal +18 y Auditoría PWA

#### 1. Script `build:embedded` y build desacoplado (`frontend/package.json` + `frontend/vite.config.ts`)
- **Build desacoplado (Vercel / Cloudflare Pages)**:
  - Mantener `"build": "tsc -b && vite build"` generando `frontend/dist/`.
  - Consume FastAPI remoto mediante `VITE_API_BASE_URL=https://<api-domain>` (`VITE_ENABLE_ADMIN_CONTROLS` omitida o `"false"` por defecto).
- **Build embebido (servido desde FastAPI en local/monolito)**:
  - Agregar en `frontend/package.json`:
    - `"build:embedded": "tsc -b && vite build --outDir ../ogstats/presentation/web/dist --emptyOutDir"`
  - En `frontend/vite.config.ts`:
    - Asegurar `base: "/"` explícito para resolución consistente de `/assets/*`, `/sw.js` y `/manifest.webmanifest`.
    - Mantener `build.rolldownOptions.output.codeSplitting.groups` con chunks separados `recharts` y `motion`.
    - Nota Vite: `--emptyOutDir` es obligatorio cuando `outDir` está fuera de `frontend/` para limpiar hashes antiguos antes de emitir el nuevo bundle.
- **Git hygiene**: confirmar en `.gitignore` si `ogstats/presentation/web/dist/` debe ignorarse como artefacto generado (o documentar su regeneración con `npm run build:embedded`).

#### 2. Routing SPA desacoplado (`frontend/vercel.json`)
- Crear `frontend/vercel.json` para reescribir rutas SPA cliente (`/`, `/football`, `/nba`, `/reports`, `/players`, `/simulator`, `/standings`) hacia `/index.html` sin interceptar `/api/*` ni assets/PWA:
  - `rewrites`:
    - `source`: `"/((?!api/|assets/|sw\\.js|workbox-.*\\.js|registerSW\\.js|manifest\\.webmanifest|favicon\\.svg|icons/).*)"`
    - `destination`: `"/index.html"`
  - `headers`:
    - `/(sw\.js|registerSW\.js|manifest\.webmanifest|index\.html)` → `Cache-Control: no-cache`
    - `/assets/(.*)` → `Cache-Control: public, max-age=31536000, immutable`

#### 3. Mount estático seguro en `ogstats/presentation/api/app.py` (sin interceptar `/api/*`)
- **Constantes de directorios**:
  - Mantener `WEB_STATIC_DIR = Path(__file__).resolve().parent.parent / "web" / "static"` (fallback legacy).
  - Agregar `WEB_DIST_DIR = Path(__file__).resolve().parent.parent / "web" / "dist"`.
- **Orden estricto de registro en `create_app()`**:
  1. Registrar primero todos los routers de dominio (`health`, `overview`, `leagues`, `matches`, `players`, `simulator`, `nba`, `reports` — todos bajo `/api/*`) para que FastAPI resuelva `/api/*`, `/docs`, `/redoc` y `/openapi.json` antes que cualquier ruta estática.
  2. Mantener `/static` montado en `WEB_STATIC_DIR`.
  3. Detectar build React embebido: `has_embedded_spa = (WEB_DIST_DIR / "index.html").is_file()`.
  4. **Cuando `has_embedded_spa` es `True`**:
     - Si `(WEB_DIST_DIR / "assets").is_dir()`, montar `/assets` con `StaticFiles(directory=str(WEB_DIST_DIR / "assets"))`.
     - Registrar catch-all SPA al **final** de `create_app()`: `@application.get("/{full_path:path}", include_in_schema=False)` (y `/` sirviendo `WEB_DIST_DIR / "index.html"` con `Cache-Control: no-cache`):
       - **Guardia anti-intercepción `/api/*`**: si `full_path == "api"` o `full_path.startswith("api/")`, lanzar `HTTPException(status_code=404, detail="Not Found")` (nunca retornar HTML para endpoints API inexistentes).
       - **Archivos estáticos raíz de `dist/`** (`manifest.webmanifest`, `sw.js`, `registerSW.js`, `workbox-*.js`, `favicon.svg`, `icons/*`): resolver `candidate = (WEB_DIST_DIR / full_path).resolve()` verificando `candidate.is_relative_to(WEB_DIST_DIR.resolve())` (anti path-traversal) y `candidate.is_file()`:
         - `manifest.webmanifest` → `media_type="application/manifest+json"`, `Cache-Control: no-cache`.
         - `sw.js` → `media_type="application/javascript"`, `Cache-Control: no-cache`, `Service-Worker-Allowed: /`.
         - Otros archivos existentes en `dist/` → `FileResponse(candidate)`.
       - **Fallback SPA**: cualquier otra ruta cliente (`/football`, `/nba`, `/reports`, `/players`, `/simulator`, `/standings`) devuelve `FileResponse(WEB_DIST_DIR / "index.html", headers={"Cache-Control": "no-cache"})`.
  5. **Cuando `has_embedded_spa` es `False`**: conservar intactos los endpoints legacy (`/`, `/manifest.webmanifest`, `/sw.js` desde `WEB_STATIC_DIR`) sin romper desarrollo ni pruebas.

#### 4. Footer global discreto con aviso legal (`+18` / herramienta estadística informativa)
- **Ubicación**: `frontend/src/components/layout/AppShell.tsx` (renderizado al final de la columna principal, visible en todas las vistas, siempre por encima de la Bottom Tab Bar fija en móvil gracias al espacio reservado `pb-[calc(5rem+env(safe-area-inset-bottom))] md:pb-8`).
- **Estructura y clases Mobile-First**:
  - `<footer role="contentinfo" className="mx-auto mt-6 w-full max-w-6xl border-t border-border/60 px-4 pt-4 pb-[calc(5.25rem+env(safe-area-inset-bottom))] text-[11px] leading-relaxed text-muted-foreground md:pb-6">`.
  - Contenido discreto y legible en `360px–430px` (sin overflow horizontal):
    - Badge `+18` (`inline-flex shrink-0 items-center rounded border border-border bg-muted/60 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-foreground tabular-nums`).
    - Texto legal conciso: *"OGSTATS es una herramienta estadística e informativa basada en modelos cuantitativos. No es una casa de apuestas, no garantiza resultados y no constituye asesoramiento financiero. Uso exclusivo para mayores de 18 años. Juega con responsabilidad."*
    - Acción opcional discreta (`Aviso completo`, target `min-h-11` o link compacto) abriendo `ResponsiveSheet` con alcance del modelo y descargo de responsabilidad.

#### 5. Auditoría PWA y Checklist de Verificación Final
- **Instalabilidad PWA**:
  - Iconos en `frontend/public/` (`favicon.svg` + PNG `icon-192.png` y `icon-512.png` con `purpose: "any maskable"` registrados en `VitePWA.manifest.icons`) y `<link rel="apple-touch-icon">` + `<meta name="theme-color" content="#0F766E">` en `frontend/index.html`.
  - Verificar en `vite.config.ts` que `workbox` mantenga `navigateFallbackDenylist: [/^\/api\//]` y `runtimeCaching` `NetworkOnly` para `/^\/api\//` (los datos deportivos nunca se sirven desde caché obsoleta del SW).
- **Verificación de cierre F3**:
  - `cd frontend && npx tsc --noEmit && npm run build && npm run build:embedded` exit 0, confirmando chunks independientes de `recharts` y `motion` y salida en `ogstats/presentation/web/dist/`.
  - `pytest` en raíz del repo exit 0 (backend intacto + prueba de que `GET /api/health` responde JSON 200, `GET /api/no-existe` responde JSON 404 y `GET /football` responde `index.html` 200 cuando existe `dist/`).
  - Auditoría rápida móvil (`360px` y `430px`): cero overflow horizontal, targets ≥ `44x44px`, footer visible sin solaparse con Bottom Tab Bar, dark/light mode funcionales y manifest + SW registrados sin errores.
- [x] F4A: PostgreSQL (`picks_ledger.py` dual SQLite/Postgres + script migración datos)

### F4A — Persistencia Dual PostgreSQL / SQLite (`picks_ledger.py` + `scripts/migrate_sqlite_to_pg.py`)
- **Configuración y dependencias**:
  - `ogstats/core/config.py` + `.env.example`: agregar `DATABASE_URL: str = os.getenv("DATABASE_URL", "")` (compatible con Neon y Supabase, aceptando `postgres://` o `postgresql://`).
  - `requirements.txt`: agregar `psycopg[binary]>=3.2.0` y `psycopg-pool>=3.2.0`.
- **Adaptación dual en `ogstats/infrastructure/repositories/picks_ledger.py`** (cero cambios en firmas públicas ni en el JSON devuelto por `build_report()`):
  - Constructor `PicksLedger(db_path: Optional[Path] = None, database_url: Optional[str] = None)`:
    - Si `database_url` (o `os.getenv("DATABASE_URL")`) está definido y no se pasó un `db_path` explícito de test SQLite, activa backend **PostgreSQL** usando `psycopg_pool.ConnectionPool` (`min_size=1, max_size=5`, `row_factory=dict_row`, normalizando `postgres://` → `postgresql://` y `sslmode=require` cuando falte en URLs cloud).
    - Si `DATABASE_URL` está vacío (desarrollo local / CI), mantiene **SQLite local** (`data/picks_ledger.db`) sin cambios de comportamiento.
  - **Esquema PostgreSQL (`PG_SCHEMA`)** idéntico al actual de SQLite:
    - Tabla `picks` con `id BIGSERIAL PRIMARY KEY`, `match_id BIGINT NOT NULL`, `probability DOUBLE PRECISION NOT NULL`, `fair_odd DOUBLE PRECISION`, resto de columnas `TEXT`, `UNIQUE(sport, match_id, pick_key)`, e índices `idx_picks_status` y `idx_picks_sport_match(sport, match_id)`.
  - **Capa de acceso dual**:
    - Helpers internos `_fetchall`, `_fetchone`, `_execute` traduciendo placeholders (`?` → `%s`) y `INSERT OR IGNORE` (SQLite) ↔ `INSERT ... ON CONFLICT (sport, match_id, pick_key) DO NOTHING` (PostgreSQL).
    - Preservar todos los métodos y retornos exactos: `has_match`, `get_match_picks`, `record_match_picks`, `due_pending`, `set_result`, `fetch`, `get_category_calibration`, `get_category_performance`, `build_report`.
- **Script idempotente `scripts/migrate_sqlite_to_pg.py`**:
  - CLI (`--sqlite-path` default `data/picks_ledger.db`, `--database-url` default `env DATABASE_URL`, `--dry-run`).
  - Inicializa `PG_SCHEMA` (`CREATE TABLE IF NOT EXISTS`).
  - Migra filas en lotes con `INSERT INTO picks (...) VALUES (...) ON CONFLICT (sport, match_id, pick_key) DO UPDATE SET status = EXCLUDED.status, result_note = EXCLUDED.result_note, settled_at = EXCLUDED.settled_at WHERE picks.status = 'pending' AND EXCLUDED.status <> 'pending'` (100% idempotente: re-ejecuciones no duplican datos y promueven liquidaciones pendientes).
  - Imprime resumen estructurado (`sqlite_rows`, `inserted`, `updated`, `pg_total`).

- [x] F4B: Upstash Redis (`fixtures_cache.py` dual memoria/Redis con TTLs)

### F4B — Caché Compartida Upstash Redis (`fixtures_cache.py` con TTLs diferenciados y fallback local)
- **Configuración y dependencias**:
  - `ogstats/core/config.py` + `.env.example`: agregar `REDIS_URL: str = os.getenv("REDIS_URL", "")` (compatible con `rediss://` TLS de Upstash Redis).
  - `requirements.txt`: agregar `redis>=5.2.0`.
- **Adaptación dual en `ogstats/infrastructure/repositories/fixtures_cache.py`** (cero cambios en los contratos JSON de `/api/*`):
  - Constructor `FixturesCache(db_path: Optional[Path] = None, redis_url: Optional[str] = None, key_prefix: str = "ogstats:cache:")`:
    - Si `REDIS_URL` existe (y no se fuerza `db_path` aislado de tests), usa `redis.Redis.from_url(url, decode_responses=True, socket_connect_timeout=2.0, socket_timeout=2.0)`. Ante errores transitorios de red/timeout en Upstash, degrada silenciosamente al fallback local sin interrumpir requests HTTP.
    - Si `REDIS_URL` no existe, mantiene SQLite local (`data/fixtures_cache.db`) + caché L1 en memoria acotada (`max_entries=512`).
  - **Envelope JSON + TTLs diferenciados (en vivo vs futuros vs cerrados)**:
    - Almacena `{"ts": <epoch_float>, "v": <payload>}` bajo `{key_prefix}{key}` para mantener intacta la semántica de `get_fresh(key, max_age_sec)` y `get_stale(key, max_stale_sec=86400.0)` usada por `OpenSportsGateway` y `NBAService`.
    - Extender `put(key: str, value: Any, ttl_sec: Optional[int] = None, stale_ttl_sec: Optional[int] = None)` (opcional y retrocompatible) aplicando `EX` automático en Redis según el tipo de clave:
      - **En vivo / día actual (`espn_raw:*:<today>`, `nba_raw:<today>`)**: fresh `20–30s`, retención stale Redis `86400s` (24h).
      - **Futuros / próximas jornadas (`espn_raw:*:<future>`, `nba_raw:<future>`, `fd_matches:*`)**: fresh `900s` (15 min), retención stale Redis `86400s`.
      - **Boxscores cerrados (`espn_box:*`)**: fresh y `EX` Redis `604800s` (7 días).
    - Verificar que `OpenSportsGateway` y `NBAService` continúen funcionando idéntico con y sin `REDIS_URL`.

- [x] F4C: Worker/Cron (`capture` y `settle_due()` desacoplados del ciclo HTTP)

### F4C — Worker / Cron Desacoplado (`ogstats/worker.py`)
- **Nuevo módulo CLI `ogstats/worker.py`** (`python -m ogstats.worker --task [all|capture|settle] --days-ahead 1`):
  - Reutiliza las instancias compartidas de `ogstats/presentation/api/dependencies.py` (`analysis_service`, `nba_service`, `picks_ledger`, `settlement_service`) fuera del ciclo HTTP de FastAPI.
  - **Tareas reutilizables**:
    - `run_capture(days_ahead: int = 1, concurrency: int = 2, delay_sec: float = 0.35) -> Dict[str, int]`: recorre `LEAGUE_CATALOG` con semáforo conservador (`2` concurrentes + pequeña pausa entre ligas para evitar saturar o disparar 403 en ESPN) y captura NBA vía `nba_service.get_games(...)`, guardando picks pre-partido en `picks_ledger`. Devuelve `{football_matches_seen, nba_games_seen, ledger_total}` (reutilizable también por `POST /api/reports/capture` para evitar lógica duplicada).
    - `run_settle() -> Dict[str, Any]`: ejecuta `await settlement_service.settle_due()` y retorna los contadores exactos (`checked`, `won`, `lost`, `void`, `still_pending`, `failed`, `provider_blocked`).
    - `run_all()`: ejecuta `run_settle()` seguido de `run_capture()`, emite log JSON estructurado en `stdout` con duración y resultados, y termina con exit code `0` (reservando exit code `1` para errores fatales de DB/config, no para bloqueos parciales de proveedor).
  - **Control de liquidación en lecturas HTTP (`ogstats/presentation/api/routers/reports.py`)**:
    - Agregar env opcional `AUTO_SETTLE_ON_READ` (default `true` en local; en producción con cron activo se puede configurar `false` para no disparar peticiones a ESPN dentro de `GET /api/reports/picks`, manteniendo `settlement: null` sin alterar el contrato JSON de `PicksReportResponse`).
  - **Cadencia recomendada en Cloud (Railway Cron / Render Cron / Fly Machines)**:
    - `python -m ogstats.worker --task all` cada `30–60` minutos (o `settle` cada 30 min + `capture` cada 2h).

- [x] F4D: Seguridad FastAPI (CORS estricto, Bearer/Cron token en admin, Rate Limiting, `Dockerfile`)

### F4D — Seguridad FastAPI, Rate Limiting y `Dockerfile` Multi-Stage
- **Variables de entorno (`ogstats/core/config.py` + `.env.example`)**:
  - `ALLOWED_ORIGINS`: lista separada por comas (default local `"http://localhost:5173,http://127.0.0.1:5173,http://localhost:8000,http://127.0.0.1:8000"`; en producción el dominio exacto del frontend en Vercel/CF).
  - `ADMIN_TOKEN`: secreto server-side para endpoints administrativos (sin default hardcodeado).
  - `RATE_LIMIT_DEFAULT` (default `"60/minute"`) y `RATE_LIMIT_SIMULATE` (default `"10/minute"`).
- **CORS estricto (`ogstats/presentation/api/app.py`)**:
  - Reemplazar `allow_origins=["*"]` por `settings.allowed_origins_list` (parseo limpio de `ALLOWED_ORIGINS`, evitando `"*"` combinado con `allow_credentials=True`).
  - Restringir `allow_methods=["GET", "POST", "OPTIONS"]` y `allow_headers=["Content-Type", "Authorization", "X-Admin-Token"]`.
- **Protección de endpoints admin (`ogstats/presentation/api/routers/reports.py`)**:
  - Dependencia `require_admin_token` aplicada a `POST /api/reports/capture` y `POST /api/reports/settle`:
    - Exige header `X-Admin-Token` validado con `hmac.compare_digest` contra `settings.ADMIN_TOKEN` (fail-closed: `503` si `ADMIN_TOKEN` no está configurado; `401` si falta o no coincide).
    - Sincronizar en `frontend/src/lib/apiClient.ts` (cuando `VITE_ENABLE_ADMIN_CONTROLS === "true"`) el envío del header `X-Admin-Token` (manteniendo cero impacto cuando los controles admin están ocultos).
    - **Contrato JSON sin cambios** en respuestas `200` de `/api/reports/capture`, `/api/reports/settle` y `/api/reports/picks`.
- **Rate Limiting con `slowapi`**:
  - `requirements.txt`: agregar `slowapi>=0.1.9`.
  - Nuevo `ogstats/presentation/api/limiter.py`: `Limiter(key_func=get_remote_address, default_limits=[settings.RATE_LIMIT_DEFAULT], storage_uri=settings.REDIS_URL or "memory://")`.
  - En `ogstats/presentation/api/app.py`: registrar `application.state.limiter = limiter`, `SlowAPIMiddleware` y handler `RateLimitExceeded` (responde `429` JSON estándar).
  - En `ogstats/presentation/api/routers/simulator.py`: añadir `request: Request` en `POST /api/simulate` y decorar con `@limiter.limit(settings.RATE_LIMIT_SIMULATE)` (`10/minute`) sin modificar `SimulateCustomRequest` ni el JSON de salida.
  - En `ogstats/presentation/api/routers/health.py`: marcar `GET /api/health` con `@limiter.exempt` para healthchecks de plataforma.
- **`Dockerfile` multi-stage (+ `.dockerignore`) listo para Railway / Render / Fly.io**:
  - **Stage 1 (`frontend-builder`, `node:22-alpine`)**: copia `frontend/package*.json`, ejecuta `npm ci` y construye bundle estático cuando se habilita modo embebido (`ARG BUILD_FRONTEND=false`).
  - **Stage 2 (`python-builder`, `python:3.12-slim`)**: instala `requirements.txt` en `/opt/venv` con `--no-cache-dir`.
  - **Stage 3 (`runtime`, `python:3.12-slim`)**:
    - Copia `/opt/venv`, `ogstats/`, `scripts/` y assets estáticos correspondientes; ejecuta bajo usuario no-root (`ogstats`).
    - Expone `${PORT:-8000}`, define `HEALTHCHECK` contra `http://127.0.0.1:${PORT:-8000}/api/health`.
    - Arranque HTTP: `uvicorn ogstats.presentation.api.app:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips="*"` (la misma imagen sirve para el servicio Cron ejecutando `python -m ogstats.worker --task all`).
  - `.dockerignore`: excluir `.git`, `.venv`, `frontend/node_modules`, `data/*.db`, `.env`, `__pycache__`.
- **Verificación de cierre F4**:
  - `pytest` completo en local (sin `DATABASE_URL` ni `REDIS_URL`) confirmando fallbacks SQLite/memoria y contratos `/api/*` intactos.
  - Pruebas unitarias dedicadas para: auth `X-Admin-Token` (`401`/`503`/`200`), rate limit `429` en `POST /api/simulate`, CORS con origen permitido vs bloqueado, `PicksLedger` dual, `FixturesCache` dual y `ogstats/worker.py`.