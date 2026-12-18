export type PlayerStatus = "AVAILABLE" | "INJURED" | "SUSPENDED" | "DOUBTFUL";

export type PlayerPosition = "GK" | "DEF" | "MID" | "FWD";

export interface CompetitionMeta {
  code: string;
  name: string;
  region: string;
  tier_type: string;
}

export interface RecentMatchItem {
  event_id?: string | null;
  date: string;
  matchup: string;
  score: string;
  stat_label: string | null;
  result: string;
  hit: boolean | null;
  competition: string;
}

export interface PastMatchStatSplit {
  home: number;
  away: number;
}

export interface PastMatchStatsResponse {
  match_id: string;
  date: string;
  competition: string;
  home_team: string;
  away_team: string;
  final_score: string | null;
  half_time_score: string | null;
  possession: PastMatchStatSplit | null;
  shots: PastMatchStatSplit | null;
  sot: PastMatchStatSplit | null;
  corners: PastMatchStatSplit | null;
  yellow_cards: PastMatchStatSplit | null;
  red_cards: PastMatchStatSplit | null;
  available: boolean;
}

export interface EmpiricalConfluence {
  recent_hits: number;
  recent_n: number;
  recent_rate: number | null;
  h2h_hits: number;
  h2h_n: number;
  h2h_rate: number | null;
  combined_rate: number | null;
  avg_recent_goals: number | null;
  high_scoring_4plus_rate: number | null;
}

export interface LiveMatchEvent {
  minute_display: string;
  minute: number;
  event_type: "GOAL" | "PENALTY_GOAL" | "OWN_GOAL" | "RED_CARD" | "YELLOW_CARD";
  team_side: "HOME" | "AWAY";
  player_name: string;
}

export interface Probabilities1X2 {
  home_win: number;
  home_win_pct: string;
  draw: number;
  draw_pct: string;
  away_win: number;
  away_win_pct: string;
  fair_odds: {
    "1": number | null;
    X: number | null;
    "2": number | null;
  };
}

export interface PlayerProfile {
  id: string;
  name: string;
  team: string;
  position: PlayerPosition;
  expected_minutes: number;
  npxg_per_90: number;
  shots_per_90: number;
  sot_per_90: number;
  cards_per_90: number;
  penalty_order: number;
  offensive_war_xg: number;
  defensive_war_xga: number;
  corners_war: number;
  status: PlayerStatus;
  absence_reason: string | null;
}

export interface PlayerPropProjection {
  id: string;
  name: string;
  team: string;
  short_team: string;
  position: PlayerPosition;
  expected_minutes: number;
  is_active_penalty_taker: boolean;
  goalscoring: {
    xg: number;
    anytime_prob: number;
    anytime_pct: string;
    anytime_fair_odd: number | null;
    first_scorer_pct: string;
    brace_2plus_pct: string;
  };
  shooting: {
    expected_shots: number;
    expected_sot: number;
    sot_1plus_prob: number;
    sot_1plus_pct: string;
    sot_1plus_fair_odd: number | null;
    sot_2plus_prob: number;
    sot_2plus_pct: string;
    sot_2plus_fair_odd: number | null;
    shots_3plus_pct: string;
  };
  discipline: {
    card_prob: number;
    card_pct: string;
  };
}

// 1. GET /api/health
export interface HealthResponse {
  status: string;
  app: string;
  version: string;
  architecture: string;
  leagues_supported: number;
  engines: string[];
  api_configured: boolean;
  provider: string;
}

// 2. GET /api/leagues
export type LeagueCode =
  | "PL"
  | "CL"
  | "PD"
  | "SA"
  | "BL1"
  | "EL"
  | "FL1"
  | "ECL"
  | "DED"
  | "PPL"
  | "MX";

export interface LeagueItem {
  code: LeagueCode | (string & {});
  name: string;
  region: string;
  tier_type: string;
  avg_goals: number;
  avg_corners: number;
  avg_cards: number;
}

// 3. GET /api/overview/welcome
export interface WelcomeOverviewParams {
  refresh?: boolean;
  tz?: string;
}

export interface OverviewLeagueSummary {
  code: string;
  name: string;
  full_name: string;
  logo?: string | null;
  region: string;
  sport: "football" | "nba";
  tier_type: string;
  today_count: number;
  today_finished_count: number;
  live_count: number;
  upcoming_count: number;
  next_date: string | null;
}

export interface TeamComparisonSide {
  team: string;
  condition_label?: string;
  hits: number;
  total: number;
  matches: RecentMatchItem[];
}

export interface TeamComparison {
  metric_label: string;
  summary_text: string;
  home: TeamComparisonSide;
  away: TeamComparisonSide;
}

export interface ValueAlternative {
  pick_key?: string | null;
  category?: string | null;
  spec?: Record<string, unknown> | null;
  selection: string;
  market_label: string;
  probability: number;
  probability_pct: string;
  fair_odd: number;
  american_odd: number | null;
  rationale: string;
}

export interface ExpectedMarketsSummary {
  goals_total?: number | null;
  corners_total?: number | null;
  cards_total?: number | null;
}

export interface SegmentHealthSummary {
  n: number;
  hit_rate: number;
  ece: number;
  status:
    | "PROMOTE_READY"
    | "ACTIVE"
    | "KILLED_SHADOW"
    | "INSUFFICIENT_SAMPLE"
    | (string & {});
}

export interface LineLadderOption {
  id: string;
  label: string;
  probability: number;
  probability_pct: string;
  fair_odd: number | null;
  market_odd?: number | null;
  ev_pct?: number | null;
  l5_hits?: number | null;
  l5_total?: number | null;
  l10_hits?: number | null;
  l10_total?: number | null;
  is_selected?: boolean;
}

export interface SituationalSplit {
  key: "l5" | "l10" | "venue" | "h2h" | (string & {});
  label: string;
  hits: number;
  total: number;
  rate_pct: number | null;
}

export interface PreMatchContextSignal {
  impacto_bajas: "bajo" | "medio" | "alto";
  riesgo_rotacion: "bajo" | "medio" | "alto";
  nota_breve: string;
}

export interface CuratedPick {
  sport: "football" | "nba";
  league_code: string;
  league_name: string;
  league_logo?: string | null;
  match_id: number;
  home_team: string;
  away_team: string;
  home_logo?: string | null;
  away_logo?: string | null;
  date: string;
  local_date: string;
  local_time?: string | null;
  time_valid?: boolean;
  status_state: "pre" | "in" | "post" | (string & {});
  category: string;
  market_label: string;
  selection: string;
  probability: number;
  probability_pct: string;
  fair_odd: number | null;
  market_odd?: number | null;
  ev_pct?: number | null;
  bookmaker_source?: string | null;
  segment_health?: SegmentHealthSummary | null;
  line_ladder?: LineLadderOption[] | null;
  situational_splits?: SituationalSplit[] | null;
  confidence_label: string;
  curator_score: number;
  rationale: string;
  trend_dots: number[];
  trend_label: string;
  recent_matches: RecentMatchItem[];
  home_recent_matches?: RecentMatchItem[];
  away_recent_matches?: RecentMatchItem[];
  edge_pct: number | null;
  pick_role: "anchor" | "sweet_spot" | "value_upside" | (string & {}) | null;
  risk_tier?: "conservador" | "equilibrado" | "alto" | (string & {}) | null;
  pick_key?: string | null;
  spec?: Record<string, unknown> | null;
  value_score: number | null;
  empirical_confluence?: EmpiricalConfluence | null;
  evidence_tags: string[];
  expected_markets?: ExpectedMarketsSummary;
  value_alternative?: ValueAlternative | null;
  team_comparison?: TeamComparison | null;
  ai_summary?: string | null;
  ai_reason?: string | null;
  conviction_tier?: "Alta convicción" | "Estándar" | "Cautela" | (string & {}) | null;
  conviction_prob?: number | null;
  context_alert?: PreMatchContextSignal | null;
  context_tag: string;
}

export interface ParlayLeg {
  sport: "football" | "nba" | (string & {});
  league_code: string;
  league_name: string;
  match_id: number;
  home_team: string;
  away_team: string;
  category: string;
  market_label: string;
  selection: string;
  probability: number;
  probability_pct: string;
  fair_odd: number;
  pick_role: "anchor" | "sweet_spot" | "value_upside" | (string & {});
  trend_label: string;
  pick_key?: string | null;
  spec?: Record<string, unknown> | null;
  match_date?: string | null;
  risk_tier?: "conservador" | "equilibrado" | "alto" | (string & {}) | null;
  value_alternative?: ValueAlternative | null;
}

export interface RecommendedParlay {
  id: string;
  profile: "Conservador" | "Equilibrado" | "Valor" | (string & {});
  title: string;
  recommendation_copy: string;
  legs_count: number;
  combined_probability: number;
  combined_probability_pct: string;
  combined_fair_odd: number;
  estimated_odd: number;
  confidence_label: string;
  legs: ParlayLeg[];
}

export interface WelcomeOverviewResponse {
  today: string;
  tomorrow: string;
  timezone: string;
  leagues: OverviewLeagueSummary[];
  nba: OverviewLeagueSummary;
  top_picks: CuratedPick[];
  tomorrow_picks: CuratedPick[];
  recommended_parlays: RecommendedParlay[];
  stats: {
    leagues_playing_today: number;
    live_now: number;
    curated_picks_count: number;
  };
}

// 4. GET /api/matches/predictions
export interface MatchPredictionsParams {
  league_code?: string;
  include_absences?: boolean;
  from_date?: string;
  to_date?: string;
  tz?: string;
  include_finished_today?: boolean;
}

export interface MatchAbsenceItem {
  id: string;
  name: string;
  position: PlayerPosition;
  status: PlayerStatus | "BAJA SIMULADA";
  reason: string;
  weight: number;
  xg_attack_impact: number;
  xga_defense_impact: number;
}

export interface MatchRecommendedPick {
  id: string;
  category: string;
  market_label: string;
  selection: string;
  probability: number;
  probability_pct: string;
  fair_odd: number;
  american_odd: number | null;
  confidence_score: number;
  confidence_label: string;
  is_official: boolean;
  rationale: string;
  trend_dots: number[];
  trend_label: string;
  edge_pct: number | null;
  recent_matches?: RecentMatchItem[];
  home_recent_matches?: RecentMatchItem[];
  away_recent_matches?: RecentMatchItem[];
  evidence_tags: string[];
  empirical_confluence: EmpiricalConfluence;
  pick_role: "anchor" | "sweet_spot" | "value_upside" | (string & {});
  pick_profile: "anchor" | "balanced" | "plus_money" | (string & {});
  risk_tier?: "conservador" | "equilibrado" | "alto" | (string & {}) | null;
  value_score: number;
  confluence_score: number;
  confluence_breakdown: {
    elo_aligned: boolean;
    war_stable: boolean;
    empirical_aligned: boolean;
    mc_dispersion_ok: boolean;
    ledger_priority: number;
  };
  value_alternative?: ValueAlternative | null;
  team_comparison?: TeamComparison | null;
  ai_summary?: string | null;
  ai_reason?: string | null;
  conviction_tier?: "Alta convicción" | "Estándar" | "Cautela" | (string & {}) | null;
  conviction_prob?: number | null;
  context_alert?: PreMatchContextSignal | null;
}

export interface MatchSettledPick {
  id: string;
  category: string;
  market_label: string;
  selection: string;
  probability: number;
  probability_pct: string;
  fair_odd: number | null;
  market_odd?: number | null;
  ev_pct?: number | null;
  bookmaker_source?: string | null;
  segment_health?: SegmentHealthSummary | null;
  line_ladder?: LineLadderOption[] | null;
  situational_splits?: SituationalSplit[] | null;
  confidence_label: string;
  status: "won" | "lost" | "pending" | "void" | (string & {});
  result_note: string;
  source: "prematch_ledger" | "model_eval";
}

export interface MatchReport {
  id: number;
  league_code: string;
  league_name: string;
  league_logo?: string | null;
  home_logo?: string | null;
  away_logo?: string | null;
  stage: string;
  status_state: "pre" | "in" | "post" | (string & {});
  final_score: {
    home: number;
    away: number;
    display: string;
  } | null;
  final_stats: {
    possession: { home: number; away: number };
    shots: { home: number; away: number };
    sot: { home: number; away: number };
    corners: { home: number; away: number };
    yellow_cards: { home: number; away: number };
    red_cards: { home: number; away: number };
    events: LiveMatchEvent[];
  } | null;
  settled_picks: MatchSettledPick[] | null;
  picks_summary: {
    won: number;
    lost: number;
    pending: number;
    total: number;
  } | null;
  venue: string | null;
  referee_is_official: boolean;
  date: string;
  local_date: string;
  local_time?: string | null;
  time_valid: boolean;
  is_high_stakes: boolean;
  home_team: string;
  away_team: string;
  short_names: {
    home: string;
    away: string;
  };
  team_forms: {
    home: string | null;
    away: string | null;
  };
  market_odds: {
    provider: string;
    home_win?: number;
    draw?: number;
    away_win?: number;
    over_2_5?: number;
    under_2_5?: number;
  } | null;
  elo_ratings: {
    home: number;
    away: number;
    h2h_delta_home: number;
  };
  live_progression: {
    is_live: boolean;
    minute: number;
    progress_value_90: number;
    display_clock: string;
    period: number;
    phase_label: string;
    score: {
      home: number;
      away: number;
      display: string;
    };
    live_stats: {
      possession_home: number;
      possession_away: number;
      shots_home: number;
      shots_away: number;
      sot_home: number;
      sot_away: number;
      corners_home: number;
      corners_away: number;
      fouls_home: number;
      fouls_away: number;
      yellow_cards_home: number;
      yellow_cards_away: number;
      red_cards_home: number;
      red_cards_away: number;
    };
    remaining_projections: {
      xg_home: number;
      xg_away: number;
      corners_total: number;
      cards_total: number;
    };
    pre_match_1x2: Probabilities1X2;
    live_shifts_pp: {
      home_win_pp: number;
      draw_pp: number;
      away_win_pp: number;
    };
    events: LiveMatchEvent[];
  } | null;
  h2h: {
    has_history: boolean;
    matches_count: number;
    home_team_wins: number;
    draws: number;
    away_team_wins: number;
    avg_total_goals: number;
    over_2_5_rate: number;
    btts_rate: number;
    dominance_index: number;
    blend_weight: number;
    blend_weight_pct: string;
    adjusted_lambda_home: number;
    adjusted_mu_away: number;
    xg_impact: {
      home_delta: number;
      away_delta: number;
    };
    elo_h2h_delta: number;
    summary_short: string;
    insight: string;
    recent_matches: Array<{
      date: string;
      competition: string;
      home_team: string;
      away_team: string;
      home_goals: number;
      away_goals: number;
      score: string;
      outcome_for_home: "HOME" | "DRAW" | "AWAY";
    }>;
  };
  recommended_picks: MatchRecommendedPick[];
  prediction: {
    match: string;
    home_team: string;
    away_team: string;
    expected_goals: {
      home: number;
      away: number;
      total: number;
      remaining_home?: number;
      remaining_away?: number;
    };
    probabilities_1x2: Probabilities1X2;
    goals_markets: {
      over_1_5: number;
      over_1_5_pct: string;
      under_1_5?: number;
      under_1_5_pct?: string;
      over_2_5: number;
      over_2_5_pct: string;
      under_2_5: number;
      under_2_5_pct: string;
      over_3_5: number;
      over_3_5_pct: string;
      under_3_5?: number;
      under_3_5_pct?: string;
      btts_yes: number;
      btts_yes_pct: string;
      btts_no: number;
      btts_no_pct: string;
    };
    first_half?: {
      goal_share: number;
      expected_goals: {
        home: number;
        away: number;
        total: number;
      };
      probabilities_1x2: {
        home_win: number;
        draw: number;
        away_win: number;
        double_chance_1x: number;
        double_chance_x2: number;
      };
      goals_markets: {
        over_0_5: number;
        under_0_5: number;
        over_1_5: number;
        under_1_5: number;
      };
    };
    uncertainty?: {
      score_entropy: number;
      outcome_concentration: number;
    };
    top_exact_scores: Array<{
      score: string;
      home_goals: number;
      away_goals: number;
      probability: number;
      percentage: string;
    }>;
    score_matrix: number[][];
  };
  corners: {
    expected: {
      home: number;
      away: number;
      total: number;
      first_half: number;
      remaining_total?: number;
    };
    race_1x2: {
      home_more_pct: string;
      tie_pct: string;
      away_more_pct: string;
      home_minus_1_5_pct: string;
    };
    total_lines: Array<{
      line: number;
      over_prob: number;
      over_pct: string;
      under_prob: number;
      under_pct: string;
      over_fair_odd: number | null;
      under_fair_odd: number | null;
    }>;
    team_lines: {
      home_over_4_5_pct: string;
      home_over_5_5_pct: string;
      away_over_3_5_pct: string;
      away_over_4_5_pct: string;
    };
  };
  cards: {
    referee: {
      name: string;
      strictness: string;
      avg_yellows: number;
      avg_reds: number;
      rigor_index: number;
    };
    expected_cards: {
      home_yellows: number;
      away_yellows: number;
      total_yellows: number;
      total_cards: number;
      booking_points: number;
      red_card_prob_pct: string;
    };
    tension_factors: {
      is_high_stakes: boolean;
      tension_multiplier: number;
    };
    card_lines: Array<{
      line: number;
      over_prob: number;
      over_pct: string;
      under_prob: number;
      under_pct: string;
      over_fair_odd: number | null;
    }>;
    team_markets: {
      home_2plus_cards_pct: string;
      away_2plus_cards_pct: string;
      both_teams_2plus_pct: string;
    };
  };
  player_props: {
    top_goalscorers: PlayerPropProjection[];
    top_shots_on_target: PlayerPropProjection[];
    top_card_candidates: PlayerPropProjection[];
    home_players: PlayerPropProjection[];
    away_players: PlayerPropProjection[];
  };
  absences_impact: {
    include_absences: boolean;
    full_strength_1x2: Probabilities1X2;
    full_strength_xg: { home: number; away: number; total: number };
    adjusted_1x2: Probabilities1X2;
    adjusted_xg: { home: number; away: number; total: number };
    probability_shifts_pp: {
      home_win_pp: number;
      draw_pp: number;
      away_win_pp: number;
    };
    xg_deltas: {
      xg_home_delta: number;
      xg_away_delta: number;
      corners_home_delta: number;
      corners_away_delta: number;
    };
    home_absences: MatchAbsenceItem[];
    away_absences: MatchAbsenceItem[];
    active_unavailable_ids: string[];
  };
  squads: {
    home: PlayerProfile[];
    away: PlayerProfile[];
  };
}

export interface MatchPredictionsResponse {
  competition: CompetitionMeta;
  timezone: string;
  from_date: string;
  to_date: string | null;
  next_available_date: string | null;
  total_matches: number;
  live_matches_count: number;
  include_absences: boolean;
  provider_source: string;
  is_demo_data: boolean;
  matches: MatchReport[];
}

// 5. GET /api/nba/games
export interface NbaGamesParams {
  from_date?: string;
  to_date?: string;
  tz?: string;
  include_finished_today?: boolean;
}

export interface NbaPick {
  id: string;
  category: string;
  spec: {
    kind: "ml" | "spread" | "total";
    side: "home" | "away" | "over" | "under";
    line?: number;
    period?: "1h";
  };
  market: string;
  selection: string;
  probability: number;
  probability_pct: string;
  fair_odd: number | null;
  american_odd: number | null;
  pick_profile: "anchor" | "balanced" | "plus_money";
  risk_tier?: "conservador" | "equilibrado" | "alto" | (string & {}) | null;
  value_alternative?: ValueAlternative | null;
  confluence_score: number;
  is_official: boolean;
  confidence_label: string;
  trend_dots: number[] | null;
  trend_label: string | null;
  recent_matches: RecentMatchItem[];
  home_recent_matches?: RecentMatchItem[];
  away_recent_matches?: RecentMatchItem[];
  team_comparison?: TeamComparison | null;
}

export interface NbaGame {
  id: number;
  date: string;
  local_date: string;
  local_time?: string | null;
  time_valid?: boolean;
  state: "pre" | "in" | "post" | (string & {});
  venue: string | null;
  home: {
    name: string | null;
    short: string | null;
    record: string;
  };
  away: {
    name: string | null;
    short: string | null;
    record: string;
  };
  home_logo?: string | null;
  away_logo?: string | null;
  league_logo?: string | null;
  ratings: {
    home_off: number;
    home_def: number;
    away_off: number;
    away_def: number;
  };
  live: {
    home_score: number;
    away_score: number;
    period: number;
    display_clock: string;
    elapsed_minutes: number;
    detail: string;
  } | null;
  analysis: {
    projected_score: {
      home: number;
      away: number;
      total: number;
    };
    expected_margin: number;
    win_probability: {
      home: number;
      home_pct: string;
      home_odd: number | null;
      away: number;
      away_pct: string;
      away_odd: number | null;
    };
    spread: {
      home_line: number;
      home_cover_pct: string;
      away_cover_pct: string;
    };
    total: {
      line: number;
      over_pct: string;
      under_pct: string;
      over_odd: number | null;
      under_odd: number | null;
    };
    first_half: {
      expected_margin: number;
      expected_total: number;
      win_probability: {
        home: number;
        away: number;
      };
      spread: {
        home_line: number;
        home_cover: number;
      };
      total: {
        line: number;
        over: number;
        under: number;
      };
    };
    picks: NbaPick[];
  };
}

export interface NbaGamesResponse {
  timezone: string;
  from_date: string;
  to_date: string | null;
  total_games: number;
  live_games_count: number;
  league_avg_points: number;
  source: string;
  games: NbaGame[];
}

// 6. GET /api/players/leaders
export interface PlayerLeadersParams {
  league_code?: string;
  include_absences?: boolean;
  from_date?: string;
  to_date?: string;
  tz?: string;
}

export interface PlayerLeaderItem extends PlayerPropProjection {
  matchup: string;
  match_id: number;
}

export interface PlayerLeadersResponse {
  competition: CompetitionMeta;
  from_date: string;
  include_absences: boolean;
  goalscorers: PlayerLeaderItem[];
  shots_on_target: PlayerLeaderItem[];
  card_candidates: PlayerLeaderItem[];
}

// 7. POST /api/simulate
export interface SimulateCustomRequest {
  home_team: string;
  away_team: string;
  lambda_home: number;
  mu_away: number;
  corners_home?: number;
  corners_away?: number;
  cards_home?: number;
  cards_away?: number;
  simulations?: number;
}

export interface SimulateCustomResponse {
  match: string;
  simulations_run: number;
  empirical_probabilities: {
    home_win: number;
    home_win_pct: string;
    draw: number;
    draw_pct: string;
    away_win: number;
    away_win_pct: string;
  };
  expected_points_xPTS: {
    home: number;
    away: number;
  };
  average_goals_simulated: {
    home: number;
    away: number;
  };
  simulated_secondary_markets: {
    avg_total_corners: number;
    corners_over_9_5_pct: string;
    avg_total_cards: number;
    cards_over_4_5_pct: string;
    over_2_5_goals_pct: string;
    btts_yes_pct: string;
  };
  handicap_spread_coverage: {
    home_minus_1_5: number;
    home_plus_0_5: number;
  };
}

// 8. GET /api/reports/picks
export interface PicksReportParams {
  sport?: "football" | "nba";
  league?: string;
  days?: number;
  auto_settle?: boolean;
  include_shadow?: boolean;
}

export interface ReportAggregateRow {
  key: string;
  won: number;
  lost: number;
  pending: number;
  hit_rate: number | null;
  avg_probability: number;
  brier_score?: number | null;
  log_loss?: number | null;
  avg_clv_pct?: number | null;
}

export interface PicksReportResponse {
  summary: {
    total: number;
    won: number;
    lost: number;
    void: number;
    pending: number;
    graded: number;
    hit_rate: number | null;
    avg_predicted_probability: number | null;
    brier_score?: number | null;
    log_loss?: number | null;
    avg_clv_pct?: number | null;
    positive_clv_rate?: number | null;
    clv_sample_size?: number;
    net_units: number;
    roi_pct: number | null;
    streak: string;
    matches: number;
    shadow_count?: number;
  };
  segment_health?: Array<{
    sport: string;
    category: string;
    n: number;
    hit_rate: number;
    avg_pred: number;
    ece: number;
    wilson_lb_80: number;
    status:
      | "PROMOTE_READY"
      | "ACTIVE"
      | "KILLED_SHADOW"
      | "INSUFFICIENT_SAMPLE"
      | (string & {});
    reason: string;
  }>;
  won_picks: Array<{
    sport: string;
    league: string;
    match_id: number;
    home: string;
    away: string;
    date: string;
    category: string;
    market: string;
    selection: string;
    probability_pct: string;
    fair_odd: number | null;
    result_note: string | null;
    settled_at: string | null;
  }>;
  by_category: ReportAggregateRow[];
  by_league: ReportAggregateRow[];
  by_sport: ReportAggregateRow[];
  by_confidence: ReportAggregateRow[];
  trend: Array<{
    date: string;
    won: number;
    lost: number;
  }>;
  matches: Array<{
    sport: string;
    league: string;
    match_id: number;
    home: string;
    away: string;
    date: string;
    won: number;
    lost: number;
    pending: number;
    void: number;
    picks: Array<{
      category: string;
      market: string;
      selection: string;
      probability_pct: string;
      fair_odd: number | null;
      status: "won" | "lost" | "pending" | "void" | (string & {});
      result_note: string | null;
    }>;
  }>;
  settlement: {
    checked: number;
    won: number;
    lost: number;
    void: number;
    still_pending: number;
    failed: number;
    provider_blocked: boolean;
  } | null;
}

export interface CapturePicksResponse {
  football_matches_seen: number;
  nba_games_seen: number;
  ledger_total: number;
}

export interface SettlePicksResponse {
  checked: number;
  won: number;
  lost: number;
  void: number;
  still_pending: number;
  failed: number;
  provider_blocked: boolean;
}

export interface UserBetItem {
  id: number;
  sport: string;
  league: string;
  match_id: number;
  home_team: string;
  away_team: string;
  match_date: string;
  category: string;
  market: string;
  selection: string;
  pick_key?: string | null;
  result_note?: string | null;
  parlay_group_id?: string | null;
  parlay_title?: string | null;
  user_odd: number;
  stake_units: number;
  closing_odd?: number | null;
  clv_pct?: number | null;
  status: "pending" | "won" | "lost" | "void" | (string & {});
  profit_units?: number | null;
  created_at: string;
  settled_at?: string | null;
}

export interface UserParlayGroup {
  parlay_group_id: string;
  title: string;
  stake_units: number;
  combined_odd: number;
  status: "pending" | "won" | "lost" | "void" | (string & {});
  profit_units?: number | null;
  created_at?: string | null;
  legs: UserBetItem[];
}

export interface UserTrackerResponse {
  summary: {
    total: number;
    won: number;
    lost: number;
    pending: number;
    hit_rate: number | null;
    staked_units: number;
    net_units: number;
    roi_pct: number | null;
    avg_clv_pct: number | null;
    clv_sample_size: number;
  };
  bets: UserBetItem[];
  parlays?: UserParlayGroup[];
}

export interface CustomParlayBuildRequest {
  query?: string;
  sport?: "all" | "football" | "nba";
  day?: "today" | "tomorrow";
  leagues?: string[];
  legs_count?: number;
  risk_profile?: "Conservador" | "Equilibrado" | "Valor";
  include_markets?: string[];
  exclude_markets?: string[];
  include_teams?: string[];
  exclude_teams?: string[];
  min_total_odd?: number;
  max_total_odd?: number;
  min_leg_prob?: number;
  direction?: "over" | "under" | "home" | "away" | "btts";
  min_trend_hits?: number;
  avoid_high_absences?: boolean;
  min_conviction?: "Alta convicción" | "Estándar";
  exclude_match_ids?: number[];
  locked_legs?: Array<{ match_id: number; selection?: string }>;
  prefer_higher_odds?: boolean;
  current_legs?: ParlayLeg[];
  previous_filters?: Record<string, unknown>;
}

export interface CustomParlayBuildResponse {
  id: string;
  profile: string;
  title: string;
  legs: ParlayLeg[];
  alternatives: ParlayLeg[];
  combined_probability: number;
  combined_probability_pct: string;
  combined_fair_odd: number;
  estimated_odd: number;
  applied_filters: {
    sport: string;
    day?: string;
    leagues: string[];
    legs_count: number;
    risk_profile: string;
    include_markets: string[];
    exclude_markets: string[];
    include_teams?: string[];
    exclude_teams?: string[];
    min_total_odd?: number;
    max_total_odd?: number;
    min_leg_prob?: number;
    direction?: string;
    min_trend_hits?: number;
    avoid_high_absences?: boolean;
    min_conviction?: string;
    prefer_higher_odds?: boolean;
  };
  explanation: string;
  shortfall_reason?: string | null;
  bottleneck_filter?: string | null;
  suggested_relaxation?: Record<string, unknown> | null;
}

export interface AIPickSelectRequest {
  query: string;
  sport?: "all" | "football" | "nba";
  max_picks?: number;
}

export interface AIPickSelectResponse {
  picks: CuratedPick[];
  applied_filters: string[];
  reason_by_key: Record<string, string>;
  used_llm: boolean;
  pool_size: number;
}

export interface AuthUser {
  id: number;
  email: string;
  name?: string | null;
  avatar_url?: string | null;
  provider: string;
}

export interface AuthMeResponse {
  authenticated: boolean;
  user: AuthUser | null;
}
