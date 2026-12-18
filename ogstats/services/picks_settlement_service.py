"""Settles pending ledger picks against official final results (ESPN open summaries)."""

import asyncio
import json
import re
import ssl
import unicodedata
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

import httpx

from ogstats.core.config import LEAGUE_CATALOG
from ogstats.core.espn import espn_get
from ogstats.infrastructure.repositories.fixtures_cache import FixturesCache
from ogstats.infrastructure.repositories.picks_ledger import PicksLedger, compute_clv_pct

SOCCER_PATH = "/apis/site/v2/sports/soccer"
NBA_PATH = "/apis/site/v2/sports/basketball/nba"
VOID_STATES = ("postponed", "canceled", "cancelled", "abandoned")


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z ]", "", s).strip()


def _stat(team_stats: List[Dict[str, Any]], name: str) -> float:
    for s in team_stats:
        if s.get("name") == name:
            try:
                return float(s.get("displayValue") if s.get("displayValue") is not None else s.get("value"))
            except (TypeError, ValueError):
                return 0.0
    return 0.0


class PicksSettlementService:
    def __init__(self, ledger: PicksLedger, cache: Optional[FixturesCache] = None) -> None:
        self.ledger = ledger
        self.cache = cache
        self._ssl = ssl.create_default_context()

    @staticmethod
    def _is_expired_pending(match_date: Any, max_hours: float = 72.0) -> bool:
        try:
            d = datetime.fromisoformat(str(match_date or "").replace("Z", "+00:00"))
            if d.tzinfo is None:
                d = d.replace(tzinfo=timezone.utc)
            return (datetime.now(timezone.utc) - d) > timedelta(hours=max_hours)
        except Exception:
            return False

    async def _fetch_summary_cached(
        self,
        client: httpx.AsyncClient,
        sem: asyncio.Semaphore,
        sport: str,
        league: str,
        mid: int,
        path: str,
    ) -> Tuple[Optional[Dict[str, Any]], bool]:
        cache_key = f"summary:{sport}:{league}:{mid}"
        if self.cache is not None:
            cached = self.cache.get(cache_key)
            if isinstance(cached, dict):
                return cached, False
        r = await espn_get(client, path, sem=sem)
        if r is None or r.status_code != 200:
            return None, (r is not None and r.status_code == 403)
        data = r.json()
        if self.cache is not None and isinstance(data, dict):
            try:
                st = (data.get("header") or {}).get("competitions", [{}])[0].get("status", {}).get("type", {}).get("state")
                if st == "post":
                    self.cache.put(cache_key, data, ttl_sec=86400)
            except Exception:
                pass
        return data, False

    # ---------- football ----------
    @staticmethod
    def _find_player(rosters: List[Dict[str, Any]], pick: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        key = pick["pick_key"]
        pid = key.split("_", 2)[-1].replace("espn_", "") if key.startswith("player_") else ""
        name = _norm(pick["selection"].split(" • ")[0])
        for side in rosters:
            for p in side.get("roster", []):
                ath = p.get("athlete", {})
                if (pid and str(ath.get("id")) == pid) or (name and _norm(ath.get("displayName", "")) == name):
                    return p
        return None

    @staticmethod
    def _extract_football_ht_score(
        comp: Dict[str, Any], s: Dict[str, Any], hg: int, ag: int
    ) -> Optional[Tuple[int, int]]:
        """Extracts (ht_home, ht_away) deterministically from 0-0 shortcut, linescores, or keyEvents."""
        if hg == 0 and ag == 0:
            return 0, 0

        competitors = comp.get("competitors") or []
        by_side = {c.get("homeAway"): c for c in competitors}
        home_comp = by_side.get("home") or {}
        away_comp = by_side.get("away") or {}

        def _parse_ls(c: Dict[str, Any]) -> Optional[int]:
            ls = c.get("linescores") or []
            if not ls:
                return None
            raw = ls[0].get("displayValue")
            if raw is None:
                raw = ls[0].get("value")
            if raw is None:
                return None
            try:
                return int(float(raw))
            except (TypeError, ValueError):
                return None

        ls_h = _parse_ls(home_comp)
        ls_a = _parse_ls(away_comp)
        if ls_h is not None and ls_a is not None:
            return ls_h, ls_a

        key_events = s.get("keyEvents") or []
        if not key_events:
            return None

        home_id = str(home_comp.get("id") or (home_comp.get("team") or {}).get("id") or "")
        away_id = str(away_comp.get("id") or (away_comp.get("team") or {}).get("id") or "")
        if not home_id and not away_id:
            return None

        ht_h = 0
        ht_a = 0
        saw_scoring_play = False
        for ev in key_events:
            if not isinstance(ev, dict):
                continue
            ev_type = str((ev.get("type") or {}).get("text") or "").lower()
            is_goal = bool(ev.get("scoringPlay")) or ("goal" in ev_type and "disallowed" not in ev_type)
            if not is_goal:
                continue
            saw_scoring_play = True
            period_num = (ev.get("period") or {}).get("number")
            clock_str = str((ev.get("clock") or {}).get("displayValue") or "").strip()
            in_1h = False
            if period_num is not None:
                in_1h = int(period_num) == 1
            elif clock_str:
                m_clk = re.match(r"^(\d+)", clock_str)
                if m_clk:
                    minute = int(m_clk.group(1))
                    in_1h = minute < 45 or (minute == 45 and "+" in clock_str)
            if not in_1h:
                continue
            tid = str((ev.get("team") or {}).get("id") or "")
            if tid and tid == home_id:
                ht_h += 1
            elif tid and tid == away_id:
                ht_a += 1

        if not saw_scoring_play:
            return None
        return ht_h, ht_a

    def _grade_football(self, pick: Dict[str, Any], s: Dict[str, Any]) -> Tuple[str, str]:
        comp = s["header"]["competitions"][0]
        state = comp["status"]["type"]
        if state.get("name", "").lower().replace("status_", "") in VOID_STATES:
            return "void", "Partido suspendido"
        if state.get("state") != "post":
            return "pending", ""
        sc = {c["homeAway"]: int(float(c.get("score") or 0)) for c in comp["competitors"]}
        hg, ag = sc.get("home", 0), sc.get("away", 0)
        teams = (s.get("boxscore") or {}).get("teams") or []
        corners = sum(_stat(t.get("statistics") or [], "wonCorners") for t in teams)
        cards = sum(
            _stat(t.get("statistics") or [], "yellowCards") + _stat(t.get("statistics") or [], "redCards")
            for t in teams
        )
        tot = hg + ag
        key = pick["pick_key"]
        base = f"{hg}-{ag}"

        def res(ok: bool, note: str) -> Tuple[str, str]:
            return ("won" if ok else "lost"), note

        if key in ("outcome_dnb_home", "outcome_dnb_away"):
            if hg == ag:
                return "void", f"Empate {base} (reembolsado)"
            won = (hg > ag) if key == "outcome_dnb_home" else (ag > hg)
            return res(won, f"Final {base}")

        simple = {
            "outcome_home": hg > ag, "outcome_away": ag > hg, "outcome_1x": hg >= ag, "outcome_x2": ag >= hg,
            "goals_o15": tot > 1, "goals_u15": tot < 2,
            "goals_o25": tot > 2, "goals_u25": tot < 3,
            "goals_o35": tot > 3, "goals_u35": tot < 4,
            "goals_btts_yes": hg > 0 and ag > 0, "goals_btts_no": not (hg > 0 and ag > 0),
        }
        if key in simple:
            return res(simple[key], f"Final {base}")
        if key.startswith("ht_"):
            ht_scores = self._extract_football_ht_score(comp, s, hg, ag)
            if ht_scores is None:
                return "void", "Sin marcador de medio tiempo oficial"
            ht_h, ht_a = ht_scores
            ht_tot = ht_h + ht_a
            ht_map = {
                "ht_goals_o05": ht_tot > 0,
                "ht_goals_u05": ht_tot == 0,
                "ht_goals_o15": ht_tot > 1,
                "ht_goals_u15": ht_tot < 2,
                "ht_outcome_home": ht_h > ht_a,
                "ht_outcome_draw": ht_h == ht_a,
                "ht_outcome_away": ht_a > ht_h,
                "ht_outcome_1x": ht_h >= ht_a,
                "ht_outcome_x2": ht_a >= ht_h,
            }
            if key in ht_map:
                return res(ht_map[key], f"1T {ht_h}-{ht_a} · Final {base}")
            return "void", "Mercado 1T no verificable"
        m = re.match(r"(corners|cards)_(over|under)_([\d.]+)$", key)
        if m:
            if not teams:
                return "void", "Sin estadísticas oficiales"
            kind, side, line = m.group(1), m.group(2), float(m.group(3))
            val = corners if kind == "corners" else cards
            ok = val > line if side == "over" else val < line
            return res(ok, f"{int(val)} {'córners' if kind == 'corners' else 'tarjetas'} (línea {line}) · Final {base}")
        if key.startswith("player_"):
            p = self._find_player(s.get("rosters", []), pick)
            if not p:
                return "void", "Jugador no figura en el partido"
            stats = {x["name"]: x.get("value", 0) for x in p.get("stats", [])}
            if float(stats.get("appearances", 1) or 0) <= 0:
                return "void", "Jugador no participó"
            if key.startswith("player_goal_"):
                g = int(stats.get("totalGoals", 0) or 0)
                return res(g >= 1, f"{g} gol(es) · Final {base}")
            sot = int(stats.get("shotsOnTarget", 0) or 0)
            need = 2 if key.startswith("player_sot2_") else 1
            return res(sot >= need, f"{sot} tiro(s) a puerta · Final {base}")
        return "void", "Mercado no verificable"

    # ---------- nba ----------
    @staticmethod
    def _grade_nba(pick: Dict[str, Any], s: Dict[str, Any]) -> Tuple[str, str]:
        comp = s["header"]["competitions"][0]
        state = comp["status"]["type"]
        if state.get("name", "").lower().replace("status_", "") in VOID_STATES:
            return "void", "Partido suspendido"
        if state.get("state") != "post":
            return "pending", ""
        sc = {c["homeAway"]: int(float(c.get("score") or 0)) for c in comp["competitors"]}
        hs, as_ = sc.get("home", 0), sc.get("away", 0)
        import json
        spec = json.loads(pick.get("spec") or "{}")
        period = spec.get("period")
        if period == "1h":
            by_side = {c.get("homeAway"): c for c in comp.get("competitors") or []}

            def _sum_1h(c: Dict[str, Any]) -> Optional[int]:
                ls = c.get("linescores") or []
                if len(ls) < 2:
                    return None
                try:
                    return sum(int(float(q.get("value") if q.get("value") is not None else q.get("displayValue"))) for q in ls[:2])
                except (TypeError, ValueError):
                    return None

            h1 = _sum_1h(by_side.get("home") or {})
            a1 = _sum_1h(by_side.get("away") or {})
            if h1 is None or a1 is None:
                return "void", "Sin marcador de medio tiempo oficial"
            eval_h, eval_a = h1, a1
            note = f"1H {h1}-{a1} · Final {hs}-{as_}"
        else:
            eval_h, eval_a = hs, as_
            note = f"Final {hs}-{as_}"

        kind, side = spec.get("kind"), spec.get("side")
        if kind == "ml":
            if eval_h == eval_a:
                return "void", f"{note} (Push)"
            ok = eval_h > eval_a if side == "home" else eval_a > eval_h
        elif kind == "spread":
            diff = (eval_h - eval_a) + float(spec["line"])
            if abs(diff) < 1e-9:
                return "void", f"{note} (Push)"
            ok = diff > 0 if side == "home" else diff < 0
        elif kind == "total":
            tot_val = eval_h + eval_a
            line_val = float(spec["line"])
            note += f" · Total {tot_val}"
            if abs(tot_val - line_val) < 1e-9:
                return "void", f"{note} (Push)"
            ok = tot_val > line_val if side == "over" else tot_val < line_val
        else:
            return "void", "Mercado no verificable"
        return ("won" if ok else "lost"), note

    @staticmethod
    def _extract_closing_odd_from_summary(pick: Dict[str, Any], data: Dict[str, Any]) -> Optional[float]:
        """Extracts decimal closing odd from ESPN pickcenter / odds when available."""
        pk_key = str(pick.get("pick_key") or "")
        pc_list = data.get("pickcenter") or data.get("odds") or []
        if not pc_list or not isinstance(pc_list, list):
            return None
        pc = pc_list[0] if isinstance(pc_list[0], dict) else {}

        def _ml_to_dec(ml: Any) -> Optional[float]:
            if ml is None:
                return None
            try:
                v = float(ml)
            except (TypeError, ValueError):
                return None
            if v >= 100:
                return round(1.0 + v / 100.0, 4)
            if v <= -100:
                return round(1.0 + 100.0 / abs(v), 4)
            return None

        if pk_key in ("outcome_home", "nba_ml"):
            spec = pick.get("spec")
            side = "home"
            if isinstance(spec, str) and '"away"' in spec:
                side = "away"
            elif isinstance(spec, dict):
                side = spec.get("side", "home")
            t_obj = pc.get("homeTeamOdds" if side == "home" else "awayTeamOdds") or {}
            return _ml_to_dec(t_obj.get("moneyLine"))
        if pk_key == "outcome_away":
            t_obj = pc.get("awayTeamOdds") or {}
            return _ml_to_dec(t_obj.get("moneyLine"))
        if pk_key in ("nba_spread", "nba_spread_alt", "nba_spread_hr"):
            spec = pick.get("spec")
            side = "home"
            if isinstance(spec, str) and '"away"' in spec:
                side = "away"
            elif isinstance(spec, dict):
                side = spec.get("side", "home")
            t_obj = pc.get("homeTeamOdds" if side == "home" else "awayTeamOdds") or {}
            return _ml_to_dec(t_obj.get("spreadOdds") or t_obj.get("pointSpreadOdds"))
        if pk_key in ("nba_total", "nba_total_hr", "goals_o25", "goals_u25"):
            spec = pick.get("spec")
            side = "over" if "o25" in pk_key else ("under" if "u25" in pk_key else "over")
            if isinstance(spec, str) and '"under"' in spec:
                side = "under"
            elif isinstance(spec, dict) and spec.get("side") == "under":
                side = "under"
            return _ml_to_dec(pc.get("overOdds" if side == "over" else "underOdds"))
        return None

    @staticmethod
    def _resolve_user_bet_pick_spec(bet: Dict[str, Any]) -> Tuple[str, Optional[str]]:
        """Resolves (pick_key, spec_json) for a user_bet, inferring from selection/market when legacy."""
        sport = str(bet.get("sport") or "").lower()
        existing_key = str(bet.get("pick_key") or "").strip()
        existing_spec = bet.get("spec")
        if isinstance(existing_spec, dict):
            existing_spec_str: Optional[str] = json.dumps(existing_spec, ensure_ascii=False)
        elif existing_spec:
            existing_spec_str = str(existing_spec)
        else:
            existing_spec_str = None

        sel = str(bet.get("selection") or "").strip()
        sel_low = sel.lower()
        mkt_low = str(bet.get("market") or "").strip().lower()
        cat_low = str(bet.get("category") or "").strip().lower()
        home_low = str(bet.get("home_team") or "").strip().lower()
        away_low = str(bet.get("away_team") or "").strip().lower()

        if sport == "nba":
            if existing_spec_str and existing_spec_str != "{}":
                return existing_key or "nba_pick", existing_spec_str
            period = "1h" if any(t in mkt_low or t in sel_low for t in ("1h", "1ra mitad", "primera mitad", "1er tiempo")) else "full"
            m_tot = re.search(r"(más de|mas de|over|\+)\s*([\d.]+)", sel_low)
            if m_tot and ("total" in mkt_low or "puntos" in sel_low or "over" in sel_low or "más" in sel_low or "mas" in sel_low):
                return existing_key or "nba_total", json.dumps({"kind": "total", "side": "over", "line": float(m_tot.group(2)), "period": period})
            m_und = re.search(r"(menos de|under)\s*([\d.]+)", sel_low)
            if m_und:
                return existing_key or "nba_total", json.dumps({"kind": "total", "side": "under", "line": float(m_und.group(2)), "period": period})
            def _match_nba_side() -> str:
                _NBA_ABBR: Dict[str, Tuple[str, ...]] = {
                    "hawks": ("atl",),
                    "celtics": ("bos",),
                    "nets": ("bkn", "brk", "njn"),
                    "hornets": ("cha", "cho"),
                    "bulls": ("chi",),
                    "cavaliers": ("cle", "cavs"),
                    "mavericks": ("dal", "mavs"),
                    "nuggets": ("den",),
                    "pistons": ("det",),
                    "warriors": ("gsw", "gs"),
                    "rockets": ("hou",),
                    "pacers": ("ind",),
                    "clippers": ("lac", "clips"),
                    "lakers": ("lal",),
                    "grizzlies": ("mem", "grizz"),
                    "heat": ("mia",),
                    "bucks": ("mil",),
                    "timberwolves": ("min", "wolves"),
                    "pelicans": ("nop", "no", "pels"),
                    "knicks": ("nyk", "ny"),
                    "thunder": ("okc",),
                    "magic": ("orl",),
                    "76ers": ("phi", "sixers"),
                    "suns": ("phx", "pho"),
                    "blazers": ("por",),
                    "kings": ("sac",),
                    "spurs": ("sas", "sa"),
                    "raptors": ("tor", "raps"),
                    "jazz": ("uta", "utah"),
                    "wizards": ("was", "wsh", "wiz"),
                }
                _GENERIC = {"los", "angeles", "new", "san", "golden", "oklahoma", "city", "portland", "trail"}

                def _tokens(t: str) -> List[str]:
                    toks = [w for w in re.split(r"[^a-z0-9]+", t.lower()) if w]
                    out: List[str] = []
                    for w in toks:
                        if len(w) >= 3 and w not in _GENERIC:
                            out.append(w)
                    if toks and toks[0] not in _GENERIC and len(toks[0]) >= 3:
                        out.append(toks[0][:3])
                    if toks:
                        out.extend(_NBA_ABBR.get(toks[-1], ()))
                    return list(dict.fromkeys(out))

                def _score(t: str) -> int:
                    return sum(1 for tok in _tokens(t) if re.search(rf"\b{re.escape(tok)}\b", sel_low))

                h_score = _score(home_low)
                a_score = _score(away_low)
                if a_score > h_score:
                    return "away"
                return "home"

            m_sp = re.search(r"([+-]\s*\d+(?:\.\d+)?)", sel_low)
            if m_sp and ("spread" in mkt_low or "hándicap" in mkt_low or "handicap" in mkt_low or m_sp):
                line_val = float(m_sp.group(1).replace(" ", ""))
                side = _match_nba_side()
                return existing_key or "nba_spread", json.dumps({"kind": "spread", "side": side, "line": line_val, "period": period})
            side = _match_nba_side()
            return existing_key or "nba_ml", json.dumps({"kind": "ml", "side": side, "period": period})

        # Football
        known_prefixes = ("outcome_", "goals_", "ht_", "corners_", "cards_", "player_")
        if existing_key.startswith(known_prefixes):
            return existing_key, existing_spec_str

        is_1h = any(t in sel_low or t in mkt_low or t in cat_low for t in ("1t", "1er tiempo", "primer tiempo", "medio tiempo"))
        if is_1h:
            if re.search(r"(más de|mas de|\+)\s*0\.5", sel_low):
                return "ht_goals_o05", existing_spec_str
            if re.search(r"menos de\s*0\.5", sel_low):
                return "ht_goals_u05", existing_spec_str
            if re.search(r"(más de|mas de|\+)\s*1\.5", sel_low):
                return "ht_goals_o15", existing_spec_str
            if re.search(r"menos de\s*1\.5", sel_low):
                return "ht_goals_u15", existing_spec_str
            if "1x" in sel_low:
                return "ht_outcome_1x", existing_spec_str
            if "x2" in sel_low:
                return "ht_outcome_x2", existing_spec_str
            if "empate" in sel_low:
                return "ht_outcome_draw", existing_spec_str
            if away_low and away_low in sel_low:
                return "ht_outcome_away", existing_spec_str
            if home_low and home_low in sel_low:
                return "ht_outcome_home", existing_spec_str

        m_cc = re.search(r"(más de|mas de|menos de|over|under)\s*([\d.]+)\s*(córner|corner|tarjeta)", sel_low)
        if m_cc:
            side = "under" if m_cc.group(1) in ("menos de", "under") else "over"
            kind = "corners" if "rner" in m_cc.group(3) else "cards"
            return f"{kind}_{side}_{m_cc.group(2)}", existing_spec_str

        m_g = re.search(r"(más de|mas de|menos de|over|under)\s*(0\.5|1\.5|2\.5|3\.5|4\.5|5\.5)", sel_low)
        if m_g:
            side_ch = "u" if m_g.group(1) in ("menos de", "under") else "o"
            line_ch = m_g.group(2).replace(".", "")
            return f"goals_{side_ch}{line_ch}", existing_spec_str

        if "ambos marcan" in sel_low or "btts" in sel_low:
            if re.search(r"\bno\b", sel_low):
                return "goals_btts_no", existing_spec_str
            return "goals_btts_yes", existing_spec_str

        if "1x" in sel_low:
            return "outcome_1x", existing_spec_str
        if "x2" in sel_low:
            return "outcome_x2", existing_spec_str
        if "sin empate" in sel_low or "dnb" in sel_low:
            if away_low and away_low in sel_low:
                return "outcome_dnb_away", existing_spec_str
            return "outcome_dnb_home", existing_spec_str

        if away_low and away_low in sel_low and (not home_low or home_low not in sel_low):
            return "outcome_away", existing_spec_str
        if home_low and home_low in sel_low:
            return "outcome_home", existing_spec_str

        return existing_key or "unknown", existing_spec_str

    # ---------- orchestration ----------
    async def settle_due_user_bets(self, user_id: Optional[int] = None) -> Dict[str, Any]:
        due = self.ledger.due_pending_user_bets(user_id=user_id)
        counts: Dict[str, Any] = {
            "checked": len(due),
            "won": 0,
            "lost": 0,
            "void": 0,
            "still_pending": 0,
            "failed": 0,
            "provider_blocked": False,
        }
        if not due:
            return counts

        remaining: List[Dict[str, Any]] = []
        for b in due:
            matched = self.ledger.find_settled_pick_for_user_bet(
                b["sport"], b["match_id"], b.get("pick_key"), b["selection"]
            )
            if matched and matched.get("status") in ("won", "lost", "void"):
                st = str(matched["status"])
                self.ledger.settle_user_bet(
                    b["id"],
                    st,
                    closing_odd=matched.get("closing_market_odds"),
                    result_note=matched.get("result_note"),
                    user_id=b.get("user_id"),
                )
                counts[st] += 1
            else:
                remaining.append(b)

        if not remaining:
            return counts

        groups: Dict[Tuple[str, str, int], List[Dict[str, Any]]] = {}
        for b in remaining:
            groups.setdefault((b["sport"], b["league"], b["match_id"]), []).append(b)

        sem = asyncio.Semaphore(6)

        async def work(client: httpx.AsyncClient, key: Tuple[str, str, int], bets: List[Dict[str, Any]]) -> None:
            sport, league, mid = key
            if sport == "nba":
                path = f"{NBA_PATH}/summary?event={mid}"
            else:
                slug = LEAGUE_CATALOG[league].espn_slug if league in LEAGUE_CATALOG else None
                if not slug:
                    counts["still_pending"] += len(bets)
                    return
                path = f"{SOCCER_PATH}/{slug}/summary?event={mid}"
            try:
                data, blocked = await self._fetch_summary_cached(client, sem, sport, league, mid, path)
                if data is None:
                    if blocked:
                        counts["provider_blocked"] = True
                    for b in bets:
                        if self._is_expired_pending(b.get("match_date")):
                            self.ledger.settle_user_bet(
                                b["id"], "void", result_note="Expirado sin resultado oficial (>72h)", user_id=b.get("user_id")
                            )
                            counts["void"] += 1
                        else:
                            counts["still_pending"] += 1
                            counts["failed"] += 1
                    return
            except Exception:
                counts["still_pending"] += len(bets)
                counts["failed"] += len(bets)
                return

            for b in bets:
                pk_key, spec_str = self._resolve_user_bet_pick_spec(b)
                pseudo = {**b, "pick_key": pk_key, "spec": spec_str}
                try:
                    status, note = self._grade_nba(pseudo, data) if sport == "nba" else self._grade_football(pseudo, data)
                except Exception:
                    status, note = "pending", ""
                if status == "pending":
                    if self._is_expired_pending(b.get("match_date")):
                        self.ledger.settle_user_bet(
                            b["id"], "void", result_note="Expirado sin resultado oficial (>72h)", user_id=b.get("user_id")
                        )
                        counts["void"] += 1
                    else:
                        counts["still_pending"] += 1
                    continue
                close_odd = self._extract_closing_odd_from_summary(pseudo, data) if b.get("closing_odd") is None else None
                self.ledger.settle_user_bet(
                    b["id"],
                    status,
                    closing_odd=close_odd,
                    result_note=note,
                    user_id=b.get("user_id"),
                )
                counts[status] += 1

        async with httpx.AsyncClient(verify=self._ssl, timeout=8.0) as client:
            await asyncio.gather(*[work(client, k, v) for k, v in groups.items()])
        return counts

    async def settle_due(self) -> Dict[str, int]:
        due = self.ledger.due_pending()
        groups: Dict[Tuple[str, str, int], List[Dict[str, Any]]] = {}
        for p in due:
            groups.setdefault((p["sport"], p["league"], p["match_id"]), []).append(p)

        counts: Dict[str, Any] = {
            "checked": len(due),
            "won": 0,
            "lost": 0,
            "void": 0,
            "still_pending": 0,
            "failed": 0,
            "provider_blocked": False,
        }
        sem = asyncio.Semaphore(6)

        async def work(client: httpx.AsyncClient, key: Tuple[str, str, int], picks: List[Dict[str, Any]]) -> None:
            sport, league, mid = key
            if sport == "nba":
                path = f"{NBA_PATH}/summary?event={mid}"
            else:
                slug = LEAGUE_CATALOG[league].espn_slug if league in LEAGUE_CATALOG else None
                if not slug:
                    return
                path = f"{SOCCER_PATH}/{slug}/summary?event={mid}"
            try:
                data, blocked = await self._fetch_summary_cached(client, sem, sport, league, mid, path)
                if data is None:
                    if blocked:
                        counts["provider_blocked"] = True
                    for p in picks:
                        if self._is_expired_pending(p.get("match_date")):
                            self.ledger.set_result(p["id"], "void", "Expirado sin resultado oficial (>72h)")
                            counts["void"] += 1
                        else:
                            counts["still_pending"] += 1
                            counts["failed"] += 1
                    return
            except Exception:
                counts["still_pending"] += len(picks)
                counts["failed"] += len(picks)
                return
            for p in picks:
                try:
                    status, note = self._grade_nba(p, data) if sport == "nba" else self._grade_football(p, data)
                except Exception:
                    status, note = "pending", ""
                if status == "pending":
                    if self._is_expired_pending(p.get("match_date")):
                        self.ledger.set_result(p["id"], "void", "Expirado sin resultado oficial (>72h)")
                        counts["void"] += 1
                    else:
                        counts["still_pending"] += 1
                    continue
                close_odd = self._extract_closing_odd_from_summary(p, data) if p.get("closing_market_odds") is None else None
                clv_val = compute_clv_pct(p.get("opening_market_odds"), close_odd) if close_odd is not None else None
                self.ledger.set_result(p["id"], status, note, closing_market_odds=close_odd, clv_pct=clv_val)
                counts[status] += 1

        async with httpx.AsyncClient(verify=self._ssl, timeout=8.0) as client:
            await asyncio.gather(*[work(client, k, v) for k, v in groups.items()])
        await self.settle_due_user_bets()
        return counts
