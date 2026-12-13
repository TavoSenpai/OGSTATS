"""Integration tests for OGSTATS v2.1 Clean Architecture REST API & Live 2026-11-26+ Fixtures."""

from datetime import datetime, timezone
from fastapi.testclient import TestClient
from ogstats.core.config import get_current_local_date
from ogstats.presentation.api.app import WEB_DIST_DIR, app

client = TestClient(app)


def _iso_to_local_date(iso_str: str):
    cleaned = iso_str.strip()
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    dt = datetime.fromisoformat(cleaned)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone().date()


def test_dashboard_and_static_assets():
    resp = client.get("/")
    assert resp.status_code == 200
    assert "OGSTATS" in resp.text
    if (WEB_DIST_DIR / "index.html").is_file():
        assert '<div id="root"></div>' in resp.text
    else:
        assert 'id="from-date-input"' in resp.text
        assert 'id="view-welcome"' in resp.text
        assert 'id="welcome-parlays-section"' in resp.text
        assert 'id="welcome-parlays-grid"' in resp.text
        assert 'data-date-mode="today"' in resp.text
        assert 'class="mobile-bottom-nav md:hidden"' in resp.text
        assert 'href="/manifest.webmanifest"' in resp.text
        assert 'name="color-scheme" content="light dark"' in resp.text
        assert "JetBrains Mono" in resp.text and "Inter" in resp.text

    manifest_resp = client.get("/manifest.webmanifest")
    assert manifest_resp.status_code == 200
    assert manifest_resp.json()["short_name"] == "OGSTATS"

    sw_resp = client.get("/sw.js")
    assert sw_resp.status_code == 200
    assert client.get("/static/icon.svg").status_code == 200

    mob_resp = client.get("/api/overview/mobile-info")
    assert mob_resp.status_code == 200
    assert "lan_url" in mob_resp.json()

    css_resp = client.get("/static/styles.css")
    assert css_resp.status_code == 200
    assert "color-scheme: light" in css_resp.text
    assert "scrollbar-color" in css_resp.text
    assert ".checkbox-custom" in css_resp.text
    assert ".parlay-card" in css_resp.text
    assert ".pick-role-badge" in css_resp.text
    assert "progress.match-progress-bar::-webkit-progress-value" in css_resp.text
    assert "progress.match-progress-bar::-moz-progress-bar" in css_resp.text

    js_resp = client.get("/static/app.js")
    assert js_resp.status_code == 200
    assert "data-toggle-picks" in js_resp.text
    assert "renderWelcomeParlaysFromState" in js_resp.text
    assert "renderPickRoleBadge" in js_resp.text


def test_health_and_expanded_leagues():
    h = client.get("/api/health").json()
    assert h["status"] == "online"
    assert h["leagues_supported"] >= 10

    leagues = client.get("/api/leagues").json()
    codes = {item["code"] for item in leagues}
    assert {"PL", "EL", "CL", "PD", "SA", "BL1", "FL1", "ECL", "DED", "PPL", "MX"}.issubset(codes)


def test_strict_date_filtering_from_nov_26_2026_onward():
    today = get_current_local_date()
    for league in ("EL", "PL", "CL", "PD", "MX"):
        resp = client.get(f"/api/matches/predictions?league_code={league}&include_absences=true")
        assert resp.status_code == 200
        payload = resp.json()
        assert payload["from_date"] == today.isoformat()
        assert payload["total_matches"] > 0
        assert "live_matches_count" in payload

        for m in payload["matches"]:
            m_local_date = _iso_to_local_date(m["date"])
            assert m_local_date >= today, f"Match {m['home_team']} vs {m['away_team']} date {m_local_date} < {today}"
            assert m["status_state"] in ("pre", "in")
            if m["status_state"] == "in":
                assert m["live_progression"] is not None
                assert m["live_progression"]["is_live"] is True
                assert "score" in m["live_progression"]
                assert "live_stats" in m["live_progression"]
            else:
                assert m["live_progression"] is None
            assert "elo_ratings" in m and "home" in m["elo_ratings"]
            assert "h2h" in m and "has_history" in m["h2h"]
            assert "recommended_picks" in m and len(m["recommended_picks"]) >= 2
            assert "corners" in m
            assert "cards" in m
            assert len(m["player_props"]["top_goalscorers"]) > 0
            assert len(m["player_props"]["top_shots_on_target"]) > 0


def test_live_match_absence_recalculation():
    preds = client.get("/api/matches/predictions?league_code=PL&include_absences=true").json()
    m0 = preds["matches"][0]
    mid = m0["id"]
    home_squad = m0["squads"]["home"]
    assert len(home_squad) >= 3

    full_resp = client.post(f"/api/matches/{mid}/recalculate-absences", json={"unavailable_player_ids": []})
    assert full_resp.status_code == 200
    full_xg_home = full_resp.json()["prediction"]["expected_goals"]["home"]

    # Mark top 2 home attackers unavailable
    home_out_ids = [p["id"] for p in home_squad[:2]]
    injured_resp = client.post(
        f"/api/matches/{mid}/recalculate-absences",
        json={"unavailable_player_ids": home_out_ids},
    )
    assert injured_resp.status_code == 200
    injured_xg_home = injured_resp.json()["prediction"]["expected_goals"]["home"]
    assert injured_xg_home < full_xg_home


def test_player_props_leaders_endpoint():
    resp = client.get("/api/players/leaders?league_code=EL&include_absences=true")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["goalscorers"]) > 0
    assert len(data["shots_on_target"]) > 0
    assert "expected_sot" in data["shots_on_target"][0]["shooting"]


def test_custom_predict_and_simulate():
    pred_resp = client.post(
        "/api/predict",
        json={
            "home_team": "Real Madrid CF",
            "away_team": "FC Barcelona",
            "league_code": "PD",
            "include_absences": True,
        },
    )
    assert pred_resp.status_code == 200
    body = pred_resp.json()
    assert "probabilities_1x2" in body
    assert body["h2h"]["has_history"] is True
    assert body["h2h"]["matches_count"] >= 3
    assert len(body["recommended_picks"]) >= 2
    assert "corners" in body
    assert "cards" in body

    unmet_resp = client.post(
        "/api/predict",
        json={
            "home_team": "Celta Vigo",
            "away_team": "AFC Bournemouth",
            "league_code": "EL",
            "include_absences": True,
        },
    )
    assert unmet_resp.status_code == 200
    assert unmet_resp.json()["h2h"]["has_history"] is False

    sim_resp = client.post(
        "/api/simulate",
        json={
            "home_team": "Celta Vigo",
            "away_team": "AFC Bournemouth",
            "lambda_home": 1.45,
            "mu_away": 1.55,
            "corners_home": 5.4,
            "corners_away": 5.8,
            "cards_home": 2.3,
            "cards_away": 2.1,
            "simulations": 2000,
        },
    )
    assert sim_resp.status_code == 200
    assert sim_resp.json()["simulations_run"] == 2000


def test_picks_report_endpoints():
    resp = client.get("/api/reports/picks?auto_settle=false")
    assert resp.status_code == 200
    body = resp.json()
    for k in ("summary", "won_picks", "by_category", "by_league", "by_confidence", "trend", "matches"):
        assert k in body
    # CSV route should be removed as requested
    csv_resp = client.get("/api/reports/picks.csv")
    assert csv_resp.status_code == 404


def test_nba_games_endpoint():
    resp = client.get("/api/nba/games")
    assert resp.status_code == 200
    data = resp.json()
    today = get_current_local_date()
    for g in data["games"]:
        assert _iso_to_local_date(g["date"]) >= today
        assert "local_date" in g
        wp = g["analysis"]["win_probability"]
        assert abs(wp["home"] + wp["away"] - 1.0) < 0.001
        assert len(g["analysis"]["picks"]) >= 3


def test_exact_date_filter_and_welcome_overview():
    today_iso = get_current_local_date().isoformat()

    # Exact today filter on MX & PD -> every returned match must have local_date == today_iso
    for code in ("MX", "PD"):
        r = client.get(f"/api/matches/predictions?league_code={code}&from_date={today_iso}&to_date={today_iso}").json()
        assert r["to_date"] == today_iso
        for m in r["matches"]:
            assert m["local_date"] == today_iso

    # Exact today filter on EL (no match today) -> returns 0 cleanly without fake shifted fallback
    r_el = client.get(f"/api/matches/predictions?league_code=EL&from_date={today_iso}&to_date={today_iso}").json()
    assert r_el["is_demo_data"] is False
    if r_el["total_matches"] == 0:
        assert r_el["next_available_date"] is not None

    # Exact today filter on NBA
    r_nba = client.get(f"/api/nba/games?from_date={today_iso}&to_date={today_iso}").json()
    assert r_nba["to_date"] == today_iso
    for g in r_nba["games"]:
        assert g["local_date"] == today_iso

    # Welcome overview
    ov = client.get("/api/overview/welcome").json()
    assert ov["today"] == today_iso
    assert len(ov["leagues"]) >= 11
    assert ov["nba"]["code"] == "NBA"
    assert len(ov["top_picks"]) > 0
    assert "recommended_parlays" in ov
    assert isinstance(ov["recommended_parlays"], list)
    for parlay in ov["recommended_parlays"]:
        mids = [leg["match_id"] for leg in parlay["legs"]]
        assert len(mids) == len(set(mids))
        assert parlay["estimated_odd"] > 1.0
        assert parlay["recommendation_copy"]
    for pk in ov["top_picks"]:
        assert pk["selection"]
        assert pk["probability"] >= 0.42


def test_multi_engine_json_contracts():
    m_resp = client.get("/api/matches/predictions?league_code=PL&include_absences=true")
    assert m_resp.status_code == 200
    m_data = m_resp.json()
    for m in m_data.get("matches", [])[:2]:
        assert "first_half" in m["prediction"]
        assert "under_1_5" in m["prediction"]["goals_markets"]
        for pk in m.get("recommended_picks", []):
            assert "confluence_score" in pk
            assert "pick_profile" in pk
            assert "recent_matches" in pk

    n_resp = client.get("/api/nba/games")
    assert n_resp.status_code == 200
    for g in n_resp.json().get("games", [])[:2]:
        assert "first_half" in g["analysis"]
        assert len(g["analysis"]["picks"]) >= 3

    rep_resp = client.get("/api/reports/picks")
    assert rep_resp.status_code == 200
    assert "summary" in rep_resp.json()


def test_f5a_strict_date_range_422_and_exact_past_or_empty_day():
    # 1. Invalid range (to_date < from_date) must return HTTP 422 instead of silently opening window
    bad_fb = client.get(
        "/api/matches/predictions?league_code=PL&from_date=2026-12-10&to_date=2026-12-08"
    )
    assert bad_fb.status_code == 422

    bad_nba = client.get("/api/nba/games?from_date=2026-12-10&to_date=2026-12-08")
    assert bad_nba.status_code == 422

    # 2. Exact date without matches (e.g. off-season July 15 for NBA / UCL) returns honest empty [] and exact to_date
    off_day = "2020-04-15"
    empty_fb = client.get(
        f"/api/matches/predictions?league_code=CL&from_date={off_day}&to_date={off_day}"
    )
    assert empty_fb.status_code == 200
    fb_payload = empty_fb.json()
    assert fb_payload["from_date"] == off_day
    assert fb_payload["to_date"] == off_day
    assert fb_payload["is_demo_data"] is False
    for m in fb_payload["matches"]:
        assert m["local_date"] == off_day

    empty_nba = client.get(
        f"/api/nba/games?from_date={off_day}&to_date={off_day}"
    )
    assert empty_nba.status_code == 200
    nba_payload = empty_nba.json()
    assert nba_payload["from_date"] == off_day
    assert nba_payload["to_date"] == off_day
    for g in nba_payload["games"]:
        assert g["local_date"] == off_day


def test_f7a_additive_contracts():
    w = client.get("/api/overview/welcome?tz=America/Mexico_City")
    assert w.status_code == 200
    data = w.json()
    for pk in data.get("top_picks", []) + data.get("tomorrow_picks", []):
        assert "local_time" in pk
        if "team_comparison" in pk and pk["team_comparison"] is not None:
            assert "home" in pk["team_comparison"] and "away" in pk["team_comparison"]
        for rm in pk.get("recent_matches", []):
            assert "stat_label" in rm


def test_f9a_past_match_stats_endpoint():
    resp = client.get("/api/matches/000000/stats?league_code=PL")
    assert resp.status_code == 200
    body = resp.json()
    assert body["match_id"] == "000000"
    assert "available" in body
    assert "final_score" in body
    assert "half_time_score" in body


if __name__ == "__main__":
    test_exact_date_filter_and_welcome_overview()
    test_nba_games_endpoint()
    test_picks_report_endpoints()
    test_dashboard_and_static_assets()
    test_health_and_expanded_leagues()
    test_strict_date_filtering_from_nov_26_2026_onward()
    test_live_match_absence_recalculation()
    test_player_props_leaders_endpoint()
    test_custom_predict_and_simulate()
    test_multi_engine_json_contracts()
    test_f7a_additive_contracts()
    test_f9a_past_match_stats_endpoint()
    print("ALL LIVE 2026-11-26+ API & DASHBOARD TESTS PASSED!")
