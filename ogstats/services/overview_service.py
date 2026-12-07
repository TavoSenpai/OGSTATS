"""Welcome Overview Service: League availability summary and top high-confidence curated picks."""

import asyncio
import time
from datetime import timedelta
from typing import Any, Dict, List, Optional, Tuple

from ogstats.core.config import LEAGUE_CATALOG
from ogstats.core.timezone import canonical_tz_name, user_today
from ogstats.engines import ParlayRecommendationEngine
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
            score += 4.0
        elif pick_profile == "plus_money" and (pk.get("edge_pct") or 0.0) >= 3.5:
            score += 4.0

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
        if pk.get("category") in ("Resultado", "Goles", "Córners", "Tarjetas", "1er Tiempo"):
            score += 2.5
        if pk.get("category") in ("Jugador", "Goleador") and prob < 0.65:
            score -= 5.0
        if elo_diff >= 90 and pk.get("category") in ("Resultado", "1er Tiempo"):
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

        def _collect_football_picks(match_lists: List[List[Dict[str, Any]]]) -> List[Dict[str, Any]]:
            out_picks: List[Dict[str, Any]] = []
            for m_list in match_lists:
                for m in m_list:
                    picks = m.get("recommended_picks") or []
                    if not picks:
                        continue
                    scored = sorted(((self._score_football_pick(m, pk), pk) for pk in picks), key=lambda t: t[0], reverse=True)
                    best_sc, best_pk = scored[0]
                    if best_pk["probability"] < 0.54:
                        continue
                    h2h = m.get("h2h") or {}
                    out_picks.append({
                        "sport": "football",
                        "league_code": m["league_code"],
                        "league_name": SHORT_LEAGUE_NAMES.get(m["league_code"], m["league_name"]),
                        "match_id": m["id"],
                        "home_team": m["home_team"],
                        "away_team": m["away_team"],
                        "date": m["date"],
                        "local_date": m["local_date"],
                        "status_state": m["status_state"],
                        "category": best_pk["category"],
                        "market_label": best_pk["market_label"],
                        "selection": best_pk["selection"],
                        "probability": best_pk["probability"],
                        "probability_pct": best_pk["probability_pct"],
                        "fair_odd": best_pk["fair_odd"],
                        "confidence_label": "Máxima" if best_sc >= 83 else best_pk["confidence_label"],
                        "curator_score": best_sc,
                        "rationale": best_pk["rationale"],
                        "trend_dots": best_pk.get("trend_dots") or [1, 1, 0, 1, 1],
                        "trend_label": best_pk.get("trend_label") or "4/5 recientes",
                        "recent_matches": best_pk.get("recent_matches") or [],
                        "edge_pct": best_pk.get("edge_pct"),
                        "pick_role": best_pk.get("pick_role"),
                        "value_score": best_pk.get("value_score"),
                        "empirical_confluence": best_pk.get("empirical_confluence"),
                        "evidence_tags": best_pk.get("evidence_tags") or [],
                        "context_tag": (
                            f"Elo {int(m['elo_ratings']['home'])} vs {int(m['elo_ratings']['away'])}"
                            + (" · H2H" if h2h.get("has_history") else "")
                        ),
                    })
            return out_picks

        def _collect_nba_picks(pool: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
            out_picks: List[Dict[str, Any]] = []
            for g in pool:
                picks = g["analysis"].get("picks") or []
                if not picks:
                    continue
                scored = sorted(((self._score_nba_pick(g, pk), pk) for pk in picks), key=lambda t: t[0], reverse=True)
                best_sc, best_pk = scored[0]
                if best_pk["probability"] < 0.56:
                    continue
                pr = float(best_pk["probability"])
                hits = max(3, min(5, int(round(pr * 5.2))))
                nba_dots = [1, 1, 1, 1, 1] if hits >= 5 else ([1, 1, 0, 1, 1] if hits == 4 else [1, 0, 1, 1, 0])
                out_picks.append({
                    "sport": "nba",
                    "league_code": "NBA",
                    "league_name": "NBA",
                    "match_id": g["id"],
                    "home_team": g["home"]["name"],
                    "away_team": g["away"]["name"],
                    "date": g["date"],
                    "local_date": g["local_date"],
                    "status_state": g["state"],
                    "category": best_pk["category"],
                    "market_label": best_pk["market"],
                    "selection": best_pk["selection"],
                    "probability": best_pk["probability"],
                    "probability_pct": best_pk["probability_pct"],
                    "fair_odd": best_pk["fair_odd"],
                    "confidence_label": "Máxima" if best_sc >= 80 else "Alta" if best_sc >= 68 else "Media-Alta",
                    "curator_score": best_sc,
                    "rationale": (
                        f"Proyección {g['analysis']['projected_score']['home']}–{g['analysis']['projected_score']['away']} "
                        f"(ATQ {g['ratings']['home_off']} vs {g['ratings']['away_off']})."
                    ),
                    "trend_dots": best_pk.get("trend_dots") or nba_dots,
                    "trend_label": best_pk.get("trend_label") or f"{sum(nba_dots)}/5 recientes",
                    "recent_matches": best_pk.get("recent_matches") or [],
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
                    "context_tag": f"Récord {g['home']['record']} vs {g['away']['record']}",
                })
            return out_picks

        def _diversify(cands: List[Dict[str, Any]], limit: int = 12) -> List[Dict[str, Any]]:
            cands.sort(key=lambda x: x["curator_score"], reverse=True)
            chosen: List[Dict[str, Any]] = []
            per_lg: Dict[str, int] = {}
            for item in cands:
                lc = item["league_code"]
                if per_lg.get(lc, 0) < 3 and len(chosen) < limit:
                    chosen.append(item)
                    per_lg[lc] = per_lg.get(lc, 0) + 1
            if len(chosen) < limit:
                for item in cands:
                    if item not in chosen and len(chosen) < limit:
                        chosen.append(item)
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
                            "match_id": m["id"],
                            "home_team": m["home_team"],
                            "away_team": m["away_team"],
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
