"""Settles pending ledger picks against official final results (ESPN open summaries)."""

import asyncio
import re
import ssl
import unicodedata
from typing import Any, Dict, List, Optional, Tuple

import httpx

from ogstats.core.config import LEAGUE_CATALOG
from ogstats.core.espn import espn_get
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
    def __init__(self, ledger: PicksLedger) -> None:
        self.ledger = ledger
        self._ssl = ssl.create_default_context()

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
            ok = eval_h > eval_a if side == "home" else eval_a > eval_h
        elif kind == "spread":
            diff = (eval_h - eval_a) + float(spec["line"])
            ok = diff > 0 if side == "home" else diff < 0
        elif kind == "total":
            ok = (eval_h + eval_a) > float(spec["line"]) if side == "over" else (eval_h + eval_a) < float(spec["line"])
            note += f" · Total {eval_h + eval_a}"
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
        return None

    # ---------- orchestration ----------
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
                r = await espn_get(client, path, sem=sem)
                if r is None or r.status_code != 200:
                    counts["still_pending"] += len(picks)
                    counts["failed"] += len(picks)
                    if r is not None and r.status_code == 403:
                        counts["provider_blocked"] = True
                    return
                data = r.json()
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
                    counts["still_pending"] += 1
                    continue
                close_odd = self._extract_closing_odd_from_summary(p, data) if p.get("closing_market_odds") is None else None
                clv_val = compute_clv_pct(p.get("opening_market_odds"), close_odd) if close_odd is not None else None
                self.ledger.set_result(p["id"], status, note, closing_market_odds=close_odd, clv_pct=clv_val)
                counts[status] += 1

        async with httpx.AsyncClient(verify=self._ssl, timeout=8.0) as client:
            await asyncio.gather(*[work(client, k, v) for k, v in groups.items()])
        return counts
