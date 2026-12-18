"""Unit tests for all OGSTATS v2.0 Quantitative Engines."""

from datetime import date
from ogstats.core.config import LEAGUE_CATALOG
from ogstats.domain.entities import HistoricalH2HMatch, LiveMatchState, LiveMatchEvent
from ogstats.engines import (
    FootballEloEngine,
    GoalsPoissonEngine,
    CornersAnalyticsEngine,
    CardsAnalyticsEngine,
    AbsenceImpactEngine,
    PlayerPropsEngine,
    MonteCarloEngine,
    HeadToHeadEngine,
    PicksRecommendationEngine,
    LiveProgressionEngine,
    ParlayRecommendationEngine,
)
from ogstats.infrastructure.repositories.knowledge_base import StatisticalKnowledgeRepository, REFEREES


def test_elo_engine():
    elo = FootballEloEngine(base_rating=1650.0, home_advantage=64.0)
    exp_h, exp_a = elo.expected_outcome("Club A", "Club B")
    assert exp_h > exp_a
    assert abs((exp_h + exp_a) - 1.0) < 1e-6

    r_h_after, r_a_after = elo.update_match("Club A", "Club B", 3, 0)
    assert r_h_after > 1650.0
    assert r_a_after < 1650.0


def test_goals_poisson_dixon_coles():
    engine = GoalsPoissonEngine()
    pred = engine.predict_match("Athletic Club", "SS Lazio", 1.65, 1.20)
    p1 = pred["probabilities_1x2"]["home_win"]
    px = pred["probabilities_1x2"]["draw"]
    p2 = pred["probabilities_1x2"]["away_win"]
    assert abs((p1 + px + p2) - 1.0) < 0.002
    assert pred["goals_markets"]["over_1_5"] > pred["goals_markets"]["over_2_5"] > pred["goals_markets"]["over_3_5"]


def test_corners_negative_binomial():
    engine = CornersAnalyticsEngine()
    res = engine.analyze_corners(6.2, 4.4, home_win_prob=0.52, away_win_prob=0.24)
    assert res["expected"]["total"] > 9.0
    lines = res["total_lines"]
    # Over 8.5 must be strictly more probable than Over 11.5
    assert lines[0]["over_prob"] > lines[-1]["over_prob"]


def test_expected_cards_referee_rigor():
    repo = StatisticalKnowledgeRepository()
    engine = CardsAnalyticsEngine()
    home = repo.get_team_profile("Real Madrid CF", "PD")
    away = repo.get_team_profile("Athletic Club", "PD")
    meta = LEAGUE_CATALOG["PD"]

    lenient_res = engine.analyze_cards(home, away, REFEREES["clement_turpin"], meta, is_derby_or_high_stakes=False)
    strict_res = engine.analyze_cards(home, away, REFEREES["istvan_kovacs"], meta, is_derby_or_high_stakes=True)

    assert strict_res["expected_cards"]["total_cards"] > lenient_res["expected_cards"]["total_cards"]
    assert strict_res["expected_cards"]["booking_points"] > lenient_res["expected_cards"]["booking_points"]


def test_absence_impact_and_penalty_reassignment():
    repo = StatisticalKnowledgeRepository()
    abs_engine = AbsenceImpactEngine()
    props_engine = PlayerPropsEngine()
    meta = LEAGUE_CATALOG["PL"]

    arsenal = repo.get_team_profile("Arsenal FC", "PL")
    chelsea = repo.get_team_profile("Chelsea FC", "PL")

    # Full strength (no absences)
    full_rep = abs_engine.compute_adjusted_intensities(arsenal, chelsea, meta, include_absences=False)
    # Force Bukayo Saka (pen=1) and Saliba (top CB) out
    out_ids = ["ars_saka", "ars_saliba"]
    adj_rep = abs_engine.compute_adjusted_intensities(
        arsenal, chelsea, meta, unavailable_override_ids=out_ids, include_absences=True
    )

    # Arsenal missing Saka lowers Arsenal xG; missing Saliba raises Chelsea xG!
    assert adj_rep["adjusted"]["lambda_home"] < full_rep["full_strength"]["lambda_home"]
    assert adj_rep["adjusted"]["mu_away"] > full_rep["full_strength"]["mu_away"]

    # Verify penalty taker transfers from Saka (pen=1) to Odegaard (pen=2)
    props_with_saka_out = props_engine.analyze_match_players(
        arsenal, chelsea, adj_rep["adjusted"]["lambda_home"], adj_rep["adjusted"]["mu_away"], unavailable_ids=out_ids
    )
    ars_players = props_with_saka_out["home_players"]
    assert all(p["id"] != "ars_saka" for p in ars_players)
    odegaard = next(p for p in ars_players if p["id"] == "ars_odegaard")
    assert odegaard["is_active_penalty_taker"] is True

    # Verify SOT hierarchy (1+ SOT > 2+ SOT)
    for p in props_with_saka_out["top_shots_on_target"]:
        assert p["shooting"]["sot_1plus_prob"] >= p["shooting"]["sot_2plus_prob"]


def test_multi_market_monte_carlo():
    mc = MonteCarloEngine(simulations=4000, seed=99)
    res = mc.simulate("Liverpool FC", "Real Madrid CF", 1.75, 1.40, 6.4, 4.8, 2.0, 2.3, n_sims=4000)
    assert res["simulations_run"] == 4000
    assert res["simulated_secondary_markets"]["avg_total_corners"] > 7.0
    assert res["simulated_secondary_markets"]["avg_total_cards"] > 2.0


def test_h2h_engine_with_and_without_history():
    h2h_engine = HeadToHeadEngine()
    ref_d = date(2026, 11, 26)

    # 1. No past meetings -> 0% H2H blend, untouched baseline
    no_hist = h2h_engine.analyze_h2h(
        "Celta Vigo", "AFC Bournemouth", "Celta", "Bournemouth", [], 1.52, 1.31, reference_date=ref_d
    )
    assert no_hist["has_history"] is False
    assert no_hist["blend_weight"] == 0.0
    assert no_hist["adjusted_lambda_home"] == 1.52
    assert no_hist["adjusted_mu_away"] == 1.31
    assert no_hist["elo_h2h_delta"] == 0

    # 2. Strong H2H dominance (including reversed away venue wins) -> positive home boost
    past_games = [
        HistoricalH2HMatch(date="2026-03-15", competition="Premier League", home_team="Arsenal FC", away_team="Chelsea FC", home_goals=3, away_goals=0),
        HistoricalH2HMatch(date="2025-11-10", competition="Premier League", home_team="Chelsea FC", away_team="Arsenal FC", home_goals=0, away_goals=2),
        HistoricalH2HMatch(date="2025-03-16", competition="Premier League", home_team="Arsenal FC", away_team="Chelsea FC", home_goals=2, away_goals=0),
    ]
    with_hist = h2h_engine.analyze_h2h(
        "Arsenal FC", "Chelsea FC", "Arsenal", "Chelsea", past_games, 1.55, 1.20, reference_date=ref_d
    )
    assert with_hist["has_history"] is True
    assert with_hist["matches_count"] == 3
    assert with_hist["home_team_wins"] == 3
    assert with_hist["adjusted_lambda_home"] > 1.55
    assert with_hist["adjusted_mu_away"] < 1.20
    assert with_hist["elo_h2h_delta"] > 0


def test_picks_recommendation_engine():
    repo = StatisticalKnowledgeRepository()
    goals_eng = GoalsPoissonEngine()
    corners_eng = CornersAnalyticsEngine()
    cards_eng = CardsAnalyticsEngine()
    props_eng = PlayerPropsEngine()
    h2h_eng = HeadToHeadEngine()
    picks_eng = PicksRecommendationEngine()

    home = repo.get_team_profile("Arsenal FC", "PL")
    away = repo.get_team_profile("Chelsea FC", "PL")
    meta = LEAGUE_CATALOG["PL"]
    h2h_rep = h2h_eng.analyze_h2h(
        home.name, away.name, home.short_name, away.short_name, repo.get_h2h_history(home.name, away.name), 1.85, 1.05
    )
    pred = goals_eng.predict_match(home.name, away.name, h2h_rep["adjusted_lambda_home"], h2h_rep["adjusted_mu_away"])
    corners = corners_eng.analyze_corners(6.4, 4.1, pred["probabilities_1x2"]["home_win"], pred["probabilities_1x2"]["away_win"])
    cards = cards_eng.analyze_cards(home, away, REFEREES["michael_oliver"], meta)
    props = props_eng.analyze_match_players(home, away, 1.85, 1.05, [])

    picks = picks_eng.generate_match_picks(
        home.name, away.name, home.short_name, away.short_name,
        home.elo_rating, away.elo_rating, pred, corners, cards, props, h2h_rep, {}
    )
    assert len(picks) >= 3
    categories = {p["category"] for p in picks}
    assert len(categories) >= 3
    for pk in picks:
        assert pk["fair_odd"] > 1.0
        assert pk["selection"]
        assert pk["rationale"]


def test_live_progression_engine_conditional_state():
    repo = StatisticalKnowledgeRepository()
    goals_eng = GoalsPoissonEngine()
    corners_eng = CornersAnalyticsEngine()
    cards_eng = CardsAnalyticsEngine()
    live_eng = LiveProgressionEngine()

    home = repo.get_team_profile("Athletic Club", "EL")
    away = repo.get_team_profile("SS Lazio", "EL")
    meta = LEAGUE_CATALOG["EL"]

    pre_pred = goals_eng.predict_match(home.name, away.name, 1.55, 1.25)
    pre_corners = corners_eng.analyze_corners(5.8, 4.4, pre_pred["probabilities_1x2"]["home_win"], pre_pred["probabilities_1x2"]["away_win"])
    pre_cards = cards_eng.analyze_cards(home, away, REFEREES["szymon_marciniak"], meta)

    live_state = LiveMatchState(
        is_live=True,
        minute=55,
        display_clock="55'",
        period=2,
        phase_label="2ª Parte",
        home_score=1,
        away_score=0,
        possession_home=54.0,
        possession_away=46.0,
        shots_home=10,
        shots_away=4,
        sot_home=4,
        sot_away=1,
        corners_home=4,
        corners_away=2,
        fouls_home=6,
        fouls_away=9,
        yellow_cards_home=1,
        yellow_cards_away=2,
        red_cards_home=0,
        red_cards_away=1,
        events=[
            LiveMatchEvent(minute_display="19'", minute=19, event_type="GOAL", team_side="HOME", player_name="O. Sancet"),
            LiveMatchEvent(minute_display="38'", minute=38, event_type="RED_CARD", team_side="AWAY", player_name="M. Gila"),
        ],
    )

    bundle = live_eng.compute_live_progression(home.name, away.name, live_state, pre_pred, pre_corners, pre_cards)
    lp = bundle["live_progression"]
    live_pred = bundle["prediction"]

    assert lp["is_live"] is True
    assert lp["progress_value_90"] == 55
    assert lp["score"]["display"] == "1 - 0"
    assert live_pred["probabilities_1x2"]["home_win"] > pre_pred["probabilities_1x2"]["home_win"]
    assert lp["live_shifts_pp"]["home_win_pp"] > 15.0
    for sc in live_pred["top_exact_scores"]:
        assert sc["home_goals"] >= 1
    assert bundle["corners"]["expected"]["total"] > 6.0


def test_timezone_date_projection():
    from ogstats.core.timezone import canonical_tz_name, utc_iso_to_user_date

    # Liga MX late-night match: 2026-11-30T03:00Z is Nov 29 in Mexico City (UTC-6), Nov 30 in Madrid (UTC+1)
    assert canonical_tz_name("America/Mexico_City") == "America/Mexico_City"
    assert canonical_tz_name("Invalid/Zone_XYZ") != "Invalid/Zone_XYZ"

    mx_date = utc_iso_to_user_date("2026-11-30T03:00Z", "America/Mexico_City")
    es_date = utc_iso_to_user_date("2026-11-30T03:00Z", "Europe/Madrid")
    utc_date = utc_iso_to_user_date("2026-11-30T03:00Z", "UTC")

    assert mx_date.isoformat() == "2026-11-29"
    assert es_date.isoformat() == "2026-11-30"
    assert utc_date.isoformat() == "2026-11-30"


def test_picks_sweet_spot_line_escalation_psg_case():
    repo = StatisticalKnowledgeRepository()
    goals_eng = GoalsPoissonEngine()
    corners_eng = CornersAnalyticsEngine()
    cards_eng = CardsAnalyticsEngine()
    props_eng = PlayerPropsEngine()
    picks_eng = PicksRecommendationEngine()

    home = repo.get_team_profile("Paris Saint-Germain", "FL1")
    away = repo.get_team_profile("Olympique Lyonnais", "FL1")
    meta = LEAGUE_CATALOG["FL1"]

    # High-scoring expectation (>= 3.40 xG) + 3/5 recent games >= 4 goals + high H2H
    pred = goals_eng.predict_match(home.name, away.name, 2.35, 1.15)
    assert "under_3_5" in pred["goals_markets"]
    assert "under_3_5_pct" in pred["goals_markets"]

    corners = corners_eng.analyze_corners(6.2, 4.3, pred["probabilities_1x2"]["home_win"], pred["probabilities_1x2"]["away_win"])
    cards = cards_eng.analyze_cards(home, away, REFEREES["clement_turpin"], meta)
    props = props_eng.analyze_match_players(home, away, 2.35, 1.15, [])

    h_rec = [
        {"date": "2026-11-20", "home_team": "PSG", "away_team": "Lens", "home_goals": 4, "away_goals": 1, "result": "W"},
        {"date": "2026-11-15", "home_team": "Nice", "away_team": "PSG", "home_goals": 1, "away_goals": 3, "result": "W"},
        {"date": "2026-11-08", "home_team": "PSG", "away_team": "Lille", "home_goals": 3, "away_goals": 1, "result": "W"},
        {"date": "2026-11-01", "home_team": "Brest", "away_team": "PSG", "home_goals": 0, "away_goals": 2, "result": "W"},
        {"date": "2026-10-25", "home_team": "PSG", "away_team": "Monaco", "home_goals": 2, "away_goals": 1, "result": "W"},
    ]
    h2h_rep = {
        "has_history": True,
        "matches_count": 3,
        "home_team_wins": 2,
        "draws": 1,
        "away_team_wins": 0,
        "avg_total_goals": 3.67,
        "recent_matches": [
            {"date": "2026-04-12", "home_team": "PSG", "away_team": "Lyon", "home_goals": 4, "away_goals": 1},
            {"date": "2025-12-14", "home_team": "Lyon", "away_team": "PSG", "home_goals": 2, "away_goals": 2},
            {"date": "2025-04-20", "home_team": "PSG", "away_team": "Lyon", "home_goals": 2, "away_goals": 0},
        ],
    }

    picks = picks_eng.generate_match_picks(
        home.name, away.name, home.short_name, away.short_name,
        home.elo_rating, away.elo_rating, pred, corners, cards, props, h2h_rep, {},
        home_recent_games=h_rec, away_recent_games=[],
    )
    goal_picks = [p for p in picks if p["category"] == "Goles"]
    assert len(goal_picks) == 1
    gp = goal_picks[0]
    assert gp["selection"] != "Más de 1.5 Goles"
    assert gp["selection"] in ("Más de 2.5 Goles", "Más de 3.5 Goles", "Ambos Equipos Marcan: Sí")
    assert gp["pick_role"] in ("sweet_spot", "anchor", "value_upside")
    assert isinstance(gp["value_score"], float)
    assert gp["empirical_confluence"]["avg_recent_goals"] >= 3.0


def test_parlay_recommendation_engine():
    engine = ParlayRecommendationEngine()

    # Empty or insufficient pool -> []
    assert engine.build_parlays([]) == []
    assert engine.build_parlays([
        {"match_id": 101, "status_state": "pre", "probability": 0.70, "fair_odd": 1.43, "selection": "Pick A"}
    ]) == []

    # Live ("in") picks must be excluded
    pool = [
        {"sport": "football", "league_code": "PL", "league_name": "Premier League", "match_id": 1, "home_team": "Arsenal", "away_team": "Everton", "status_state": "in", "category": "Goles", "market_label": "Total", "selection": "Más de 2.5 Goles", "probability": 0.72, "probability_pct": "72.0%", "fair_odd": 1.39, "pick_role": "anchor", "value_score": 82.0},
        {"sport": "football", "league_code": "PL", "league_name": "Premier League", "match_id": 2, "home_team": "Liverpool", "away_team": "Wolves", "status_state": "pre", "category": "Resultado", "market_label": "1X2", "selection": "Victoria Liverpool", "probability": 0.74, "probability_pct": "74.0%", "fair_odd": 1.35, "pick_role": "anchor", "value_score": 84.0},
        {"sport": "football", "league_code": "PD", "league_name": "LaLiga", "match_id": 3, "home_team": "Real Madrid", "away_team": "Getafe", "status_state": "pre", "category": "Goles", "market_label": "Total", "selection": "Más de 2.5 Goles", "probability": 0.66, "probability_pct": "66.0%", "fair_odd": 1.52, "pick_role": "sweet_spot", "value_score": 86.0},
        {"sport": "football", "league_code": "FL1", "league_name": "Ligue 1", "match_id": 4, "home_team": "PSG", "away_team": "Lyon", "status_state": "pre", "category": "Goles", "market_label": "Total", "selection": "Más de 3.5 Goles", "probability": 0.50, "probability_pct": "50.0%", "fair_odd": 2.00, "pick_role": "sweet_spot", "value_score": 78.0},
        {"sport": "nba", "league_code": "NBA", "league_name": "NBA", "match_id": 5, "home_team": "Celtics", "away_team": "Heat", "status_state": "pre", "category": "Moneyline", "market_label": "Ganador", "selection": "Celtics ML", "probability": 0.68, "probability_pct": "68.0%", "fair_odd": 1.47, "pick_role": "sweet_spot", "value_score": 81.0},
        {"sport": "football", "league_code": "SA", "league_name": "Serie A", "match_id": 6, "home_team": "Inter", "away_team": "Roma", "status_state": "pre", "category": "Córners", "market_label": "Córners", "selection": "Más de 9.5 Córners", "probability": 0.58, "probability_pct": "58.0%", "fair_odd": 1.72, "pick_role": "sweet_spot", "value_score": 79.0},
        # Duplicate match_id=3 with different selection to verify zero-correlation enforcement
        {"sport": "football", "league_code": "PD", "league_name": "LaLiga", "match_id": 3, "home_team": "Real Madrid", "away_team": "Getafe", "status_state": "pre", "category": "Resultado", "market_label": "1X2", "selection": "Victoria Real Madrid", "probability": 0.72, "probability_pct": "72.0%", "fair_odd": 1.39, "pick_role": "anchor", "value_score": 80.0},
    ]

    parlays = engine.build_parlays(pool, max_parlays=3)
    assert len(parlays) >= 2
    for parlay in parlays:
        mids = [leg["match_id"] for leg in parlay["legs"]]
        assert len(mids) == len(set(mids)), "Parlay must never repeat match_id"
        assert 1 not in mids, "Live match must not be included in parlay"
        assert parlay["legs_count"] == len(parlay["legs"])
        assert parlay["estimated_odd"] == round(parlay["combined_fair_odd"] * (0.96 ** parlay["legs_count"]), 2)
        assert parlay["recommendation_copy"]


def test_goals_first_half_and_35_markets():
    engine = GoalsPoissonEngine()
    pred = engine.predict_match("Bayern Munich", "Dortmund", 2.05, 1.45, first_half_share=0.45)
    gm = pred["goals_markets"]
    assert gm["over_1_5"] > gm["over_2_5"] > gm["over_3_5"]
    assert abs((gm["over_1_5"] + gm["under_1_5"]) - 1.0) < 0.002
    assert abs((gm["over_3_5"] + gm["under_3_5"]) - 1.0) < 0.002

    fh = pred["first_half"]
    fh_1x2 = fh["probabilities_1x2"]
    assert abs((fh_1x2["home_win"] + fh_1x2["draw"] + fh_1x2["away_win"]) - 1.0) < 0.002
    assert fh["goals_markets"]["over_0_5"] > fh["goals_markets"]["over_1_5"]
    assert abs((fh["goals_markets"]["over_0_5"] + fh["goals_markets"]["under_0_5"]) - 1.0) < 0.002


def test_picks_multi_engine_confluence_and_odds_freedom():
    repo = StatisticalKnowledgeRepository()
    goals_engine = GoalsPoissonEngine()
    corners_engine = CornersAnalyticsEngine()
    cards_engine = CardsAnalyticsEngine()
    props_engine = PlayerPropsEngine()
    picks_engine = PicksRecommendationEngine()
    meta = LEAGUE_CATALOG["PL"]

    home = repo.get_team_profile("Arsenal FC", "PL")
    away = repo.get_team_profile("Chelsea FC", "PL")

    # (a) Strong Anchor (@1.22 / ~82% prob) with aligned Elo, H2H, recent form, and zero WAR hit
    pred_anchor = goals_engine.predict_match("Arsenal FC", "Chelsea FC", 2.55, 0.55, first_half_share=0.44)
    corners_a = corners_engine.analyze_corners(6.5, 3.8, 0.80, 0.08)
    cards_a = cards_engine.analyze_cards(home, away, REFEREES["clement_turpin"], meta)
    props_a = props_engine.analyze_match_players(home, away, 2.55, 0.55, [])
    h2h_aligned = {
        "has_history": True,
        "matches_count": 4,
        "home_team_wins": 4,
        "draws": 0,
        "away_team_wins": 0,
        "avg_total_goals": 3.0,
        "recent_matches": [
            {"date": "2026-10-01", "home_goals": 3, "away_goals": 0, "result": "W"},
            {"date": "2026-05-01", "home_goals": 2, "away_goals": 0, "result": "W"},
            {"date": "2026-01-10", "home_goals": 3, "away_goals": 1, "result": "W"},
            {"date": "2025-11-01", "home_goals": 2, "away_goals": 1, "result": "W"},
        ],
    }
    rec_wins = [
        {"date": "2026-11-20", "opponent": "T1", "home_goals": 2, "away_goals": 0, "result": "W"},
        {"date": "2026-11-12", "opponent": "T2", "home_goals": 3, "away_goals": 1, "result": "W"},
        {"date": "2026-11-05", "opponent": "T3", "home_goals": 2, "away_goals": 1, "result": "W"},
        {"date": "2026-10-28", "opponent": "T4", "home_goals": 1, "away_goals": 0, "result": "W"},
        {"date": "2026-10-20", "opponent": "T5", "home_goals": 3, "away_goals": 0, "result": "W"},
    ]
    abs_clean = {"probability_shifts_pp": {"home_win_pp": 0.0, "away_win_pp": 0.0}, "xg_deltas": {"xg_home_delta": 0.0, "xg_away_delta": 0.0}}
    anchor_picks = picks_engine.generate_match_picks(
        "Arsenal FC", "Chelsea FC", "ARS", "CHE", 1880.0, 1620.0,
        pred_anchor, corners_a, cards_a, props_a, h2h_aligned, abs_clean,
        home_form="WWWWW", away_form="LLDLL",
        home_recent_games=rec_wins, away_recent_games=[],
    )
    res_anchor = [p for p in anchor_picks if p["id"] == "outcome_home"]
    assert res_anchor, "Strong anchor outcome_home should be included without <1.32 penalty"
    assert res_anchor[0]["pick_profile"] == "anchor"
    assert res_anchor[0]["american_odd"] < 0
    assert res_anchor[0]["is_official"] is True

    # (b) Plus-money pick (@2.26 / +126) with positive edge & empirical alignment
    pred_pm = goals_engine.predict_match("Arsenal FC", "Chelsea FC", 1.85, 1.40, first_half_share=0.44)
    pm_picks = picks_engine.generate_match_picks(
        "Arsenal FC", "Chelsea FC", "ARS", "CHE", 1760.0, 1660.0,
        pred_pm, corners_a, cards_a, props_a, h2h_aligned, abs_clean,
        home_form="WWWWW", away_form="LDLLD",
        market_odds={"home_win": 0.37},  # model ~0.48 -> blended ~0.44 -> edge ~ +7%, fair_odd ~2.26
        home_recent_games=rec_wins, away_recent_games=[],
    )
    pm_home = [p for p in pm_picks if p["id"] == "outcome_home"]
    assert pm_home, "Plus-money outcome_home with edge should be selected"
    assert pm_home[0]["pick_profile"] == "plus_money"
    assert pm_home[0]["american_odd"] > 0
    assert pm_home[0]["is_official"] is True

    # (c) Contradiction + severe WAR hit must block is_official and lower confluence_score
    abs_hit = {"probability_shifts_pp": {"home_win_pp": -7.5, "away_win_pp": 4.0}, "xg_deltas": {"xg_home_delta": -0.45, "xg_away_delta": 0.0}}
    rec_losses = [
        {"date": "2026-11-20", "opponent": "T1", "home_goals": 0, "away_goals": 2, "result": "L"},
        {"date": "2026-11-12", "opponent": "T2", "home_goals": 0, "away_goals": 1, "result": "L"},
        {"date": "2026-11-05", "opponent": "T3", "home_goals": 1, "away_goals": 2, "result": "L"},
        {"date": "2026-10-28", "opponent": "T4", "home_goals": 0, "away_goals": 0, "result": "D"},
        {"date": "2026-10-20", "opponent": "T5", "home_goals": 0, "away_goals": 1, "result": "L"},
    ]
    h2h_contra = {
        "has_history": True, "matches_count": 4, "home_team_wins": 0, "draws": 1, "away_team_wins": 3, "avg_total_goals": 1.25,
        "recent_matches": [
            {"date": "2026-10-01", "home_goals": 0, "away_goals": 1, "result": "L"},
            {"date": "2026-05-01", "home_goals": 0, "away_goals": 1, "result": "L"},
            {"date": "2026-01-10", "home_goals": 1, "away_goals": 1, "result": "D"},
            {"date": "2025-11-01", "home_goals": 0, "away_goals": 1, "result": "L"},
        ],
    }
    contra_picks = picks_engine.generate_match_picks(
        "Arsenal FC", "Chelsea FC", "ARS", "CHE", 1600.0, 1780.0,
        pred_anchor, corners_a, cards_a, props_a, h2h_contra, abs_hit,
        home_form="LLDLL", away_form="WWWWW",
        home_recent_games=rec_losses, away_recent_games=[],
    )
    for cp in contra_picks:
        if cp["id"] in ("outcome_home", "outcome_1x"):
            assert cp["confluence_score"] < res_anchor[0]["confluence_score"]
            assert cp["is_official"] is False


def test_settlement_1t_1h_and_35_markets():
    from ogstats.services.picks_settlement_service import PicksSettlementService
    svc = PicksSettlementService(ledger=None)  # pure _grade_* unit test

    # 1. Football with linescores (1T 2-0, Final 3-1 -> total 4)
    summary_ls = {
        "header": {"competitions": [{
            "status": {"type": {"name": "STATUS_FINAL", "state": "post"}},
            "competitors": [
                {"id": "1", "homeAway": "home", "score": "3", "linescores": [{"displayValue": "2"}]},
                {"id": "2", "homeAway": "away", "score": "1", "linescores": [{"displayValue": "0"}]},
            ],
        }]},
        "boxscore": {"teams": []},
    }
    assert svc._grade_football({"pick_key": "goals_o35"}, summary_ls)[0] == "won"
    assert svc._grade_football({"pick_key": "goals_u35"}, summary_ls)[0] == "lost"
    assert svc._grade_football({"pick_key": "ht_goals_o05"}, summary_ls) == ("won", "1T 2-0 · Final 3-1")
    assert svc._grade_football({"pick_key": "ht_goals_u15"}, summary_ls) == ("lost", "1T 2-0 · Final 3-1")
    assert svc._grade_football({"pick_key": "ht_outcome_1x"}, summary_ls) == ("won", "1T 2-0 · Final 3-1")

    # 2. Football fallback with keyEvents (no linescores, 1T 1-0, 2T goal -> Final 2-0)
    summary_ke = {
        "header": {"competitions": [{
            "status": {"type": {"name": "STATUS_FINAL", "state": "post"}},
            "competitors": [
                {"id": "10", "homeAway": "home", "score": "2"},
                {"id": "20", "homeAway": "away", "score": "0"},
            ],
        }]},
        "keyEvents": [
            {"scoringPlay": True, "period": {"number": 1}, "team": {"id": "10"}},
            {"scoringPlay": True, "period": {"number": 2}, "team": {"id": "10"}},
        ],
    }
    assert svc._grade_football({"pick_key": "ht_goals_o05"}, summary_ke) == ("won", "1T 1-0 · Final 2-0")
    assert svc._grade_football({"pick_key": "ht_goals_u15"}, summary_ke) == ("won", "1T 1-0 · Final 2-0")

    # 3. Football 0-0 shortcut
    summary_00 = {
        "header": {"competitions": [{
            "status": {"type": {"name": "STATUS_FINAL", "state": "post"}},
            "competitors": [{"id": "1", "homeAway": "home", "score": "0"}, {"id": "2", "homeAway": "away", "score": "0"}],
        }]},
    }
    assert svc._grade_football({"pick_key": "ht_goals_u05"}, summary_00) == ("won", "1T 0-0 · Final 0-0")
    assert svc._grade_football({"pick_key": "ht_outcome_1x"}, summary_00) == ("won", "1T 0-0 · Final 0-0")

    # 4. NBA 1H grading via Q1 + Q2 linescores
    nba_summary = {
        "header": {"competitions": [{
            "status": {"type": {"name": "STATUS_FINAL", "state": "post"}},
            "competitors": [
                {"homeAway": "home", "score": "114", "linescores": [{"value": 30}, {"value": 28}, {"value": 26}, {"value": 30}]},
                {"homeAway": "away", "score": "102", "linescores": [{"value": 24}, {"value": 25}, {"value": 27}, {"value": 26}]},
            ],
        }]},
    }
    st_ml, note_ml = svc._grade_nba({"spec": '{"kind":"ml","side":"home","period":"1h"}'}, nba_summary)
    assert st_ml == "won" and "1H 58-49" in note_ml
    st_tot, _ = svc._grade_nba({"spec": '{"kind":"total","side":"over","line":104.5,"period":"1h"}'}, nba_summary)
    assert st_tot == "won"


def test_f7a_dnb_settlement_local_time_and_team_comparison():
    from ogstats.core.timezone import utc_iso_to_user_time
    from ogstats.services.picks_settlement_service import PicksSettlementService

    # 1. Local time formatting
    assert utc_iso_to_user_time("2026-12-08T20:00:00Z", "America/Mexico_City") == "14:00"
    assert utc_iso_to_user_time("", "America/Mexico_City") == ""

    # 2. DNB settlement (empate -> void) & ht_goals_o15
    svc = PicksSettlementService(ledger=None)  # type: ignore[arg-type]
    draw_summary = {
        "header": {"competitions": [{
            "status": {"type": {"name": "STATUS_FINAL", "state": "post"}},
            "competitors": [{"id": "1", "homeAway": "home", "score": "1"}, {"id": "2", "homeAway": "away", "score": "1"}],
        }]},
        "keyEvents": [
            {"type": {"text": "Goal"}, "clock": {"displayValue": "22'"}, "team": {"id": "1"}},
            {"type": {"text": "Goal"}, "clock": {"displayValue": "39'"}, "team": {"id": "2"}},
        ],
    }
    st_dnb, note_dnb = svc._grade_football({"pick_key": "outcome_dnb_home"}, draw_summary)
    assert st_dnb == "void" and "reembolsado" in note_dnb
    st_dnb_away, _ = svc._grade_football({"pick_key": "outcome_dnb_away"}, draw_summary)
    assert st_dnb_away == "void"
    st_ht15, _ = svc._grade_football({"pick_key": "ht_goals_o15"}, draw_summary)
    assert st_ht15 == "won"

    win_summary = {
        "header": {"competitions": [{
            "status": {"type": {"name": "STATUS_FINAL", "state": "post"}},
            "competitors": [{"id": "1", "homeAway": "home", "score": "2"}, {"id": "2", "homeAway": "away", "score": "1"}],
        }]},
    }
    assert svc._grade_football({"pick_key": "outcome_dnb_home"}, win_summary)[0] == "won"
    assert svc._grade_football({"pick_key": "outcome_dnb_away"}, win_summary)[0] == "lost"


def test_f8a_strict_stat_labels_and_condition_labels():
    from ogstats.engines import PicksRecommendationEngine
    from ogstats.engines.nba_engine import NBAEngine
    from ogstats.infrastructure.providers.open_sports_gateway import OpenSportsGateway

    # 1. Gateway HT score extraction returns per-team HT score
    summary_ht = {
        "header": {"competitions": [{
            "competitors": [
                {"id": "10", "homeAway": "home", "score": "2", "linescores": [{"value": 1}]},
                {"id": "20", "homeAway": "away", "score": "1", "linescores": [{"value": 0}]},
            ],
        }]},
    }
    ht_info = OpenSportsGateway._extract_ht_score_from_summary(summary_ht)
    assert ht_info == {"ht_home_goals": 1, "ht_away_goals": 0, "ht_goals": 1, "ht_score": "1-0"}

    # 2. Football picks have strict stat_label & condition_label for 1X2/DNB/1T/Corners/Cards
    picks_engine = PicksRecommendationEngine()
    h_rec = [
        {"date": "2026-11-20", "team": "ARS", "opponent": "T1", "home_goals": 2, "away_goals": 0, "score": "2-0", "result": "W", "corners": 11, "cards": 5, "ht_goals": 1, "ht_team_goals": 1, "ht_opp_goals": 0, "ht_score": "1-0"},
        {"date": "2026-11-12", "team": "ARS", "opponent": "T2", "home_goals": 1, "away_goals": 1, "score": "1-1", "result": "D", "corners": 8, "cards": 4, "ht_goals": 0, "ht_team_goals": 0, "ht_opp_goals": 0, "ht_score": "0-0"},
        {"date": "2026-11-05", "team": "ARS", "opponent": "T3", "home_goals": 3, "away_goals": 1, "score": "3-1", "result": "W", "corners": 10, "cards": 6, "ht_goals": 2, "ht_team_goals": 2, "ht_opp_goals": 0, "ht_score": "2-0"},
    ]
    a_rec = [
        {"date": "2026-11-20", "team": "CHE", "opponent": "T4", "home_goals": 0, "away_goals": 2, "score": "0-2", "result": "L", "corners": 9, "cards": 5},
    ]
    pred = {
        "expected_goals": {"home": 1.85, "away": 0.95, "total": 2.80},
        "probabilities_1x2": {"home_win": 0.62, "draw": 0.24, "away_win": 0.14},
        "goals_markets": {"over_1_5": 0.78, "over_2_5": 0.58, "under_2_5": 0.42, "over_3_5": 0.34, "under_3_5": 0.66, "btts_yes": 0.50, "btts_no": 0.50},
        "first_half": {
            "expected_goals": {"home": 0.85, "away": 0.35, "total": 1.20},
            "probabilities_1x2": {"home_win": 0.48, "draw": 0.34, "away_win": 0.18, "double_chance_1x": 0.82, "double_chance_x2": 0.52},
            "goals_markets": {"over_0_5": 0.70, "over_1_5": 0.38, "under_1_5": 0.62},
        },
    }
    corners = {"expected": {"home": 6.2, "away": 4.1, "total": 10.3}, "total_lines": [{"line": 9.5, "over_prob": 0.62, "under_prob": 0.38}]}
    cards = {"expected_cards": {"total_cards": 4.6}, "referee": {"name": "Por confirmar"}, "card_lines": [{"line": 3.5, "over_prob": 0.65, "under_prob": 0.35}]}
    props = {"top_shots_on_target": [], "top_goalscorers": []}
    h2h = {"has_history": False, "matches_count": 0}
    abs_clean = {"probability_shifts_pp": {"home_win_pp": 0.0, "away_win_pp": 0.0}, "xg_deltas": {"xg_home_delta": 0.0, "xg_away_delta": 0.0}}

    fb_picks = picks_engine.generate_match_picks(
        "Arsenal", "Chelsea", "ARS", "CHE", 1840.0, 1680.0,
        pred, corners, cards, props, h2h, abs_clean,
        home_recent_games=h_rec, away_recent_games=a_rec,
    )
    assert fb_picks
    for pk in fb_picks:
        for rm in pk.get("recent_matches") or []:
            assert rm.get("stat_label"), f"Missing stat_label on {pk['id']}: {rm}"
        tc = pk.get("team_comparison") or {}
        if pk["category"] in ("Resultado", "1er Tiempo") and pk["id"].startswith(("outcome_", "ht_outcome_")):
            assert tc["home"].get("condition_label")
            assert tc["away"].get("condition_label")
            assert tc["home"]["condition_label"] != tc["away"]["condition_label"]

    # 3. NBA 1H uses 1H linescores or returns hit=None + "Sin dato 1H"
    nba = NBAEngine()
    nba_res = nba.analyze_game(
        {"name": "Boston", "short": "BOS", "off": 122.0, "allowed": 106.0, "home_win_pct": 0.85, "l10_win_pct": 0.80},
        {"name": "Charlotte", "short": "CHA", "off": 106.0, "allowed": 119.0, "road_win_pct": 0.25, "l10_win_pct": 0.30},
        league_avg=114.0,
        home_recent_games=[
            {"date": "2026-12-01", "team": "BOS", "opponent": "NYK", "team_score": 118, "opp_score": 105, "score": "118-105", "result": "W", "total": 223, "team_1h_score": 60, "opp_1h_score": 50},
            {"date": "2026-11-29", "team": "BOS", "opponent": "MIA", "team_score": 110, "opp_score": 108, "score": "110-108", "result": "W", "total": 218},  # No 1H data
        ],
        away_recent_games=[
            {"date": "2026-12-01", "team": "CHA", "opponent": "CLE", "team_score": 98, "opp_score": 115, "score": "98-115", "result": "L", "total": 213, "team_1h_score": 45, "opp_1h_score": 62},
        ],
    )
    pk_1h = next((p for p in nba_res["picks"] if p["id"] == "nba_1h_ml"), None)
    if pk_1h:
        assert pk_1h["recent_matches"][0]["stat_label"] == "1H: 60-50"
        assert pk_1h["recent_matches"][1]["stat_label"] == "Sin dato 1H"
        assert pk_1h["recent_matches"][1]["hit"] is None


def test_f9a_1t_blocking_ht_minute_45_and_dual_evidence():
    from ogstats.engines import PicksRecommendationEngine
    from ogstats.infrastructure.providers.open_sports_gateway import OpenSportsGateway

    # 1. Minute 45 exact via clock.displayValue and clock.value <= 2700
    summary_45 = {
        "header": {"competitions": [{
            "competitors": [
                {"id": "10", "homeAway": "home", "score": "1"},
                {"id": "20", "homeAway": "away", "score": "1"},
            ],
            "details": [
                {"scoringPlay": True, "clock": {"displayValue": "45'"}, "team": {"id": "10"}},
                {"scoringPlay": True, "clock": {"value": 3600}, "team": {"id": "20"}},
            ],
        }]},
    }
    ht_45 = OpenSportsGateway._extract_ht_score_from_summary(summary_45)
    assert ht_45 == {"ht_home_goals": 1, "ht_away_goals": 0, "ht_goals": 1, "ht_score": "1-0"}

    # 2. Picks engine blocks 1T picks when < 3 real 1T samples exist, and emits home/away_recent_matches
    pe = PicksRecommendationEngine()
    h_no_ht = [
        {"id": "101", "date": "2026-11-20", "team": "ARS", "opponent": "T1", "home_goals": 2, "away_goals": 0, "score": "2-0", "result": "W"},
        {"id": "102", "date": "2026-11-12", "team": "ARS", "opponent": "T2", "home_goals": 2, "away_goals": 1, "score": "2-1", "result": "W"},
        {"id": "103", "date": "2026-11-05", "team": "ARS", "opponent": "T3", "home_goals": 1, "away_goals": 0, "score": "1-0", "result": "W"},
    ]
    a_no_ht = [
        {"id": "201", "date": "2026-11-20", "team": "CHE", "opponent": "T4", "home_goals": 0, "away_goals": 2, "score": "0-2", "result": "L"},
    ]
    pred = {
        "expected_goals": {"home": 1.65, "away": 0.95, "total": 2.60},
        "probabilities_1x2": {"home_win": 0.58, "draw": 0.25, "away_win": 0.17},
        "goals_markets": {"over_1_5": 0.74, "over_2_5": 0.55, "under_2_5": 0.45, "over_3_5": 0.31, "under_3_5": 0.69, "btts_yes": 0.48, "btts_no": 0.52},
        "first_half": {
            "expected_goals": {"home": 0.85, "away": 0.35, "total": 1.20},
            "probabilities_1x2": {"home_win": 0.60, "draw": 0.25, "away_win": 0.15, "double_chance_1x": 0.85, "double_chance_x2": 0.40},
            "goals_markets": {"over_0_5": 0.78, "over_1_5": 0.48, "under_1_5": 0.52},
        },
    }
    res = pe.generate_match_picks(
        "Arsenal", "Chelsea", "ARS", "CHE", 1840.0, 1680.0,
        pred,
        {"expected": {"home": 5.5, "away": 4.0, "total": 9.5}, "total_lines": []},
        {"expected_cards": {"total_cards": 4.2}, "referee": {"name": "Por confirmar"}, "card_lines": []},
        {"top_shots_on_target": [], "top_goalscorers": []},
        {"has_history": False, "matches_count": 0},
        {"probability_shifts_pp": {"home_win_pp": 0.0, "away_win_pp": 0.0}, "xg_deltas": {"xg_home_delta": 0.0, "xg_away_delta": 0.0}},
        home_recent_games=h_no_ht, away_recent_games=a_no_ht,
    )
    assert res
    assert all(pk["category"] != "1er Tiempo" for pk in res)
    assert res[0].get("home_recent_matches") is not None and len(res[0]["home_recent_matches"]) == 3
    assert res[0].get("away_recent_matches") is not None and len(res[0]["away_recent_matches"]) == 1
    assert res[0]["home_recent_matches"][0]["event_id"] == "101"


def test_f11a_full_match_priority_over_low_odd_1t():
    from ogstats.engines import PicksRecommendationEngine

    pe = PicksRecommendationEngine()
    h_with_ht = [
        {"id": "301", "date": "2026-11-20", "team": "MCI", "opponent": "T1", "home_goals": 3, "away_goals": 0, "score": "3-0", "result": "W", "corners": 11, "cards": 4, "ht_goals": 1, "ht_team_goals": 1, "ht_opp_goals": 0, "ht_score": "1-0"},
        {"id": "302", "date": "2026-11-12", "team": "MCI", "opponent": "T2", "home_goals": 2, "away_goals": 1, "score": "2-1", "result": "W", "corners": 10, "cards": 5, "ht_goals": 2, "ht_team_goals": 1, "ht_opp_goals": 1, "ht_score": "1-1"},
        {"id": "303", "date": "2026-11-05", "team": "MCI", "opponent": "T3", "home_goals": 2, "away_goals": 0, "score": "2-0", "result": "W", "corners": 12, "cards": 4, "ht_goals": 1, "ht_team_goals": 1, "ht_opp_goals": 0, "ht_score": "1-0"},
    ]
    a_with_ht = [
        {"id": "401", "date": "2026-11-20", "team": "AVL", "opponent": "T4", "home_goals": 1, "away_goals": 2, "score": "1-2", "result": "L", "corners": 9, "cards": 5, "ht_goals": 1, "ht_team_goals": 0, "ht_opp_goals": 1, "ht_score": "0-1"},
    ]
    pred = {
        "expected_goals": {"home": 2.05, "away": 0.90, "total": 2.95},
        "probabilities_1x2": {"home_win": 0.65, "draw": 0.21, "away_win": 0.14},
        "goals_markets": {"over_1_5": 0.80, "over_2_5": 0.62, "under_2_5": 0.38, "over_3_5": 0.36, "under_3_5": 0.64, "btts_yes": 0.50, "btts_no": 0.50},
        "first_half": {
            "expected_goals": {"home": 0.92, "away": 0.38, "total": 1.30},
            "probabilities_1x2": {"home_win": 0.52, "draw": 0.32, "away_win": 0.16, "double_chance_1x": 0.84, "double_chance_x2": 0.48},
            "goals_markets": {"over_0_5": 0.78, "over_1_5": 0.42, "under_1_5": 0.58},
        },
    }
    res = pe.generate_match_picks(
        "Man City", "Aston Villa", "MCI", "AVL", 1920.0, 1740.0,
        pred,
        {"expected": {"home": 6.4, "away": 4.2, "total": 10.6}, "total_lines": [{"line": 9.5, "over_prob": 0.64, "under_prob": 0.36}]},
        {"expected_cards": {"total_cards": 4.4}, "referee": {"name": "Por confirmar"}, "card_lines": [{"line": 3.5, "over_prob": 0.64, "under_prob": 0.36}]},
        {"top_shots_on_target": [], "top_goalscorers": []},
        {"has_history": False, "matches_count": 0},
        {"probability_shifts_pp": {"home_win_pp": 0.0, "away_win_pp": 0.0}, "xg_deltas": {"xg_home_delta": 0.0, "xg_away_delta": 0.0}},
        home_recent_games=h_with_ht, away_recent_games=a_with_ht,
    )
    assert res
    assert res[0]["category"] != "1er Tiempo"
    for pk in res:
        if pk["category"] == "1er Tiempo" and float(pk["fair_odd"]) < 1.55:
            assert pk["is_official"] is False


def test_f11b_dynamic_line_escalation_across_markets():
    from ogstats.engines import PicksRecommendationEngine

    pe = PicksRecommendationEngine()
    h_games = [
        {"id": "501", "date": "2026-11-20", "team": "PSG", "opponent": "T1", "home_goals": 4, "away_goals": 1, "score": "4-1", "result": "W", "corners": 12, "cards": 5, "ht_goals": 2, "ht_team_goals": 2, "ht_opp_goals": 0, "ht_score": "2-0"},
        {"id": "502", "date": "2026-11-12", "team": "PSG", "opponent": "T2", "home_goals": 3, "away_goals": 1, "score": "3-1", "result": "W", "corners": 11, "cards": 6, "ht_goals": 2, "ht_team_goals": 1, "ht_opp_goals": 1, "ht_score": "1-1"},
        {"id": "503", "date": "2026-11-05", "team": "PSG", "opponent": "T3", "home_goals": 3, "away_goals": 0, "score": "3-0", "result": "W", "corners": 13, "cards": 5, "ht_goals": 2, "ht_team_goals": 2, "ht_opp_goals": 0, "ht_score": "2-0"},
    ]
    a_games = [
        {"id": "601", "date": "2026-11-20", "team": "LYO", "opponent": "T4", "home_goals": 2, "away_goals": 2, "score": "2-2", "result": "D", "corners": 10, "cards": 5, "ht_goals": 2, "ht_team_goals": 1, "ht_opp_goals": 1, "ht_score": "1-1"},
    ]
    pred = {
        "expected_goals": {"home": 2.40, "away": 1.15, "total": 3.55},
        "probabilities_1x2": {"home_win": 0.68, "draw": 0.19, "away_win": 0.13},
        "goals_markets": {"over_1_5": 0.85, "over_2_5": 0.74, "under_2_5": 0.26, "over_3_5": 0.56, "under_3_5": 0.44, "btts_yes": 0.54, "btts_no": 0.46},
        "first_half": {
            "expected_goals": {"home": 1.15, "away": 0.45, "total": 1.60},
            "probabilities_1x2": {"home_win": 0.56, "draw": 0.28, "away_win": 0.16, "double_chance_1x": 0.84, "double_chance_x2": 0.44},
            "goals_markets": {"over_0_5": 0.80, "over_1_5": 0.57, "under_1_5": 0.43},
        },
    }
    corners = {
        "expected": {"home": 7.0, "away": 4.5, "total": 11.5},
        "total_lines": [
            {"line": 8.5, "over_prob": 0.78, "under_prob": 0.22},
            {"line": 9.5, "over_prob": 0.68, "under_prob": 0.32},
            {"line": 10.5, "over_prob": 0.58, "under_prob": 0.42},
        ],
    }
    cards = {
        "expected_cards": {"total_cards": 5.2},
        "referee": {"name": "C. Turpin", "rigor_index": 1.12},
        "card_lines": [
            {"line": 3.5, "over_prob": 0.76, "under_prob": 0.24},
            {"line": 4.5, "over_prob": 0.63, "under_prob": 0.37},
        ],
    }
    res = pe.generate_match_picks(
        "PSG", "Lyon", "PSG", "LYO", 1910.0, 1730.0,
        pred, corners, cards,
        {"top_shots_on_target": [], "top_goalscorers": []},
        {"has_history": False, "matches_count": 0},
        {"probability_shifts_pp": {"home_win_pp": 0.0, "away_win_pp": 0.0}, "xg_deltas": {"xg_home_delta": 0.0, "xg_away_delta": 0.0}},
        home_recent_games=h_games, away_recent_games=a_games,
    )
    assert res
    by_cat = {pk["category"]: pk for pk in res}
    if "Goles" in by_cat:
        assert by_cat["Goles"]["id"] in ("goals_o25", "goals_o35")
        assert float(by_cat["Goles"]["fair_odd"]) >= 1.35
    if "Córners" in by_cat:
        assert by_cat["Córners"]["id"] != "corners_over_8.5"
        assert float(by_cat["Córners"]["fair_odd"]) >= 1.42
    if "Tarjetas" in by_cat:
        assert by_cat["Tarjetas"]["id"] == "cards_over_4.5"
        assert float(by_cat["Tarjetas"]["fair_odd"]) >= 1.42


def test_f12_calibration_zscore_and_correlations():
    import tempfile
    from pathlib import Path
    from ogstats.engines.statistical_guards import (
        apply_temperature_scaling,
        are_picks_redundant,
        compute_cross_market_bonus,
        compute_zscore_regression,
    )
    from ogstats.infrastructure.repositories.picks_ledger import PicksLedger

    # 1. Temperature scaling & Z-score regression bounds
    p_scaled = apply_temperature_scaling(0.85, 1.35)
    assert 0.70 < p_scaled < 0.85
    z_hot, damp_hot = compute_zscore_regression([3.0, 4.0, 3.0, 3.0, 4.0], baseline_mean=1.4, sd_floor=0.85)
    assert z_hot >= 1.6 and 0.92 <= damp_hot < 1.0

    # 2. Cross-market bonus & redundancy check
    bonus = compute_cross_market_bonus("PL", 2.1, 0.9, 6.8, 3.9, 1.0, "outcome_home", "Resultado")
    assert 2.0 <= bonus <= 4.5
    assert are_picks_redundant("outcome_home", "ht_outcome_home") is True
    assert are_picks_redundant("outcome_home", "corners_over_9.5") is False

    # 3. Brier Score, Log-Loss, and overconfidence temperature in PicksLedger
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmpdir:
        ledger = PicksLedger(str(Path(tmpdir) / "test_f12.sqlite"))
        picks = [
            {"id": f"p{i}", "category": "Resultado", "market": "1X2", "selection": "Local", "probability": 0.80, "fair_odd": 1.25}
            for i in range(20)
        ]
        for i in range(20):
            ledger.record_match_picks("football", "PL", 1000 + i, "Home", "Away", "2026-11-01T15:00:00Z", [picks[i]])
        rows = ledger.fetch("football")
        for idx, r in enumerate(rows):
            ledger.set_result(r["id"], "won" if idx < 11 else "lost", "Final")
        rep = ledger.build_report("football")
        assert rep["summary"]["brier_score"] is not None
        assert rep["summary"]["log_loss"] is not None
        assert rep["by_category"][0]["brier_score"] is not None
        temps = ledger.get_calibration_temperatures("football")
        assert "Resultado" in temps and 1.0 < temps["Resultado"] <= 1.45


def test_f14a_espn_logo_extraction_and_optional_dto_fields():
    from ogstats.core.espn import extract_espn_logo, get_league_logo_url
    from ogstats.domain.entities import MatchFixture, RefereeProfile
    from ogstats.services.match_analysis_service import MatchAnalysisService

    espn_team_obj = {
        "logos": [
            {"href": "https://a.espncdn.com/i/teamlogos/default.png", "rel": ["full", "default"]},
            {"href": "https://a.espncdn.com/i/teamlogos/dark-only.png", "rel": ["dark"]},
            {"href": "https://a.espncdn.com/i/teamlogos/full-dark.png", "rel": ["full", "dark"]},
        ]
    }
    assert extract_espn_logo(espn_team_obj, prefer_dark=True) == "https://a.espncdn.com/i/teamlogos/full-dark.png"
    assert extract_espn_logo(espn_team_obj, prefer_dark=False) == "https://a.espncdn.com/i/teamlogos/default.png"
    assert extract_espn_logo({"logo": "https://a.espncdn.com/i/teamlogos/plain.png"}) == "https://a.espncdn.com/i/teamlogos/plain.png"
    assert extract_espn_logo({"crest": "https://crests.football-data.org/57.png"}) == "https://crests.football-data.org/57.png"
    assert extract_espn_logo({"emblem": "https://crests.football-data.org/PL.png"}) == "https://crests.football-data.org/PL.png"
    assert extract_espn_logo({}) is None
    assert extract_espn_logo(None) is None

    assert get_league_logo_url("PL", [{"logos": [{"href": "https://cdn/pl-dark.png", "rel": ["full", "dark"]}]}]) == "https://cdn/pl-dark.png"
    assert get_league_logo_url("NBA") == "https://a.espncdn.com/i/teamlogos/leagues/500/nba.png"
    assert get_league_logo_url("PL") is not None
    assert get_league_logo_url("UNKNOWN_CODE") is None

    fixture_default = MatchFixture(
        id=9991,
        league_code="PL",
        utc_date="2026-12-08T20:00:00Z",
        referee=RefereeProfile(name="Ref"),
        home_team="Arsenal FC",
        away_team="Chelsea FC",
    )
    assert fixture_default.home_logo is None
    assert fixture_default.away_logo is None
    assert fixture_default.league_logo is None

    fixture_logos = fixture_default.model_copy(
        update={
            "home_logo": "https://cdn/ars.png",
            "away_logo": "https://cdn/che.png",
            "league_logo": "https://cdn/pl.png",
        }
    )
    svc = MatchAnalysisService()
    report = svc.build_full_match_report(fixture=fixture_logos)
    assert report["home_logo"] == "https://cdn/ars.png"
    assert report["away_logo"] == "https://cdn/che.png"
    assert report["league_logo"] == "https://cdn/pl.png"


def test_live_inplay_pick_filtering_and_overview_exclusion():
    import asyncio
    from unittest.mock import AsyncMock, MagicMock
    from ogstats.core.config import get_current_local_date
    from ogstats.domain.entities import LiveMatchState, MatchFixture, RefereeProfile
    from ogstats.engines.live_progression_engine import is_live_pick_valid
    from ogstats.services.match_analysis_service import MatchAnalysisService
    from ogstats.services.overview_service import OverviewService

    # 1. Direct validator checks for a live 2-1 match at minute 50
    live_prog_50 = {
        "is_live": True,
        "minute": 50,
        "period": 2,
        "phase_label": "2ª Parte",
        "score": {"home": 2, "away": 1},
        "live_stats": {
            "corners_home": 6,
            "corners_away": 4,  # 10 total corners
            "yellow_cards_home": 2,
            "yellow_cards_away": 2,
            "red_cards_home": 0,
            "red_cards_away": 0,  # 4 total cards
        },
    }
    assert is_live_pick_valid({"id": "goals_o25", "category": "Goles", "selection": "Más de 2.5 Goles", "fair_odd": 1.45}, live_prog_50) is False
    assert is_live_pick_valid({"id": "goals_u25", "category": "Goles", "selection": "Menos de 2.5 Goles", "fair_odd": 2.10}, live_prog_50) is False
    assert is_live_pick_valid({"id": "goals_btts_yes", "category": "Goles", "market_label": "Ambos Marcan", "selection": "Ambos Equipos Marcan: Sí", "fair_odd": 1.50}, live_prog_50) is False
    assert is_live_pick_valid({"id": "goals_btts_no", "category": "Goles", "market_label": "Ambos Marcan", "selection": "Ambos Equipos Marcan: No", "fair_odd": 2.40}, live_prog_50) is False
    assert is_live_pick_valid({"id": "ht_goals_o05", "category": "1er Tiempo", "selection": "1T Más de 0.5 Goles", "fair_odd": 1.60}, live_prog_50) is False
    assert is_live_pick_valid({"id": "corners_over_9.5", "category": "Córners", "selection": "Más de 9.5 Córners", "fair_odd": 1.65}, live_prog_50) is False
    assert is_live_pick_valid({"id": "cards_under_3.5", "category": "Tarjetas", "selection": "Menos de 3.5 Tarjetas", "fair_odd": 1.80}, live_prog_50) is False
    assert is_live_pick_valid({"id": "goals_o35", "category": "Goles", "selection": "Más de 3.5 Goles", "fair_odd": 1.55}, live_prog_50) is True
    assert is_live_pick_valid({"id": "outcome_home", "category": "Resultado", "selection": "Victoria ARS", "fair_odd": 1.25}, live_prog_50) is False

    # Late game (>= 78') blocks even open lines
    live_prog_80 = {**live_prog_50, "minute": 80}
    assert is_live_pick_valid({"id": "goals_o35", "category": "Goles", "selection": "Más de 3.5 Goles", "fair_odd": 1.90}, live_prog_80) is False

    # 2. Full report on live 2-1 match at minute 50 must never recommend +2.5, BTTS, or 1T
    today_iso = get_current_local_date().isoformat()
    fixture_live = MatchFixture(
        id=88001,
        league_code="PL",
        utc_date=f"{today_iso}T15:00:00Z",
        local_date=today_iso,
        status_state="in",
        referee=RefereeProfile(name="Ref"),
        home_team="Arsenal FC",
        away_team="Chelsea FC",
        live_state=LiveMatchState(
            is_live=True,
            minute=50,
            display_clock="50'",
            period=2,
            phase_label="2ª Parte",
            home_score=2,
            away_score=1,
            shots_home=9,
            shots_away=6,
            sot_home=5,
            sot_away=3,
            corners_home=6,
            corners_away=4,
            yellow_cards_home=2,
            yellow_cards_away=2,
        ),
    )
    svc = MatchAnalysisService()
    rep50 = svc.build_full_match_report(fixture=fixture_live)
    rec_ids_50 = {p["id"] for p in rep50["recommended_picks"]}
    assert "goals_o25" not in rec_ids_50
    assert "goals_u25" not in rec_ids_50
    assert "goals_o15" not in rec_ids_50
    assert "goals_btts_yes" not in rec_ids_50
    assert "goals_btts_no" not in rec_ids_50
    assert not any(pid.startswith("ht_") for pid in rec_ids_50)

    # 3. OverviewService excludes live match from top_picks when no valid open pick remains
    mock_analysis = MagicMock()
    mock_analysis.get_league_predictions = AsyncMock(
        return_value={
            "matches": [
                {
                    "id": 88002,
                    "league_code": "PL",
                    "league_name": "Premier League",
                    "home_team": "Arsenal FC",
                    "away_team": "Chelsea FC",
                    "date": f"{today_iso}T15:00:00Z",
                    "local_date": today_iso,
                    "local_time": "15:00",
                    "time_valid": True,
                    "status_state": "in",
                    "elo_ratings": {"home": 1850, "away": 1750},
                    "h2h": {"has_history": False},
                    "live_progression": live_prog_50,
                    "recommended_picks": [
                        {
                            "id": "goals_o25",
                            "category": "Goles",
                            "market_label": "Total de Goles",
                            "selection": "Más de 2.5 Goles",
                            "probability": 0.90,
                            "probability_pct": "90.0%",
                            "fair_odd": 1.45,
                            "confidence_label": "Máxima",
                            "rationale": "Already hit",
                            "is_official": True,
                        },
                        {
                            "id": "goals_btts_yes",
                            "category": "Goles",
                            "market_label": "Ambos Marcan",
                            "selection": "Ambos Equipos Marcan: Sí",
                            "probability": 0.88,
                            "probability_pct": "88.0%",
                            "fair_odd": 1.50,
                            "confidence_label": "Máxima",
                            "rationale": "Already hit",
                            "is_official": True,
                        },
                    ],
                }
            ]
        }
    )
    mock_analysis.gateway = MagicMock()
    mock_analysis.gateway.get_fixtures = AsyncMock(
        side_effect=lambda code, **kw: ([fixture_live], False, "mock") if code == "PL" else ([], False, "mock")
    )
    mock_nba = MagicMock()
    mock_nba.get_games = AsyncMock(return_value={"games": [], "live_games_count": 0})
    ov = OverviewService(mock_analysis, mock_nba)
    ov_res = asyncio.run(ov.get_welcome_overview(tz="UTC"))
    assert all(p["match_id"] != 88002 for p in ov_res["top_picks"])


def test_f23_risk_tier_and_low_odd_value_alternatives():
    import json
    from ogstats.core.config import settings
    from ogstats.engines import PicksRecommendationEngine
    from ogstats.engines.nba_engine import NBAEngine
    from ogstats.services.picks_settlement_service import PicksSettlementService

    low_odd_thr = float(settings.LOW_ODD_THRESHOLD)
    high_risk_thr = float(settings.HIGH_RISK_MIN_ODD)

    # 1. Football low-odd picks expose coherent value_alternative with pick_key & category
    pe = PicksRecommendationEngine()
    pred = {
        "expected_goals": {"home": 2.35, "away": 0.65, "total": 3.00},
        "probabilities_1x2": {"home_win": 0.78, "draw": 0.14, "away_win": 0.08},
        "goals_markets": {
            "over_1_5": 0.84,
            "over_2_5": 0.60,
            "under_2_5": 0.40,
            "over_3_5": 0.36,
            "under_3_5": 0.64,
            "btts_yes": 0.44,
            "btts_no": 0.56,
        },
        "first_half": {
            "expected_goals": {"home": 1.05, "away": 0.25, "total": 1.30},
            "probabilities_1x2": {"home_win": 0.62, "draw": 0.26, "away_win": 0.12, "double_chance_1x": 0.88, "double_chance_x2": 0.38},
            "goals_markets": {"over_0_5": 0.78, "over_1_5": 0.44, "under_1_5": 0.56},
        },
    }
    fb_picks = pe.generate_match_picks(
        "Arsenal FC", "Burnley FC", "ARS", "BUR", 1910.0, 1580.0,
        pred,
        {"expected": {"home": 7.0, "away": 3.0, "total": 10.0}, "total_lines": [{"line": 9.5, "over_prob": 0.62, "under_prob": 0.38}]},
        {"expected_cards": {"total_cards": 4.0}, "referee": {"name": "Por confirmar"}, "card_lines": [{"line": 3.5, "over_prob": 0.60, "under_prob": 0.40}]},
        {"top_shots_on_target": [], "top_goalscorers": []},
        {"has_history": False, "matches_count": 0},
        {"probability_shifts_pp": {"home_win_pp": 0.0, "away_win_pp": 0.0}, "xg_deltas": {"xg_home_delta": 0.0, "xg_away_delta": 0.0}},
    )
    assert fb_picks
    for pk in fb_picks:
        assert pk.get("risk_tier") in ("conservador", "equilibrado", "alto")
        if float(pk["fair_odd"]) >= high_risk_thr:
            assert pk["risk_tier"] == "alto"
        if float(pk["fair_odd"]) < low_odd_thr and pk.get("value_alternative"):
            va = pk["value_alternative"]
            assert va.get("pick_key")
            assert va.get("category")
            assert float(va["fair_odd"]) >= low_odd_thr

    # 2. Football settlement supports promoted/alternative keys cleanly
    svc = PicksSettlementService(ledger=None)  # type: ignore[arg-type]
    summary_win = {
        "header": {"competitions": [{
            "status": {"type": {"name": "STATUS_FINAL", "state": "post"}},
            "competitors": [{"id": "1", "homeAway": "home", "score": "3"}, {"id": "2", "homeAway": "away", "score": "1"}],
        }]},
        "boxscore": {"teams": []},
    }
    assert svc._grade_football({"pick_key": "outcome_home"}, summary_win)[0] == "won"
    assert svc._grade_football({"pick_key": "goals_o25"}, summary_win)[0] == "won"

    # 3. NBA low-odd ML favorite generates settleable nba_spread_alt value_alternative (home & away)
    nba = NBAEngine()
    for h_team, a_team, expect_side in [
        (
            {"name": "Boston Celtics", "short": "BOS", "off": 124.0, "allowed": 104.0, "home_win_pct": 0.88, "l10_win_pct": 0.90},
            {"name": "Washington Wizards", "short": "WAS", "off": 105.0, "allowed": 121.0, "road_win_pct": 0.18, "l10_win_pct": 0.20},
            "home",
        ),
        (
            {"name": "Washington Wizards", "short": "WAS", "off": 105.0, "allowed": 121.0, "home_win_pct": 0.20, "l10_win_pct": 0.20},
            {"name": "Boston Celtics", "short": "BOS", "off": 124.0, "allowed": 104.0, "road_win_pct": 0.82, "l10_win_pct": 0.90},
            "away",
        ),
    ]:
        res = nba.analyze_game(h_team, a_team, league_avg=114.0)
        ml_pick = next(p for p in res["picks"] if p["id"] == "nba_ml")
        assert ml_pick["risk_tier"] in ("conservador", "equilibrado", "alto")
        assert float(ml_pick["fair_odd"]) < low_odd_thr
        va = ml_pick.get("value_alternative")
        assert va is not None
        assert va["pick_key"] == "nba_spread_alt"
        assert va["category"] == "Hándicap"
        assert va["spec"]["kind"] == "spread"
        assert va["spec"]["side"] == expect_side
        assert float(va["fair_odd"]) >= low_odd_thr

        # Verify _grade_nba grades the exact synthesized spec accurately
        line_val = float(va["spec"]["line"])
        if expect_side == "home":
            # Home wins by more than |line_val| -> won
            h_sc, a_sc = 120, int(120 + line_val - 2)
        else:
            # Away wins by more than line_val -> won
            h_sc, a_sc = 100, int(100 + line_val + 2)
        nba_final = {
            "header": {"competitions": [{
                "status": {"type": {"name": "STATUS_FINAL", "state": "post"}},
                "competitors": [
                    {"homeAway": "home", "score": str(h_sc)},
                    {"homeAway": "away", "score": str(a_sc)},
                ],
            }]},
        }
        status, _ = svc._grade_nba({"spec": json.dumps(va["spec"])}, nba_final)
        assert status == "won"


def test_f24_high_risk_generation_derivation_and_diversify():
    import asyncio
    import json
    from unittest.mock import AsyncMock, MagicMock
    from ogstats.core.config import get_current_local_date, settings
    from ogstats.engines import PicksRecommendationEngine
    from ogstats.engines.nba_engine import NBAEngine
    from ogstats.services.overview_service import OverviewService
    from ogstats.services.picks_settlement_service import PicksSettlementService

    high_risk_thr = float(settings.HIGH_RISK_MIN_ODD)

    # 1. Football engine attaches a coherent non-contradictory high-risk slot when none in top 3
    pe = PicksRecommendationEngine()
    pred = {
        "expected_goals": {"home": 2.00, "away": 0.90, "total": 2.90},
        "probabilities_1x2": {"home_win": 0.64, "draw": 0.21, "away_win": 0.15},
        "goals_markets": {
            "over_1_5": 0.80,
            "over_2_5": 0.57,
            "under_2_5": 0.43,
            "over_3_5": 0.44,
            "under_3_5": 0.56,
            "btts_yes": 0.49,
            "btts_no": 0.51,
        },
        "first_half": {
            "expected_goals": {"home": 0.90, "away": 0.35, "total": 1.25},
            "probabilities_1x2": {"home_win": 0.50, "draw": 0.32, "away_win": 0.18, "double_chance_1x": 0.82, "double_chance_x2": 0.50},
            "goals_markets": {"over_0_5": 0.74, "over_1_5": 0.40, "under_1_5": 0.60},
        },
    }
    fb_picks = pe.generate_match_picks(
        "Liverpool FC", "Everton FC", "LIV", "EVE", 1890.0, 1690.0,
        pred,
        {
            "expected": {"home": 6.6, "away": 4.0, "total": 10.6},
            "total_lines": [
                {"line": 8.5, "over_prob": 0.72, "under_prob": 0.28},
                {"line": 9.5, "over_prob": 0.61, "under_prob": 0.39},
                {"line": 10.5, "over_prob": 0.48, "under_prob": 0.52},
            ],
        },
        {
            "expected_cards": {"total_cards": 4.8},
            "referee": {"name": "M. Oliver", "rigor_index": 1.05},
            "card_lines": [
                {"line": 3.5, "over_prob": 0.70, "under_prob": 0.30},
                {"line": 4.5, "over_prob": 0.54, "under_prob": 0.46},
                {"line": 5.5, "over_prob": 0.43, "under_prob": 0.57},
            ],
        },
        {"top_shots_on_target": [], "top_goalscorers": []},
        {"has_history": False, "matches_count": 0},
        {"probability_shifts_pp": {"home_win_pp": 0.0, "away_win_pp": 0.0}, "xg_deltas": {"xg_home_delta": 0.0, "xg_away_delta": 0.0}},
    )
    hr_fb = [p for p in fb_picks if p.get("risk_tier") == "alto"]
    assert hr_fb, "Expected at least one coherent high-risk pick from football engine"
    assert float(hr_fb[0]["fair_odd"]) >= high_risk_thr
    assert float(hr_fb[0]["probability"]) >= 0.40
    assert hr_fb[0]["category"] in ("Resultado", "Goles", "Córners", "Tarjetas")

    # 2. NBA engine generates a settleable high-risk spread/total pick
    nba = NBAEngine()
    svc = PicksSettlementService(ledger=None)  # type: ignore[arg-type]
    nba_res = nba.analyze_game(
        {"name": "Boston Celtics", "short": "BOS", "off": 120.0, "allowed": 108.0, "home_win_pct": 0.78, "l10_win_pct": 0.80},
        {"name": "Miami Heat", "short": "MIA", "off": 110.0, "allowed": 112.0, "road_win_pct": 0.45, "l10_win_pct": 0.50},
        league_avg=114.0,
    )
    hr_nba = [p for p in nba_res["picks"] if p.get("risk_tier") == "alto"]
    assert hr_nba, "Expected NBA high-risk pick"
    assert hr_nba[0]["id"] in ("nba_spread_hr", "nba_total_hr", "nba_spread", "nba_total", "nba_ml")
    assert float(hr_nba[0]["fair_odd"]) >= high_risk_thr
    assert float(hr_nba[0]["probability"]) >= 0.42
    # Confirm spec grades cleanly
    status, _ = svc._grade_nba(
        {"spec": json.dumps(hr_nba[0]["spec"])},
        {
            "header": {"competitions": [{
                "status": {"type": {"name": "STATUS_FINAL", "state": "post"}},
                "competitors": [
                    {"homeAway": "home", "score": "122"},
                    {"homeAway": "away", "score": "100"},
                ],
            }]},
        },
    )
    assert status in ("won", "lost")

    # 3. OverviewService preserves direct high-risk picks AND derives fallback from value_alternative
    today_iso = get_current_local_date().isoformat()
    mock_analysis = MagicMock()
    mock_analysis.gateway = MagicMock()
    mock_analysis.gateway.get_fixtures = AsyncMock(return_value=([], False, "mock"))
    mock_analysis.get_league_predictions = AsyncMock(
        return_value={
            "matches": [
                {
                    "id": 99001,
                    "league_code": "PL",
                    "league_name": "Premier League",
                    "home_team": "Arsenal FC",
                    "away_team": "Chelsea FC",
                    "date": f"{today_iso}T18:00:00Z",
                    "local_date": today_iso,
                    "local_time": "18:00",
                    "time_valid": True,
                    "status_state": "pre",
                    "elo_ratings": {"home": 1860, "away": 1720},
                    "h2h": {"has_history": False},
                    "recommended_picks": [
                        {
                            "id": "outcome_1x",
                            "category": "Resultado",
                            "market_label": "Doble Oportunidad",
                            "selection": "ARS o Empate (1X)",
                            "probability": 0.78,
                            "probability_pct": "78.0%",
                            "fair_odd": 1.28,
                            "confluence_score": 82.0,
                            "confidence_label": "Alta",
                            "rationale": "Solidez local.",
                            "risk_tier": "conservador",
                            "is_official": True,
                            "value_alternative": {
                                "pick_key": "goals_o35",
                                "category": "Goles",
                                "selection": "Más de 3.5 Goles",
                                "market_label": "Total de Goles",
                                "probability": 0.48,
                                "probability_pct": "48.0%",
                                "fair_odd": 2.08,
                                "american_odd": 108,
                                "rationale": "Alternativa de mayor cuota.",
                            },
                        }
                    ],
                }
            ]
        }
    )
    mock_nba = MagicMock()
    mock_nba.get_games = AsyncMock(return_value={"games": [], "live_games_count": 0})
    ov = OverviewService(mock_analysis, mock_nba)
    # Seed fixture so PL is considered active today
    from ogstats.domain.entities import MatchFixture, RefereeProfile
    mock_analysis.gateway.get_fixtures = AsyncMock(
        side_effect=lambda code, **kw: (
            [MatchFixture(id=99001, league_code="PL", utc_date=f"{today_iso}T18:00:00Z", local_date=today_iso, status_state="pre", referee=RefereeProfile(name="Ref"), home_team="Arsenal FC", away_team="Chelsea FC")],
            False,
            "mock",
        ) if code == "PL" else ([], False, "mock")
    )
    ov_res = asyncio.run(ov.get_welcome_overview(tz="UTC"))
    derived_hr = [p for p in ov_res["top_picks"] if p.get("risk_tier") == "alto"]
    assert derived_hr, "OverviewService should derive high-risk pick from value_alternative when none direct"
    assert derived_hr[0]["pick_key"] == "goals_o35"
    assert float(derived_hr[0]["fair_odd"]) >= 1.80

    # 4. Also verify direct NBA high-risk pick passes _collect_nba_picks & _diversify
    mock_nba.get_games = AsyncMock(
        return_value={
            "games": [
                {
                    "id": 99501,
                    "date": f"{today_iso}T23:00:00Z",
                    "local_date": today_iso,
                    "local_time": "17:00",
                    "time_valid": True,
                    "state": "pre",
                    "home": {"name": "Boston Celtics", "short": "BOS", "record": "20-5"},
                    "away": {"name": "Miami Heat", "short": "MIA", "record": "12-13"},
                    "ratings": {"home_off": 120.0, "away_off": 110.0},
                    "analysis": nba_res,
                }
            ],
            "live_games_count": 0,
        }
    )
    ov_nba = OverviewService(mock_analysis, mock_nba)
    ov_nba_res = asyncio.run(ov_nba.get_welcome_overview(tz="UTC"))
    nba_hr_curated = [p for p in ov_nba_res["top_picks"] if p["sport"] == "nba" and p.get("risk_tier") == "alto"]
    assert nba_hr_curated, "OverviewService should include direct NBA high-risk pick (Hándicap/Total)"


def test_f25_p3_match_script_blend_and_coherence():
    from ogstats.domain.entities import MatchFixture, RefereeProfile
    from ogstats.engines import PicksRecommendationEngine
    from ogstats.engines.statistical_guards import (
        are_picks_script_incoherent,
        blend_recent_vs_baseline,
        classify_match_script,
        compute_script_alignment_adjustment,
    )
    from ogstats.services.match_analysis_service import MatchAnalysisService

    # 1. Sample-bounded blend_recent_vs_baseline
    assert blend_recent_vs_baseline(3.0, 1.5, 0) == 1.5
    b_small = blend_recent_vs_baseline(3.0, 1.5, 1)  # w=0.15 -> 1.725
    b_large = blend_recent_vs_baseline(3.0, 1.5, 10)  # w=0.35 -> 2.025
    assert 1.5 < b_small < b_large < 3.0
    # Extreme Z-score dampens recent pull compared to normal Z-score
    b_damped = blend_recent_vs_baseline(3.0, 1.5, 10, z_score=2.5)
    assert 1.5 < b_damped < b_large

    # 2. Match script classification across tactical regimes
    s_dom_h, c_dom_h = classify_match_script(2.3, 0.7, 160, 6.8, 3.6, 1.0)
    assert s_dom_h == "dominio_local" and 0.55 <= c_dom_h <= 0.95
    s_dom_a, _ = classify_match_script(0.7, 2.2, -140, 3.5, 6.4, 1.0)
    assert s_dom_a == "dominio_visitante"
    s_open, _ = classify_match_script(1.9, 1.5, 20, 6.0, 5.2, 1.0)
    assert s_open == "partido_abierto"
    s_closed, _ = classify_match_script(1.1, 0.9, 15, 4.2, 3.8, 1.15)
    assert s_closed == "duelo_cerrado"
    s_eq, _ = classify_match_script(1.5, 1.2, 30, 5.0, 4.5, 1.0)
    assert s_eq == "equilibrado"

    # 3. Script alignment bonuses/penalties & cross-market incoherence guard
    assert compute_script_alignment_adjustment("partido_abierto", "goals_o25", "Goles") >= 2.0
    assert compute_script_alignment_adjustment("partido_abierto", "goals_u25", "Goles") < 0
    assert compute_script_alignment_adjustment("duelo_cerrado", "corners_over_10.5", "Córners") < 0
    assert are_picks_script_incoherent("goals_u25", "corners_over_10.5") is True
    assert are_picks_script_incoherent("goals_o25", "corners_over_10.5") is False

    # 4. generate_match_picks attaches match_script and avoids incoherent goals_u25 + corners_over_10.5
    pe = PicksRecommendationEngine()
    pred_closed = {
        "expected_goals": {"home": 1.15, "away": 0.90, "total": 2.05},
        "probabilities_1x2": {"home_win": 0.44, "draw": 0.30, "away_win": 0.26},
        "goals_markets": {"over_1_5": 0.62, "over_2_5": 0.35, "under_2_5": 0.65, "over_3_5": 0.16, "under_3_5": 0.84, "btts_yes": 0.39, "btts_no": 0.61},
        "first_half": {
            "expected_goals": {"home": 0.50, "away": 0.40, "total": 0.90},
            "probabilities_1x2": {"home_win": 0.36, "draw": 0.42, "away_win": 0.22, "double_chance_1x": 0.78, "double_chance_x2": 0.64},
            "goals_markets": {"over_0_5": 0.59, "over_1_5": 0.22, "under_1_5": 0.78},
        },
    }
    picks = pe.generate_match_picks(
        "Getafe CF", "Atletico Madrid", "GET", "ATM", 1640.0, 1660.0,
        pred_closed,
        {
            "expected": {"home": 5.5, "away": 5.0, "total": 10.5},
            "total_lines": [
                {"line": 9.5, "over_prob": 0.56, "under_prob": 0.44},
                {"line": 10.5, "over_prob": 0.48, "under_prob": 0.52},
            ],
        },
        {"expected_cards": {"total_cards": 5.1}, "referee": {"name": "J. Gil", "rigor_index": 1.15}, "card_lines": [{"line": 4.5, "over_prob": 0.62, "under_prob": 0.38}]},
        {"top_shots_on_target": [], "top_goalscorers": []},
        {"has_history": False, "matches_count": 0},
        {"probability_shifts_pp": {"home_win_pp": 0.0, "away_win_pp": 0.0}, "xg_deltas": {"xg_home_delta": 0.0, "xg_away_delta": 0.0}},
    )
    assert picks
    assert all(p.get("match_script") == "duelo_cerrado" for p in picks)
    pick_ids = {p["id"] for p in picks}
    assert not ("goals_u25" in pick_ids and "corners_over_10.5" in pick_ids)

    # 5. MatchAnalysisService exposes optional match_script & script_confidence
    svc = MatchAnalysisService()
    fx = MatchFixture(
        id=99801,
        league_code="PL",
        utc_date="2026-12-20T15:00:00Z",
        referee=RefereeProfile(name="Ref"),
        home_team="Arsenal FC",
        away_team="Chelsea FC",
    )
    rep = svc.build_full_match_report(fixture=fx)
    assert rep.get("match_script") in ("dominio_local", "dominio_visitante", "partido_abierto", "duelo_cerrado", "equilibrado")
    assert 0.55 <= float(rep.get("script_confidence") or 0.0) <= 0.95


if __name__ == "__main__":
    test_elo_engine()
    test_goals_poisson_dixon_coles()
    test_corners_negative_binomial()
    test_expected_cards_referee_rigor()
    test_absence_impact_and_penalty_reassignment()
    test_multi_market_monte_carlo()
    test_h2h_engine_with_and_without_history()
    test_picks_recommendation_engine()
    test_live_progression_engine_conditional_state()
    test_timezone_date_projection()
    test_picks_sweet_spot_line_escalation_psg_case()
    test_parlay_recommendation_engine()
    test_goals_first_half_and_35_markets()
    test_picks_multi_engine_confluence_and_odds_freedom()
    test_settlement_1t_1h_and_35_markets()
    test_f7a_dnb_settlement_local_time_and_team_comparison()
    test_f8a_strict_stat_labels_and_condition_labels()
    test_f9a_1t_blocking_ht_minute_45_and_dual_evidence()
    test_f11a_full_match_priority_over_low_odd_1t()
    test_f11b_dynamic_line_escalation_across_markets()
    test_f12_calibration_zscore_and_correlations()
    print("ALL QUANTITATIVE ENGINE TESTS PASSED!")
