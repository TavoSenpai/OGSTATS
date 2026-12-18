"""Unit tests for the AI support layer (IA-1 explainer, IA-2 conviction meta-model, IA-3 context)."""

import asyncio
from datetime import datetime, timedelta, timezone

from ogstats.core.config import settings
from ogstats.engines.conviction_model import (
    ConvictionModel,
    map_conviction_tier,
    train_conviction_model,
)
from ogstats.infrastructure.repositories.fixtures_cache import FixturesCache
from ogstats.services.ai_context_service import (
    AIContextService,
    PreMatchContextSignal,
    context_confluence_penalty,
)
from ogstats.services.ai_explainer_service import AIExplainerService


def test_ia1_explainer_fallback_and_cache(tmp_path, monkeypatch):
    cache = FixturesCache(db_path=tmp_path / "cache.db")
    svc = AIExplainerService(cache=cache)
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")
    monkeypatch.setattr(settings, "AI_FEATURES_ENABLED", True)

    payload = {
        "sport": "football",
        "match_id": 9001,
        "pick_key": "goals_o25",
        "selection": "Más de 2.5 Goles",
        "probability_pct": "68.4%",
        "fair_odd": 1.46,
        "league": "Premier League",
        "expected_goals": 3.12,
        "trend_label": "4/5 recientes",
        "absences_summary": "",
    }
    text = asyncio.run(svc.explain_pick(payload))
    assert "Más de 2.5 Goles" in text
    assert "68.4%" in text
    assert "1.46" in text

    # Mocked Gemini response gets cached and reused on subsequent calls
    calls = {"n": 0}

    class FakeResp:
        status_code = 200

        def json(self):
            return {
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {"text": "Más de 2.5 Goles destaca por 68.4% y 3.12 Goles esp. Vigilar eficacia frente al arco."}
                            ]
                        }
                    }
                ]
            }

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, *args, **kwargs):
            calls["n"] += 1
            return FakeResp()

    import ogstats.services.ai_explainer_service as mod

    monkeypatch.setattr(settings, "GEMINI_API_KEY", "fake-gemini-key")
    monkeypatch.setattr(mod.httpx, "AsyncClient", FakeClient)

    first = asyncio.run(svc.explain_pick(payload))
    second = asyncio.run(svc.explain_pick(payload))
    assert first == second
    assert calls["n"] == 1


def test_ia2_conviction_model_temporal_cv_and_fallback(tmp_path):
    artifact = tmp_path / "conviction.joblib"
    model = ConvictionModel(artifact_path=artifact)

    # Without artifact -> transparent fallback to Estándar
    tier, prob = model.predict_conviction({"sport": "football", "league": "PL", "category": "Goles", "probability": 0.72})
    assert tier == "Estándar"
    assert prob is None

    # < 80 samples -> stays inactive
    small_res = train_conviction_model(
        [
            {
                "id": i,
                "sport": "football",
                "league": "PL",
                "category": "Goles",
                "match_date": "2026-01-01T12:00:00Z",
                "probability": 0.70,
                "fair_odd": 1.43,
                "status": "won" if i % 2 == 0 else "lost",
            }
            for i in range(40)
        ],
        artifact_path=artifact,
    )
    assert small_res.activated is False
    assert small_res.reason == "insufficient_samples"

    # >= 80 samples with clear signal -> activates and predicts
    base_dt = datetime(2026, 1, 1, tzinfo=timezone.utc)
    rows = []
    for i in range(140):
        is_strong = (i % 2 == 0)
        rows.append(
            {
                "id": i + 1,
                "sport": "football",
                "league": "PL" if is_strong else "MX",
                "category": "Resultado" if is_strong else "Tarjetas",
                "match_date": (base_dt + timedelta(hours=i)).isoformat(),
                "probability": 0.72 if is_strong else 0.72,  # base is overconfident on Tarjetas
                "fair_odd": 1.39,
                "opening_market_odds": 1.55 if is_strong else 1.30,
                "status": "won" if (is_strong and i % 10 != 0) or (not is_strong and i % 5 == 0) else "lost",
            }
        )

    res = train_conviction_model(rows, artifact_path=artifact)
    assert res.activated is True
    assert res.model_brier is not None and res.base_brier is not None
    assert res.model_brier <= res.base_brier

    tier_hi, p_hi = model.predict_conviction(
        {
            "sport": "football",
            "league": "PL",
            "category": "Resultado",
            "probability": 0.72,
            "fair_odd": 1.39,
            "edge_pct": 6.0,
            "recent_hit_rate": 0.85,
        }
    )
    tier_lo, p_lo = model.predict_conviction(
        {
            "sport": "football",
            "league": "MX",
            "category": "Tarjetas",
            "probability": 0.72,
            "fair_odd": 1.39,
            "edge_pct": -4.0,
            "recent_hit_rate": 0.25,
        }
    )
    assert p_hi is not None and p_lo is not None
    assert p_hi > p_lo
    assert map_conviction_tier(0.70) == "Alta convicción"
    assert map_conviction_tier(0.60) == "Estándar"
    assert map_conviction_tier(0.45) == "Cautela"
    assert tier_hi in ("Alta convicción", "Estándar", "Cautela")
    assert tier_lo in ("Alta convicción", "Estándar", "Cautela")


def test_ia3_context_detector_and_bounded_penalty(tmp_path, monkeypatch):
    cache = FixturesCache(db_path=tmp_path / "ctx_cache.db")
    svc = AIContextService(cache=cache)
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")

    sig_high = asyncio.run(
        svc.evaluate_context(
            {
                "sport": "football",
                "match_id": 8801,
                "absences_impact": {"probability_shifts_pp": {"home_win": -7.5, "total_goals": -0.3}},
                "is_high_stakes": False,
                "days_since_last_match": 2,
            }
        )
    )
    assert isinstance(sig_high, PreMatchContextSignal)
    assert sig_high.impacto_bajas == "alto"
    assert sig_high.riesgo_rotacion == "alto"
    assert len(sig_high.nota_breve) <= 140
    assert context_confluence_penalty(sig_high.model_dump()) == -6.0

    sig_low = asyncio.run(
        svc.evaluate_context(
            {
                "sport": "football",
                "match_id": 8802,
                "absences_impact": {"probability_shifts_pp": {"home_win": 1.0}},
                "is_high_stakes": True,
                "days_since_last_match": 6,
            }
        )
    )
    assert sig_low.impacto_bajas == "bajo"
    assert sig_low.riesgo_rotacion == "bajo"
    assert context_confluence_penalty(sig_low.model_dump()) == 0.0


def test_ai3_features_json_migration_and_hgb_isotonic(tmp_path):
    import json
    from ogstats.infrastructure.repositories.fixtures_cache import FixturesCache
    from ogstats.infrastructure.repositories.picks_ledger import PicksLedger

    ledger = PicksLedger(db_path=tmp_path / "ai3_ledger.db")
    ledger.record_match_picks(
        "football", "PL", 7001, "Arsenal", "Chelsea", "2026-12-01T15:00:00Z",
        [{
            "id": "goals_o25",
            "category": "Goles",
            "market": "Total de Goles",
            "selection": "Más de 2.5 Goles",
            "probability": 0.68,
            "fair_odd": 1.47,
            "published": True,
            "features_json": {
                "elo_diff": 120.0,
                "xg_total": 3.1,
                "mc_entropy": 0.70,
                "corners_total": 10.2,
                "ref_rigor": 1.05,
                "absences_shift_pp": 1.5,
                "recent_hits_rate": 0.80,
                "h2h_rate": 0.67,
                "zscore_max": 0.8,
                "market_edge": 4.2,
            },
        }],
    )
    rows = ledger.get_match_picks("football", 7001)
    assert len(rows) == 1
    assert json.loads(rows[0]["features_json"])["xg_total"] == 3.1
    assert int(rows[0]["ai_selected"]) == 0

    assert ledger.mark_ai_selected("football", 7001, "goals_o25") == 1
    ledger.set_result(rows[0]["id"], "won", "Final 3-1")
    cmp = ledger.get_ai_vs_base_summary()
    assert cmp["ai_selected"]["n"] == 1
    assert cmp["ai_selected"]["hit_rate"] == 100.0
    assert cmp["baseline"]["n"] == 0

    # Train HistGradientBoosting + Isotonic Calibration on n >= 150
    base_dt = datetime(2026, 1, 1, tzinfo=timezone.utc)
    synth_rows = []
    for i in range(180):
        strong = (i % 2 == 0)
        synth_rows.append({
            "id": i + 1,
            "sport": "football",
            "league": "PL" if strong else "MX",
            "category": "Goles" if strong else "Tarjetas",
            "match_date": (base_dt + timedelta(hours=i)).isoformat(),
            "probability": 0.68,
            "fair_odd": 1.47,
            "opening_market_odds": 1.60 if strong else 1.35,
            "features_json": json.dumps({
                "elo_diff": 140.0 if strong else -10.0,
                "xg_total": 3.4 if strong else 2.0,
                "mc_entropy": 0.62 if strong else 0.90,
                "corners_total": 10.5 if strong else 8.0,
                "ref_rigor": 1.0,
                "absences_shift_pp": 0.5 if strong else 6.0,
                "recent_hits_rate": 0.8 if strong else 0.2,
                "h2h_rate": 0.7 if strong else 0.3,
                "zscore_max": 0.8 if strong else 1.9,
                "market_edge": 5.0 if strong else -3.0,
            }),
            "status": "won" if (strong and i % 10 != 0) or (not strong and i % 6 == 0) else "lost",
        })
    res = train_conviction_model(synth_rows, artifact_path=tmp_path / "hgb_conviction.joblib")
    assert res.model_type == "hgb_isotonic"
    assert res.activated is True


def test_ai4_pick_selector_zero_hallucination_and_shadow(tmp_path, monkeypatch):
    import json
    from fastapi.testclient import TestClient
    from ogstats.infrastructure.repositories.fixtures_cache import FixturesCache
    from ogstats.infrastructure.repositories.picks_ledger import PicksLedger
    from ogstats.presentation.api.app import create_app
    from ogstats.presentation.api.routers import overview as overview_router
    from ogstats.services import ai_pick_selector_service as sel_mod
    from ogstats.services.ai_pick_selector_service import AIPickSelectorService

    ledger = PicksLedger(db_path=tmp_path / "ai4_ledger.db")
    ledger.record_match_picks(
        "football", "PL", 301, "Arsenal", "Chelsea", "2026-12-20T15:00:00Z",
        [{"id": "goals_o25", "category": "Goles", "market": "Total de Goles", "selection": "Más de 2.5 Goles", "probability": 0.70, "fair_odd": 1.43, "published": True}],
    )

    sample_overview = {
        "top_picks": [
            {
                "sport": "football",
                "league_code": "PL",
                "league_name": "Premier League",
                "match_id": 301,
                "home_team": "Arsenal",
                "away_team": "Chelsea",
                "date": "2026-12-20T15:00:00Z",
                "local_date": "2026-12-20",
                "status_state": "pre",
                "category": "Goles",
                "market_label": "Total de Goles",
                "selection": "Más de 2.5 Goles",
                "probability": 0.70,
                "probability_pct": "70.0%",
                "fair_odd": 1.43,
                "risk_tier": "conservador",
                "curator_score": 84.0,
                "pick_key": "goals_o25",
                "trend_label": "4/5 recientes",
                "expected_markets": {"goals_total": 3.15},
            },
            {
                "sport": "nba",
                "league_code": "NBA",
                "league_name": "NBA",
                "match_id": 401,
                "home_team": "Boston Celtics",
                "away_team": "Miami Heat",
                "date": "2026-12-20T23:00:00Z",
                "local_date": "2026-12-20",
                "status_state": "pre",
                "category": "Hándicap",
                "market_label": "Hándicap Exigente",
                "selection": "BOS -8.5",
                "probability": 0.48,
                "probability_pct": "48.0%",
                "fair_odd": 2.08,
                "risk_tier": "alto",
                "curator_score": 68.0,
                "pick_key": "nba_spread_hr",
                "trend_label": "3/5 recientes",
            },
        ],
        "tomorrow_picks": [],
    }

    class FakeOv:
        async def get_welcome_overview(self, force_refresh=False, tz=None):
            return sample_overview

    # 1. Deterministic fallback (no API key)
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")
    selector = AIPickSelectorService(
        overview_service=FakeOv(),
        ledger=ledger,
        cache=FixturesCache(db_path=tmp_path / "ai4_cache.db"),
    )
    det_res = asyncio.run(selector.select_picks("picks de goles seguros", max_picks=2))
    assert det_res["used_llm"] is False
    assert det_res["picks"][0]["pick_key"] == "goals_o25"
    assert det_res["picks"][0]["ai_reason"]

    # Ledger shadow flag marked ai_selected = 1
    row = ledger.get_match_picks("football", 301)[0]
    assert int(row["ai_selected"]) == 1

    # 2. LLM returns one hallucinated ID + one valid ID -> hallucinated is stripped (0% hallucinations)
    class FakeResp:
        status_code = 200

        def json(self):
            return {
                "candidates": [{
                    "content": {
                        "parts": [{
                            "text": json.dumps({
                                "selected_ids": ["fake:999:ghost", "nba:401:nba_spread_hr"],
                                "applied_filters": ["Mayor riesgo"],
                                "reasons": [
                                    {"id": "fake:999:ghost", "reason": "No existe"},
                                    {"id": "nba:401:nba_spread_hr", "reason": "Cuota justa 2.08 con 48.0% de probabilidad."},
                                ],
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

        async def post(self, *args, **kwargs):
            return FakeResp()

    monkeypatch.setattr(settings, "GEMINI_API_KEY", "fake-key")
    monkeypatch.setattr(settings, "AI_FEATURES_ENABLED", True)
    monkeypatch.setattr(sel_mod.httpx, "AsyncClient", FakeClient)

    llm_res = asyncio.run(selector.select_picks("mayor riesgo nba", max_picks=2))
    assert llm_res["used_llm"] is True
    assert len(llm_res["picks"]) == 1
    assert llm_res["picks"][0]["pick_key"] == "nba_spread_hr"
    assert "ghost" not in str(llm_res["reason_by_key"])

    # 3. API endpoint POST /api/picks/ai-select works cleanly
    monkeypatch.setattr(overview_router, "ai_pick_selector_service", selector)
    client = TestClient(create_app())
    resp = client.post("/api/picks/ai-select", json={"query": "mayor riesgo nba", "max_picks": 2})
    assert resp.status_code == 200
    assert resp.json()["picks"][0]["pick_key"] == "nba_spread_hr"

    # 4. Strict high-risk mode ("alto riesgo"): never pads with safe picks, respects requested count & derives value_alternative
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")
    sample_overview["top_picks"][0]["value_alternative"] = {
        "pick_key": "goals_o35",
        "category": "Goles",
        "market_label": "Total de Goles",
        "selection": "Más de 3.5 Goles",
        "probability": 0.46,
        "probability_pct": "46.0%",
        "fair_odd": 2.17,
        "rationale": "Línea exigente de goles.",
    }
    hr_strict = asyncio.run(selector.select_picks("dame 3 picks de alto riesgo", max_picks=4))
    assert "Mayor riesgo" in hr_strict["applied_filters"]
    assert len(hr_strict["picks"]) == 2  # 1 direct NBA + 1 derived Arsenal/Chelsea -> NEVER pads with safe 1.43!
    assert all(float(p["fair_odd"]) >= 1.75 for p in hr_strict["picks"])
    assert any(p["pick_key"] == "goals_o35" for p in hr_strict["picks"])
    assert all(p["pick_key"] != "goals_o25" for p in hr_strict["picks"])

    # Requested count respected ("1 pick de alto riesgo")
    hr_one = asyncio.run(selector.select_picks("dame 1 pick de alto riesgo", max_picks=4))
    assert len(hr_one["picks"]) == 1

    # F29A: requesting "mañana" when tomorrow_picks is empty returns honest empty response (no silent fallback to today)
    tmr_empty = asyncio.run(selector.select_picks("picks seguros para mañana", max_picks=3))
    assert tmr_empty["picks"] == []
    assert "Mañana" in tmr_empty["applied_filters"]
    assert "Sin partidos disponibles" in tmr_empty["applied_filters"]

    # F29A: reason_by_key indexed by full sport:match_id:pick_key (zero collision)
    assert "football:301:goals_o35" in hr_strict["reason_by_key"]
