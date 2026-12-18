"""PicksLedger dual-backend tests (SQLite behaviour + PostgreSQL URL handling, no live PG required)."""

from ogstats.infrastructure.repositories.picks_ledger import PicksLedger, normalize_database_url


def _picks():
    return [
        {"id": "p1", "category": "Goles", "market": "Over 2.5", "selection": "Más de 2.5", "probability": 0.62, "fair_odd": 1.61},
        {"id": "p2", "category": "BTTS", "market": "BTTS", "selection": "Sí", "probability": 0.58, "fair_odd": 1.72},
    ]


def test_normalize_database_url_scheme_and_ssl():
    assert normalize_database_url("postgres://u:p@db.neon.tech/app") == "postgresql://u:p@db.neon.tech/app?sslmode=require"
    assert normalize_database_url("postgresql://u:p@localhost:5432/app") == "postgresql://u:p@localhost:5432/app"
    assert normalize_database_url("postgresql://u:p@host/app?sslmode=disable").endswith("sslmode=disable")


def test_sqlite_backend_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://ignored@example.com/db")
    ledger = PicksLedger(db_path=tmp_path / "ledger.db")  # explicit db_path forces SQLite
    assert ledger.is_postgres is False

    assert ledger.record_match_picks("football", "PL", 1, "A", "B", "2026-01-01T12:00:00Z", _picks()) == 2
    assert ledger.record_match_picks("football", "PL", 1, "A", "B", "2026-01-01T12:00:00Z", _picks()) == 0
    assert ledger.has_match("football", 1) is True

    stored = ledger.get_match_picks("football", 1)
    assert len(stored) == 2 and stored[0]["status"] == "pending"

    assert len(ledger.due_pending()) == 2
    ledger.set_result(stored[0]["id"], "won", "ok")
    report = ledger.build_report()
    assert report["summary"]["total"] == 2 and report["summary"]["won"] == 1


def test_f13a_clv_migration_capture_and_report(tmp_path):
    import sqlite3
    from ogstats.infrastructure.repositories.picks_ledger import compute_clv_pct

    # 1. Legacy SQLite schema without CLV columns gets safely migrated via ALTER TABLE
    db_file = tmp_path / "legacy_clv.db"
    conn = sqlite3.connect(db_file)
    conn.execute(
        "CREATE TABLE picks (id INTEGER PRIMARY KEY AUTOINCREMENT, sport TEXT NOT NULL, league TEXT NOT NULL, "
        "match_id INTEGER NOT NULL, home_team TEXT NOT NULL, away_team TEXT NOT NULL, match_date TEXT NOT NULL, "
        "pick_key TEXT NOT NULL, category TEXT NOT NULL, market TEXT NOT NULL, selection TEXT NOT NULL, "
        "probability REAL NOT NULL, fair_odd REAL, confidence TEXT, spec TEXT, "
        "status TEXT NOT NULL DEFAULT 'pending', result_note TEXT, created_at TEXT NOT NULL, settled_at TEXT, "
        "UNIQUE(sport, match_id, pick_key))"
    )
    conn.commit()
    conn.close()

    ledger = PicksLedger(db_path=db_file)
    cols = {r[1] for r in sqlite3.connect(db_file).execute("PRAGMA table_info(picks)").fetchall()}
    assert {"opening_market_odds", "closing_market_odds", "clv_pct"}.issubset(cols)

    # 2. CLV calculation & update_closing_odds + build_report summary
    assert compute_clv_pct(2.00, 1.80) == round(((1.0 / 1.80) - (1.0 / 2.00)) * 100.0, 2)
    picks = [
        {"id": "outcome_home", "category": "Resultado", "market": "1X2", "selection": "Local", "probability": 0.60, "fair_odd": 1.67, "opening_market_odds": 2.00},
        {"id": "goals_o25", "category": "Goles", "market": "O2.5", "selection": "Más de 2.5", "probability": 0.58, "fair_odd": 1.72, "opening_market_odds": 1.80},
    ]
    assert ledger.record_match_picks("football", "PL", 77, "A", "B", "2026-12-09T15:00:00Z", picks) == 2
    assert ledger.update_closing_odds("football", 77, {"outcome_home": 1.80, "goals_o25": 1.90}) == 2

    rep = ledger.build_report("football")
    assert rep["summary"]["clv_sample_size"] == 2
    assert rep["summary"]["positive_clv_rate"] == 50.0
    assert rep["summary"]["avg_clv_pct"] is not None


def test_phase1_shadow_mode_migration_and_gates(tmp_path):
    import sqlite3
    from ogstats.engines.statistical_guards import is_shadow_pick

    assert is_shadow_pick("football", "Jugador", 0.72) is True
    assert is_shadow_pick("football", "Goleador", 0.65) is True
    assert is_shadow_pick("football", "1er Tiempo", 0.78) is True
    assert is_shadow_pick("football", "Córners", 0.57) is True
    assert is_shadow_pick("football", "Córners", 0.64) is False
    assert is_shadow_pick("nba", "Hándicap", 0.70) is True
    assert is_shadow_pick("nba", "Total", 0.70) is True
    assert is_shadow_pick("nba", "Moneyline", 0.66) is False

    ledger = PicksLedger(db_path=tmp_path / "shadow.db")
    cols = {r[1] for r in sqlite3.connect(tmp_path / "shadow.db").execute("PRAGMA table_info(picks)").fetchall()}
    assert {"published", "raw_probability"}.issubset(cols)

    picks = [
        {
            "id": "corners_o85", "category": "Córners", "market": "Córners O8.5",
            "selection": "Más de 8.5", "probability": 0.65, "raw_probability": 0.67,
            "fair_odd": 1.54, "published": True,
        },
        {
            "id": "sot_player_1", "category": "Jugador", "market": "Tiros a Puerta",
            "selection": "Jugador X 1+ TAP", "probability": 0.68, "raw_probability": 0.68,
            "fair_odd": 1.47, "published": False,
        },
    ]
    assert ledger.record_match_picks("football", "PL", 99, "Arsenal", "Chelsea", "2025-01-01T12:00:00Z", picks) == 2

    # Both official and shadow picks remain settleable via due_pending()
    due = ledger.due_pending()
    assert len(due) == 2
    for row in due:
        ledger.set_result(row["id"], "won" if row["published"] == 1 else "lost", "checked")

    rep_pub = ledger.build_report("football", published_only=True)
    assert rep_pub["summary"]["total"] == 1
    assert rep_pub["summary"]["won"] == 1
    assert rep_pub["summary"]["shadow_count"] == 1

    rep_all = ledger.build_report("football", published_only=False)
    assert rep_all["summary"]["total"] == 2
    assert rep_all["summary"]["won"] == 1
    assert rep_all["summary"]["lost"] == 1


def test_phase2_hierarchical_platt_and_wilson_tiers(tmp_path):
    from ogstats.engines.calibration import (
        HierarchicalPlattCalibrator,
        calibrated_confidence_tier,
        wilson_lower_bound,
    )

    # Wilson lower bound penalizes small samples and low hit rates
    assert wilson_lower_bound(7, 10) < wilson_lower_bound(70, 100)
    assert calibrated_confidence_tier(0.75, segment_wins=24, segment_n=30) == "Alta"
    # High p_cal cannot reach "Alta" if historical segment Wilson LB < 0.63
    assert calibrated_confidence_tier(0.75, segment_wins=15, segment_n=30) != "Alta"
    assert calibrated_confidence_tier(0.66, is_shadow=True) == "Sombra"

    # Synthetic overconfident football category ("Goles": pred ~0.72, actual ~0.55)
    rows = []
    for i in range(40):
        rows.append({
            "sport": "football",
            "category": "Goles",
            "league": "PL",
            "raw_probability": 0.72,
            "probability": 0.72,
            "status": "won" if i < 22 else "lost",
        })
    # Strong football category ("Resultado": pred ~0.72, actual ~0.75)
    for i in range(40):
        rows.append({
            "sport": "football",
            "category": "Resultado",
            "league": "PL",
            "raw_probability": 0.72,
            "probability": 0.72,
            "status": "won" if i < 30 else "lost",
        })

    cal = HierarchicalPlattCalibrator.fit(rows)
    p_goals = cal.predict("football", "Goles", 0.72, league="PL")
    p_res = cal.predict("football", "Resultado", 0.72, league="PL")
    assert p_goals < 0.68
    assert p_res > p_goals
    assert cal.confidence_tier("football", "Resultado", 0.74) == "Alta"
    assert cal.confidence_tier("football", "Goles", 0.74) != "Alta"

    # Ledger integration
    ledger = PicksLedger(db_path=tmp_path / "platt.db")
    picks = [
        {
            "id": f"g_{i}", "category": "Goles", "market": "O2.5",
            "selection": "Más de 2.5", "probability": 0.70, "raw_probability": 0.74,
            "fair_odd": 1.43, "published": True,
        }
        for i in range(25)
    ]
    ledger.record_match_picks("football", "PL", 500, "A", "B", "2025-01-01T12:00:00Z", picks)
    for idx, row in enumerate(ledger.due_pending()):
        ledger.set_result(row["id"], "won" if idx < 13 else "lost", "checked")

    ledger_cal = ledger.get_platt_calibrator("football")
    assert ledger_cal.predict("football", "Goles", 0.74, league="PL") < 0.74


def test_phase3_logit_market_blending_and_ev():
    from ogstats.engines.calibration import blend_logit_probabilities, calibrated_market_ev_pct

    # Logit blend falls between model and market and preserves extremes better than linear average
    blended = blend_logit_probabilities(0.75, 0.60, w_model=0.65, w_market=0.35)
    assert 0.60 < blended < 0.75
    assert blend_logit_probabilities(0.72, None) == 0.72
    assert blend_logit_probabilities(0.72, 0.01) == 0.72  # out-of-range market ignored

    # Positive EV when calibrated probability > market implied probability
    ev_pos = calibrated_market_ev_pct(0.65, 0.55)
    ev_neg = calibrated_market_ev_pct(0.50, 0.60)
    assert ev_pos is not None and ev_pos > 15.0
    assert ev_neg is not None and ev_neg < -10.0


def test_phase4_5_segment_gates_killswitch_and_no_leakage(tmp_path):
    from ogstats.engines.calibration import evaluate_segment_gates
    from ogstats.engines.statistical_guards import is_shadow_pick

    # Small-sample leagues (FL1, DED, ECL, PPL) enforce >= 62% floor
    assert is_shadow_pick("football", "Córners", 0.60, league="PL") is False
    assert is_shadow_pick("football", "Córners", 0.60, league="FL1") is True
    assert is_shadow_pick("football", "Córners", 0.63, league="FL1") is False

    # Dynamic kill-switch routes degraded segments to shadow mode
    assert is_shadow_pick("football", "Goles", 0.68, killed_categories={"Goles"}) is True

    # Rolling gate & no-leakage check in ledger: pending picks MUST NOT influence Platt or gates
    ledger = PicksLedger(db_path=tmp_path / "gates.db")
    degraded = [
        {
            "id": f"bad_{i}", "category": "Goles", "market": "O2.5",
            "selection": "Más de 2.5", "probability": 0.72, "raw_probability": 0.72,
            "fair_odd": 1.39, "published": True,
        }
        for i in range(35)
    ]
    ledger.record_match_picks("football", "PL", 801, "A", "B", "2025-01-01T12:00:00Z", degraded)
    for idx, row in enumerate(ledger.due_pending()):
        # Only 12 wins out of 35 (~34.3%) -> triggers rolling kill-switch
        ledger.set_result(row["id"], "won" if idx < 12 else "lost", "checked")

    # Add 50 future pending picks: must be ignored (no data leakage)
    future_pending = [
        {
            "id": f"pend_{i}", "category": "Goles", "market": "O2.5",
            "selection": "Más de 2.5", "probability": 0.72, "raw_probability": 0.72,
            "fair_odd": 1.39, "published": True,
        }
        for i in range(50)
    ]
    ledger.record_match_picks("football", "PL", 802, "C", "D", "2099-01-01T12:00:00Z", future_pending)

    killed = ledger.get_killed_categories("football")
    assert "Goles" in killed

    gates = evaluate_segment_gates([
        {"id": i, "sport": "football", "category": "Córners", "probability": 0.66, "match_date": f"2025-01-{(i % 28) + 1:02d}", "status": "won" if i < 32 else "lost"}
        for i in range(45)
    ])
    assert gates[("football", "Córners")].promote_ready is True
    assert gates[("football", "Córners")].killed is False


def test_e1_odds_adapter_devig_and_book_odds():
    from ogstats.infrastructure.providers.open_sports_gateway import OpenSportsGateway

    # 1. ESPN _parse_market_odds extracts both devigged probs and raw decimal book_odds
    comp = {
        "odds": [{
            "provider": {"displayName": "ESPN BET"},
            "moneyline": {
                "home": {"close": {"odds": "-150"}},
                "draw": {"close": {"odds": "+280"}},
                "away": {"close": {"odds": "+400"}},
            },
            "total": {
                "over": {"close": {"line": "o2.5", "odds": "-115"}},
                "under": {"close": {"line": "u2.5", "odds": "-105"}},
            },
        }]
    }
    parsed_espn = OpenSportsGateway._parse_market_odds(comp)
    assert parsed_espn is not None
    assert abs(parsed_espn["home_win"] + parsed_espn["draw"] + parsed_espn["away_win"] - 1.0) < 1e-3
    assert parsed_espn["book_odds"]["home_win"] == round(1.0 + 100.0 / 150.0, 4)
    assert parsed_espn["book_odds"]["over_2_5"] == round(1.0 + 100.0 / 115.0, 4)

    # 2. The Odds API parser picks best available decimal odds and devigs cleanly
    toa_events = [{
        "home_team": "Arsenal",
        "away_team": "Chelsea",
        "bookmakers": [
            {
                "title": "Bet365",
                "markets": [
                    {
                        "key": "h2h",
                        "outcomes": [
                            {"name": "Arsenal", "price": 1.80},
                            {"name": "Draw", "price": 3.60},
                            {"name": "Chelsea", "price": 4.50},
                        ],
                    },
                    {
                        "key": "totals",
                        "outcomes": [
                            {"name": "Over", "point": 2.5, "price": 1.92},
                            {"name": "Under", "point": 2.5, "price": 1.90},
                        ],
                    },
                ],
            },
            {
                "title": "Pinnacle",
                "markets": [
                    {
                        "key": "h2h",
                        "outcomes": [
                            {"name": "Arsenal", "price": 1.85},
                            {"name": "Draw", "price": 3.70},
                            {"name": "Chelsea", "price": 4.60},
                        ],
                    },
                ],
            },
        ],
    }]
    parsed_toa = OpenSportsGateway.parse_the_odds_api_events(toa_events)
    ars = parsed_toa[("arsenal", "chelsea")]
    assert ars["provider"] == "Pinnacle"
    assert ars["book_odds"]["home_win"] == 1.85
    assert ars["book_odds"]["over_2_5"] == 1.92
    assert abs(ars["home_win"] + ars["draw"] + ars["away_win"] - 1.0) < 1e-3


def test_e2_e4_e5_segment_health_player_eb_and_user_tracker(tmp_path):
    from ogstats.engines.player_props_engine import PlayerPropsEngine

    # E4: Empirical Bayes positional shrinkage curbs extreme outlier SOT rates
    raw_outlier = 2.60
    shrunk_fwd = PlayerPropsEngine._shrink_rate(raw_outlier, "FWD", "sot", 85.0)
    shrunk_low_min = PlayerPropsEngine._shrink_rate(raw_outlier, "FWD", "sot", 45.0)
    assert shrunk_fwd < raw_outlier
    assert shrunk_low_min < shrunk_fwd

    # E2 + E5: segment_health in report & user_bets personal tracker
    ledger = PicksLedger(db_path=tmp_path / "tracker.db")
    rep = ledger.build_report()
    assert "segment_health" in rep

    bet_id = ledger.add_user_bet({
        "sport": "football",
        "league": "PL",
        "match_id": 1001,
        "home_team": "Arsenal",
        "away_team": "Chelsea",
        "match_date": "2026-12-13T15:00:00Z",
        "category": "Resultado",
        "market": "Ganador",
        "selection": "Arsenal",
        "user_odd": 2.00,
        "stake_units": 2.0,
    })
    assert bet_id > 0
    assert ledger.settle_user_bet(bet_id, "won", closing_odd=1.80) is True

    summary = ledger.get_user_tracker_summary()
    assert summary["summary"]["won"] == 1
    assert summary["summary"]["net_units"] == 2.0
    assert summary["summary"]["roi_pct"] == 100.0
    assert summary["summary"]["avg_clv_pct"] is not None and summary["summary"]["avg_clv_pct"] > 0
    assert ledger.delete_user_bet(bet_id) is True


def test_f17_segment_health_insufficient_sample_and_shadow_filter(tmp_path):
    ledger = PicksLedger(db_path=tmp_path / "f17_health.db")
    ledger.record_match_picks(
        "football",
        "PL",
        2001,
        "Arsenal",
        "Chelsea",
        "2026-12-13T15:00:00Z",
        [
            {
                "id": "pub_1",
                "category": "Resultado",
                "market": "1X2",
                "selection": "Victoria Arsenal",
                "probability": 0.72,
                "fair_odd": 1.39,
                "published": True,
            },
            {
                "id": "sh_1",
                "category": "Córners",
                "market": "Córners",
                "selection": "Más de 9.5 Córners",
                "probability": 0.61,
                "fair_odd": 1.64,
                "published": False,
            },
        ],
    )
    for row in ledger.due_pending():
        ledger.set_result(row["id"], "won", "ok")

    rep_pub = ledger.build_report("football", published_only=True)
    assert rep_pub["summary"]["total"] == 1
    assert rep_pub["summary"]["shadow_count"] == 1

    rep_all = ledger.build_report("football", published_only=False)
    assert rep_all["summary"]["total"] == 2
    # n < 30 must be marked INSUFFICIENT_SAMPLE, never ACTIVE
    assert len(rep_pub["segment_health"]) >= 1
    for seg in rep_pub["segment_health"]:
        assert seg["n"] < 30
        assert seg["status"] == "INSUFFICIENT_SAMPLE"


def test_f21c_user_bets_schema_and_auto_settlement(tmp_path):
    import asyncio
    import sqlite3
    from ogstats.infrastructure.repositories.picks_ledger import PicksLedger
    from ogstats.services.picks_settlement_service import PicksSettlementService

    db_file = tmp_path / "tracker.db"
    ledger = PicksLedger(db_path=db_file)
    cols = {r[1] for r in sqlite3.connect(db_file).execute("PRAGMA table_info(user_bets)").fetchall()}
    assert {"pick_key", "spec", "result_note"}.issubset(cols)

    # 1) Pre-settled pick in `picks` table is reused with zero ESPN calls
    ledger.record_match_picks(
        "football",
        "PL",
        5001,
        "Arsenal",
        "Chelsea",
        "2025-01-01T12:00:00Z",
        [
            {
                "id": "outcome_home",
                "category": "Resultado",
                "market": "1X2",
                "selection": "Victoria Arsenal",
                "probability": 0.72,
                "fair_odd": 1.39,
                "published": True,
            }
        ],
    )
    for row in ledger.due_pending():
        ledger.set_result(row["id"], "won", "Final 2-0", closing_market_odds=1.35)

    bet_id = ledger.add_user_bet(
        {
            "sport": "football",
            "league": "PL",
            "match_id": 5001,
            "home_team": "Arsenal",
            "away_team": "Chelsea",
            "match_date": "2025-01-01T12:00:00Z",
            "category": "Resultado",
            "market": "1X2",
            "selection": "Victoria Arsenal",
            "user_odd": 1.50,
            "stake_units": 2.0,
        }
    )
    assert bet_id > 0
    assert len(ledger.due_pending_user_bets()) == 1

    svc = PicksSettlementService(ledger)
    counts = asyncio.run(svc.settle_due_user_bets())
    assert counts["checked"] == 1
    assert counts["won"] == 1

    summary = ledger.get_user_tracker_summary()
    assert summary["summary"]["won"] == 1
    assert summary["summary"]["pending"] == 0
    assert summary["bets"][0]["result_note"] == "Final 2-0"
    assert summary["bets"][0]["profit_units"] == 1.0

    # 2) Fallback resolver handles legacy football and NBA selections without pick_key/spec
    key_fb, _ = svc._resolve_user_bet_pick_spec(
        {
            "sport": "football",
            "home_team": "PSG",
            "away_team": "Lyon",
            "category": "Goles",
            "market": "Total de Goles",
            "selection": "Más de 2.5 Goles",
        }
    )
    assert key_fb == "goals_o25"

    key_nba, spec_nba = svc._resolve_user_bet_pick_spec(
        {
            "sport": "nba",
            "home_team": "Lakers",
            "away_team": "Celtics",
            "category": "Total",
            "market": "Total",
            "selection": "Más de 224.5 Puntos",
        }
    )
    assert key_nba == "nba_total"
    assert '"side": "over"' in (spec_nba or "")
