"""Ledger that snapshots recommended picks and stores their settled outcomes.

Dual backend: local SQLite (default, dev/CI) or PostgreSQL (Neon/Supabase) when ``DATABASE_URL`` is set.
"""

import json
import os
import sqlite3
from collections import defaultdict
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

DB_PATH = Path(__file__).resolve().parents[3] / "data" / "picks_ledger.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS picks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sport TEXT NOT NULL,
    league TEXT NOT NULL,
    match_id INTEGER NOT NULL,
    home_team TEXT NOT NULL,
    away_team TEXT NOT NULL,
    match_date TEXT NOT NULL,
    pick_key TEXT NOT NULL,
    category TEXT NOT NULL,
    market TEXT NOT NULL,
    selection TEXT NOT NULL,
    probability REAL NOT NULL,
    fair_odd REAL,
    confidence TEXT,
    spec TEXT,
    status TEXT NOT NULL DEFAULT 'pending',
    result_note TEXT,
    created_at TEXT NOT NULL,
    settled_at TEXT,
    UNIQUE(sport, match_id, pick_key)
);
CREATE INDEX IF NOT EXISTS idx_picks_status ON picks(status);
CREATE INDEX IF NOT EXISTS idx_picks_sport_match ON picks(sport, match_id);
"""

PG_SCHEMA = """
CREATE TABLE IF NOT EXISTS picks (
    id BIGSERIAL PRIMARY KEY,
    sport TEXT NOT NULL,
    league TEXT NOT NULL,
    match_id BIGINT NOT NULL,
    home_team TEXT NOT NULL,
    away_team TEXT NOT NULL,
    match_date TEXT NOT NULL,
    pick_key TEXT NOT NULL,
    category TEXT NOT NULL,
    market TEXT NOT NULL,
    selection TEXT NOT NULL,
    probability DOUBLE PRECISION NOT NULL,
    fair_odd DOUBLE PRECISION,
    confidence TEXT,
    spec TEXT,
    status TEXT NOT NULL DEFAULT 'pending',
    result_note TEXT,
    created_at TEXT NOT NULL,
    settled_at TEXT,
    UNIQUE(sport, match_id, pick_key)
);
CREATE INDEX IF NOT EXISTS idx_picks_status ON picks(status);
CREATE INDEX IF NOT EXISTS idx_picks_sport_match ON picks(sport, match_id);
"""

INSERT_COLUMNS = (
    "sport, league, match_id, home_team, away_team, match_date, pick_key, category, market, "
    "selection, probability, fair_odd, confidence, spec, created_at"
)

_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1", ""}


def normalize_database_url(url: str) -> str:
    """Normalize ``postgres://`` to ``postgresql://`` and enforce ``sslmode=require`` on non-local hosts."""
    url = (url or "").strip()
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    parsed = urlparse(url)
    query = dict(parse_qsl(parsed.query, keep_blank_values=True))
    if "sslmode" not in query and (parsed.hostname or "") not in _LOCAL_HOSTS:
        query["sslmode"] = "require"
        parsed = parsed._replace(query=urlencode(query))
        url = urlunparse(parsed)
    return url


class _Tx:
    """Minimal uniform cursor wrapper over sqlite3 / psycopg connections."""

    def __init__(self, raw: Any, is_pg: bool) -> None:
        self._raw = raw
        self._is_pg = is_pg

    def _sql(self, query: str) -> str:
        return query.replace("?", "%s") if self._is_pg else query

    def execute(self, query: str, params: Any = ()) -> Any:
        return self._raw.execute(self._sql(query), tuple(params))


def _confidence_bucket(p: float) -> str:
    if p >= 0.70:
        return "70%+"
    if p >= 0.60:
        return "60–70%"
    return "50–60%"


class PicksLedger:
    def __init__(self, db_path: Optional[Path] = None, database_url: Optional[str] = None) -> None:
        # An explicit db_path (tests) forces SQLite unless a database_url is also passed explicitly.
        url = database_url if database_url is not None else (os.getenv("DATABASE_URL", "") if db_path is None else "")
        url = (url or "").strip()
        self.is_postgres = bool(url)
        self.db_path = Path(db_path) if db_path else DB_PATH
        self._pool: Any = None

        if self.is_postgres:
            from psycopg.rows import dict_row
            from psycopg_pool import ConnectionPool

            self.database_url = normalize_database_url(url)
            self._pool = ConnectionPool(
                self.database_url,
                min_size=1,
                max_size=5,
                kwargs={"row_factory": dict_row, "prepare_threshold": None},
                open=True,
            )
            with self._pool.connection() as conn:
                for statement in PG_SCHEMA.split(";"):
                    if statement.strip():
                        conn.execute(statement)
        else:
            self.database_url = ""
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
            with self._conn() as c:
                c.executescript(SCHEMA)

    def close(self) -> None:
        if self._pool is not None:
            self._pool.close()
            self._pool = None

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=10)
        conn.row_factory = sqlite3.Row
        return conn

    @contextmanager
    def _tx(self) -> Iterator[_Tx]:
        """Transactional scope: commits on success, rolls back on error, for either backend."""
        if self.is_postgres:
            with self._pool.connection() as conn:  # commits on clean exit, rolls back on exception
                yield _Tx(conn, True)
        else:
            conn = self._conn()
            try:
                yield _Tx(conn, False)
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()

    def _fetchall(self, query: str, params: Any = ()) -> List[Dict[str, Any]]:
        with self._tx() as tx:
            return [dict(r) for r in tx.execute(query, params).fetchall()]

    def _fetchone(self, query: str, params: Any = ()) -> Optional[Dict[str, Any]]:
        with self._tx() as tx:
            row = tx.execute(query, params).fetchone()
        return dict(row) if row is not None else None

    def _execute(self, query: str, params: Any = ()) -> int:
        with self._tx() as tx:
            return tx.execute(query, params).rowcount

    def _insert_ignore_sql(self) -> str:
        placeholders = ",".join(["?"] * 15)
        if self.is_postgres:
            return (
                f"INSERT INTO picks ({INSERT_COLUMNS}) VALUES ({placeholders}) "
                "ON CONFLICT (sport, match_id, pick_key) DO NOTHING"
            )
        return f"INSERT OR IGNORE INTO picks ({INSERT_COLUMNS}) VALUES ({placeholders})"

    # ---------- writes ----------
    def has_match(self, sport: str, match_id: int) -> bool:
        row = self._fetchone("SELECT 1 AS present FROM picks WHERE sport=? AND match_id=? LIMIT 1", (sport, match_id))
        return row is not None

    def get_match_picks(self, sport: str, match_id: int) -> List[Dict[str, Any]]:
        return self._fetchall(
            "SELECT * FROM picks WHERE sport=? AND match_id=? ORDER BY id ASC",
            (sport, match_id),
        )

    def record_match_picks(
        self,
        sport: str,
        league: str,
        match_id: int,
        home: str,
        away: str,
        match_date: str,
        picks: List[Dict[str, Any]],
    ) -> int:
        """Snapshot picks the first time a match is seen (original pre-match prediction is never overwritten)."""
        if not picks or self.has_match(sport, match_id):
            return 0
        now = datetime.now(timezone.utc).isoformat()
        inserted = 0
        insert_sql = self._insert_ignore_sql()
        with self._tx() as tx:
            for p in picks:
                cur = tx.execute(
                    insert_sql,
                    (
                        sport, league, match_id, home, away, match_date,
                        str(p["id"]), p["category"], p["market"], p["selection"],
                        float(p["probability"]), p.get("fair_odd"), p.get("confidence"),
                        json.dumps(p.get("spec") or {}), now,
                    ),
                )
                inserted += cur.rowcount
        return inserted

    def due_pending(self, grace_hours: float = 1.4) -> List[Dict[str, Any]]:
        cutoff = datetime.now(timezone.utc) - timedelta(hours=grace_hours)
        rows = self._fetchall("SELECT * FROM picks WHERE status='pending'")
        due = []
        for r in rows:
            try:
                d = datetime.fromisoformat(r["match_date"].replace("Z", "+00:00"))
                if d.tzinfo is None:
                    d = d.replace(tzinfo=timezone.utc)
            except ValueError:
                continue
            if d <= cutoff:
                due.append(dict(r))
        return due

    def set_result(self, pick_id: int, status: str, note: str) -> None:
        self._execute(
            "UPDATE picks SET status=?, result_note=?, settled_at=? WHERE id=?",
            (status, note, datetime.now(timezone.utc).isoformat(), pick_id),
        )

    # ---------- reads ----------
    def fetch(self, sport: Optional[str] = None, league: Optional[str] = None, days: Optional[int] = None) -> List[Dict[str, Any]]:
        q, args = "SELECT * FROM picks WHERE 1=1", []
        if sport:
            q += " AND sport=?"
            args.append(sport)
        if league:
            q += " AND league=?"
            args.append(league)
        if days:
            q += " AND match_date >= ?"
            args.append((datetime.now(timezone.utc) - timedelta(days=days)).isoformat())
        q += " ORDER BY match_date DESC, id ASC"
        return self._fetchall(q, args)

    @staticmethod
    def _agg(rows: List[Dict[str, Any]], key_fn) -> List[Dict[str, Any]]:
        groups: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        for r in rows:
            groups[key_fn(r)].append(r)
        out = []
        for k, items in groups.items():
            won = sum(1 for i in items if i["status"] == "won")
            lost = sum(1 for i in items if i["status"] == "lost")
            graded = won + lost
            out.append({
                "key": k, "won": won, "lost": lost, "pending": sum(1 for i in items if i["status"] == "pending"),
                "hit_rate": round(won / graded * 100, 1) if graded else None,
                "avg_probability": round(sum(i["probability"] for i in items) / len(items) * 100, 1),
            })
        out.sort(key=lambda g: (g["won"] + g["lost"]), reverse=True)
        return out

    def get_category_calibration(self, sport: Optional[str] = None) -> Dict[str, float]:
        """Bayesian empirical shrinkage factors per category (optionally scoped by sport)."""
        q = "SELECT category, probability, status FROM picks WHERE status IN ('won', 'lost')"
        args: List[Any] = []
        if sport:
            q += " AND sport=?"
            args.append(sport)
        rows = self._fetchall(q, args)
        by_cat: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        for r in rows:
            by_cat[r["category"]].append(dict(r))

        factors: Dict[str, float] = {}
        for cat, items in by_cat.items():
            n = len(items)
            if n < 6:
                continue
            emp_hits = sum(1.0 for i in items if i["status"] == "won")
            pred_hits = sum(float(i["probability"]) for i in items)
            # Smooth Bayesian shrinkage with pseudo-count prior = 8
            ratio = (emp_hits + 8.0 * 0.62) / max(1e-6, pred_hits + 8.0 * 0.62)
            factors[cat] = round(max(0.78, min(1.06, ratio)), 4)
        return factors

    def get_category_performance(self, sport: Optional[str] = None) -> Dict[str, Dict[str, Any]]:
        """Read-only aggregated category metrics (factor, hit_rate, sample_size) for pick prioritization."""
        q = "SELECT category, probability, status FROM picks WHERE status IN ('won', 'lost')"
        args: List[Any] = []
        if sport:
            q += " AND sport=?"
            args.append(sport)
        rows = self._fetchall(q, args)
        by_cat: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        for r in rows:
            by_cat[r["category"]].append(dict(r))

        perf: Dict[str, Dict[str, Any]] = {}
        for cat, items in by_cat.items():
            n = len(items)
            won = sum(1 for i in items if i["status"] == "won")
            pred_hits = sum(float(i["probability"]) for i in items)
            ratio = (won + 8.0 * 0.62) / max(1e-6, pred_hits + 8.0 * 0.62)
            perf[cat] = {
                "factor": round(max(0.78, min(1.06, ratio)), 4) if n >= 6 else 1.0,
                "hit_rate": round((won / n) * 100.0, 1) if n > 0 else None,
                "sample_size": n,
            }
        return perf

    def build_report(self, sport: Optional[str] = None, league: Optional[str] = None, days: Optional[int] = None) -> Dict[str, Any]:
        rows = self.fetch(sport, league, days)
        won = sum(1 for r in rows if r["status"] == "won")
        lost = sum(1 for r in rows if r["status"] == "lost")
        void = sum(1 for r in rows if r["status"] == "void")
        pending = sum(1 for r in rows if r["status"] == "pending")
        graded = [r for r in rows if r["status"] in ("won", "lost")]
        avg_pred = (sum(r["probability"] for r in graded) / len(graded) * 100) if graded else None

        # Unit profit & ROI simulation (1.0u flat stake at fair_odd * 0.96 realistic bookmaker payout)
        net_units = 0.0
        for r in graded:
            if r["status"] == "won":
                odd = float(r["fair_odd"] or (1.0 / max(0.05, float(r["probability"]))))
                realistic_odd = max(1.18, odd * 0.96)
                net_units += (realistic_odd - 1.0)
            else:
                net_units -= 1.0
        roi_pct = round((net_units / len(graded)) * 100.0, 1) if graded else None

        # Current settled streak
        graded_chrono = sorted(graded, key=lambda r: (r["settled_at"] or r["match_date"]), reverse=True)
        streak_count = 0
        streak_type = None
        for r in graded_chrono:
            if streak_type is None:
                streak_type = r["status"]
            if r["status"] == streak_type:
                streak_count += 1
            else:
                break
        streak_label = f"{streak_count}{'W' if streak_type == 'won' else 'L'}" if streak_count > 0 else "--"

        by_day: Dict[str, Dict[str, int]] = defaultdict(lambda: {"won": 0, "lost": 0})
        for r in graded:
            by_day[r["match_date"][:10]][r["status"]] += 1
        trend = [{"date": d, **v} for d, v in sorted(by_day.items())]

        matches: Dict[str, Dict[str, Any]] = {}
        for r in rows:
            mk = f"{r['sport']}:{r['match_id']}"
            m = matches.setdefault(mk, {
                "sport": r["sport"], "league": r["league"], "match_id": r["match_id"],
                "home": r["home_team"], "away": r["away_team"], "date": r["match_date"],
                "won": 0, "lost": 0, "pending": 0, "void": 0, "picks": [],
            })
            m[r["status"]] += 1
            m["picks"].append({
                "category": r["category"], "market": r["market"], "selection": r["selection"],
                "probability_pct": f"{r['probability'] * 100:.1f}%", "fair_odd": r["fair_odd"],
                "status": r["status"], "result_note": r["result_note"],
            })

        won_picks = [
            {
                "sport": r["sport"],
                "league": r["league"],
                "match_id": r["match_id"],
                "home": r["home_team"],
                "away": r["away_team"],
                "date": r["match_date"],
                "category": r["category"],
                "market": r["market"],
                "selection": r["selection"],
                "probability_pct": f"{r['probability'] * 100:.1f}%",
                "fair_odd": r["fair_odd"],
                "result_note": r["result_note"],
                "settled_at": r["settled_at"],
            }
            for r in rows
            if r["status"] == "won"
        ]
        won_picks.sort(key=lambda x: x["settled_at"] or x["date"], reverse=True)

        # Graded matches first (newest first), then upcoming pending matches (soonest first)
        graded_matches = sorted(
            [m for m in matches.values() if (m["won"] + m["lost"] + m["void"]) > 0],
            key=lambda m: m["date"],
            reverse=True,
        )
        pending_matches = sorted(
            [m for m in matches.values() if (m["won"] + m["lost"] + m["void"]) == 0],
            key=lambda m: m["date"],
        )

        return {
            "summary": {
                "total": len(rows), "won": won, "lost": lost, "void": void, "pending": pending,
                "graded": len(graded),
                "hit_rate": round(won / len(graded) * 100, 1) if graded else None,
                "avg_predicted_probability": round(avg_pred, 1) if avg_pred is not None else None,
                "net_units": round(net_units, 2) if graded else 0.0,
                "roi_pct": roi_pct,
                "streak": streak_label,
                "matches": len(matches),
            },
            "won_picks": won_picks[:30],
            "by_category": self._agg(rows, lambda r: r["category"]),
            "by_league": self._agg(rows, lambda r: r["league"]),
            "by_sport": self._agg(rows, lambda r: "NBA" if r["sport"] == "nba" else "Fútbol"),
            "by_confidence": self._agg(rows, lambda r: _confidence_bucket(r["probability"])),
            "trend": trend,
            "matches": graded_matches + pending_matches,
        }
