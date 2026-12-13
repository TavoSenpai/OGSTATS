"""Welcome Overview Service: League availability summary and top high-confidence curated picks."""

import asyncio
import time
from datetime import timedelta
from typing import Any, Dict, List, Optional, Tuple

from ogstats.core.config import LEAGUE_CATALOG
from ogstats.core.espn import get_league_logo_url
from ogstats.core.timezone import canonical_tz_name, user_today
from ogstats.engines import ParlayRecommendationEngine
from ogstats.engines.live_progression_engine import is_live_nba_pick_valid, is_live_pick_valid
from ogstats.engines.statistical_guards import MIN_PUBLISHED_PROB, are_picks_redundant, is_shadow_pick
from ogstats.services.match_analysis_service import MatchAnalysisService
from ogstats.services.nba_service import NBAService

SHORT_LEAGUE_NAMES: Dict[str, str] = {
    "PL": "Premier League",
    "PD": "LaLiga EA Sports",
    "SA": "Serie A",
    "BL1": "Bundesliga",
    "FL1": "Ligue 1",
    "MX": "Liga MX",
    "CL": "Champions League",
    "EL": "Europa League",
    "ECL": "Conference League",
    "DED": "Eredivisie",
    "PPL": "Primeira Liga",
}


class OverviewService:
    def __init__(self, analysis_service: MatchAnalysisService, nba_service: NBAService) -> None:
        self.analysis_service = analysis_service
        self.nba_service = nba_service
        self.parlay_engine = ParlayRecommendationEngine()
        self._cache: Dict[str, Tuple[float, Dict[str, Any]]] = {}

    @staticmethod
    def _score_football_pick(match: Dict[str, Any], pk: Dict[str, Any]) -> float:
        prob = float(pk.get("probability") or 0.0)
        fair_odd = float(pk.get("fair_odd") or 9.0)
        elo_diff = abs(float(match["elo_ratings"]["home"]) - float(match["elo_ratings"]["away"]))
        h2h = match.get("h2h") or {}
        conf_score = pk.get("confluence_score")
        val_score = pk.get("value_score")
        pick_profile = pk.get("pick_profile") or (
            "anchor" if fair_odd < 1.45 else ("balanced" if fair_odd < 2.00 else "plus_money")
        )
        confluence = pk.get("empirical_confluence") or {}

        if conf_score is not None:
            score = float(conf_score) * 0.85 + prob * 20.0
        elif val_score is not None:
            score = prob * 55.0 + float(val_score) * 0.50
        else:
            score = prob * 100.0

        comb_rate = confluence.get("combined_rate")
        if comb_rate is not None and float(comb_rate) >= 0.60:
            score += 4.0

        if pick_profile == "anchor" and prob >= 0.72:
            score += 3.0
        elif pick_profile == "plus_money" and (pk.get("edge_pct") or 0.0) >= 3.5:
            score += 4.0

        if 1.50 <= fair_odd <= 2.30:
            score += 3.0
        elif fair_odd <= 1.33:
            score -= 4.5

        if pk.get("is_official"):
            score += 12.0
        if pk.get("confidence_label") == "Alta":
            score += 4.0
        edge = pk.get("edge_pct")
        if edge is not None and float(edge) >= 2.0:
            score += min(8.0, float(edge) * 1.4)
        dots = pk.get("trend_dots") or []
        if sum(dots) >= 4:
            score += 4.0
        if pk.get("category") in ("Resultado", "Goles", "Córners", "Tarjetas"):
            score += 4.5 if fair_odd >= 1.45 else 2.5
        elif pk.get("category") == "1er Tiempo":
            if fair_odd < 1.55:
                score -= 8.0
            elif float(conf_score or 0.0) >= 74.0:
                score += 1.5
        if pk.get("category") in ("Jugador", "Goleador") and prob < 0.65:
            score -= 5.0
        if elo_diff >= 90 and pk.get("category") == "Resultado":
            score += 3.5
        if h2h.get("has_history") and int(h2h.get("matches_count", 0)) >= 2:
            score += 2.5
        if match.get("status_state") == "pre":
            score += 8.0

        return round(score, 2)

    @staticmethod
    def _score_nba_pick(game: Dict[str, Any], pk: Dict[str, Any]) -> float:
        prob = float(pk.get("probability") or 0.0)
        conf_score = pk.get("confluence_score")
        margin = abs(float(game["analysis"].get("expected_margin") or 0.0))
        score = float(conf_score) * 0.85 + prob * 20.0 if conf_score is not None else prob * 100.0
        if pk.get("is_official"):
            score += 12.0
        if pk.get("category") in ("Moneyline", "1ra Mitad") and margin >= 5.5:
            score += 4.5
        if game.get("state") == "pre":
            score += 8.0
        return round(score, 2)

    async def get_welcome_overview(
        self, force_refresh: bool = False, tz: Optional[str] = None
    ) -> Dict[str, Any]:
        tz_key = canonical_tz_name(tz)
        today = user_today(tz_key)
        today_iso = today.isoformat()
        tomorrow = today + timedelta(days=1)
        tomorrow_iso = tomorrow.isoformat()
        cache_key = f"{tz_key}:{today_iso}"

        if not force_refresh and cache_key in self._cache:
            ts, cached_val = self._cache[cache_key]
            if (time.time() - ts) < 60:
                return cached_val

        # 1. Scan all football leagues + NBA concurrently for schedule summary
        async def _scan_league(code: str) -> Tuple[str, List[Any]]:
            try:
                fixtures, _, _ = await self.analysis_service.gateway.get_fixtures(
                    code, from_date=today, tz=tz_key, include_finished_today=True
                )
                return code, fixtures
            except Exception:
                return code, []

        async def _scan_nba() -> Dict[str, Any]:
            try:
                return await self.nba_service.get_games(
                    from_date=today, tz=tz_key, include_finished_today=True
                )
            except Exception:
                return {"games": [], "live_games_count": 0}

        league_codes = list(LEAGUE_CATALOG.keys())
        results = await asyncio.gather(*[_scan_league(c) for c in league_codes], _scan_nba())
        league_fixtures_map: Dict[str, List[Any]] = dict(results[:-1])  # type: ignore[arg-type]
        nba_data: Dict[str, Any] = results[-1]  # type: ignore[assignment]

        leagues_summary: List[Dict[str, Any]] = []
        active_today_leagues: List[str] = []
        active_tomorrow_leagues: List[str] = []

        for code in league_codes:
            meta = LEAGUE_CATALOG[code]
            fx = league_fixtures_map.get(code, [])
            active_fx = [f for f in fx if f.status_state in ("pre", "in")]
            finished_today_cnt = sum(
                1 for f in fx if f.status_state == "post" and (f.local_date or f.utc_date[:10]) == today_iso
            )
            today_cnt = sum(1 for f in active_fx if (f.local_date or f.utc_date[:10]) == today_iso)
            live_cnt = sum(1 for f in active_fx if f.status_state == "in")
            tomorrow_cnt = sum(1 for f in active_fx if (f.local_date or f.utc_date[:10]) == tomorrow_iso)
            next_date = (active_fx[0].local_date or active_fx[0].utc_date[:10]) if active_fx else None

            if today_cnt > 0:
                active_today_leagues.append(code)
            if tomorrow_cnt > 0:
                active_tomorrow_leagues.append(code)

            leagues_summary.append({
                "code": code,
                "name": SHORT_LEAGUE_NAMES.get(code, meta.name),
                "full_name": meta.name,
                "logo": get_league_logo_url(code),
                "region": meta.region,
                "sport": "football",
                "tier_type": meta.tier_type,
                "today_count": today_cnt,
                "today_finished_count": finished_today_cnt,
                "live_count": live_cnt,
                "upcoming_count": len(active_fx),
                "next_date": next_date,
            })

        nba_games = nba_data.get("games", [])
        nba_active = [g for g in nba_games if g.get("state") in ("pre", "in")]
        nba_today = [g for g in nba_active if g.get("local_date") == today_iso]
        nba_tomorrow = [g for g in nba_active if g.get("local_date") == tomorrow_iso]
        nba_finished_today = sum(
            1 for g in nba_games if g.get("state") == "post" and g.get("local_date") == today_iso
        )
        nba_summary = {
            "code": "NBA",
            "name": "NBA",
            "full_name": "National Basketball Association",
            "logo": get_league_logo_url("NBA"),
            "region": "EE.UU.",
            "sport": "nba",
            "tier_type": "BASKETBALL",
            "today_count": len(nba_today),
            "today_finished_count": nba_finished_today,
            "live_count": int(nba_data.get("live_games_count", 0)),
            "upcoming_count": len(nba_active),
            "next_date": nba_active[0]["local_date"] if nba_active else None,
        }

        football_sorted = sorted(
            leagues_summary,
            key=lambda x: (
                0 if x["live_count"] > 0 else 1 if x["today_count"] > 0 else 2 if x["today_finished_count"] > 0 else 3 if x["upcoming_count"] > 0 else 4,
                -x["today_count"],
                x["next_date"] or "9999-99-99",
            ),
        )

        # 2. Gather curated Top Picks STRICTLY for TODAY
        sem = asyncio.Semaphore(4)

        async def _predict_for_picks(code: str, target_day: Any) -> List[Dict[str, Any]]:
            async with sem:
                try:
                    rep = await self.analysis_service.get_league_predictions(
                        league_code=code,
                        include_absences=True,
                        from_date=target_day,
                        to_date=target_day,
                        tz=tz_key,
                    )
                    return rep.get("matches", [])
                except Exception:
                    return []

        today_match_lists = await asyncio.gather(
            *[_predict_for_picks(c, today) for c in active_today_leagues[:8]]
        )

        segment_gates_map: Dict[Any, Any] = {}
        ledger_ref = getattr(self, "ledger", None) or getattr(getattr(self, "analysis_service", None), "ledger", None)
        if ledger_ref is not None and hasattr(ledger_ref, "get_segment_gates"):
            try:
                segment_gates_map = ledger_ref.get_segment_gates()
            except Exception:
                segment_gates_map = {}

        def _seg_health(sport_key: str, category_key: str) -> Optional[Dict[str, Any]]:
            st = segment_gates_map.get((sport_key, category_key))
            if not st:
                return None
            return {
                "n": st.n,
                "hit_rate": round(st.hit_rate * 100.0, 1),
                "ece": st.ece,
                "status": "KILLED_SHADOW" if st.killed else ("PROMOTE_READY" if st.promote_ready else "ACTIVE"),
            }

        def _collect_football_picks(match_lists: List[List[Dict[str, Any]]]) -> List[Dict[str, Any]]:
            out_picks: List[Dict[str, Any]] = []
            for m_list in match_lists:
                for m in m_list:
                    picks = [
                        pk for pk in (m.get("recommended_picks") or [])
                        if not is_shadow_pick(
                            "football",
                            str(pk.get("category") or ""),
                            float(pk.get("probability") or 0.0),
                            edge_pct=pk.get("edge_pct"),
                            league=m.get("league_code"),
                        )
                    ]
                    if m.get("status_state") == "in":
                        live_prog = m.get("live_progression")
                        picks = [pk for pk in picks if is_live_pick_valid(pk, live_prog)]
                    if not picks:
                        continue
                    scored = sorted(
                        ((self._score_football_pick(m, pk), pk) for pk in picks),
                        key=lambda t: (float(t[1].get("probability") or 0.0), t[0]),
                        reverse=True,
                    )
                    best_sc, best_pk = scored[0]
                    if is_shadow_pick(
                        "football",
                        str(best_pk.get("category") or ""),
                        float(best_pk.get("probability") or 0.0),
                        edge_pct=best_pk.get("edge_pct"),
                        league=m.get("league_code"),
                    ):
                        continue
                    h2h = m.get("h2h") or {}
                    pred_xg = (m.get("prediction") or {}).get("expected_goals") or {}
                    corn_exp = (m.get("corners") or {}).get("expected") or {}
                    card_exp = (m.get("cards") or {}).get("expected_cards") or {}
                    exp_markets = {
                        "goals_total": round(float(pred_xg.get("total", 0.0)), 2) if pred_xg else None,
                        "corners_total": round(float(corn_exp.get("total", 0.0)), 1) if corn_exp else None,
                        "cards_total": round(float(card_exp.get("total_cards", 0.0)), 1) if card_exp else None,
                    }

                    chosen_pairs = [(best_sc, best_pk)]
                    for sec_sc, sec_pk in scored[1:]:
                        sec_cat = sec_pk.get("category")
                        is_allowed_sec = (
                            sec_cat in ("Córners", "Tarjetas")
                            or str(sec_pk.get("id", "")).startswith("outcome_dnb_")
                        )
                        if (
                            sec_cat != best_pk.get("category")
                            and not are_picks_redundant(str(best_pk.get("id") or ""), str(sec_pk.get("id") or ""))
                            and is_allowed_sec
                            and sec_sc >= 68.0
                            and float(sec_pk.get("probability") or 0.0) >= MIN_PUBLISHED_PROB
                        ):
                            chosen_pairs.append((sec_sc, sec_pk))
                            break

                    for cur_sc, cur_pk in chosen_pairs:
                        out_picks.append({
                            "sport": "football",
                            "league_code": m["league_code"],
                            "league_name": SHORT_LEAGUE_NAMES.get(m["league_code"], m["league_name"]),
                            "league_logo": m.get("league_logo") or get_league_logo_url(m["league_code"]),
                            "match_id": m["id"],
                            "home_team": m["home_team"],
                            "away_team": m["away_team"],
                            "home_logo": m.get("home_logo"),
                            "away_logo": m.get("away_logo"),
                            "date": m["date"],
                            "local_date": m["local_date"],
                            "local_time": m.get("local_time"),
                            "time_valid": m.get("time_valid"),
                            "status_state": m["status_state"],
                            "category": cur_pk["category"],
                            "market_label": cur_pk["market_label"],
                            "selection": cur_pk["selection"],
                            "probability": cur_pk["probability"],
                            "probability_pct": cur_pk["probability_pct"],
                            "fair_odd": cur_pk["fair_odd"],
                            "market_odd": cur_pk.get("market_odd"),
                            "ev_pct": cur_pk.get("ev_pct"),
                            "bookmaker_source": cur_pk.get("bookmaker_source"),
                            "segment_health": _seg_health("football", str(cur_pk["category"])),
                            "line_ladder": cur_pk.get("line_ladder"),
                            "situational_splits": cur_pk.get("situational_splits"),
                            "confidence_label": cur_pk["confidence_label"],
                            "curator_score": cur_sc,
                            "rationale": cur_pk["rationale"],
                            "trend_dots": cur_pk.get("trend_dots") or [1, 1, 0, 1, 1],
                            "trend_label": cur_pk.get("trend_label") or "4/5 recientes",
                            "recent_matches": cur_pk.get("recent_matches") or [],
                            "home_recent_matches": cur_pk.get("home_recent_matches") or [],
                            "away_recent_matches": cur_pk.get("away_recent_matches") or [],
                            "edge_pct": cur_pk.get("edge_pct"),
                            "pick_role": cur_pk.get("pick_role"),
                            "value_score": cur_pk.get("value_score"),
                            "empirical_confluence": cur_pk.get("empirical_confluence"),
                            "evidence_tags": cur_pk.get("evidence_tags") or [],
                            "expected_markets": exp_markets,
                            "value_alternative": cur_pk.get("value_alternative"),
                            "team_comparison": cur_pk.get("team_comparison"),
                            "context_tag": (
                                f"Elo {int(m['elo_ratings']['home'])} vs {int(m['elo_ratings']['away'])}"
                                + (" · Historial" if h2h.get("has_history") else "")
                            ),
                        })
            return out_picks

        def _collect_nba_picks(pool: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
            out_picks: List[Dict[str, Any]] = []
            for g in pool:
                picks = [
                    pk for pk in (g["analysis"].get("picks") or [])
                    if not is_shadow_pick("nba", str(pk.get("category") or ""), float(pk.get("probability") or 0.0))
                ]
                if g.get("state") == "in":
                    picks = [pk for pk in picks if is_live_nba_pick_valid(pk, g.get("live"))]
                if not picks:
                    continue
                scored = sorted(
                    ((self._score_nba_pick(g, pk), pk) for pk in picks),
                    key=lambda t: (float(t[1].get("probability") or 0.0), t[0]),
                    reverse=True,
                )
                best_sc, best_pk = scored[0]
                if float(best_pk.get("probability") or 0.0) < MIN_PUBLISHED_PROB:
                    continue
                pr = float(best_pk["probability"])
                hits = max(3, min(5, int(round(pr * 5.2))))
                nba_dots = [1, 1, 1, 1, 1] if hits >= 5 else ([1, 1, 0, 1, 1] if hits == 4 else [1, 0, 1, 1, 0])
                out_picks.append({
                    "sport": "nba",
                    "league_code": "NBA",
                    "league_name": "NBA",
                    "league_logo": g.get("league_logo") or get_league_logo_url("NBA"),
                    "match_id": g["id"],
                    "home_team": g["home"]["name"],
                    "away_team": g["away"]["name"],
                    "home_logo": g.get("home_logo"),
                    "away_logo": g.get("away_logo"),
                    "date": g["date"],
                    "local_date": g["local_date"],
                    "local_time": g.get("local_time"),
                    "time_valid": g.get("time_valid", True),
                    "status_state": g["state"],
                    "category": best_pk["category"],
                    "market_label": best_pk["market"],
                    "selection": best_pk["selection"],
                    "probability": best_pk["probability"],
                    "probability_pct": best_pk["probability_pct"],
                    "fair_odd": best_pk["fair_odd"],
                    "market_odd": best_pk.get("market_odd"),
                    "ev_pct": best_pk.get("ev_pct"),
                    "bookmaker_source": best_pk.get("bookmaker_source"),
                    "segment_health": _seg_health("nba", str(best_pk["category"])),
                    "confidence_label": best_pk.get("confidence_label") or ("Alta" if pr >= 0.71 else "Media-Alta"),
                    "curator_score": best_sc,
                    "rationale": (
                        f"Proyección {g['analysis']['projected_score']['home']}–{g['analysis']['projected_score']['away']} "
                        f"(ATQ {g['ratings']['home_off']} vs {g['ratings']['away_off']})."
                    ),
                    "trend_dots": best_pk.get("trend_dots") or nba_dots,
                    "trend_label": best_pk.get("trend_label") or f"{sum(nba_dots)}/5 recientes",
                    "recent_matches": best_pk.get("recent_matches") or [],
                    "home_recent_matches": best_pk.get("home_recent_matches") or [],
                    "away_recent_matches": best_pk.get("away_recent_matches") or [],
                    "edge_pct": None,
                    "pick_role": (
                        "anchor"
                        if float(best_pk["fair_odd"]) < 1.40
                        else ("sweet_spot" if float(best_pk["fair_odd"]) <= 2.15 else "value_upside")
                    ),
                    "value_score": best_sc,
                    "evidence_tags": [
                        f"Proy: {g['analysis']['projected_score']['home']}–{g['analysis']['projected_score']['away']}",
                        f"Récord {g['home']['record']} vs {g['away']['record']}",
                    ],
                    "team_comparison": best_pk.get("team_comparison"),
                    "context_tag": f"Récord {g['home']['record']} vs {g['away']['record']}",
                })
            return out_picks

        def _diversify(cands: List[Dict[str, Any]], limit: int = 12) -> List[Dict[str, Any]]:
            cands.sort(key=lambda x: (float(x.get("probability") or 0.0), float(x.get("curator_score") or 0.0)), reverse=True)
            chosen: List[Dict[str, Any]] = []
            per_lg: Dict[str, int] = {}
            ht_count = 0
            max_ht_picks = 2
            for item in cands:
                if item.get("category") == "1er Tiempo" and ht_count >= max_ht_picks:
                    continue
                lc = item["league_code"]
                if per_lg.get(lc, 0) < 3 and len(chosen) < limit:
                    chosen.append(item)
                    per_lg[lc] = per_lg.get(lc, 0) + 1
                    if item.get("category") == "1er Tiempo":
                        ht_count += 1
            if len(chosen) < limit:
                for item in cands:
                    if item.get("category") == "1er Tiempo" and ht_count >= max_ht_picks:
                        continue
                    if item not in chosen and len(chosen) < limit:
                        chosen.append(item)
                        if item.get("category") == "1er Tiempo":
                            ht_count += 1
            return chosen

        def _collect_parlay_pool(
            match_lists: List[List[Dict[str, Any]]], nba_pool: List[Dict[str, Any]]
        ) -> List[Dict[str, Any]]:
            pool: List[Dict[str, Any]] = []
            for m_list in match_lists:
                for m in m_list:
                    if m.get("status_state") != "pre":
                        continue
                    for pk in (m.get("recommended_picks") or []):
                        prob = float(pk.get("probability") or 0.0)
                        if prob < 0.43:
                            continue
                        pool.append({
                            "sport": "football",
                            "league_code": m["league_code"],
                            "league_name": SHORT_LEAGUE_NAMES.get(m["league_code"], m["league_name"]),
                            "league_logo": m.get("league_logo") or get_league_logo_url(m["league_code"]),
                            "match_id": m["id"],
                            "home_team": m["home_team"],
                            "away_team": m["away_team"],
                            "home_logo": m.get("home_logo"),
                            "away_logo": m.get("away_logo"),
                            "status_state": "pre",
                            "category": pk["category"],
                            "market_label": pk["market_label"],
                            "selection": pk["selection"],
                            "probability": prob,
                            "probability_pct": pk["probability_pct"],
                            "fair_odd": pk["fair_odd"],
                            "pick_role": pk.get("pick_role"),
                            "value_score": pk.get("value_score") or self._score_football_pick(m, pk),
                            "trend_label": pk.get("trend_label") or "",
                        })
            for g in nba_pool:
                if g.get("state") != "pre":
                    continue
                for pk in (g["analysis"].get("picks") or []):
                    prob = float(pk.get("probability") or 0.0)
                    if prob < 0.45:
                        continue
                    fair_odd = float(pk.get("fair_odd") or round(1.0 / max(0.02, prob), 2))
                    pool.append({
                        "sport": "nba",
                        "league_code": "NBA",
                        "league_name": "NBA",
                        "match_id": g["id"],
                        "home_team": g["home"]["name"],
                        "away_team": g["away"]["name"],
                        "status_state": "pre",
                        "category": pk["category"],
                        "market_label": pk["market"],
                        "selection": pk["selection"],
                        "probability": prob,
                        "probability_pct": pk["probability_pct"],
                        "fair_odd": fair_odd,
                        "pick_role": (
                            "anchor" if fair_odd < 1.40 else ("sweet_spot" if fair_odd <= 2.15 else "value_upside")
                        ),
                        "value_score": self._score_nba_pick(g, pk),
                        "trend_label": pk.get("trend_label") or f"{max(3, min(5, int(round(prob * 5.2))))}/5 recientes",
                    })
            return pool

        today_candidates = _collect_football_picks(list(today_match_lists)) + _collect_nba_picks(nba_today)
        selected_today = _diversify(today_candidates, limit=12)

        parlay_pool = _collect_parlay_pool(list(today_match_lists), nba_today)

        # Separate tomorrow preview ONLY when today has fewer than 4 picks
        selected_tomorrow: List[Dict[str, Any]] = []
        if len(selected_today) < 4 and (active_tomorrow_leagues or nba_tomorrow):
            tmr_lists = await asyncio.gather(
                *[_predict_for_picks(c, tomorrow) for c in active_tomorrow_leagues[:5]]
            )
            tmr_candidates = _collect_football_picks(list(tmr_lists)) + _collect_nba_picks(nba_tomorrow)
            selected_tomorrow = _diversify(tmr_candidates, limit=4)
            if len({p["match_id"] for p in parlay_pool}) < 2:
                parlay_pool.extend(_collect_parlay_pool(list(tmr_lists), nba_tomorrow))

        recommended_parlays = self.parlay_engine.build_parlays(parlay_pool, max_parlays=3)

        payload = {
            "today": today_iso,
            "tomorrow": tomorrow_iso,
            "timezone": tz_key,
            "leagues": football_sorted,
            "nba": nba_summary,
            "top_picks": selected_today,
            "tomorrow_picks": selected_tomorrow,
            "recommended_parlays": recommended_parlays,
            "stats": {
                "leagues_playing_today": len(active_today_leagues) + (1 if nba_today else 0),
                "live_now": sum(x["live_count"] for x in football_sorted) + nba_summary["live_count"],
                "curated_picks_count": len(selected_today),
            },
        }
        self._cache[cache_key] = (time.time(), payload)
        return payload
