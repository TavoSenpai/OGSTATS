"""NBA service: live ESPN open data (scoreboard + standings) -> quantitative game reports."""

import asyncio
import re
import ssl
import time
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from fastapi import HTTPException
import httpx

from ogstats.core.espn import espn_get, ESPN_BROWSER_HEADERS, extract_espn_logo, get_league_logo_url
from ogstats.core.timezone import canonical_tz_name, user_today, utc_iso_to_user_date, utc_iso_to_user_time
from ogstats.engines.nba_engine import NBAEngine
from ogstats.infrastructure.repositories.fixtures_cache import FixturesCache

SITE_PATH = "/apis/site/v2/sports/basketball/nba"
STANDINGS_PATH = "/apis/v2/sports/basketball/nba/standings"
NBA_HEADERS = ESPN_BROWSER_HEADERS


def _record_pct(summary: Optional[str]) -> Optional[float]:
    if not summary or "-" not in str(summary):
        return None
    try:
        w, l = str(summary).split("-", 1)
        wi, lo = int(w.strip()), int(l.strip())
        tot = wi + lo
        return (wi / tot) if tot > 0 else None
    except ValueError:
        return None


def _american_to_prob(odds_str: Optional[str]) -> Optional[float]:
    if not odds_str:
        return None
    s = str(odds_str).strip().upper()
    if s in ("EVEN", "EV"):
        return 0.5
    try:
        val = float(s.replace("+", ""))
    except ValueError:
        return None
    if val >= 100:
        return 100.0 / (val + 100.0)
    if val <= -100:
        return (-val) / (-val + 100.0)
    return None


def _extract_nba_odds(comp: Dict[str, Any]) -> Dict[str, Any]:
    odds_list = comp.get("odds") or []
    if not odds_list:
        return {}
    o = odds_list[0]
    out: Dict[str, Any] = {}
    if o.get("overUnder") is not None:
        try:
            out["total"] = float(o["overUnder"])
        except (TypeError, ValueError):
            pass
    ps = o.get("pointSpread") or {}
    home_line = ((ps.get("home") or {}).get("close") or {}).get("line")
    if home_line is not None:
        try:
            out["home_spread"] = float(str(home_line).replace("+", ""))
        except ValueError:
            pass
    ml = o.get("moneyline") or {}
    ph = _american_to_prob(((ml.get("home") or {}).get("close") or {}).get("odds"))
    pa = _american_to_prob(((ml.get("away") or {}).get("close") or {}).get("odds"))
    if ph and pa and (ph + pa) > 0:
        out["home_win"] = round(ph / (ph + pa), 4)
        out["away_win"] = round(pa / (ph + pa), 4)
    return out


class NBAService:
    def __init__(self, ledger: Optional[Any] = None) -> None:
        self.ledger = ledger
        self.engine = NBAEngine()
        self._ssl = ssl.create_default_context()
        self._disk_cache = FixturesCache()
        self._sem = asyncio.Semaphore(3)
        self._cache: Dict[str, Tuple[float, Any]] = {}
        self._raw_days: Dict[str, Tuple[float, int, List[Dict[str, Any]]]] = {}

    async def _ratings(self, client: httpx.AsyncClient) -> Tuple[Dict[str, Dict[str, Any]], float]:
        cached = self._cache.get("ratings")
        if cached and time.time() - cached[0] < 1800:
            return cached[1]
        ratings: Dict[str, Dict[str, Any]] = {}
        try:
            resp = await espn_get(client, STANDINGS_PATH, sem=self._sem)
            data = resp.json() if (resp is not None and resp.status_code == 200) else {}
            for child in data.get("children", []):
                for e in child.get("standings", {}).get("entries", []):
                    s = {x["name"]: (x.get("value") if x.get("value") is not None else x.get("displayValue")) for x in e.get("stats", [])}
                    t = e.get("team", {})
                    pf, pa = s.get("avgPointsFor"), s.get("avgPointsAgainst")
                    if pf and pa:
                        ratings[str(t.get("id"))] = {
                            "off": float(pf), "allowed": float(pa),
                            "wins": int(s.get("wins") or 0), "losses": int(s.get("losses") or 0),
                            "home_win_pct": _record_pct(s.get("Home")),
                            "road_win_pct": _record_pct(s.get("Road")),
                            "l10_win_pct": _record_pct(s.get("Last Ten Games")),
                        }
        except Exception:
            pass
        avg = (sum(r["off"] for r in ratings.values()) / len(ratings)) if ratings else 114.0
        out = (ratings, avg)
        self._cache["ratings"] = (time.time(), out)
        return out

    @staticmethod
    def _live_state(ev: Dict[str, Any], hs: int, as_: int) -> Dict[str, Any]:
        st = ev.get("status", {})
        period = int(st.get("period") or 1)
        clock = float(st.get("clock") or 0.0)  # seconds left in period
        elapsed = (min(period, 4) - 1) * 12.0 + (12.0 - clock / 60.0) if period <= 4 else 48.0
        return {
            "home_score": hs, "away_score": as_, "period": period,
            "display_clock": st.get("displayClock", ""), "elapsed_minutes": max(0.0, elapsed),
            "detail": (st.get("type") or {}).get("shortDetail", ""),
        }

    async def _fetch_raw_day(self, client: httpx.AsyncClient, yyyymmdd: str) -> List[Dict[str, Any]]:
        cached = self._raw_days.get(yyyymmdd)
        if cached:
            ts, ttl, evs = cached
            if (time.time() - ts) < ttl:
                return evs
        disk_key = f"nba_raw:{yyyymmdd}"
        today_ymd = datetime.now(timezone.utc).strftime("%Y%m%d")
        disk_ttl = 30.0 if yyyymmdd == today_ymd else 900.0
        fresh = self._disk_cache.get_fresh(disk_key, max_age_sec=disk_ttl)
        if fresh is not None:
            self._raw_days[yyyymmdd] = (time.time(), int(disk_ttl), fresh)
            return fresh
        try:
            r = await espn_get(client, f"{SITE_PATH}/scoreboard?dates={yyyymmdd}", sem=self._sem)
            if r is not None and r.status_code == 200:
                evs = r.json().get("events", [])
                has_live = any((ev.get("status") or {}).get("type", {}).get("state") == "in" for ev in evs)
                ttl = 20 if has_live else 300
                self._raw_days[yyyymmdd] = (time.time(), ttl, evs)
                self._disk_cache.put(disk_key, evs)
                return evs
        except Exception:
            pass
        stale = self._disk_cache.get_stale(disk_key, max_stale_sec=86400.0)
        if stale is not None:
            self._raw_days[yyyymmdd] = (time.time(), 60, stale)
            return stale
        return []

    async def _team_recent_games(
        self, client: httpx.AsyncClient, team_id: str, team_short: str
    ) -> List[Dict[str, Any]]:
        if not team_id:
            return []
        ckey = f"nba_sched:{team_id}"
        cached = self._cache.get(ckey)
        if cached and time.time() - cached[0] < 1800:
            return cached[1]
        recent: List[Dict[str, Any]] = []
        try:
            r = await espn_get(client, f"{SITE_PATH}/teams/{team_id}/schedule", sem=self._sem)
            if r is not None and r.status_code == 200:
                evs = r.json().get("events") or []
                completed = [
                    ev for ev in evs
                    if ((ev.get("competitions") or [{}])[0].get("status") or {}).get("type", {}).get("state") == "post"
                ]
                for ev in reversed(completed[-5:]):
                    comp = ev["competitions"][0]
                    comps = comp.get("competitors") or []
                    if len(comps) < 2:
                        continue
                    me = next((c for c in comps if str((c.get("team") or {}).get("id")) == team_id), None)
                    opp = next((c for c in comps if c is not me), None)
                    if not me or not opp:
                        continue
                    try:
                        ms = int(float((me.get("score") or {}).get("value") or (me.get("score") or {}).get("displayValue") or 0))
                        os_ = int(float((opp.get("score") or {}).get("value") or (opp.get("score") or {}).get("displayValue") or 0))
                    except (TypeError, ValueError):
                        continue
                    opp_t = opp.get("team") or {}
                    opp_short = opp_t.get("abbreviation") or opp_t.get("shortDisplayName") or "Rival"
                    is_home = me.get("homeAway") == "home"
                    me_ls = me.get("linescores") or []
                    opp_ls = opp.get("linescores") or []
                    team_1h: Optional[int] = None
                    opp_1h: Optional[int] = None
                    if len(me_ls) >= 2 and len(opp_ls) >= 2:
                        try:
                            team_1h = sum(
                                int(float(q.get("value") if q.get("value") is not None else q.get("displayValue")))
                                for q in me_ls[:2]
                            )
                            opp_1h = sum(
                                int(float(q.get("value") if q.get("value") is not None else q.get("displayValue")))
                                for q in opp_ls[:2]
                            )
                        except (TypeError, ValueError):
                            team_1h, opp_1h = None, None
                    item_rec: Dict[str, Any] = {
                        "id": str(ev.get("id") or ""),
                        "date": str(ev.get("date") or "")[:10],
                        "team": team_short,
                        "opponent": opp_short,
                        "at_vs": "vs" if is_home else "@",
                        "team_score": ms,
                        "opp_score": os_,
                        "score": f"{ms}-{os_}",
                        "result": "W" if ms > os_ else "L",
                        "total": ms + os_,
                    }
                    if team_1h is not None and opp_1h is not None:
                        item_rec["team_1h_score"] = team_1h
                        item_rec["opp_1h_score"] = opp_1h
                    recent.append(item_rec)
        except Exception:
            pass
        self._cache[ckey] = (time.time(), recent)
        return recent

    async def get_games(
        self,
        from_date: Optional[date] = None,
        to_date: Optional[date] = None,
        tz: Optional[str] = None,
        include_finished_today: bool = False,
    ) -> Dict[str, Any]:
        tz_key = canonical_tz_name(tz)
        today_user = user_today(tz_key)
        min_d = from_date or today_user
        if to_date is not None and to_date < min_d:
            raise HTTPException(
                status_code=422,
                detail="Rango de fechas inválido: to_date no puede ser menor que from_date.",
            )
        max_d = to_date
        is_exact_past_day = max_d is not None and min_d == max_d and min_d < today_user
        key = f"games_v29:{tz_key}:{min_d.isoformat()}:{max_d.isoformat() if max_d else 'open'}:{int(include_finished_today)}"
        cached = self._cache.get(key)
        if cached and time.time() - cached[0] < 25:
            return cached[1]

        async with httpx.AsyncClient(verify=self._ssl, timeout=9.0) as client:
            span = min(7, (max_d - min_d).days) if max_d is not None else 4
            days = [(min_d + timedelta(days=i)).strftime("%Y%m%d") for i in range(-1, span + 2)]
            day_lists, (ratings, lg_avg) = await asyncio.gather(
                asyncio.gather(*[self._fetch_raw_day(client, d) for d in days]),
                self._ratings(client),
            )

            # Pre-collect team IDs for active games to fetch their last 5 completed games concurrently
            team_pairs: Dict[str, str] = {}
            for ev_list in day_lists:
                for ev in ev_list:
                    st = ev.get("status", {}).get("type", {}).get("state", "pre")
                    if st not in ("pre", "in") and not include_finished_today and not is_exact_past_day:
                        continue
                    g_loc = utc_iso_to_user_date(ev["date"], tz_key)
                    if g_loc < min_d or (max_d is not None and g_loc > max_d):
                        continue
                    for c in (ev.get("competitions") or [{}])[0].get("competitors") or []:
                        t = c.get("team") or {}
                        tid = str(t.get("id") or "")
                        if tid:
                            team_pairs[tid] = t.get("abbreviation") or t.get("shortDisplayName") or "NBA"
            sched_results = await asyncio.gather(
                *[self._team_recent_games(client, tid, sh) for tid, sh in team_pairs.items()],
                return_exceptions=True,
            )
            team_recent_map: Dict[str, List[Dict[str, Any]]] = {
                tid: (res if isinstance(res, list) else [])
                for tid, res in zip(team_pairs.keys(), sched_results)
            }

        # Track played dates per team to detect Back-to-Back (B2B) fatigue
        played_dates: Dict[str, set] = {}
        for ev_list in day_lists:
            for ev in ev_list:
                try:
                    ev_d = utc_iso_to_user_date(ev["date"], tz_key)
                    for c in ev["competitions"][0]["competitors"]:
                        tid = str((c.get("team") or {}).get("id") or "")
                        if tid:
                            played_dates.setdefault(tid, set()).add(ev_d)
                except Exception:
                    continue

        calib = (
            self.ledger.get_category_calibration("nba")
            if self.ledger is not None and hasattr(self.ledger, "get_category_calibration")
            else {}
        )
        calib_temps = (
            self.ledger.get_calibration_temperatures("nba")
            if self.ledger is not None and hasattr(self.ledger, "get_calibration_temperatures")
            else {}
        )
        platt_cal = (
            self.ledger.get_platt_calibrator("nba")
            if self.ledger is not None and hasattr(self.ledger, "get_platt_calibrator")
            else None
        )
        killed_cats = (
            self.ledger.get_killed_categories("nba")
            if self.ledger is not None and hasattr(self.ledger, "get_killed_categories")
            else None
        )

        seen, games = set(), []
        for ev_list in day_lists:
            for ev in ev_list:
                eid = ev.get("id")
                state = ev.get("status", {}).get("type", {}).get("state", "pre")
                if not eid or eid in seen:
                    continue
                g_local = utc_iso_to_user_date(ev["date"], tz_key)
                if state == "post":
                    allow_post = (include_finished_today and g_local == today_user) or (
                        is_exact_past_day and g_local == min_d
                    )
                    if not allow_post:
                        continue
                elif state not in ("pre", "in"):
                    continue
                if g_local < min_d or (max_d is not None and g_local > max_d):
                    continue
                seen.add(eid)
                comp_obj = ev["competitions"][0]
                comp = comp_obj["competitors"]
                h = next(c for c in comp if c["homeAway"] == "home")
                a = next(c for c in comp if c["homeAway"] == "away")
                prev_day = g_local - timedelta(days=1)

                def side(c: Dict[str, Any]) -> Dict[str, Any]:
                    t = c["team"]
                    tid = str(t.get("id") or "")
                    rt = ratings.get(tid, {})
                    rec = next((x.get("summary") for x in c.get("records", []) if x.get("type") == "total"), None)
                    rec = rec or (c.get("records") or [{}])[0].get("summary") or (
                        f"{rt['wins']}-{rt['losses']}" if rt else "")
                    return {
                        "name": t.get("displayName"), "short": t.get("abbreviation") or t.get("shortDisplayName"),
                        "logo": extract_espn_logo(t),
                        "record": rec, "off": rt.get("off", lg_avg), "allowed": rt.get("allowed", lg_avg),
                        "home_win_pct": rt.get("home_win_pct"),
                        "road_win_pct": rt.get("road_win_pct"),
                        "l10_win_pct": rt.get("l10_win_pct"),
                        "is_b2b": prev_day in played_dates.get(tid, set()),
                    }

                hs, as_ = side(h), side(a)
                h_id = str((h.get("team") or {}).get("id") or "")
                a_id = str((a.get("team") or {}).get("id") or "")
                mkt_odds = _extract_nba_odds(comp_obj)
                live = None
                if state in ("in", "post"):
                    live = self._live_state(ev, int(float(h.get("score") or 0)), int(float(a.get("score") or 0)))
                analysis = self.engine.analyze_game(
                    hs, as_, lg_avg,
                    live=live if state == "in" else None,
                    market_odds=mkt_odds,
                    calibration_factors=calib,
                    calibration_temperatures=calib_temps,
                    home_recent_games=team_recent_map.get(h_id, []),
                    away_recent_games=team_recent_map.get(a_id, []),
                    platt_calibrator=platt_cal,
                    killed_categories=killed_cats,
                )
                if self.ledger is not None and state == "pre":
                    nba_odds_map: Dict[str, float] = {}
                    if mkt_odds and mkt_odds.get("home_win") is not None:
                        p_hw = float(mkt_odds["home_win"])
                        if 0.01 < p_hw < 0.99:
                            for pk in analysis["picks"]:
                                spec = pk.get("spec") or {}
                                if spec.get("kind") == "ml":
                                    side_p = p_hw if spec.get("side") == "home" else (1.0 - p_hw)
                                    if 0.01 < side_p < 0.99:
                                        nba_odds_map[str(pk["id"])] = round(1.0 / side_p, 4)
                    mid = int(eid)
                    if self.ledger.has_match("nba", mid):
                        if nba_odds_map and hasattr(self.ledger, "update_closing_odds"):
                            self.ledger.update_closing_odds("nba", mid, nba_odds_map)
                    else:
                        def _build_nba_features(pk_obj: Dict[str, Any]) -> Dict[str, Any]:
                            proj = analysis.get("projected_score") or {}
                            return {
                                "elo_diff": round(float(analysis.get("expected_margin") or 0.0), 2),
                                "xg_total": round(float(proj.get("total") or 224.0), 2),
                                "mc_entropy": 0.72,
                                "corners_total": 0.0,
                                "ref_rigor": 1.0,
                                "absences_shift_pp": 0.0,
                                "recent_hits_rate": round(float((hs.get("l10_win_pct") or 0.5)), 3),
                                "h2h_rate": round(float((as_.get("l10_win_pct") or 0.5)), 3),
                                "zscore_max": 0.0,
                                "market_edge": round(float(pk_obj.get("ev_pct") or 0.0), 2),
                            }

                        official_picks = [
                            {
                                **pk,
                                "raw_probability": pk.get("raw_probability", pk.get("probability")),
                                "confidence": pk.get("confidence_label") or "Media-Alta",
                                "published": True,
                                "opening_market_odds": nba_odds_map.get(str(pk["id"])),
                                "features_json": _build_nba_features(pk),
                            }
                            for pk in analysis["picks"]
                            if pk.get("is_official")
                        ][:1]
                        shadow_picks = [
                            {
                                **pk,
                                "raw_probability": pk.get("raw_probability", pk.get("probability")),
                                "confidence": pk.get("confidence_label") or "Sombra",
                                "published": False,
                                "opening_market_odds": nba_odds_map.get(str(pk["id"])),
                                "features_json": _build_nba_features(pk),
                            }
                            for pk in analysis["picks"]
                            if not pk.get("is_official")
                        ][:2]
                        picks_to_record = official_picks + shadow_picks
                        if picks_to_record:
                            self.ledger.record_match_picks(
                                "nba", "NBA", mid, hs["name"], as_["name"], ev["date"], picks_to_record,
                            )
                games.append({
                    "id": int(eid), "date": ev["date"], "local_date": g_local.isoformat(),
                    "local_time": utc_iso_to_user_time(ev["date"], tz_key) or None,
                    "time_valid": True,
                    "state": state,
                    "venue": (ev["competitions"][0].get("venue") or {}).get("fullName"),
                    "home": {k: hs[k] for k in ("name", "short", "record")},
                    "away": {k: as_[k] for k in ("name", "short", "record")},
                    "home_logo": hs.get("logo"),
                    "away_logo": as_.get("logo"),
                    "league_logo": get_league_logo_url("NBA"),
                    "ratings": {"home_off": round(hs["off"], 1), "home_def": round(hs["allowed"], 1),
                                "away_off": round(as_["off"], 1), "away_def": round(as_["allowed"], 1)},
                    "live": live, "analysis": analysis,
                })

        games.sort(key=lambda g: (
            g["local_date"],
            0 if g["state"] == "in" else 1 if g["state"] == "pre" else 2,
            g["date"],
        ))
        out = {
            "timezone": tz_key,
            "from_date": min_d.isoformat(),
            "to_date": max_d.isoformat() if max_d else None,
            "total_games": len(games),
            "live_games_count": sum(1 for g in games if g["state"] == "in"),
            "league_avg_points": round(lg_avg, 1), "source": "ESPN Open NBA API", "games": games,
        }
        self._cache[key] = (time.time(), out)
        return out
