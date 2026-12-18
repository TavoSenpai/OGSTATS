"""Tests for Google OAuth session auth, HttpOnly JWT cookies, and multi-user tracker isolation."""

import asyncio
from fastapi.testclient import TestClient

from ogstats.core import auth as auth_core
from ogstats.core.config import settings
from ogstats.infrastructure.repositories.picks_ledger import PicksLedger
from ogstats.presentation.api import dependencies as deps
from ogstats.presentation.api.app import create_app
from ogstats.presentation.api.routers import auth as auth_router
from ogstats.presentation.api.routers import reports as reports_router
from ogstats.services.picks_settlement_service import PicksSettlementService


def _setup_isolated_env(tmp_path, monkeypatch):
    ledger = PicksLedger(db_path=tmp_path / "auth_tracker.db")
    svc = PicksSettlementService(ledger)
    monkeypatch.setattr(deps, "picks_ledger", ledger)
    monkeypatch.setattr(deps, "settlement_service", svc)
    monkeypatch.setattr(auth_core, "picks_ledger", ledger)
    monkeypatch.setattr(auth_router, "picks_ledger", ledger)
    monkeypatch.setattr(reports_router, "picks_ledger", ledger)
    monkeypatch.setattr(reports_router, "settlement_service", svc)
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_ID", "test-google-client-id.apps.googleusercontent.com")
    monkeypatch.setattr(settings, "AUTH_JWT_SECRET", "test-jwt-secret-key-32-chars-minimum!")
    monkeypatch.setattr(settings, "AUTO_SETTLE_ON_READ", False)
    return ledger, svc, TestClient(create_app())


def test_auth_config_fail_closed_503(tmp_path, monkeypatch):
    _, _, client = _setup_isolated_env(tmp_path, monkeypatch)
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_ID", "")
    monkeypatch.setattr(settings, "AUTH_JWT_SECRET", "")

    res = client.post("/api/auth/google", json={"credential": "dummy.google.token"})
    assert res.status_code == 503


def test_tracker_requires_auth_and_me_unauthenticated(tmp_path, monkeypatch):
    _, _, client = _setup_isolated_env(tmp_path, monkeypatch)

    me = client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json() == {"authenticated": False, "user": None}

    assert client.get("/api/reports/tracker").status_code == 401
    assert (
        client.post(
            "/api/reports/tracker",
            json={
                "sport": "football",
                "league": "PL",
                "match_id": 100,
                "home_team": "Arsenal",
                "away_team": "Chelsea",
                "match_date": "2026-12-14T18:00:00Z",
                "category": "Goles",
                "market": "Total de Goles",
                "selection": "Más de 2.5 Goles",
                "user_odd": 1.85,
                "stake_units": 1.0,
            },
        ).status_code
        == 401
    )
    assert client.patch("/api/reports/tracker/1", json={"status": "won"}).status_code == 401
    assert client.delete("/api/reports/tracker/1").status_code == 401


def test_google_login_logout_and_multiuser_tracker_isolation(tmp_path, monkeypatch):
    ledger, svc, client_a = _setup_isolated_env(tmp_path, monkeypatch)
    client_b = TestClient(client_a.app)

    profiles = {
        "token_user_a": {
            "sub": "google-sub-a",
            "email": "alice@example.com",
            "email_verified": True,
            "name": "Alice",
            "picture": "https://lh3.googleusercontent.com/a/alice",
            "iss": "accounts.google.com",
        },
        "token_user_b": {
            "sub": "google-sub-b",
            "email": "bob@example.com",
            "email_verified": True,
            "name": "Bob",
            "picture": "https://lh3.googleusercontent.com/a/bob",
            "iss": "https://accounts.google.com",
        },
    }

    def fake_verify(token, _req, audience=None):
        assert audience == settings.GOOGLE_CLIENT_ID
        if token not in profiles:
            raise ValueError("bad token")
        return profiles[token]

    monkeypatch.setattr(auth_core.google_id_token, "verify_oauth2_token", fake_verify)

    # Login User A
    res_a = client_a.post("/api/auth/google", json={"credential": "token_user_a"})
    assert res_a.status_code == 200
    assert res_a.json()["user"]["email"] == "alice@example.com"
    assert auth_core.SESSION_COOKIE_NAME in client_a.cookies

    me_a = client_a.get("/api/auth/me")
    assert me_a.status_code == 200
    assert me_a.json()["authenticated"] is True
    assert me_a.json()["user"]["name"] == "Alice"

    # Login User B
    res_b = client_b.post("/api/auth/google", json={"credential": "token_user_b"})
    assert res_b.status_code == 200
    assert res_b.json()["user"]["email"] == "bob@example.com"

    # User A saves 2 different picks
    bet_a1 = client_a.post(
        "/api/reports/tracker",
        json={
            "sport": "football",
            "league": "PL",
            "match_id": 7001,
            "home_team": "Arsenal",
            "away_team": "Chelsea",
            "match_date": "2025-01-01T12:00:00Z",
            "category": "Resultado",
            "market": "1X2",
            "selection": "Victoria Arsenal",
            "pick_key": "outcome_home",
            "user_odd": 1.65,
            "stake_units": 1.0,
        },
    )
    bet_a2 = client_a.post(
        "/api/reports/tracker",
        json={
            "sport": "football",
            "league": "PL",
            "match_id": 7001,
            "home_team": "Arsenal",
            "away_team": "Chelsea",
            "match_date": "2025-01-01T12:00:00Z",
            "category": "Goles",
            "market": "Total de Goles",
            "selection": "Más de 2.5 Goles",
            "pick_key": "goals_o25",
            "user_odd": 1.90,
            "stake_units": 2.0,
        },
    )
    assert bet_a1.status_code == 200
    assert bet_a2.status_code == 200
    bet_a1_id = bet_a1.json()["id"]

    # User B saves 1 pick on the same match
    bet_b1 = client_b.post(
        "/api/reports/tracker",
        json={
            "sport": "football",
            "league": "PL",
            "match_id": 7001,
            "home_team": "Arsenal",
            "away_team": "Chelsea",
            "match_date": "2025-01-01T12:00:00Z",
            "category": "Resultado",
            "market": "1X2",
            "selection": "Victoria Arsenal",
            "pick_key": "outcome_home",
            "user_odd": 1.70,
            "stake_units": 0.5,
        },
    )
    assert bet_b1.status_code == 200

    # Strict isolation: Alice sees 2 bets, Bob sees 1 bet
    tr_a = client_a.get("/api/reports/tracker").json()
    tr_b = client_b.get("/api/reports/tracker").json()
    assert tr_a["summary"]["total"] == 2
    assert tr_b["summary"]["total"] == 1

    # IDOR check: Bob cannot delete or patch Alice's bet
    assert client_b.delete(f"/api/reports/tracker/{bet_a1_id}").status_code == 404
    assert client_b.patch(f"/api/reports/tracker/{bet_a1_id}", json={"status": "won"}).status_code == 404

    # Multi-user auto-settlement settles both Alice's and Bob's due bets from `picks`
    ledger.record_match_picks(
        "football",
        "PL",
        7001,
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
            },
            {
                "id": "goals_o25",
                "category": "Goles",
                "market": "Total de Goles",
                "selection": "Más de 2.5 Goles",
                "probability": 0.65,
                "fair_odd": 1.54,
                "published": True,
            },
        ],
    )
    for row in ledger.due_pending():
        ledger.set_result(row["id"], "won", "Final 3-1")

    counts = asyncio.run(svc.settle_due_user_bets())
    assert counts["checked"] == 3
    assert counts["won"] == 3

    assert client_a.get("/api/reports/tracker").json()["summary"]["won"] == 2
    assert client_b.get("/api/reports/tracker").json()["summary"]["won"] == 1

    # Logout clears session
    out = client_a.post("/api/auth/logout")
    assert out.status_code == 200
    assert client_a.get("/api/auth/me").json() == {"authenticated": False, "user": None}
    assert client_a.get("/api/reports/tracker").status_code == 401


def test_f27_accounting_dedup_push_and_csrf(tmp_path, monkeypatch):
    import json
    from ogstats.services.picks_settlement_service import PicksSettlementService

    ledger = PicksLedger(db_path=tmp_path / "f27_test.db")
    u = ledger.upsert_google_user("sub-f27", "f27@example.com", "F27")
    uid = int(u["id"])

    # 1. Deduplicate pending single bets
    id1 = ledger.add_user_bet(
        {
            "sport": "football", "league": "PL", "match_id": 1001,
            "home_team": "Arsenal", "away_team": "Chelsea",
            "match_date": "2026-12-20T15:00:00Z", "category": "Goles",
            "market": "Total", "selection": "Más de 2.5 Goles",
            "pick_key": "goals_o25", "user_odd": 1.80, "stake_units": 1.0,
        },
        user_id=uid,
    )
    id2 = ledger.add_user_bet(
        {
            "sport": "football", "league": "PL", "match_id": 1001,
            "home_team": "Arsenal", "away_team": "Chelsea",
            "match_date": "2026-12-20T15:00:00Z", "category": "Goles",
            "market": "Total", "selection": "Más de 2.5 Goles",
            "pick_key": "goals_o25", "user_odd": 1.80, "stake_units": 1.0,
        },
        user_id=uid,
    )
    assert id1 == id2

    # 2. Parlay stake/profit consolidated at ticket level (not double-counted per leg!)
    p_res = ledger.add_user_parlay(
        user_id=uid,
        title="Parlay F27",
        stake_units=2.0,
        legs=[
            {
                "sport": "football", "league": "PL", "match_id": 2001,
                "home_team": "Liverpool", "away_team": "Everton",
                "match_date": "2026-12-20T15:00:00Z", "category": "Resultado",
                "market": "1X2", "selection": "Victoria Liverpool",
                "pick_key": "outcome_home", "user_odd": 1.50,
            },
            {
                "sport": "football", "league": "PD", "match_id": 2002,
                "home_team": "Real Madrid", "away_team": "Getafe",
                "match_date": "2026-12-20T17:00:00Z", "category": "Goles",
                "market": "Total", "selection": "Más de 2.5 Goles",
                "pick_key": "goals_o25", "user_odd": 2.00,
            },
        ],
    )
    for lid in p_res["ids"]:
        ledger.settle_user_bet(lid, "won", user_id=uid)

    summary = ledger.get_user_tracker_summary(user_id=uid)["summary"]
    assert summary["won"] == 1
    assert summary["pending"] == 1
    assert summary["staked_units"] == 2.0  # NOT 4.0!
    assert summary["net_units"] == 4.0  # 2.0 * (1.5*2.0 - 1) = 4.0

    # 3. Mojibake fixed in build_report
    ledger.record_match_picks(
        "football", "PL", 3001, "A", "B", "2026-12-20T15:00:00Z",
        [{"id": "goals_o25", "category": "Goles", "market": "Total", "selection": "Más de 2.5", "probability": 0.65, "fair_odd": 1.54, "published": True}],
    )
    rep = ledger.build_report()
    assert rep["by_sport"][0]["key"] == "Fútbol"

    # 4. NBA exact push -> void
    svc = PicksSettlementService(ledger)
    nba_push_sum = {
        "header": {"competitions": [{
            "status": {"type": {"name": "STATUS_FINAL", "state": "post"}},
            "competitors": [
                {"homeAway": "home", "score": "110"},
                {"homeAway": "away", "score": "105"},
            ],
        }]},
    }
    st_sp, note_sp = svc._grade_nba({"spec": json.dumps({"kind": "spread", "side": "home", "line": -5.0})}, nba_push_sum)
    assert st_sp == "void" and "Push" in note_sp
    st_tot, note_tot = svc._grade_nba({"spec": json.dumps({"kind": "total", "side": "over", "line": 215.0})}, nba_push_sum)
    assert st_tot == "void" and "Push" in note_tot

    # 5. Expanded football regex & NBA side matching
    pk_05, _ = svc._resolve_user_bet_pick_spec({"sport": "football", "selection": "Más de 0.5 Goles", "market": "Total", "category": "Goles"})
    assert pk_05 == "goals_o05"
    pk_nba, sp_nba = svc._resolve_user_bet_pick_spec({
        "sport": "nba", "selection": "BOS -4.5", "market": "Spread",
        "home_team": "Miami Heat", "away_team": "Boston Celtics",
    })
    assert pk_nba == "nba_spread"
    assert json.loads(sp_nba)["side"] == "away"

    # 6. CSRF Origin middleware rejects mismatched Origin when session cookie is present
    monkeypatch.setattr(settings, "ALLOWED_ORIGINS", "https://ogstats.example")
    client = TestClient(create_app())
    resp = client.post(
        "/api/auth/logout",
        headers={"Origin": "https://evil.example", "Cookie": "ogstats_session=abc"},
    )
    assert resp.status_code == 403
