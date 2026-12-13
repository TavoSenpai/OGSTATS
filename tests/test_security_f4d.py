"""Security, CORS, rate-limiting, cache fallback, and worker tests for F4."""

from fastapi.testclient import TestClient

from ogstats.core.config import settings
from ogstats.infrastructure.repositories.fixtures_cache import (
    CLOSED_BOXSCORE_TTL_SEC,
    STALE_RETENTION_SEC,
    FixturesCache,
    default_ttl_for_key,
)
from ogstats.presentation.api.app import create_app
from ogstats.presentation.api.limiter import limiter
from ogstats.presentation.api.routers import reports as reports_router
from ogstats.worker import main as worker_main


def test_admin_token_fail_closed_and_auth(monkeypatch):
    client = TestClient(create_app())

    # 1. Fail-closed (503) when ADMIN_TOKEN is not configured
    monkeypatch.setattr(settings, "ADMIN_TOKEN", "")
    assert client.post("/api/reports/settle").status_code == 503
    assert client.post("/api/reports/capture").status_code == 503

    # 2. Configured ADMIN_TOKEN: missing or invalid header -> 401
    monkeypatch.setattr(settings, "ADMIN_TOKEN", "super-secret-admin-token")
    assert client.post("/api/reports/settle").status_code == 401
    assert (
        client.post(
            "/api/reports/settle", headers={"X-Admin-Token": "wrong-token"}
        ).status_code
        == 401
    )

    # 3. Valid X-Admin-Token -> 200 with unchanged JSON contract
    async def fake_settle_due():
        return {
            "checked": 0,
            "won": 0,
            "lost": 0,
            "void": 0,
            "still_pending": 0,
            "failed": 0,
            "provider_blocked": False,
        }

    async def fake_run_capture(days_ahead: int = 1, concurrency: int = 3, delay_sec: float = 0.0):
        _ = (days_ahead, concurrency, delay_sec)
        return {"football_matches_seen": 2, "nba_games_seen": 1, "ledger_total": 10}

    monkeypatch.setattr(reports_router.settlement_service, "settle_due", fake_settle_due)
    monkeypatch.setattr(reports_router, "run_capture", fake_run_capture)

    ok_settle = client.post(
        "/api/reports/settle",
        headers={"X-Admin-Token": "super-secret-admin-token"},
    )
    assert ok_settle.status_code == 200
    assert ok_settle.json()["checked"] == 0

    ok_capture = client.post(
        "/api/reports/capture",
        headers={"X-Admin-Token": "super-secret-admin-token"},
    )
    assert ok_capture.status_code == 200
    assert ok_capture.json()["football_matches_seen"] == 2


def test_cors_allowed_vs_blocked_origin(monkeypatch):
    monkeypatch.setattr(
        settings,
        "ALLOWED_ORIGINS",
        "https://ogstats.vercel.app, http://localhost:5173/",
    )
    assert settings.allowed_origins_list == [
        "https://ogstats.vercel.app",
        "http://localhost:5173",
    ]

    client = TestClient(create_app())

    allowed = client.get(
        "/api/health", headers={"Origin": "https://ogstats.vercel.app"}
    )
    assert allowed.status_code == 200
    assert (
        allowed.headers.get("access-control-allow-origin")
        == "https://ogstats.vercel.app"
    )

    blocked = client.get(
        "/api/health", headers={"Origin": "https://evil.example.com"}
    )
    assert blocked.status_code == 200
    assert "access-control-allow-origin" not in blocked.headers


def test_simulate_rate_limit_429_and_health_exempt():
    limiter.reset()
    client = TestClient(create_app())
    payload = {
        "home_team": "Team A",
        "away_team": "Team B",
        "lambda_home": 1.5,
        "mu_away": 1.2,
        "simulations": 200,
    }
    try:
        statuses = [
            client.post("/api/simulate", json=payload).status_code
            for _ in range(11)
        ]
        assert statuses[:10] == [200] * 10
        assert statuses[10] == 429

        # /api/health is exempt even when rate limit is exhausted
        for _ in range(5):
            assert client.get("/api/health").status_code == 200
    finally:
        limiter.reset()


def test_spa_api_404_guard():
    client = TestClient(create_app())
    res = client.get("/api/nonexistent-endpoint")
    assert res.status_code == 404
    assert res.headers["content-type"].startswith("application/json")
    assert "detail" in res.json()


def test_fixtures_cache_dual_and_worker_dry_run(tmp_path):
    assert default_ttl_for_key("espn_box:999") == CLOSED_BOXSCORE_TTL_SEC
    assert default_ttl_for_key("nba_raw:20261207") == STALE_RETENTION_SEC

    cache = FixturesCache(db_path=tmp_path / "cache.db")
    assert not cache.uses_redis
    cache.put("espn_raw:PL:20261207", {"events": [1, 2]})
    assert cache.get_fresh("espn_raw:PL:20261207", max_age_sec=30.0) == {
        "events": [1, 2]
    }
    assert cache.get_stale("espn_raw:PL:20261207") == {"events": [1, 2]}

    assert worker_main(["--task", "all", "--dry-run"]) == 0


def test_f15_bearer_auth_security_headers_and_prod_hardening(monkeypatch):
    # 1. Production mode disables /docs, /redoc, /openapi.json, localhost CORS defaults, and LAN IP leak
    monkeypatch.setattr(settings, "ENV", "production")
    monkeypatch.setattr(settings, "ALLOWED_ORIGINS", "")
    assert settings.is_production is True
    assert settings.allowed_origins_list == []

    prod_client = TestClient(create_app())
    for doc_path in ("/docs", "/redoc", "/openapi.json"):
        r_doc = prod_client.get(doc_path)
        assert r_doc.status_code == 404

    health = prod_client.get("/api/health")
    assert health.status_code == 200
    assert health.headers.get("x-content-type-options") == "nosniff"
    assert health.headers.get("x-frame-options") == "DENY"
    assert health.headers.get("referrer-policy") == "strict-origin-when-cross-origin"
    assert "camera=()" in (health.headers.get("permissions-policy") or "")
    assert "max-age=31536000" in (health.headers.get("strict-transport-security") or "")
    csp = health.headers.get("content-security-policy") or ""
    assert "default-src 'self'" in csp
    assert "https://a.espncdn.com" in csp
    assert "frame-ancestors 'none'" in csp

    mob = prod_client.get("/api/overview/mobile-info")
    assert mob.status_code == 200
    assert mob.json()["is_lan_available"] is False
    assert mob.json()["lan_ip"] == ""

    # 2. Dual Admin Auth: Authorization: Bearer <token>
    monkeypatch.setattr(settings, "ADMIN_TOKEN", "prod-bearer-secret-123")

    async def fake_settle_due():
        return {
            "checked": 1,
            "won": 1,
            "lost": 0,
            "void": 0,
            "still_pending": 0,
            "failed": 0,
            "provider_blocked": False,
        }

    monkeypatch.setattr(reports_router.settlement_service, "settle_due", fake_settle_due)

    bad_bearer = prod_client.post(
        "/api/reports/settle",
        headers={"Authorization": "Bearer wrong-token"},
    )
    assert bad_bearer.status_code == 401

    ok_bearer = prod_client.post(
        "/api/reports/settle",
        headers={"Authorization": "Bearer prod-bearer-secret-123"},
    )
    assert ok_bearer.status_code == 200
    assert ok_bearer.json()["won"] == 1


def test_f15_payload_limit_pydantic_bounds_and_sanitized_500(monkeypatch):
    limiter.reset()
    try:
        # 1. 413 Payload Too Large when body exceeds MAX_REQUEST_BODY_BYTES
        monkeypatch.setattr(settings, "MAX_REQUEST_BODY_BYTES", 256)
        client = TestClient(create_app(), raise_server_exceptions=False)

        huge_body = '{"home_team":"' + ("A" * 400) + '","away_team":"B"}'
        r_413 = client.post(
            "/api/predict",
            content=huge_body,
            headers={"Content-Type": "application/json"},
        )
        assert r_413.status_code == 413
        assert r_413.json() == {"detail": "Payload Too Large"}

        # 2. Pydantic bounds reject invalid/abusive values with 422
        monkeypatch.setattr(settings, "MAX_REQUEST_BODY_BYTES", 65536)
        r_bad_xg = client.post(
            "/api/predict",
            json={"home_team": "Arsenal", "away_team": "Chelsea", "lambda_home": 99.0},
        )
        assert r_bad_xg.status_code == 422

        r_too_many_ids = client.post(
            "/api/predict",
            json={
                "home_team": "Arsenal",
                "away_team": "Chelsea",
                "unavailable_player_ids": [f"p{i}" for i in range(45)],
            },
        )
        assert r_too_many_ids.status_code == 422

        # 3. Unhandled server exceptions return sanitized 500 without leaking internals
        def _boom_build_report(*_args, **_kwargs):
            raise RuntimeError("SELECT * FROM secret_table WHERE password='leaked'")

        monkeypatch.setattr(reports_router.picks_ledger, "build_report", _boom_build_report)
        r_500 = client.get("/api/reports/picks?auto_settle=false")
        assert r_500.status_code == 500
        assert r_500.json() == {"detail": "Internal server error"}
        assert "secret_table" not in r_500.text
        assert "leaked" not in r_500.text
    finally:
        limiter.reset()
