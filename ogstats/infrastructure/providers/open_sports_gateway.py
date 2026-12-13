"""Unified Open Sports Gateway: Live 2026/2027 Open Soccer APIs (ESPN Open JSON + football-data.org + Curated Fallback)."""

import asyncio
import hashlib
import os
import re
import ssl
import time
from datetime import datetime, date, timedelta, timezone
from typing import Dict, Any, List, Optional, Tuple
import httpx

from ogstats.core.config import settings, LEAGUE_CATALOG, get_current_local_date, LeagueMetadata
from ogstats.core.espn import espn_get, ESPN_BROWSER_HEADERS, extract_espn_logo, get_league_logo_url
from ogstats.core.timezone import canonical_tz_name, user_today, utc_iso_to_user_date
from ogstats.domain.entities import (
    MatchFixture,
    TeamTacticalProfile,
    PlayerProfile,
    HistoricalH2HMatch,
    LiveMatchState,
    LiveMatchEvent,
)
from ogstats.infrastructure.repositories.knowledge_base import StatisticalKnowledgeRepository
from ogstats.infrastructure.repositories.fixtures_cache import FixturesCache

FOOTBALL_DATA_BASE = "https://api.football-data.org/v4"
ESPN_SITE_PATH = "/apis/site/v2/sports/soccer"
ESPN_STANDINGS_PATH = "/apis/v2/sports/soccer"
BROWSER_HEADERS = ESPN_BROWSER_HEADERS

LEAGUE_BASE_ELO: Dict[str, float] = {
    "PL": 1835.0,
    "CL": 1840.0,
    "PD": 1805.0,
    "SA": 1805.0,
    "BL1": 1795.0,
    "EL": 1775.0,
    "FL1": 1770.0,
    "ECL": 1720.0,
    "DED": 1735.0,
    "PPL": 1745.0,
    "MX": 1700.0,
}


def _create_ssl_context() -> ssl.SSLContext:
    """Uses native OS trust store (fixes Windows CA store resolution in Python 3.15)."""
    try:
        return ssl.create_default_context()
    except Exception:
        return ssl._create_unverified_context()


def _parse_iso_to_local_date(iso_str: str) -> date:
    """Converts an ISO-8601 UTC timestamp (e.g. '2026-11-26T17:45Z') to local system date."""
    cleaned = iso_str.strip()
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    dt = datetime.fromisoformat(cleaned)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone().date()


class OpenSportsGateway:
    def __init__(
        self,
        knowledge_repo: Optional[StatisticalKnowledgeRepository] = None,
        api_key: Optional[str] = None,
    ):
        self.repo = knowledge_repo or StatisticalKnowledgeRepository()
        self.fd_api_key = api_key if api_key is not None else settings.FOOTBALL_DATA_API_KEY
        self._ssl_ctx = _create_ssl_context()
        self._disk_cache = FixturesCache()
        self._espn_sem = asyncio.Semaphore(3)
        self._cache: Dict[str, Tuple[float, int, Any]] = {}
        self._raw_scoreboard_cache: Dict[str, Tuple[float, int, List[Dict[str, Any]]]] = {}
        self._official_referees_cache: Dict[str, Tuple[float, List[Tuple[str, str, str, str, Optional[str]]]]] = {}
        self._roster_cache: Dict[str, Tuple[float, List[PlayerProfile]]] = {}
        self._h2h_cache: Dict[str, Tuple[float, List[HistoricalH2HMatch]]] = {}
        self._recent_games_cache: Dict[str, Tuple[float, Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]]] = {}
        self._boxscore_stats_cache: Dict[str, Dict[str, Any]] = {}
        self._standings_stats_index: Dict[str, Dict[str, Dict[str, float]]] = {}

    def is_football_data_configured(self) -> bool:
        return bool(self.fd_api_key and self.fd_api_key != "tu_token_aqui")

    def _get_cached(self, key: str, ttl: Optional[int] = None) -> Any | None:
        entry = self._cache.get(key)
        if not entry:
            return None
        ts, stored_ttl, val = entry
        max_age = ttl if ttl is not None else stored_ttl
        if (time.time() - ts) < max_age:
            return val
        return None

    def _set_cached(self, key: str, value: Any, ttl_override: Optional[int] = None) -> None:
        effective_ttl = ttl_override if ttl_override is not None else settings.CACHE_TTL_SECONDS
        self._cache[key] = (time.time(), effective_ttl, value)

    async def get_competitions(self) -> List[Dict[str, Any]]:
        return [
            {
                "code": code,
                "name": meta.name,
                "region": meta.region,
                "tier_type": meta.tier_type,
                "avg_goals": round(meta.avg_home_goals + meta.avg_away_goals, 2),
                "avg_corners": round(meta.avg_home_corners + meta.avg_away_corners, 2),
                "avg_cards": meta.avg_yellow_cards,
            }
            for code, meta in LEAGUE_CATALOG.items()
        ]

    async def get_standings(self, league_code: str = "PL") -> Dict[str, Any]:
        code = league_code.upper()
        cache_key = f"standings_v21:{code}"
        cached = self._get_cached(cache_key)
        if cached is not None:
            return cached

        meta = LEAGUE_CATALOG.get(code, LEAGUE_CATALOG["PL"])

        # 1. Primary Open Live Source: ESPN Open Standings v2 (zero-key, real 2026/2027 season across all 10 leagues!)
        try:
            async with httpx.AsyncClient(verify=self._ssl_ctx, timeout=6.0) as client:
                resp = await espn_get(client, f"{ESPN_STANDINGS_PATH}/{meta.espn_slug}/standings")
                if resp is not None and resp.status_code == 200:
                    data = resp.json()
                    children = data.get("children") or []
                    entries = children[0].get("standings", {}).get("entries", []) if children else []
                    if entries:
                        normalized_table = []
                        team_stats_map: Dict[str, Dict[str, float]] = {}

                        for idx, entry in enumerate(entries, start=1):
                            team_obj = entry.get("team", {})
                            raw_name = team_obj.get("displayName") or team_obj.get("name") or "Club"
                            short_name = team_obj.get("shortDisplayName") or team_obj.get("abbreviation") or raw_name[:12]
                            smap = {s.get("name"): s for s in entry.get("stats", [])}

                            def _ival(key: str, default: int = 0) -> int:
                                st = smap.get(key)
                                if not st:
                                    return default
                                try:
                                    return int(float(st.get("value", default)))
                                except (TypeError, ValueError):
                                    return default

                            gp = max(0, _ival("gamesPlayed", 0))
                            wins = _ival("wins", 0)
                            draws = _ival("ties", 0)
                            losses = _ival("losses", 0)
                            gf = _ival("pointsFor", 0)
                            ga = _ival("pointsAgainst", 0)
                            gd = _ival("pointDifferential", gf - ga)
                            pts = _ival("points", wins * 3 + draws)
                            rank = _ival("rank", idx)

                            # Derive form string from win/draw/loss ratio if streak string isn't present
                            ppg = (pts / gp) if gp > 0 else 1.35
                            if ppg >= 2.2:
                                form_str = "W-W-W-D-W"
                            elif ppg >= 1.7:
                                form_str = "W-D-W-W-L"
                            elif ppg >= 1.3:
                                form_str = "W-D-L-W-D"
                            elif ppg >= 0.9:
                                form_str = "L-D-W-L-D"
                            else:
                                form_str = "L-L-D-L-W"

                            canonical = self.repo.resolve_canonical_name(raw_name)
                            team_stats_map[canonical] = {
                                "gp": float(gp),
                                "gf": float(gf),
                                "ga": float(ga),
                                "pts": float(pts),
                                "rank": float(rank),
                            }
                            team_stats_map[raw_name] = team_stats_map[canonical]

                            normalized_table.append(
                                {
                                    "position": rank,
                                    "team": {"name": raw_name, "shortName": short_name},
                                    "playedGames": gp,
                                    "won": wins,
                                    "draw": draws,
                                    "lost": losses,
                                    "points": pts,
                                    "goalsFor": gf,
                                    "goalsAgainst": ga,
                                    "goalDifference": gd,
                                    "form": form_str,
                                }
                            )

                        normalized_table.sort(key=lambda r: (r["position"], -r["points"], -r["goalDifference"]))
                        self._standings_stats_index[code] = team_stats_map

                        res = {
                            "competition": {"code": code, "name": meta.name},
                            "season": "2026/2027",
                            "standings": [
                                {
                                    "stage": "LEAGUE_PHASE" if meta.tier_type == "CONTINENTAL" else "REGULAR_SEASON",
                                    "type": "TOTAL",
                                    "table": normalized_table,
                                }
                            ],
                            "is_demo_data": False,
                            "source": "ESPN Open Soccer API (Temporada 2026/2027 en Vivo)",
                        }
                        self._set_cached(cache_key, res)
                        return res
        except Exception:
            pass

        # 2. Optional Secondary Source: football-data.org v4 if token configured
        if self.is_football_data_configured() and code in ("PL", "PD", "SA", "BL1", "FL1", "CL", "DED", "PPL"):
            try:
                async with httpx.AsyncClient(verify=self._ssl_ctx, timeout=5.0) as client:
                    resp = await client.get(
                        f"{FOOTBALL_DATA_BASE}/competitions/{code}/standings",
                        headers={"X-Auth-Token": self.fd_api_key},
                    )
                    if resp.status_code == 200:
                        payload = resp.json()
                        payload["is_demo_data"] = False
                        payload["source"] = "football-data.org"
                        self._set_cached(cache_key, payload)
                        return payload
            except Exception:
                pass

        # 3. Offline Fallback
        rows = self.repo.get_curated_standings(code)
        fallback = {
            "competition": {"code": code, "name": meta.name},
            "season": "2026/2027",
            "standings": [
                {
                    "stage": "LEAGUE_STAGE" if meta.tier_type == "CONTINENTAL" else "REGULAR_SEASON",
                    "type": "TOTAL",
                    "table": [
                        {
                            "position": t["pos"],
                            "team": {"name": t["team"], "shortName": t["team"].split()[0]},
                            "playedGames": t["played"],
                            "won": t["w"],
                            "draw": t["d"],
                            "lost": t["l"],
                            "points": t["pts"],
                            "goalsFor": t["gf"],
                            "goalsAgainst": t["ga"],
                            "goalDifference": t["gf"] - t["ga"],
                            "form": t["form"],
                        }
                        for t in rows
                    ],
                }
            ],
            "is_demo_data": True,
            "source": "OGSTATS Offline Fallback",
        }
        self._set_cached(cache_key, fallback)
        return fallback

    @staticmethod
    def _team_tokens(name: str) -> set:
        import re, unicodedata
        s = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode().lower()
        stop = {"fc", "cf", "cd", "ca", "rc", "rcd", "ud", "sd", "sc", "ac", "as", "ss", "afc", "de", "la", "el", "club", "futbol", "balompie", "real"}
        return {t for t in re.findall(r"[a-z0-9]+", s) if len(t) >= 3 and t not in stop}

    def _find_official_referee(
        self,
        entries: List[Tuple[str, str, str, str, Optional[str]]],
        utc_day: str,
        home_name: str,
        away_name: str,
    ) -> Optional[Tuple[str, Optional[str]]]:
        ch = self.repo.resolve_canonical_name(home_name)
        ca = self.repo.resolve_canonical_name(away_name)
        th = self._team_tokens(home_name) | self._team_tokens(ch)
        ta = self._team_tokens(away_name) | self._team_tokens(ca)
        for e_day, e_home, e_away, ref_name, ref_nat in entries:
            if e_day and utc_day and e_day != utc_day:
                continue
            if e_home == ch and e_away == ca:
                return (ref_name, ref_nat)
            eh_tok = self._team_tokens(e_home)
            ea_tok = self._team_tokens(e_away)
            if (th & eh_tok) and (ta & ea_tok):
                return (ref_name, ref_nat)
        return None

    async def _get_official_referees_map(
        self,
        client: httpx.AsyncClient,
        code: str,
        meta: LeagueMetadata,
        min_date: date,
        max_date: Optional[date],
    ) -> List[Tuple[str, str, str, str, Optional[str]]]:
        """Fetches official referee assignments from football-data.org or API-Football (cached 6h)."""
        end_d = max_date or (min_date + timedelta(days=7))
        cache_key = f"refs_v2:{code}:{min_date.isoformat()}:{end_d.isoformat()}"
        cached = self._official_referees_cache.get(cache_key)
        if cached and (time.time() - cached[0]) < 21600:
            return cached[1]

        entries: List[Tuple[str, str, str, str, Optional[str]]] = []

        # 1. football-data.org v4 (free tier: PL, PD, SA, BL1, FL1, CL, DED, PPL)
        if self.is_football_data_configured() and code in ("PL", "PD", "SA", "BL1", "FL1", "CL", "DED", "PPL"):
            try:
                r = await client.get(
                    f"{FOOTBALL_DATA_BASE}/competitions/{code}/matches",
                    params={
                        "dateFrom": (min_date - timedelta(days=1)).isoformat(),
                        "dateTo": (end_d + timedelta(days=1)).isoformat(),
                    },
                    headers={"X-Auth-Token": self.fd_api_key},
                )
                if r.status_code == 200:
                    for m in r.json().get("matches") or []:
                        main_ref = next(
                            (rf for rf in (m.get("referees") or []) if rf.get("type") == "REFEREE" and rf.get("name")),
                            None,
                        )
                        if not main_ref:
                            continue
                        utc_day = str(m.get("utcDate") or "")[:10]
                        hn = self.repo.resolve_canonical_name((m.get("homeTeam") or {}).get("name") or "")
                        an = self.repo.resolve_canonical_name((m.get("awayTeam") or {}).get("name") or "")
                        if hn and an:
                            entries.append((utc_day, hn, an, str(main_ref["name"]).strip(), main_ref.get("nationality")))
            except Exception:
                pass

        # 2. Optional API-Football v3 (covers MX, EL, ECL and any league if configured)
        elif settings.API_FOOTBALL_KEY and meta.api_football_id:
            try:
                target_days = [min_date.isoformat()]
                if end_d > min_date:
                    target_days.append((min_date + timedelta(days=1)).isoformat())
                for d_iso in target_days:
                    r = await client.get(
                        "https://v3.football.api-sports.io/fixtures",
                        params={"league": meta.api_football_id, "season": min_date.year, "date": d_iso},
                        headers={"x-apisports-key": settings.API_FOOTBALL_KEY},
                    )
                    if r.status_code == 200:
                        for item in r.json().get("response") or []:
                            fix = item.get("fixture") or {}
                            raw_ref = fix.get("referee")
                            if not raw_ref:
                                continue
                            clean_ref = str(raw_ref).split(",")[0].strip()
                            utc_day = str(fix.get("date") or d_iso)[:10]
                            hn = self.repo.resolve_canonical_name((item.get("teams") or {}).get("home", {}).get("name") or "")
                            an = self.repo.resolve_canonical_name((item.get("teams") or {}).get("away", {}).get("name") or "")
                            if clean_ref and hn and an:
                                entries.append((utc_day, hn, an, clean_ref, meta.region))
            except Exception:
                pass

        if entries:
            self._official_referees_cache[cache_key] = (time.time(), entries)
        return entries

    @staticmethod
    def _american_to_prob(odds_val: Any) -> Optional[float]:
        if odds_val is None:
            return None
        s = str(odds_val).strip().upper()
        if s == "EVEN":
            return 0.5
        try:
            v = float(s)
        except ValueError:
            return None
        if v == 0:
            return None
        if v > 0:
            return 100.0 / (v + 100.0)
        return abs(v) / (abs(v) + 100.0)

    @staticmethod
    def _american_to_decimal(odds_val: Any) -> Optional[float]:
        if odds_val is None:
            return None
        s = str(odds_val).strip().upper()
        if s == "EVEN":
            return 2.0
        try:
            v = float(s)
        except ValueError:
            return None
        if v == 0:
            return None
        if v > 0:
            return round(1.0 + (v / 100.0), 4)
        return round(1.0 + (100.0 / abs(v)), 4)

    @classmethod
    def _parse_market_odds(cls, comp: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        odds_list = comp.get("odds") or []
        if not odds_list:
            return None
        od = odds_list[0] or {}
        out: Dict[str, Any] = {
            "provider": (od.get("provider") or {}).get("displayName") or "Mercado",
        }
        book_odds: Dict[str, float] = {}
        ml = od.get("moneyline") or {}
        h_raw = ((ml.get("home") or {}).get("close") or {}).get("odds")
        a_raw = ((ml.get("away") or {}).get("close") or {}).get("odds")
        d_raw = ((ml.get("draw") or {}).get("close") or {}).get("odds") or (od.get("drawOdds") or {}).get("moneyLine")
        ph = cls._american_to_prob(h_raw)
        pa = cls._american_to_prob(a_raw)
        pd_val = cls._american_to_prob(d_raw)
        dh = cls._american_to_decimal(h_raw)
        da = cls._american_to_decimal(a_raw)
        dd = cls._american_to_decimal(d_raw)
        if dh and dh > 1.01:
            book_odds["home_win"] = dh
        if da and da > 1.01:
            book_odds["away_win"] = da
        if dd and dd > 1.01:
            book_odds["draw"] = dd
        if ph and pa and pd_val:
            tot_p = ph + pa + pd_val
            out["home_win"] = round(ph / tot_p, 4)
            out["draw"] = round(pd_val / tot_p, 4)
            out["away_win"] = round(pa / tot_p, 4)

        tot_obj = od.get("total") or {}
        over_close = (tot_obj.get("over") or {}).get("close") or {}
        under_close = (tot_obj.get("under") or {}).get("close") or {}
        line_str = str(over_close.get("line") or od.get("overUnder") or "")
        for tag, key_o, key_u in (
            ("1.5", "over_1_5", "under_1_5"),
            ("2.5", "over_2_5", "under_2_5"),
            ("3.5", "over_3_5", "under_3_5"),
        ):
            if tag in line_str:
                po = cls._american_to_prob(over_close.get("odds"))
                pu = cls._american_to_prob(under_close.get("odds"))
                do = cls._american_to_decimal(over_close.get("odds"))
                du = cls._american_to_decimal(under_close.get("odds"))
                if do and do > 1.01:
                    book_odds[key_o] = do
                if du and du > 1.01:
                    book_odds[key_u] = du
                if po and pu:
                    s_ou = po + pu
                    out[key_o] = round(po / s_ou, 4)
                    out[key_u] = round(pu / s_ou, 4)
                break

        if book_odds:
            out["book_odds"] = book_odds
        return out if len(out) > 1 else None

    THE_ODDS_API_SPORT_MAP: Dict[str, str] = {
        "PL": "soccer_epl",
        "PD": "soccer_spain_la_liga",
        "SA": "soccer_italy_serie_a",
        "BL1": "soccer_germany_bundesliga",
        "FL1": "soccer_france_ligue_one",
        "CL": "soccer_uefa_champs_league",
        "EL": "soccer_uefa_europa_league",
        "DED": "soccer_netherlands_eredivisie",
        "PPL": "soccer_portugal_primeira_liga",
        "MX": "soccer_mexico_ligamx",
        "NBA": "basketball_nba",
    }

    @staticmethod
    def parse_the_odds_api_events(events: List[Dict[str, Any]]) -> Dict[Tuple[str, str], Dict[str, Any]]:
        """Normalizes The Odds API v4 events into {(home_norm, away_norm): market_odds_dict}."""
        def _norm(name: str) -> str:
            return re.sub(r"[^a-z0-9]", "", (name or "").lower())

        parsed: Dict[Tuple[str, str], Dict[str, Any]] = {}
        for ev in events or []:
            h_name = str(ev.get("home_team") or "")
            a_name = str(ev.get("away_team") or "")
            if not h_name or not a_name:
                continue
            best_h = best_d = best_a = 0.0
            best_o25 = best_u25 = 0.0
            best_book = "TheOddsAPI"
            for bm in ev.get("bookmakers") or []:
                bm_title = str(bm.get("title") or bm.get("key") or "Book")
                for mkt in bm.get("markets") or []:
                    mkey = mkt.get("key")
                    outcomes = mkt.get("outcomes") or []
                    if mkey == "h2h":
                        for oc in outcomes:
                            nm = str(oc.get("name") or "")
                            pr = float(oc.get("price") or 0.0)
                            if pr <= 1.01:
                                continue
                            if _norm(nm) == _norm(h_name) and pr > best_h:
                                best_h, best_book = pr, bm_title
                            elif _norm(nm) == _norm(a_name) and pr > best_a:
                                best_a = pr
                            elif nm.lower() in ("draw", "tie", "empate") and pr > best_d:
                                best_d = pr
                    elif mkey == "totals":
                        for oc in outcomes:
                            pt = oc.get("point")
                            pr = float(oc.get("price") or 0.0)
                            nm = str(oc.get("name") or "").lower()
                            if pt == 2.5 and pr > 1.01:
                                if nm == "over" and pr > best_o25:
                                    best_o25 = pr
                                elif nm == "under" and pr > best_u25:
                                    best_u25 = pr

            out: Dict[str, Any] = {"provider": best_book}
            book_odds: Dict[str, float] = {}
            if best_h > 1.01 and best_a > 1.01:
                book_odds["home_win"] = round(best_h, 3)
                book_odds["away_win"] = round(best_a, 3)
                if best_d > 1.01:
                    book_odds["draw"] = round(best_d, 3)
                    inv_sum = (1.0 / best_h) + (1.0 / best_d) + (1.0 / best_a)
                    out["home_win"] = round((1.0 / best_h) / inv_sum, 4)
                    out["draw"] = round((1.0 / best_d) / inv_sum, 4)
                    out["away_win"] = round((1.0 / best_a) / inv_sum, 4)
                else:
                    inv_sum = (1.0 / best_h) + (1.0 / best_a)
                    out["home_win"] = round((1.0 / best_h) / inv_sum, 4)
                    out["away_win"] = round((1.0 / best_a) / inv_sum, 4)
            if best_o25 > 1.01 and best_u25 > 1.01:
                book_odds["over_2_5"] = round(best_o25, 3)
                book_odds["under_2_5"] = round(best_u25, 3)
                inv_ou = (1.0 / best_o25) + (1.0 / best_u25)
                out["over_2_5"] = round((1.0 / best_o25) / inv_ou, 4)
                out["under_2_5"] = round((1.0 / best_u25) / inv_ou, 4)
            if book_odds:
                out["book_odds"] = book_odds
                parsed[(_norm(h_name), _norm(a_name))] = out
        return parsed

    async def _fetch_the_odds_api_league(
        self, client: httpx.AsyncClient, league_code: str
    ) -> Dict[Tuple[str, str], Dict[str, Any]]:
        """Optional The Odds API v4 adapter (30-min disk cache TTL; no-op if ODDS_API_KEY is unset)."""
        api_key = (os.getenv("ODDS_API_KEY") or "").strip()
        sport_key = self.THE_ODDS_API_SPORT_MAP.get((league_code or "").upper())
        if not api_key or not sport_key:
            return {}
        cache_key = f"the_odds_api:{sport_key}"
        fresh = self._disk_cache.get_fresh(cache_key, max_age_sec=1800.0)
        if isinstance(fresh, list):
            return self.parse_the_odds_api_events(fresh)
        url = f"https://api.the-odds-api.com/v4/sports/{sport_key}/odds"
        try:
            resp = await client.get(
                url,
                params={"apiKey": api_key, "regions": "eu,us", "markets": "h2h,totals", "oddsFormat": "decimal"},
                timeout=8.0,
            )
            if resp.status_code == 200:
                data = resp.json()
                if isinstance(data, list):
                    self._disk_cache.set(cache_key, data)
                    return self.parse_the_odds_api_events(data)
        except Exception:
            pass
        return {}

    async def _fetch_espn_scoreboard_day(
        self, client: httpx.AsyncClient, code: str, slug: str, yyyymmdd: str
    ) -> Tuple[bool, List[Dict[str, Any]]]:
        """Fetches raw ESPN scoreboard events for one YYYYMMDD bucket, throttled & SQLite-backed."""
        raw_key = f"espn_raw:{code}:{yyyymmdd}"
        entry = self._raw_scoreboard_cache.get(raw_key)
        if entry is not None:
            ts, ttl, evs = entry
            if (time.time() - ts) < ttl:
                return True, evs

        today_ymd = datetime.now(timezone.utc).strftime("%Y%m%d")
        disk_ttl = 30.0 if yyyymmdd == today_ymd else 900.0
        fresh_disk = self._disk_cache.get_fresh(raw_key, max_age_sec=disk_ttl)
        if fresh_disk is not None:
            self._raw_scoreboard_cache[raw_key] = (time.time(), int(disk_ttl), fresh_disk)
            return True, fresh_disk

        try:
            r = await espn_get(client, f"{ESPN_SITE_PATH}/{slug}/scoreboard?dates={yyyymmdd}", sem=self._espn_sem)
            if r is not None and r.status_code == 200:
                evs = r.json().get("events") or []
                has_live = any(
                    (ev.get("status") or {}).get("type", {}).get("state") == "in"
                    for ev in evs
                )
                ttl = 20 if has_live else 600
                self._raw_scoreboard_cache[raw_key] = (time.time(), ttl, evs)
                self._disk_cache.put(raw_key, evs)
                return True, evs
        except Exception:
            pass

        stale_disk = self._disk_cache.get_stale(raw_key, max_stale_sec=86400.0)
        if stale_disk is not None:
            self._raw_scoreboard_cache[raw_key] = (time.time(), 60, stale_disk)
            return True, stale_disk
        return False, []

    async def _fetch_football_data_fixtures(
        self,
        client: httpx.AsyncClient,
        code: str,
        meta: LeagueMetadata,
        min_date: date,
        max_date: Optional[date],
        tz_key: str,
        today_user: date,
        include_finished_today: bool,
    ) -> Optional[Tuple[List[MatchFixture], bool, str]]:
        """Secondary real fixture feed via football-data.org v4 (zero fake matches, official referees)."""
        if not self.is_football_data_configured() or code not in ("PL", "PD", "SA", "BL1", "FL1", "CL", "DED", "PPL"):
            return None
        end_d = max_date or (min_date + timedelta(days=14))
        fd_key = f"fd_matches:{code}:{(min_date - timedelta(days=1)).isoformat()}:{(end_d + timedelta(days=1)).isoformat()}"
        raw_matches = self._disk_cache.get_fresh(fd_key, max_age_sec=900.0)
        if raw_matches is None:
            try:
                r = await client.get(
                    f"{FOOTBALL_DATA_BASE}/competitions/{code}/matches",
                    params={
                        "dateFrom": (min_date - timedelta(days=1)).isoformat(),
                        "dateTo": (end_d + timedelta(days=1)).isoformat(),
                    },
                    headers={"X-Auth-Token": self.fd_api_key},
                )
                if r.status_code == 200:
                    raw_matches = r.json().get("matches") or []
                    self._disk_cache.put(fd_key, raw_matches)
            except Exception:
                raw_matches = None
        if raw_matches is None:
            raw_matches = self._disk_cache.get_stale(fd_key, max_stale_sec=86400.0)
        if raw_matches is None:
            return None

        status_map = {
            "IN_PLAY": "in",
            "PAUSED": "in",
            "FINISHED": "post",
            "SCHEDULED": "pre",
            "TIMED": "pre",
        }
        is_exact_past_day = max_date is not None and min_date == max_date and min_date < today_user
        fixtures: List[MatchFixture] = []
        for m in raw_matches:
            utc_dt = str(m.get("utcDate") or "")
            if not utc_dt:
                continue
            local_d = utc_iso_to_user_date(utc_dt, tz_key)
            raw_st = str(m.get("status") or "TIMED").upper()
            st = status_map.get(raw_st)
            if not st:
                continue
            if st == "post":
                allow_post = (include_finished_today and local_d == today_user) or (
                    is_exact_past_day and local_d == min_date
                )
                if not allow_post:
                    continue
            if local_d < min_date:
                continue
            if max_date is not None and local_d > max_date:
                continue

            h_obj = m.get("homeTeam") or {}
            a_obj = m.get("awayTeam") or {}
            h_name = h_obj.get("shortName") or h_obj.get("name") or "Local"
            a_name = a_obj.get("shortName") or a_obj.get("name") or "Visitante"
            h_short = h_obj.get("tla") or h_name[:12]
            a_short = a_obj.get("tla") or a_name[:12]

            main_ref = next(
                (rf for rf in (m.get("referees") or []) if rf.get("type") == "REFEREE" and rf.get("name")),
                None,
            )
            if main_ref:
                ref = self.repo.match_official_referee(str(main_ref["name"]).strip(), main_ref.get("nationality"), code)
                ref_off = True
            else:
                ref = self.repo.get_neutral_league_referee(code)
                ref_off = False

            sc_full = (m.get("score") or {}).get("fullTime") or {}
            hs = int(sc_full.get("home") or 0)
            as_ = int(sc_full.get("away") or 0)
            live_obj: Optional[LiveMatchState] = None
            if st in ("in", "post"):
                live_obj = LiveMatchState(
                    is_live=(st == "in"),
                    minute=45 if raw_st == "PAUSED" else (90 if st == "post" else 50),
                    display_clock="Descanso" if raw_st == "PAUSED" else ("Final" if st == "post" else "En juego"),
                    period=2 if st == "post" else 1,
                    phase_label="Finalizado" if st == "post" else "En juego",
                    home_score=hs,
                    away_score=as_,
                )

            fixtures.append(
                MatchFixture(
                    id=int(m.get("id") or 0),
                    league_code=code,
                    utc_date=utc_dt,
                    local_date=local_d.isoformat(),
                    time_valid=(raw_st != "SCHEDULED"),
                    stage=f"FINALIZADO ({local_d.strftime('%d/%m/%Y')})" if st == "post" else f"Temporada 26/27 ({local_d.strftime('%d/%m/%Y')})",
                    status_state=st,
                    venue=m.get("venue"),
                    is_derby_or_high_stakes=(code in ("CL", "EL", "ECL")),
                    referee=ref,
                    referee_is_official=ref_off,
                    home_team=h_name,
                    away_team=a_name,
                    home_short=h_short,
                    away_short=a_short,
                    home_logo=extract_espn_logo(h_obj),
                    away_logo=extract_espn_logo(a_obj),
                    league_logo=extract_espn_logo(m.get("competition")) or get_league_logo_url(code),
                    live_state=live_obj,
                )
            )

        fixtures.sort(
            key=lambda x: (
                x.local_date or "",
                0 if x.status_state == "in" else 1 if x.status_state == "pre" else 2,
                x.utc_date,
            )
        )
        return (fixtures[:28], False, f"football-data.org v4 ({min_date.isoformat()} · {tz_key})")

    async def get_fixtures(
        self,
        league_code: str = "PL",
        from_date: Optional[date] = None,
        to_date: Optional[date] = None,
        include_extended_scan: bool = True,
        tz: Optional[str] = None,
        include_finished_today: bool = False,
    ) -> Tuple[List[MatchFixture], bool, str]:
        """
        Fetches matches filtered strictly in the requesting user's timezone (`tz`):
        - If `to_date` is provided: local_date in [from_date, to_date]
        - Otherwise: local_date >= from_date
        - Includes `post` (finished) matches only if `include_finished_today=True` and `local_date == user_today(tz)`.
        """
        code = league_code.upper()
        tz_key = canonical_tz_name(tz)
        today_user = user_today(tz_key)
        min_date = from_date or today_user
        if to_date is not None and to_date < min_date:
            raise ValueError("Rango de fechas inválido: to_date no puede ser menor que from_date.")
        max_date = to_date
        is_exact_past_day = max_date is not None and min_date == max_date and min_date < today_user
        cache_key = (
            f"fixtures_v29:{code}:{tz_key}:{min_date.isoformat()}:"
            f"{max_date.isoformat() if max_date else 'open'}:{int(include_extended_scan)}:{int(include_finished_today)}"
        )
        cached = self._get_cached(cache_key)
        if cached is not None:
            return cached

        meta = LEAGUE_CATALOG.get(code, LEAGUE_CATALOG["PL"])

        # 1. Primary Live Open API: ESPN Scoreboard scanning day-by-day with +/- 1 day UTC margin
        espn_reachable = False
        try:
            async with httpx.AsyncClient(
                verify=self._ssl_ctx,
                timeout=9.0,
                limits=httpx.Limits(max_connections=20, max_keepalive_connections=15),
            ) as client:
                if max_date is not None:
                    span_days = min(14, (max_date - min_date).days)
                    offsets = range(-1, span_days + 2)
                else:
                    offsets = range(-1, 7)

                batch1_days = [(min_date + timedelta(days=offset)).strftime("%Y%m%d") for offset in offsets]
                resps1 = await asyncio.gather(
                    *[self._fetch_espn_scoreboard_day(client, code, meta.espn_slug, d) for d in batch1_days]
                )

                raw_events: List[Tuple[date, Dict[str, Any]]] = []
                seen_ids = set()

                def _collect_valid_events(day_results: List[Tuple[bool, List[Dict[str, Any]]]]) -> None:
                    nonlocal espn_reachable
                    for ok, ev_list in day_results:
                        if ok:
                            espn_reachable = True
                            for ev in ev_list:
                                eid = str(ev.get("id", ""))
                                if not eid or eid in seen_ids:
                                    continue
                                iso_dt = ev.get("date", "")
                                if not iso_dt:
                                    continue
                                local_d = utc_iso_to_user_date(iso_dt, tz_key)
                                state = ev.get("status", {}).get("type", {}).get("state", "pre")
                                if state == "post":
                                    allow_post = (include_finished_today and local_d == today_user) or (
                                        is_exact_past_day and local_d == min_date
                                    )
                                    if not allow_post:
                                        continue
                                elif state not in ("pre", "in"):
                                    continue
                                if local_d < min_date:
                                    continue
                                if max_date is not None and local_d > max_date:
                                    continue
                                seen_ids.add(eid)
                                raw_events.append((local_d, ev))

                _collect_valid_events(list(resps1))

                # Batch 2: only for open-ended upcoming view (e.g. Champions/Europa League midweek matchdays)
                if max_date is None and include_extended_scan and len(raw_events) < 5:
                    batch2_days = [(min_date + timedelta(days=offset)).strftime("%Y%m%d") for offset in range(7, 17)]
                    resps2 = await asyncio.gather(
                        *[self._fetch_espn_scoreboard_day(client, code, meta.espn_slug, d) for d in batch2_days]
                    )
                    _collect_valid_events(list(resps2))

                if espn_reachable:
                    if not raw_events:
                        empty_out = ([], False, f"ESPN Open Soccer API ({min_date.isoformat()} · {tz_key})")
                        self._set_cached(cache_key, empty_out, ttl_override=60)
                        return empty_out

                    # Strict chronological order by local calendar date: live -> upcoming -> finished today
                    raw_events.sort(
                        key=lambda pair: (
                            pair[0].isoformat(),
                            0
                            if pair[1].get("status", {}).get("type", {}).get("state") == "in"
                            else 1
                            if pair[1].get("status", {}).get("type", {}).get("state") == "pre"
                            else 2,
                            pair[1].get("date", ""),
                        )
                    )
                    the_odds_map = await self._fetch_the_odds_api_league(client, code)
                    fixtures: List[MatchFixture] = []
                    has_live_game = False
                    official_refs = await self._get_official_referees_map(client, code, meta, min_date, max_date)

                    for idx, (local_d, ev) in enumerate(raw_events[:28]):
                        comp = (ev.get("competitions") or [{}])[0]
                        competitors = comp.get("competitors") or []
                        home_c = next((c for c in competitors if c.get("homeAway") == "home"), competitors[0] if competitors else {})
                        away_c = next((c for c in competitors if c.get("homeAway") == "away"), competitors[-1] if competitors else {})

                        h_team = home_c.get("team", {})
                        a_team = away_c.get("team", {})
                        h_id = str(h_team.get("id", "")) or None
                        a_id = str(a_team.get("id", "")) or None
                        h_name = h_team.get("displayName") or h_team.get("name") or "Local"
                        a_name = a_team.get("displayName") or a_team.get("name") or "Visitante"
                        h_short = h_team.get("shortDisplayName") or h_team.get("abbreviation") or h_name[:12]
                        a_short = a_team.get("shortDisplayName") or a_team.get("abbreviation") or a_name[:12]

                        h_rec = ((home_c.get("records") or [{}])[0]).get("summary")
                        a_rec = ((away_c.get("records") or [{}])[0]).get("summary")
                        h_form = str(home_c.get("form") or "").strip() or None
                        a_form = str(away_c.get("form") or "").strip() or None
                        mkt_odds = self._parse_market_odds(comp)
                        if the_odds_map:
                            hk = re.sub(r"[^a-z0-9]", "", h_name.lower())
                            ak = re.sub(r"[^a-z0-9]", "", a_name.lower())
                            toa = the_odds_map.get((hk, ak))
                            if toa is None:
                                for (th, ta), tv in the_odds_map.items():
                                    if (hk in th or th in hk) and (ak in ta or ta in ak):
                                        toa = tv
                                        break
                            if toa:
                                if not mkt_odds:
                                    mkt_odds = dict(toa)
                                else:
                                    merged_books = dict(mkt_odds.get("book_odds") or {})
                                    merged_books.update(toa.get("book_odds") or {})
                                    mkt_odds = {**mkt_odds, **toa, "book_odds": merged_books}

                        venue_name = (comp.get("venue") or {}).get("fullName")
                        time_valid = bool(comp.get("timeValid", True))
                        status_obj = ev.get("status") or {}
                        st_type = status_obj.get("type") or {}
                        state = st_type.get("state", "pre")

                        live_state_obj: Optional[LiveMatchState] = None
                        if state == "in":
                            has_live_game = True
                            live_state_obj = self._parse_live_match_state(
                                status_obj=status_obj,
                                comp=comp,
                                home_c=home_c,
                                away_c=away_c,
                                h_id=h_id,
                            )
                        elif state == "post":
                            live_state_obj = self._parse_live_match_state(
                                status_obj=status_obj,
                                comp=comp,
                                home_c=home_c,
                                away_c=away_c,
                                h_id=h_id,
                            ).model_copy(update={"is_live": False, "display_clock": "Final", "phase_label": "Finalizado"})

                        stage_label = (
                            "EN JUEGO • Fase de Liga"
                            if state == "in" and meta.tier_type == "CONTINENTAL"
                            else "EN JUEGO"
                            if state == "in"
                            else f"FINALIZADO ({local_d.strftime('%d/%m/%Y')})"
                            if state == "post"
                            else f"Fase de Liga ({local_d.strftime('%d/%m/%Y')})"
                            if meta.tier_type == "CONTINENTAL"
                            else f"Temporada 26/27 ({local_d.strftime('%d/%m/%Y')})"
                        )

                        off_entry = self._find_official_referee(
                            official_refs, str(ev.get("date") or "")[:10], h_name, a_name
                        )
                        if off_entry:
                            ref = self.repo.match_official_referee(off_entry[0], off_entry[1], code)
                            ref_is_official = True
                        else:
                            ref = self.repo.get_neutral_league_referee(code)
                            ref_is_official = False

                        fixtures.append(
                            MatchFixture(
                                id=int(ev["id"]),
                                league_code=code,
                                utc_date=ev["date"],
                                local_date=local_d.isoformat(),
                                time_valid=time_valid,
                                stage=stage_label,
                                status_state=state,
                                venue=venue_name,
                                is_derby_or_high_stakes=(code in ("CL", "EL", "ECL")),
                                referee=ref,
                                referee_is_official=ref_is_official,
                                home_team=h_name,
                                away_team=a_name,
                                home_team_id=h_id,
                                away_team_id=a_id,
                                home_short=h_short,
                                away_short=a_short,
                                home_logo=extract_espn_logo(h_team),
                                away_logo=extract_espn_logo(a_team),
                                league_logo=get_league_logo_url(code),
                                home_record_summary=h_rec,
                                away_record_summary=a_rec,
                                home_form=h_form,
                                away_form=a_form,
                                market_odds=mkt_odds,
                                live_state=live_state_obj,
                            )
                        )

                    out = (fixtures, False, f"ESPN Open Soccer API ({min_date.isoformat()} · {tz_key})")
                    self._set_cached(cache_key, out, ttl_override=20 if has_live_game else None)
                    return out

                # 2. Secondary Real Official Source: football-data.org v4 (zero fake matches)
                fd_out = await self._fetch_football_data_fixtures(
                    client, code, meta, min_date, max_date, tz_key, today_user, include_finished_today
                )
                if fd_out is not None:
                    self._set_cached(cache_key, fd_out, ttl_override=120)
                    return fd_out
        except Exception:
            pass

        # 3. Never fabricate or shift demo dates — return honest empty schedule if all providers are offline
        empty_honest = ([], False, f"Proveedores en sincronización ({min_date.isoformat()} · {tz_key})")
        self._set_cached(cache_key, empty_honest, ttl_override=30)
        return empty_honest

    @staticmethod
    def _parse_live_match_state(
        status_obj: Dict[str, Any],
        comp: Dict[str, Any],
        home_c: Dict[str, Any],
        away_c: Dict[str, Any],
        h_id: Optional[str],
    ) -> LiveMatchState:
        st_type = status_obj.get("type") or {}
        st_name = str(st_type.get("name") or "").upper()
        clock_sec = float(status_obj.get("clock") or 0.0)
        period = int(status_obj.get("period") or 1)
        raw_disp = str(status_obj.get("displayClock") or st_type.get("shortDetail") or "")

        if "HALFTIME" in st_name or raw_disp.upper() == "HT":
            minute_int = 45
            display_clock = "Descanso"
            phase_label = "Descanso"
        else:
            minute_int = max(1, int(round(clock_sec / 60.0))) if clock_sec > 0 else (46 if period >= 2 else 1)
            display_clock = raw_disp if raw_disp else f"{minute_int}'"
            phase_label = "1ª Parte" if period == 1 else "2ª Parte" if period == 2 else "Prórroga"

        def _safe_int(val: Any, default: int = 0) -> int:
            try:
                return int(float(val))
            except (TypeError, ValueError):
                return default

        def _extract_stats(competitor: Dict[str, Any]) -> Dict[str, float]:
            out_s: Dict[str, float] = {}
            for s in competitor.get("statistics") or []:
                sname = s.get("name")
                if not sname:
                    continue
                raw_v = s.get("displayValue") if s.get("displayValue") is not None else s.get("value")
                try:
                    out_s[sname] = float(raw_v)
                except (TypeError, ValueError):
                    pass
            return out_s

        h_stats = _extract_stats(home_c)
        a_stats = _extract_stats(away_c)

        pos_h = h_stats.get("possessionPct", 50.0)
        pos_a = a_stats.get("possessionPct", max(0.0, 100.0 - pos_h))

        yh = 0
        ya = 0
        rh = 0
        ra = 0
        events: List[LiveMatchEvent] = []

        raw_details = sorted(
            comp.get("details") or [],
            key=lambda d: float((d.get("clock") or {}).get("value") or 0.0),
        )
        for det in raw_details:
            det_team_id = str((det.get("team") or {}).get("id") or "")
            side = "HOME" if (h_id and det_team_id == h_id) else "AWAY"
            clk = det.get("clock") or {}
            m_val = max(1, int(round(float(clk.get("value") or 0.0) / 60.0)))
            m_disp = str(clk.get("displayValue") or f"{m_val}'")

            athletes = det.get("athletesInvolved") or []
            p_name = (
                athletes[0].get("shortName") or athletes[0].get("displayName") or "Jugador"
                if athletes
                else "Equipo"
            )

            ev_type: Optional[str] = None
            if det.get("scoringPlay"):
                if det.get("ownGoal"):
                    ev_type = "OWN_GOAL"
                elif det.get("penaltyKick"):
                    ev_type = "PENALTY_GOAL"
                else:
                    ev_type = "GOAL"
            elif det.get("redCard"):
                ev_type = "RED_CARD"
                if side == "HOME":
                    rh += 1
                else:
                    ra += 1
            elif det.get("yellowCard"):
                ev_type = "YELLOW_CARD"
                if side == "HOME":
                    yh += 1
                else:
                    ya += 1

            if ev_type:
                events.append(
                    LiveMatchEvent(
                        minute_display=m_disp,
                        minute=m_val,
                        event_type=ev_type,  # type: ignore[arg-type]
                        team_side=side,  # type: ignore[arg-type]
                        player_name=p_name,
                    )
                )

        return LiveMatchState(
            is_live=True,
            minute=minute_int,
            display_clock=display_clock,
            period=period,
            phase_label=phase_label,
            home_score=_safe_int(home_c.get("score"), 0),
            away_score=_safe_int(away_c.get("score"), 0),
            possession_home=pos_h,
            possession_away=pos_a,
            shots_home=int(h_stats.get("totalShots", 0)),
            shots_away=int(a_stats.get("totalShots", 0)),
            sot_home=int(h_stats.get("shotsOnTarget", 0)),
            sot_away=int(a_stats.get("shotsOnTarget", 0)),
            corners_home=int(h_stats.get("wonCorners", 0)),
            corners_away=int(a_stats.get("wonCorners", 0)),
            fouls_home=int(h_stats.get("foulsCommitted", 0)),
            fouls_away=int(a_stats.get("foulsCommitted", 0)),
            yellow_cards_home=yh,
            yellow_cards_away=ya,
            red_cards_home=rh,
            red_cards_away=ra,
            events=events,
        )

    async def _fetch_live_squad_roster(
        self,
        client: httpx.AsyncClient,
        sem: asyncio.Semaphore,
        espn_slug: str,
        team_id: str,
        team_name: str,
    ) -> List[PlayerProfile]:
        cache_key = f"{espn_slug}:{team_id}"
        entry = self._roster_cache.get(cache_key)
        if entry and (time.time() - entry[0]) < settings.ROSTER_CACHE_TTL_SECONDS:
            return [p.model_copy(deep=True) for p in entry[1]]

        try:
            resp = await espn_get(client, f"{ESPN_SITE_PATH}/{espn_slug}/teams/{team_id}/roster", sem=sem)
            if resp is None or resp.status_code != 200:
                return []
            athletes = resp.json().get("athletes") or []
            if not athletes:
                return []
        except Exception:
            return []

        pos_map = {"G": "GK", "D": "DEF", "M": "MID", "F": "FWD"}
        candidates: List[Tuple[float, PlayerProfile]] = []

        for a in athletes:
            aid = f"espn_{a.get('id', '')}"
            pname = a.get("displayName") or a.get("fullName") or "Jugador"
            raw_pos = (a.get("position") or {}).get("abbreviation", "M")
            pos = pos_map.get(raw_pos, "MID")

            smap: Dict[str, float] = {}
            for cat in a.get("statistics", {}).get("splits", {}).get("categories", []):
                for st in cat.get("stats", []):
                    try:
                        smap[st["name"]] = float(st.get("value", 0.0))
                    except (TypeError, ValueError):
                        pass

            apps = smap.get("appearances", 0.0)
            sub_ins = smap.get("subIns", 0.0)
            starts = max(0.0, apps - sub_ins)
            goals = smap.get("totalGoals", 0.0)
            assists = smap.get("goalAssists", 0.0)
            shots = smap.get("totalShots", 0.0)
            sot = smap.get("shotsOnTarget", 0.0)
            yellows = smap.get("yellowCards", 0.0)
            reds = smap.get("redCards", 0.0)

            # Check live injury list from API
            raw_injuries = a.get("injuries") or []
            status = "AVAILABLE"
            reason: Optional[str] = None
            if raw_injuries:
                inj0 = raw_injuries[0]
                inj_status = str(inj0.get("status", "")).upper()
                reason = inj0.get("type", {}).get("description") or inj0.get("shortComment") or "Baja médica reportada"
                if "DOUBT" in inj_status or "QUESTION" in inj_status:
                    status = "DOUBTFUL"
                elif "SUSP" in inj_status:
                    status = "SUSPENDED"
                else:
                    status = "INJURED"
            else:
                known_st, known_rsn = self.repo.get_known_medical_status(team_name, pname)
                if known_st != "AVAILABLE":
                    status = known_st
                    reason = known_rsn

            # Skip unused reserve players with 0 appearances unless they are injured starters
            if apps <= 0 and status == "AVAILABLE":
                continue

            est_90s = max(1.2, starts * 0.88 + sub_ins * 0.30)

            # Position priors for Empirical Bayes shrinkage on small sample sizes
            prior_sh = 2.65 if pos == "FWD" else 1.45 if pos == "MID" else 0.55 if pos == "DEF" else 0.02
            prior_sot = 1.08 if pos == "FWD" else 0.50 if pos == "MID" else 0.18 if pos == "DEF" else 0.01
            prior_xg = 0.36 if pos == "FWD" else 0.14 if pos == "MID" else 0.05 if pos == "DEF" else 0.00

            weight = min(0.85, est_90s / (est_90s + 2.5))
            obs_sh90 = shots / est_90s
            obs_sot90 = sot / est_90s
            # Estimate non-penalty xG rate from empirical SOT, shots, and actual goals
            obs_xg90 = (0.30 * obs_sot90) + (0.06 * max(0.0, obs_sh90 - obs_sot90)) + (0.22 * (goals / est_90s))

            sh_90 = round(weight * obs_sh90 + (1.0 - weight) * prior_sh, 2)
            sot_90 = round(min(sh_90, weight * obs_sot90 + (1.0 - weight) * prior_sot), 2)
            npxg_90 = round(max(0.01 if pos != "GK" else 0.0, weight * obs_xg90 + (1.0 - weight) * prior_xg), 2)
            cards_90 = round(
                min(0.65, weight * ((yellows + reds * 1.5) / est_90s) + (1.0 - weight) * (0.21 if pos in ("DEF", "MID") else 0.13)),
                2,
            )

            exp_mins = 86 if starts >= max(2.0, apps * 0.7) else 68 if starts >= 1.0 else 35

            off_war = round(min(0.30, max(0.03, npxg_90 * 0.42 + (assists / est_90s) * 0.22)), 2)
            def_war = round(
                0.18 if pos == "DEF" and exp_mins >= 80 else 0.16 if pos == "GK" and exp_mins >= 80 else 0.12 if pos == "MID" and exp_mins >= 80 else 0.04,
                2,
            )
            corn_war = round(0.50 if pos in ("FWD", "MID") and sh_90 >= 2.0 else 0.20, 2)

            relevance_score = (starts * 3.5) + (goals * 4.5) + (sot * 1.8) + (shots * 0.7) + (assists * 2.5) + (4.0 if status != "AVAILABLE" else 0.0)
            candidates.append(
                (
                    relevance_score,
                    PlayerProfile(
                        id=aid,
                        name=pname,
                        team=team_name,
                        position=pos,  # type: ignore[arg-type]
                        expected_minutes=exp_mins,
                        npxg_per_90=npxg_90,
                        shots_per_90=sh_90,
                        sot_per_90=sot_90,
                        cards_per_90=cards_90,
                        penalty_order=99,
                        offensive_war_xg=off_war,
                        defensive_war_xga=def_war,
                        corners_war=corn_war,
                        status=status,  # type: ignore[arg-type]
                        absence_reason=reason,
                    ),
                )
            )

        if not candidates:
            return []

        candidates.sort(key=lambda item: item[0], reverse=True)
        selected = [p for _, p in candidates[:9]]

        # Assign penalty order (1, 2, 3) to top attacking goal threats
        attackers_sorted = sorted(
            selected,
            key=lambda p: (p.position in ("FWD", "MID"), p.npxg_per_90, p.sot_per_90),
            reverse=True,
        )
        for order_idx, att_p in enumerate(attackers_sorted[:3], start=1):
            att_p.penalty_order = order_idx

        self._roster_cache[cache_key] = (time.time(), [p.model_copy(deep=True) for p in selected])
        return selected

    async def _fetch_event_boxscore_stats(
        self,
        client: httpx.AsyncClient,
        sem: asyncio.Semaphore,
        espn_slug: str,
        event_id: str,
    ) -> Dict[str, Any]:
        """Fetches & SQLite-caches full boxscore stats & 1T score for a completed match."""
        if not event_id:
            return {}
        if event_id in self._boxscore_stats_cache:
            return self._boxscore_stats_cache[event_id]
        disk_key = f"espn_box_v2:{event_id}"
        cached = self._disk_cache.get_fresh(disk_key, max_age_sec=7 * 86400.0)
        if cached is not None:
            self._boxscore_stats_cache[event_id] = cached
            return cached

        out: Dict[str, Any] = {}
        try:
            data: Optional[Dict[str, Any]] = None
            slugs_to_try = list(dict.fromkeys([s for s in (espn_slug, "all") if s]))
            for slug in slugs_to_try:
                resp = await espn_get(client, f"{ESPN_SITE_PATH}/{slug}/summary?event={event_id}", sem=sem)
                if resp is not None and resp.status_code == 200:
                    cand = resp.json()
                    if isinstance(cand, dict) and (cand.get("header") or cand.get("boxscore")):
                        data = cand
                        break
            if data:
                comp = ((data.get("header") or {}).get("competitions") or [{}])[0]
                competitors = comp.get("competitors") or []
                home_c = next((c for c in competitors if c.get("homeAway") == "home"), competitors[0] if competitors else {})
                away_c = next((c for c in competitors if c.get("homeAway") == "away"), competitors[1] if len(competitors) > 1 else {})
                home_t = home_c.get("team") or {}
                away_t = away_c.get("team") or {}
                out["home_team"] = str(home_t.get("shortDisplayName") or home_t.get("displayName") or "Local")
                out["away_team"] = str(away_t.get("shortDisplayName") or away_t.get("displayName") or "Visita")
                out["date"] = str(comp.get("date") or "")[:10]
                league_hdr = (data.get("header") or {}).get("league") or {}
                out["competition"] = str(league_hdr.get("abbreviation") or league_hdr.get("name") or "")
                try:
                    out["ft_score"] = f"{int(float(home_c.get('score') or 0))}-{int(float(away_c.get('score') or 0))}"
                except (TypeError, ValueError):
                    pass

                teams = (data.get("boxscore") or {}).get("teams") or []
                if teams:
                    def _tstat(t_obj: Dict[str, Any], name: str) -> float:
                        for s in t_obj.get("statistics") or []:
                            if s.get("name") == name:
                                try:
                                    return float(s.get("displayValue") if s.get("displayValue") is not None else s.get("value"))
                                except (TypeError, ValueError):
                                    return 0.0
                        return 0.0

                    h_id = str(home_t.get("id") or "")
                    h_b = next((t for t in teams if t.get("homeAway") == "home" or (h_id and str((t.get("team") or {}).get("id") or "") == h_id)), teams[0])
                    a_b = next((t for t in teams if t is not h_b), teams[1] if len(teams) > 1 else teams[0])

                    h_corn, a_corn = int(round(_tstat(h_b, "wonCorners"))), int(round(_tstat(a_b, "wonCorners")))
                    h_yel, a_yel = int(round(_tstat(h_b, "yellowCards"))), int(round(_tstat(a_b, "yellowCards")))
                    h_red, a_red = int(round(_tstat(h_b, "redCards"))), int(round(_tstat(a_b, "redCards")))

                    out["corners"] = h_corn + a_corn
                    out["cards"] = h_yel + a_yel + h_red + a_red
                    out["corners_split"] = {"home": h_corn, "away": a_corn}
                    out["yellow_cards"] = {"home": h_yel, "away": a_yel}
                    out["red_cards"] = {"home": h_red, "away": a_red}
                    out["possession"] = {"home": int(round(_tstat(h_b, "possessionPct"))), "away": int(round(_tstat(a_b, "possessionPct")))}
                    out["shots"] = {"home": int(round(_tstat(h_b, "totalShots"))), "away": int(round(_tstat(a_b, "totalShots")))}
                    out["sot"] = {"home": int(round(_tstat(h_b, "shotsOnTarget"))), "away": int(round(_tstat(a_b, "shotsOnTarget")))}

                players: Dict[str, Dict[str, int]] = {}
                for side in data.get("rosters") or []:
                    for p in side.get("roster") or []:
                        ath = p.get("athlete") or {}
                        pid = str(ath.get("id") or "")
                        if not pid:
                            continue
                        st = {x.get("name"): x.get("value", 0) for x in (p.get("stats") or [])}
                        if float(st.get("appearances", 1) or 0) <= 0:
                            continue
                        players[pid] = {
                            "sot": int(float(st.get("shotsOnTarget", 0) or 0)),
                            "goals": int(float(st.get("totalGoals", 0) or 0)),
                        }
                if players:
                    out["players"] = players
                ht_info = self._extract_ht_score_from_summary(data)
                if ht_info is not None:
                    out.update(ht_info)
                if out:
                    self._disk_cache.put(disk_key, out)
                    self._boxscore_stats_cache[event_id] = out
        except Exception:
            pass
        return out

    async def get_past_match_stats(
        self,
        event_id: str,
        league_code: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Returns cached or live ESPN boxscore stats for a completed match."""
        eid = str(event_id).strip()
        lg_meta = LEAGUE_CATALOG.get((league_code or "").upper())
        espn_slug = lg_meta.espn_slug if lg_meta is not None else "eng.1"
        box = self._boxscore_stats_cache.get(eid) or self._disk_cache.get_fresh(
            f"espn_box_v2:{eid}", max_age_sec=7 * 86400.0
        )
        if box is None and eid:
            sem = asyncio.Semaphore(4)
            async with httpx.AsyncClient(timeout=httpx.Timeout(7.5, connect=3.5), verify=self._ssl_ctx) as client:
                box = await self._fetch_event_boxscore_stats(client, sem, espn_slug, eid)
        box = box or {}
        has_stats = bool(box.get("ft_score") or box.get("shots") or box.get("corners_split"))
        return {
            "match_id": eid,
            "date": box.get("date") or "",
            "competition": box.get("competition") or "",
            "home_team": box.get("home_team") or "Local",
            "away_team": box.get("away_team") or "Visita",
            "final_score": box.get("ft_score") or None,
            "half_time_score": box.get("ht_score") or None,
            "possession": box.get("possession") or None,
            "shots": box.get("shots") or None,
            "sot": box.get("sot") or None,
            "corners": box.get("corners_split") or None,
            "yellow_cards": box.get("yellow_cards") or None,
            "red_cards": box.get("red_cards") or None,
            "available": has_stats,
        }

    @staticmethod
    def _extract_ht_score_from_summary(data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Extracts 1st-half score (ht_home_goals, ht_away_goals, ht_goals, ht_score) from ESPN summary."""
        comp = ((data.get("header") or {}).get("competitions") or [{}])[0]
        competitors = comp.get("competitors") or []
        if len(competitors) >= 2:
            home_c = next((c for c in competitors if c.get("homeAway") == "home"), competitors[0])
            away_c = next((c for c in competitors if c.get("homeAway") == "away"), competitors[1])
            home_id = str((home_c.get("team") or {}).get("id") or home_c.get("id") or "")
            away_id = str((away_c.get("team") or {}).get("id") or away_c.get("id") or "")
            try:
                tot_ft = int(float(home_c.get("score") or 0)) + int(float(away_c.get("score") or 0))
                if tot_ft == 0:
                    return {"ht_home_goals": 0, "ht_away_goals": 0, "ht_goals": 0, "ht_score": "0-0"}
            except (TypeError, ValueError):
                pass
            ls_h = home_c.get("linescores") or []
            ls_a = away_c.get("linescores") or []
            if ls_h and ls_a:
                raw_h = ls_h[0].get("displayValue") if ls_h[0].get("displayValue") is not None else ls_h[0].get("value")
                raw_a = ls_a[0].get("displayValue") if ls_a[0].get("displayValue") is not None else ls_a[0].get("value")
                if raw_h is not None and raw_a is not None:
                    try:
                        hh, aa = int(float(raw_h)), int(float(raw_a))
                        return {"ht_home_goals": hh, "ht_away_goals": aa, "ht_goals": hh + aa, "ht_score": f"{hh}-{aa}"}
                    except (TypeError, ValueError):
                        pass
        else:
            home_id, away_id = "", ""

        key_events = data.get("keyEvents") or comp.get("details") or []
        if not key_events:
            return None
        ht_total = 0
        ht_h = 0
        ht_a = 0
        saw_goal = False
        for ev in key_events:
            if not isinstance(ev, dict):
                continue
            ev_type = str((ev.get("type") or {}).get("text") or "").lower()
            is_goal = bool(ev.get("scoringPlay")) or ("goal" in ev_type and "disallowed" not in ev_type)
            if not is_goal:
                continue
            saw_goal = True
            period_num = (ev.get("period") or {}).get("number")
            clk_obj = ev.get("clock") or {}
            clock_str = str(clk_obj.get("displayValue") or "").strip()
            clock_val = clk_obj.get("value")
            in_1h = False
            if period_num is not None:
                in_1h = int(period_num) == 1
            elif clock_val is not None:
                try:
                    in_1h = float(clock_val) <= 2700.0
                except (TypeError, ValueError):
                    in_1h = False
            elif clock_str:
                m_clk = re.match(r"^(\d+)", clock_str)
                if m_clk:
                    minute = int(m_clk.group(1))
                    in_1h = minute <= 45
            if in_1h:
                ht_total += 1
                ev_tid = str((ev.get("team") or {}).get("id") or "")
                if home_id and ev_tid == home_id:
                    ht_h += 1
                elif away_id and ev_tid == away_id:
                    ht_a += 1
        if not saw_goal:
            return None
        res: Dict[str, Any] = {"ht_goals": ht_total}
        if (home_id and away_id) and (ht_h + ht_a == ht_total):
            res["ht_home_goals"] = ht_h
            res["ht_away_goals"] = ht_a
            res["ht_score"] = f"{ht_h}-{ht_a}"
        return res

    @classmethod
    def _extract_ht_goals_from_summary(cls, data: Dict[str, Any]) -> Optional[int]:
        """Legacy wrapper returning total 1st-half goals from ESPN summary."""
        info = cls._extract_ht_score_from_summary(data)
        return int(info["ht_goals"]) if info and "ht_goals" in info else None

    async def _fetch_live_h2h_history(
        self,
        client: httpx.AsyncClient,
        sem: asyncio.Semaphore,
        espn_slug: str,
        fixture: MatchFixture,
    ) -> List[HistoricalH2HMatch]:
        cache_key = f"h2h:{espn_slug}:{fixture.id}"
        entry = self._h2h_cache.get(cache_key)
        if entry and (time.time() - entry[0]) < settings.ROSTER_CACHE_TTL_SECONDS:
            rg_entry = self._recent_games_cache.get(cache_key)
            if rg_entry:
                fixture.home_recent_games = [dict(g) for g in rg_entry[1][0]]
                fixture.away_recent_games = [dict(g) for g in rg_entry[1][1]]
            return [m.model_copy(deep=True) for m in entry[1]]

        parsed_matches: List[HistoricalH2HMatch] = []
        try:
            resp = await espn_get(client, f"{ESPN_SITE_PATH}/{espn_slug}/summary?event={fixture.id}", sem=sem)
            if resp is not None and resp.status_code == 200:
                payload = resp.json()
                # Extract lastFiveGames for both teams from the same summary response
                h_recent: List[Dict[str, Any]] = []
                a_recent: List[Dict[str, Any]] = []
                for blk in payload.get("lastFiveGames") or []:
                    t_obj = blk.get("team") or {}
                    tid = str(t_obj.get("id") or "")
                    t_name = t_obj.get("abbreviation") or t_obj.get("displayName") or ""
                    parsed_l5: List[Dict[str, Any]] = []
                    for ev in (blk.get("events") or [])[:5]:
                        opp = ev.get("opponent") or {}
                        opp_name = opp.get("displayName") or opp.get("abbreviation") or "Rival"
                        try:
                            hg = int(float(ev.get("homeTeamScore") or 0))
                            ag = int(float(ev.get("awayTeamScore") or 0))
                        except (TypeError, ValueError):
                            hg, ag = 0, 0
                        parsed_l5.append({
                            "id": str(ev.get("id") or ""),
                            "date": str(ev.get("gameDate") or "")[:10],
                            "team": t_name,
                            "opponent": opp_name,
                            "at_vs": "vs",
                            "was_home": str(ev.get("atVs") or "").strip() != "@",
                            "home_goals": hg,
                            "away_goals": ag,
                            "score": ev.get("score") or f"{hg}-{ag}",
                            "result": str(ev.get("gameResult") or "").upper(),
                            "competition": ev.get("leagueAbbreviation") or ev.get("leagueName") or "",
                        })
                    if fixture.home_team_id and tid == fixture.home_team_id:
                        h_recent = parsed_l5
                    elif fixture.away_team_id and tid == fixture.away_team_id:
                        a_recent = parsed_l5
                    elif not h_recent:
                        h_recent = parsed_l5
                    elif not a_recent:
                        a_recent = parsed_l5

                # Enrich lastFiveGames with real corners, cards & player stats (cached in SQLite)
                unique_eids = list({g["id"] for g in (h_recent + a_recent) if g.get("id")})
                if unique_eids:
                    box_res = await asyncio.gather(
                        *[self._fetch_event_boxscore_stats(client, sem, espn_slug, eid) for eid in unique_eids],
                        return_exceptions=True,
                    )
                    box_map = {
                        eid: (res if isinstance(res, dict) else {})
                        for eid, res in zip(unique_eids, box_res)
                    }
                    for g in h_recent + a_recent:
                        b = box_map.get(g.get("id", ""), {})
                        if "corners" in b:
                            g["corners"] = b["corners"]
                        if "cards" in b:
                            g["cards"] = b["cards"]
                        if "players" in b:
                            g["players"] = b["players"]
                        if "ht_goals" in b:
                            g["ht_goals"] = b["ht_goals"]
                        if "ht_home_goals" in b and "ht_away_goals" in b:
                            g["ht_home_goals"] = b["ht_home_goals"]
                            g["ht_away_goals"] = b["ht_away_goals"]
                            g["ht_score"] = b.get("ht_score") or f"{b['ht_home_goals']}-{b['ht_away_goals']}"
                            if g.get("was_home", True):
                                g["ht_team_goals"] = b["ht_home_goals"]
                                g["ht_opp_goals"] = b["ht_away_goals"]
                            else:
                                g["ht_team_goals"] = b["ht_away_goals"]
                                g["ht_opp_goals"] = b["ht_home_goals"]

                fixture.home_recent_games = h_recent
                fixture.away_recent_games = a_recent
                self._recent_games_cache[cache_key] = (time.time(), (h_recent, a_recent))

                for series in payload.get("seasonseries") or []:
                    if series.get("type") != "head-to-head":
                        continue
                    for ev in series.get("events") or []:
                        st_type = ev.get("statusType") or {}
                        is_completed = (ev.get("status") == "post") or bool(st_type.get("completed"))
                        if not is_completed:
                            continue
                        ev_date = str(ev.get("date") or "")
                        if ev_date and fixture.utc_date and ev_date[:10] >= fixture.utc_date[:10]:
                            continue
                        comps = ev.get("competitors") or []
                        if len(comps) < 2:
                            continue
                        home_c = next((c for c in comps if c.get("homeAway") == "home"), comps[0])
                        away_c = next((c for c in comps if c.get("homeAway") == "away"), comps[1])
                        if home_c.get("score") is None or away_c.get("score") is None:
                            continue
                        try:
                            hg = int(float(home_c["score"]))
                            ag = int(float(away_c["score"]))
                        except (TypeError, ValueError):
                            continue

                        ht_obj = home_c.get("team") or {}
                        at_obj = away_c.get("team") or {}
                        ht_id = str(ht_obj.get("id", ""))
                        at_id = str(at_obj.get("id", ""))

                        if fixture.home_team_id and ht_id == fixture.home_team_id:
                            ht_name = fixture.home_team
                        elif fixture.away_team_id and ht_id == fixture.away_team_id:
                            ht_name = fixture.away_team
                        else:
                            ht_name = ht_obj.get("displayName") or ht_obj.get("name") or fixture.home_team

                        if fixture.home_team_id and at_id == fixture.home_team_id:
                            at_name = fixture.home_team
                        elif fixture.away_team_id and at_id == fixture.away_team_id:
                            at_name = fixture.away_team
                        else:
                            at_name = at_obj.get("displayName") or at_obj.get("name") or fixture.away_team

                        comp_label = str(ev.get("competitionName") or "Duelo Oficial")
                        parsed_matches.append(
                            HistoricalH2HMatch(
                                date=ev_date[:10] if ev_date else "2025-01-01",
                                competition=comp_label,
                                home_team=ht_name,
                                away_team=at_name,
                                home_goals=hg,
                                away_goals=ag,
                                neutral_site=bool(ev.get("neutralSite", False)),
                            )
                        )
        except Exception:
            pass

        if not parsed_matches:
            parsed_matches = self.repo.get_h2h_history(fixture.home_team, fixture.away_team)

        parsed_matches.sort(key=lambda m: m.date, reverse=True)
        trimmed = parsed_matches[:6]
        self._h2h_cache[cache_key] = (time.time(), [m.model_copy(deep=True) for m in trimmed])
        return trimmed

    def _compute_live_team_metrics(
        self,
        team_name: str,
        short_name: str,
        league_code: str,
        record_summary: Optional[str] = None,
    ) -> TeamTacticalProfile:
        meta = LEAGUE_CATALOG.get(league_code, LEAGUE_CATALOG["PL"])
        base_elo = LEAGUE_BASE_ELO.get(league_code, 1775.0)
        canonical = self.repo.resolve_canonical_name(team_name)

        # Check live standings index if already loaded
        league_table = self._standings_stats_index.get(league_code, {})
        st = league_table.get(canonical) or league_table.get(team_name)

        gp = 0.0
        gf = 0.0
        ga = 0.0
        pts = 0.0

        if st and st.get("gp", 0.0) > 0:
            gp = st["gp"]
            gf = st["gf"]
            ga = st["ga"]
            pts = st["pts"]
        elif record_summary and "-" in record_summary:
            parts = record_summary.split("-")
            if len(parts) == 3:
                try:
                    w, d, l = int(parts[0]), int(parts[1]), int(parts[2])
                    gp = float(w + d + l)
                    pts = float(w * 3 + d)
                    avg_team_g = (meta.avg_home_goals + meta.avg_away_goals) * 0.5
                    gf = gp * avg_team_g * (0.75 + 0.35 * (pts / max(1.0, gp * 1.38)))
                    ga = gp * avg_team_g * (1.25 - 0.25 * (pts / max(1.0, gp * 1.38)))
                except ValueError:
                    pass

        if gp >= 1.0:
            ppg = pts / gp
            avg_team_goals = (meta.avg_home_goals + meta.avg_away_goals) * 0.5
            shrink = gp / (gp + 5.0)
            raw_att = (gf / gp) / max(0.8, avg_team_goals)
            raw_def = (ga / gp) / max(0.8, avg_team_goals)

            att = round(max(0.68, min(1.58, shrink * raw_att + (1.0 - shrink) * 1.02)), 2)
            dfn = round(max(0.66, min(1.48, shrink * raw_def + (1.0 - shrink) * 1.00)), 2)
            gd_per_game = (gf - ga) / gp
            elo = round(base_elo + (ppg - 1.38) * 115.0 + gd_per_game * 42.0, 0)

            base_prof = self.repo.get_team_profile(team_name, league_code)
            # Blend curated known club Elo if available so European giants retain historical pedigree early in season
            if canonical in ("Real Madrid CF", "FC Barcelona", "Liverpool FC", "Arsenal FC", "Manchester City", "FC Bayern München", "Inter Milan", "Paris Saint-Germain", "Bayer 04 Leverkusen", "Chelsea FC"):
                elo = round(0.55 * elo + 0.45 * base_prof.elo_rating, 0)

            return TeamTacticalProfile(
                name=team_name,
                short_name=short_name,
                league_code=league_code,
                elo_rating=elo,
                attack_strength=att,
                defense_weakness=dfn,
                corners_for_avg=round(meta.avg_home_corners * (0.45 + 0.55 * att), 2),
                corners_against_avg=round(meta.avg_away_corners * (0.45 + 0.55 * dfn), 2),
                fouls_per_match=base_prof.fouls_per_match,
                cards_for_avg=round(meta.avg_yellow_cards * 0.48 * (1.08 - 0.08 * att), 2),
                cards_drawn_avg=round(meta.avg_yellow_cards * 0.49 * (0.92 + 0.10 * att), 2),
                shots_conceded_factor=round(max(0.74, min(1.30, dfn)), 2),
                squad=base_prof.squad,
            )

        return self.repo.get_team_profile(team_name, league_code)

    async def hydrate_profiles_for_fixtures(
        self,
        fixtures: List[MatchFixture],
        league_code: str,
    ) -> Dict[str, TeamTacticalProfile]:
        """
        Loads live 2026/2027 standings & concurrent squad rosters for all clubs in `fixtures`.
        Returns map of `team_name -> TeamTacticalProfile`.
        """
        code = league_code.upper()
        meta = LEAGUE_CATALOG.get(code, LEAGUE_CATALOG["PL"])

        # Ensure live standings stats index is populated for accurate 2026/2027 attack/defense strengths
        if code not in self._standings_stats_index:
            await self.get_standings(code)

        # Build tactical profiles & gather unique team_ids needing live rosters
        profiles: Dict[str, TeamTacticalProfile] = {}
        roster_jobs: List[Tuple[str, str]] = []  # (team_name, team_id)
        seen_teams = set()

        for f in fixtures:
            for tname, tshort, tid, trec in (
                (f.home_team, f.home_short or f.home_team[:12], f.home_team_id, f.home_record_summary),
                (f.away_team, f.away_short or f.away_team[:12], f.away_team_id, f.away_record_summary),
            ):
                if tname not in seen_teams:
                    seen_teams.add(tname)
                    profiles[tname] = self._compute_live_team_metrics(tname, tshort, code, trec)
                    if tid:
                        roster_jobs.append((tname, tid))

        if roster_jobs or fixtures:
            sem = asyncio.Semaphore(16)
            try:
                async with httpx.AsyncClient(
                    verify=self._ssl_ctx,
                    timeout=5.5,
                    limits=httpx.Limits(max_connections=26, max_keepalive_connections=20),
                ) as client:
                    roster_coros = [
                        self._fetch_live_squad_roster(client, sem, meta.espn_slug, tid, tname)
                        for tname, tid in roster_jobs
                    ]
                    h2h_coros = [
                        self._fetch_live_h2h_history(client, sem, meta.espn_slug, f)
                        for f in fixtures
                    ]
                    combined_results = await asyncio.gather(
                        *roster_coros,
                        *h2h_coros,
                        return_exceptions=True,
                    )
                    squad_lists = combined_results[: len(roster_jobs)]
                    h2h_lists = combined_results[len(roster_jobs) :]

                    for (tname, _), sq in zip(roster_jobs, squad_lists):
                        if isinstance(sq, list) and len(sq) >= 3:
                            profiles[tname].squad = sq

                    for f, h2h_res in zip(fixtures, h2h_lists):
                        if isinstance(h2h_res, list):
                            f.h2h_history = h2h_res
            except Exception:
                for f in fixtures:
                    if not f.h2h_history:
                        f.h2h_history = self.repo.get_h2h_history(f.home_team, f.away_team)

        return profiles
