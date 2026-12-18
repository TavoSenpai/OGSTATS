"""Tests for the Interactive Parlay Assistant (PAR-1, PAR-2, PAR-3)."""

import asyncio
from fastapi.testclient import TestClient

from ogstats.core import auth as auth_core
from ogstats.core.config import settings
from ogstats.engines.parlay_engine import ParlayRecommendationEngine
from ogstats.infrastructure.repositories.picks_ledger import PicksLedger
from ogstats.presentation.api import dependencies as deps
from ogstats.presentation.api.app import create_app
from ogstats.presentation.api.routers import auth as auth_router
from ogstats.presentation.api.routers import parlays as parlays_router
from ogstats.presentation.api.routers import reports as reports_router
from ogstats.services.parlay_assistant_service import ParlayAssistantService, parse_parlay_query
from ogstats.services.picks_settlement_service import PicksSettlementService


def _sample_pool():
    return [
        {
            "sport": "football",
            "league_code": "PL",
            "league_name": "Premier League",
            "match_id": 101,
            "home_team": "Arsenal",
            "away_team": "Chelsea",
            "category": "Goles",
            "market_label": "Total de Goles",
            "selection": "Más de 2.5 Goles",
            "probability": 0.72,
            "probability_pct": "72.0%",
            "fair_odd": 1.39,
            "value_score": 84.0,
            "pick_key": "goals_o25",
            "match_date": "2025-01-01T12:00:00Z",
        },
        {
            "sport": "football",
            "league_code": "PL",
            "league_name": "Premier League",
            "match_id": 101,  # Same match_id -> must not duplicate in parlay
            "home_team": "Arsenal",
            "away_team": "Chelsea",
            "category": "Córners",
            "market_label": "Córners Totales",
            "selection": "Más de 9.5 Córners",
            "probability": 0.68,
            "probability_pct": "68.0%",
            "fair_odd": 1.47,
            "value_score": 80.0,
            "pick_key": "corners_over_9.5",
            "match_date": "2025-01-01T12:00:00Z",
        },
        {
            "sport": "football",
            "league_code": "PD",
            "league_name": "LaLiga EA Sports",
            "match_id": 102,
            "home_team": "Real Madrid",
            "away_team": "Sevilla",
            "category": "Resultado",
            "market_label": "Resultado Final",
            "selection": "Victoria Real Madrid",
            "probability": 0.74,
            "probability_pct": "74.0%",
            "fair_odd": 1.35,
            "value_score": 86.0,
            "pick_key": "outcome_home",
            "match_date": "2025-01-01T15:00:00Z",
        },
        {
            "sport": "nba",
            "league_code": "NBA",
            "league_name": "NBA",
            "match_id": 201,
            "home_team": "Lakers",
            "away_team": "Celtics",
            "category": "Total",
            "market_label": "Total",
            "selection": "Más de 224.5 Puntos",
            "probability": 0.65,
            "probability_pct": "65.0%",
            "fair_odd": 1.54,
            "value_score": 78.0,
            "pick_key": "nba_total",
            "spec": {"kind": "total", "side": "over", "line": 224.5, "period": "full"},
            "match_date": "2025-01-01T20:00:00Z",
        },
        {
            "sport": "football",
            "league_code": "SA",
            "league_name": "Serie A",
            "match_id": 103,
            "home_team": "Inter",
            "away_team": "Milan",
            "category": "Tarjetas",
            "market_label": "Tarjetas Totales",
            "selection": "Más de 4.5 Tarjetas",
            "probability": 0.66,
            "probability_pct": "66.0%",
            "fair_odd": 1.52,
            "value_score": 76.0,
            "pick_key": "cards_over_4.5",
            "match_date": "2025-01-01T18:00:00Z",
        },
    ]


def test_par1_spanish_query_parser():
    p1 = parse_parlay_query("3 picks seguros de hoy")
    assert p1["legs_count"] == 3
    assert p1["risk_profile"] == "Conservador"

    p2 = parse_parlay_query("Solo fútbol, sin córners ni tarjetas")
    assert p2["sport"] == "football"
    assert set(p2["exclude_markets"]) == {"Córners", "Tarjetas"}

    p3 = parse_parlay_query("Combinada Fútbol + NBA")
    assert p3["sport"] == "all"

    p4 = parse_parlay_query("2 selecciones de goles")
    assert p4["legs_count"] == 2
    assert p4["include_markets"] == ["Goles"]


def test_par1_custom_builder_zero_correlation_and_shortfall():
    engine = ParlayRecommendationEngine()
    pool = _sample_pool()

    res = engine.build_custom_parlay(
        pool,
        {"sport": "all", "legs_count": 3, "risk_profile": "Conservador", "exclude_markets": ["Tarjetas"]},
    )
    assert len(res["legs"]) == 3
    # Never repeats match_id
    mids = [l["match_id"] for l in res["legs"]]
    assert len(mids) == len(set(mids))
    # Excluded market not present
    assert all(l["category"] != "Tarjetas" for l in res["legs"])

    # Shortfall when requesting more unique matches than available after filter
    short = engine.build_custom_parlay(
        pool,
        {"sport": "nba", "legs_count": 3, "risk_profile": "Equilibrado"},
    )
    assert len(short["legs"]) == 1
    assert short["shortfall_reason"] is not None

    # F23B: prefer_higher_odds promotes low-odd legs to their value_alternative
    low_odd_pool = [
        {
            "sport": "football",
            "league_code": "PL",
            "league_name": "Premier League",
            "match_id": 501,
            "home_team": "Liverpool",
            "away_team": "Brentford",
            "category": "Goles",
            "market_label": "Total de Goles",
            "selection": "Más de 1.5 Goles",
            "probability": 0.80,
            "probability_pct": "80.0%",
            "fair_odd": 1.25,
            "value_score": 82.0,
            "pick_key": "goals_o15",
            "risk_tier": "conservador",
            "match_date": "2025-01-01T12:00:00Z",
            "value_alternative": {
                "pick_key": "goals_o25",
                "category": "Goles",
                "selection": "Más de 2.5 Goles",
                "market_label": "Total de Goles",
                "probability": 0.61,
                "probability_pct": "61.0%",
                "fair_odd": 1.64,
            },
        },
        {
            "sport": "football",
            "league_code": "PD",
            "league_name": "LaLiga EA Sports",
            "match_id": 502,
            "home_team": "Barcelona",
            "away_team": "Getafe",
            "category": "Resultado",
            "market_label": "Resultado Final",
            "selection": "Victoria Barcelona",
            "probability": 0.49,
            "probability_pct": "49.0%",
            "fair_odd": 2.04,
            "value_score": 72.0,
            "pick_key": "outcome_home",
            "risk_tier": "alto",
            "match_date": "2025-01-01T15:00:00Z",
        },
    ]
    hr_res = engine.build_custom_parlay(
        low_odd_pool,
        {"sport": "football", "legs_count": 2, "risk_profile": "Valor", "prefer_higher_odds": True},
    )
    assert len(hr_res["legs"]) == 2
    promoted = next(l for l in hr_res["legs"] if l["match_id"] == 501)
    assert promoted["selection"] == "Más de 2.5 Goles"
    assert promoted["pick_key"] == "goals_o25"
    assert promoted["fair_odd"] == 1.64

    p_hr = parse_parlay_query("Combinada de mayor riesgo")
    assert p_hr["risk_profile"] == "Valor"
    assert p_hr["prefer_higher_odds"] is True


def test_par2_and_par3_endpoint_and_grouped_tracker_settlement(tmp_path, monkeypatch):
    ledger = PicksLedger(db_path=tmp_path / "parlay_tracker.db")
    svc = PicksSettlementService(ledger)

    class FakeOverview:
        async def get_parlay_pool(self, tz=None, day="today"):
            return _sample_pool()

    assistant = ParlayAssistantService(overview_service=FakeOverview())

    monkeypatch.setattr(deps, "picks_ledger", ledger)
    monkeypatch.setattr(deps, "settlement_service", svc)
    monkeypatch.setattr(deps, "parlay_assistant_service", assistant)
    monkeypatch.setattr(auth_core, "picks_ledger", ledger)
    monkeypatch.setattr(auth_router, "picks_ledger", ledger)
    monkeypatch.setattr(reports_router, "picks_ledger", ledger)
    monkeypatch.setattr(reports_router, "settlement_service", svc)
    monkeypatch.setattr(parlays_router, "parlay_assistant_service", assistant)
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_ID", "test-client-id")
    monkeypatch.setattr(settings, "AUTH_JWT_SECRET", "test-secret-32-chars-minimum-1234")
    monkeypatch.setattr(settings, "AUTO_SETTLE_ON_READ", False)

    client = TestClient(create_app())

    # 1) POST /api/parlays/build works publicly using real pool
    build_res = client.post("/api/parlays/build", json={"query": "3 picks seguros de hoy"})
    assert build_res.status_code == 200
    body = build_res.json()
    assert len(body["legs"]) == 3

    # 2) Saving parlay requires auth (401)
    save_payload = {
        "title": "Parlay Conservador · 2 selecciones",
        "stake_units": 2.0,
        "legs": [
            {
                "sport": "football",
                "league": "PL",
                "match_id": 101,
                "home_team": "Arsenal",
                "away_team": "Chelsea",
                "match_date": "2025-01-01T12:00:00Z",
                "category": "Goles",
                "market": "Total de Goles",
                "selection": "Más de 2.5 Goles",
                "pick_key": "goals_o25",
                "user_odd": 1.39,
            },
            {
                "sport": "football",
                "league": "PD",
                "match_id": 102,
                "home_team": "Real Madrid",
                "away_team": "Sevilla",
                "match_date": "2025-01-01T15:00:00Z",
                "category": "Resultado",
                "market": "Resultado Final",
                "selection": "Victoria Real Madrid",
                "pick_key": "outcome_home",
                "user_odd": 1.35,
            },
        ],
    }
    assert client.post("/api/reports/tracker/parlay", json=save_payload).status_code == 401

    # 3) Login and save grouped parlay
    monkeypatch.setattr(
        auth_core.google_id_token,
        "verify_oauth2_token",
        lambda *_a, **_kw: {
            "sub": "sub-parlay-1",
            "email": "parlay@example.com",
            "email_verified": True,
            "name": "Tester",
            "iss": "accounts.google.com",
        },
    )
    assert client.post("/api/auth/google", json={"credential": "tok-parlay-1"}).status_code == 200

    saved = client.post("/api/reports/tracker/parlay", json=save_payload)
    assert saved.status_code == 200
    gid = saved.json()["parlay_group_id"]
    assert len(saved.json()["ids"]) == 2

    # 4) Auto-settlement settles both legs and computes combined parlay status
    ledger.record_match_picks(
        "football", "PL", 101, "Arsenal", "Chelsea", "2025-01-01T12:00:00Z",
        [{"id": "goals_o25", "category": "Goles", "market": "Total de Goles", "selection": "Más de 2.5 Goles", "probability": 0.72, "fair_odd": 1.39, "published": True}],
    )
    ledger.record_match_picks(
        "football", "PD", 102, "Real Madrid", "Sevilla", "2025-01-01T15:00:00Z",
        [{"id": "outcome_home", "category": "Resultado", "market": "Resultado Final", "selection": "Victoria Real Madrid", "probability": 0.74, "fair_odd": 1.35, "published": True}],
    )
    for r in ledger.due_pending():
        ledger.set_result(r["id"], "won", "Final 3-0")

    asyncio.run(svc.settle_due_user_bets())

    tracker = client.get("/api/reports/tracker").json()
    assert len(tracker["parlays"]) == 1
    p = tracker["parlays"][0]
    assert p["parlay_group_id"] == gid
    assert p["status"] == "won"
    assert p["combined_odd"] == 1.88
    assert p["profit_units"] == 1.76

    # 5) Delete parlay group cleans all legs
    assert client.delete(f"/api/reports/tracker/parlay/{gid}").status_code == 200
    assert client.get("/api/reports/tracker").json()["parlays"] == []


def test_par4_value_alternative_preserves_pick_key_spec_and_settles(tmp_path, monkeypatch):
    import json
    ledger = PicksLedger(db_path=tmp_path / "par4_tracker.db")
    svc = PicksSettlementService(ledger)

    # Build a parlay containing an NBA leg with low fair_odd and a spread value_alternative carrying exact spec
    pool = [
        {
            "sport": "football",
            "league_code": "PL",
            "league_name": "Premier League",
            "match_id": 801,
            "home_team": "Arsenal",
            "away_team": "Wolves",
            "category": "Resultado",
            "market_label": "Resultado Final",
            "selection": "Victoria Arsenal",
            "probability": 0.62,
            "probability_pct": "62.0%",
            "fair_odd": 1.61,
            "value_score": 81.0,
            "pick_key": "outcome_home",
            "match_date": "2025-01-01T12:00:00Z",
        },
        {
            "sport": "nba",
            "league_code": "NBA",
            "league_name": "NBA",
            "match_id": 802,
            "home_team": "Celtics",
            "away_team": "Wizards",
            "category": "Moneyline",
            "market_label": "Ganador (Moneyline)",
            "selection": "BOS",
            "probability": 0.80,
            "probability_pct": "80.0%",
            "fair_odd": 1.25,
            "value_score": 84.0,
            "pick_key": "nba_ml",
            "spec": {"kind": "ml", "side": "home"},
            "match_date": "2025-01-01T23:00:00Z",
            "value_alternative": {
                "pick_key": "nba_spread_alt",
                "category": "Hándicap",
                "market_label": "Hándicap Exigente",
                "selection": "BOS -9.5",
                "probability": 0.50,
                "probability_pct": "50.0%",
                "fair_odd": 2.00,
                "spec": {"kind": "spread", "side": "home", "line": -9.5},
            },
        },
    ]

    engine = ParlayRecommendationEngine()
    built = engine.build_custom_parlay(
        pool,
        {"sport": "all", "legs_count": 2, "risk_profile": "Valor", "prefer_higher_odds": True},
    )
    assert len(built["legs"]) == 2
    assert len({l["match_id"] for l in built["legs"]}) == 2
    nba_leg = next(l for l in built["legs"] if l["match_id"] == 802)
    assert nba_leg["pick_key"] == "nba_spread_alt"
    assert nba_leg["spec"] == {"kind": "spread", "side": "home", "line": -9.5}
    assert nba_leg["selection"] == "BOS -9.5"

    # Confirm exact grading of the promoted NBA leg spec via _grade_nba
    status, _ = svc._grade_nba(
        {"spec": json.dumps(nba_leg["spec"])},
        {
            "header": {"competitions": [{
                "status": {"type": {"name": "STATUS_FINAL", "state": "post"}},
                "competitors": [
                    {"homeAway": "home", "score": "118"},
                    {"homeAway": "away", "score": "104"},
                ],
            }]},
        },
    )
    assert status == "won"

    # Save via API preserving pick_key, spec, and match_date
    monkeypatch.setattr(deps, "picks_ledger", ledger)
    monkeypatch.setattr(deps, "settlement_service", svc)
    monkeypatch.setattr(auth_core, "picks_ledger", ledger)
    monkeypatch.setattr(auth_router, "picks_ledger", ledger)
    monkeypatch.setattr(reports_router, "picks_ledger", ledger)
    monkeypatch.setattr(reports_router, "settlement_service", svc)
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_ID", "test-client-id")
    monkeypatch.setattr(settings, "AUTH_JWT_SECRET", "test-secret-32-chars-minimum-1234")
    monkeypatch.setattr(settings, "AUTO_SETTLE_ON_READ", False)
    monkeypatch.setattr(
        auth_core.google_id_token,
        "verify_oauth2_token",
        lambda *_a, **_kw: {
            "sub": "sub-par4",
            "email": "par4@example.com",
            "email_verified": True,
            "name": "Par4Tester",
            "iss": "accounts.google.com",
        },
    )

    client = TestClient(create_app())
    assert client.post("/api/auth/google", json={"credential": "tok-par4-valid"}).status_code == 200
    saved = client.post(
        "/api/reports/tracker/parlay",
        json={
            "title": "Par4 Test",
            "stake_units": 1.0,
            "legs": [
                {
                    "sport": l["sport"],
                    "league": l["league_code"],
                    "match_id": l["match_id"],
                    "home_team": l["home_team"],
                    "away_team": l["away_team"],
                    "match_date": l["match_date"],
                    "category": l["category"],
                    "market": l["market_label"],
                    "selection": l["selection"],
                    "user_odd": l["fair_odd"],
                    "pick_key": l["pick_key"],
                    "spec": l.get("spec"),
                }
                for l in built["legs"]
            ],
        },
    )
    assert saved.status_code == 200
    tracker_bets = client.get("/api/reports/tracker").json()["bets"]
    nba_saved = next(b for b in tracker_bets if b["match_id"] == 802)
    assert nba_saved["pick_key"] == "nba_spread_alt"
    assert nba_saved["match_date"] == "2025-01-01T23:00:00Z"


def test_ai1_hybrid_llm_merge_extended_criteria_and_bottleneck(tmp_path, monkeypatch):
    import json
    from ogstats.infrastructure.repositories.fixtures_cache import FixturesCache
    from ogstats.services import parlay_assistant_service as pas_mod

    # 1. Extended criteria & bottleneck_filter in ParlayRecommendationEngine
    engine = ParlayRecommendationEngine()
    rich_pool = [
        {
            "sport": "football",
            "league_code": "PL",
            "league_name": "Premier League",
            "match_id": 901,
            "home_team": "FC Barcelona",
            "away_team": "Sevilla",
            "category": "Goles",
            "market_label": "Total de Goles",
            "selection": "Más de 2.5 Goles",
            "probability": 0.68,
            "probability_pct": "68.0%",
            "fair_odd": 1.47,
            "pick_key": "goals_o25",
            "trend_label": "4/5 recientes",
            "conviction_tier": "Alta convicción",
            "context_alert": {"impacto_bajas": "bajo", "riesgo_rotacion": "bajo", "nota_breve": ""},
            "match_date": "2025-01-02T15:00:00Z",
        },
        {
            "sport": "football",
            "league_code": "PD",
            "league_name": "LaLiga",
            "match_id": 902,
            "home_team": "Real Madrid",
            "away_team": "Getafe",
            "category": "Goles",
            "market_label": "Total de Goles",
            "selection": "Menos de 2.5 Goles",
            "probability": 0.60,
            "probability_pct": "60.0%",
            "fair_odd": 1.67,
            "pick_key": "goals_u25",
            "trend_label": "2/5 recientes",
            "conviction_tier": "Cautela",
            "context_alert": {"impacto_bajas": "alto", "riesgo_rotacion": "bajo", "nota_breve": "Bajas clave"},
            "match_date": "2025-01-02T18:00:00Z",
        },
        {
            "sport": "nba",
            "league_code": "NBA",
            "league_name": "NBA",
            "match_id": 903,
            "home_team": "Los Angeles Lakers",
            "away_team": "Miami Heat",
            "category": "Total",
            "market_label": "Total",
            "selection": "Más de 225.5",
            "probability": 0.62,
            "probability_pct": "62.0%",
            "fair_odd": 1.61,
            "pick_key": "nba_total",
            "trend_label": "4/5 recientes",
            "conviction_tier": "Alta convicción",
            "context_alert": {"impacto_bajas": "bajo", "riesgo_rotacion": "bajo", "nota_breve": ""},
            "match_date": "2025-01-02T22:00:00Z",
        },
    ]

    strict_res = engine.build_custom_parlay(
        rich_pool,
        {
            "legs_count": 3,
            "direction": "over",
            "min_trend_hits": 4,
            "avoid_high_absences": True,
            "min_conviction": "Alta convicción",
        },
    )
    assert len(strict_res["legs"]) == 2
    assert strict_res["bottleneck_filter"] is not None
    assert strict_res["suggested_relaxation"] is not None

    # 2. LLM parser is invoked even when regex matches (bypass eliminated) + responseSchema sent
    captured = {"called": False, "has_schema": False, "has_catalog": False}

    class FakeResp:
        status_code = 200

        def json(self):
            return {
                "candidates": [{
                    "content": {
                        "parts": [{
                            "text": json.dumps({
                                "include_teams": ["Barcelona"],
                                "avoid_high_absences": True,
                            })
                        }]
                    }
                }]
            }

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, _url, **kwargs):
            captured["called"] = True
            payload = kwargs.get("json") or {}
            gen_cfg = payload.get("generationConfig") or {}
            captured["has_schema"] = "responseSchema" in gen_cfg
            prompt_txt = payload["contents"][0]["parts"][0]["text"]
            captured["has_catalog"] = "FC Barcelona" in prompt_txt
            return FakeResp()

    class FakeOv:
        async def get_parlay_pool(self, tz=None, day="today"):
            return rich_pool

    monkeypatch.setattr(settings, "GEMINI_API_KEY", "fake-gemini-key")
    monkeypatch.setattr(settings, "AI_FEATURES_ENABLED", True)
    monkeypatch.setattr(pas_mod.httpx, "AsyncClient", FakeClient)

    svc = ParlayAssistantService(
        overview_service=FakeOv(),
        cache=FixturesCache(db_path=tmp_path / "ai1_cache.db"),
    )
    res = asyncio.run(svc.build_parlay({"query": "2 picks de goles con el Barça sin bajas"}))
    assert captured["called"] is True
    assert captured["has_schema"] is True
    assert captured["has_catalog"] is True
    assert res["applied_filters"].get("include_teams") == ["barcelona"]
    assert res["applied_filters"].get("avoid_high_absences") is True

    # 3. Follow-up refinement removes NBA leg when requested
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")
    refined = asyncio.run(
        svc.build_parlay(
            {
                "query": "quita el de NBA",
                "previous_filters": {"sport": "all", "legs_count": 2},
                "current_legs": [rich_pool[0], rich_pool[2]],
            }
        )
    )
    assert refined["applied_filters"]["sport"] == "football"
    assert all(l["sport"] != "nba" for l in refined["legs"])
