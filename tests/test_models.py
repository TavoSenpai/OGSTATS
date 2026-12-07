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
    print("ALL QUANTITATIVE ENGINE TESTS PASSED!")
