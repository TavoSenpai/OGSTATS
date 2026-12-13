"""Ledger that snapshots recommended picks and stores their settled outcomes.

Dual backend: local SQLite (default, dev/CI) or PostgreSQL (Neon/Supabase) when ``DATABASE_URL`` is set.
"""

import json
import math
import os
import sqlite3
from collections import defaultdict
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from ogstats.engines.calibration import HierarchicalPlattCalibrator, SegmentGateStatus, evaluate_segment_gates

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
    raw_probability REAL,
    fair_odd REAL,
    confidence TEXT,
    spec TEXT,
    published INTEGER NOT NULL DEFAULT 1,
    status TEXT NOT NULL DEFAULT 'pending',
    result_note TEXT,
    opening_market_odds REAL,
    closing_market_odds REAL,
    clv_pct REAL,
    created_at TEXT NOT NULL,
    settled_at TEXT,
    UNIQUE(sport, match_id, pick_key)
);
CREATE INDEX IF NOT EXISTS idx_picks_status ON picks(status);
CREATE INDEX IF NOT EXISTS idx_picks_sport_match ON picks(sport, match_id);
CREATE TABLE IF NOT EXISTS user_bets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sport TEXT NOT NULL,
    league TEXT NOT NULL,
    match_id INTEGER NOT NULL,
    home_team TEXT NOT NULL,
    away_team TEXT NOT NULL,
    match_date TEXT NOT NULL,
    category TEXT NOT NULL,
    market TEXT NOT NULL,
    selection TEXT NOT NULL,
    user_odd REAL NOT NULL,
    stake_units REAL NOT NULL DEFAULT 1.0,
    closing_odd REAL,
    clv_pct REAL,
    status TEXT NOT NULL DEFAULT 'pending',
    profit_units REAL,
    created_at TEXT NOT NULL,
    settled_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_user_bets_status ON user_bets(status);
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
    raw_probability DOUBLE PRECISION,
    fair_odd DOUBLE PRECISION,
    confidence TEXT,
    spec TEXT,
    published INTEGER NOT NULL DEFAULT 1,
    status TEXT NOT NULL DEFAULT 'pending',
    result_note TEXT,
    opening_market_odds DOUBLE PRECISION,
    closing_market_odds DOUBLE PRECISION,
    clv_pct DOUBLE PRECISION,
    created_at TEXT NOT NULL,
    settled_at TEXT,
    UNIQUE(sport, match_id, pick_key)
);
CREATE INDEX IF NOT EXISTS idx_picks_status ON picks(status);
CREATE INDEX IF NOT EXISTS idx_picks_sport_match ON picks(sport, match_id);
CREATE TABLE IF NOT EXISTS user_bets (
    id BIGSERIAL PRIMARY KEY,
    sport TEXT NOT NULL,
    league TEXT NOT NULL,
    match_id BIGINT NOT NULL,
    home_team TEXT NOT NULL,
    away_team TEXT NOT NULL,
    match_date TEXT NOT NULL,
    category TEXT NOT NULL,
    market TEXT NOT NULL,
    selection TEXT NOT NULL,
    user_odd DOUBLE PRECISION NOT NULL,
    stake_units DOUBLE PRECISION NOT NULL DEFAULT 1.0,
    closing_odd DOUBLE PRECISION,
    clv_pct DOUBLE PRECISION,
    status TEXT NOT NULL DEFAULT 'pending',
    profit_units DOUBLE PRECISION,
    created_at TEXT NOT NULL,
    settled_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_user_bets_status ON user_bets(status);
"""

INSERT_COLUMNS = (
    "sport, league, match_id, home_team, away_team, match_date, pick_key, category, market, "
    "selection, probability, raw_probability, fair_odd, confidence, spec, published, "
    "opening_market_odds, closing_market_odds, clv_pct, created_at"
)


def compute_clv_pct(
    opening_odd: Optional[float],
    closing_odd: Optional[float],
) -> Optional[float]:
    """Positive CLV (%) means our opening odd beat the closing line (higher implied win prob at close)."""
    if opening_odd is None or closing_odd is None:
        return None
    try:
        op = float(opening_odd)
        cl = float(closing_odd)
    except (TypeError, ValueError):
        return None
    if op <= 1.01 or cl <= 1.01:
        return None
    return round(((1.0 / cl) - (1.0 / op)) * 100.0, 2)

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
        return "60â€“70%"
    return "50â€“60%"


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
            self._ensure_clv_columns()
        else:
            self.database_url = ""
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
            with self._conn() as c:
                c.executescript(SCHEMA)
            self._ensure_clv_columns()

    def _ensure_clv_columns(self) -> None:
        clv_cols = ("opening_market_odds", "closing_market_odds", "clv_pct", "raw_probability")
        if self.is_postgres:
            with self._pool.connection() as conn:
                for col in clv_cols:
                    conn.execute(f"ALTER TABLE picks ADD COLUMN IF NOT EXISTS {col} DOUBLE PRECISION")
                conn.execute("ALTER TABLE picks ADD COLUMN IF NOT EXISTS published INTEGER NOT NULL DEFAULT 1")
                conn.execute("CREATE INDEX IF NOT EXISTS idx_picks_published ON picks(published)")
        else:
            with self._conn() as c:
                existing = {row[1] for row in c.execute("PRAGMA table_info(picks)").fetchall()}
                for col in clv_cols:
                    if col not in existing:
                        c.execute(f"ALTER TABLE picks ADD COLUMN {col} REAL")
                if "published" not in existing:
                    c.execute("ALTER TABLE picks ADD COLUMN published INTEGER NOT NULL DEFAULT 1")
                c.execute("CREATE INDEX IF NOT EXISTS idx_picks_published ON picks(published)")
                c.commit()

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
        placeholders = ",".join(["?"] * 20)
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
                open_odd = p.get("opening_market_odds")
                close_odd = p.get("closing_market_odds")
                clv_val = compute_clv_pct(open_odd, close_odd)
                prob_val = float(p["probability"])
                raw_prob = p.get("raw_probability")
                raw_prob_val = float(raw_prob) if raw_prob is not None else prob_val
                pub_val = 1 if p.get("published", True) else 0
                cur = tx.execute(
                    insert_sql,
                    (
                        sport, league, match_id, home, away, match_date,
                        str(p["id"]), p["category"], p["market"], p["selection"],
                        prob_val, raw_prob_val, p.get("fair_odd"), p.get("confidence"),
                        json.dumps(p.get("spec") or {}),
                        pub_val,
                        float(open_odd) if open_odd is not None else None,
                        float(close_odd) if close_odd is not None else None,
                        clv_val,
                        now,
                    ),
                )
                inserted += cur.rowcount
        return inserted

    def update_closing_odds(self, sport: str, match_id: int, odds_by_key: Dict[str, float]) -> int:
        """Updates closing_market_odds and clv_pct on pending pre-match picks."""
        if not odds_by_key:
            return 0
        rows = self._fetchall(
            "SELECT id, pick_key, opening_market_odds FROM picks WHERE sport=? AND match_id=? AND status='pending'",
            (sport, match_id),
        )
        updated = 0
        with self._tx() as tx:
            for r in rows:
                close_odd = odds_by_key.get(str(r["pick_key"]))
                if close_odd is None or float(close_odd) <= 1.01:
                    continue
                clv_val = compute_clv_pct(r.get("opening_market_odds"), float(close_odd))
                cur = tx.execute(
                    "UPDATE picks SET closing_market_odds=?, clv_pct=? WHERE id=?",
                    (round(float(close_odd), 4), clv_val, r["id"]),
                )
                updated += cur.rowcount
        return updated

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

    def set_result(
        self,
        pick_id: int,
        status: str,
        note: str,
        closing_market_odds: Optional[float] = None,
        clv_pct: Optional[float] = None,
    ) -> None:
        now = datetime.now(timezone.utc).isoformat()
        if closing_market_odds is not None:
            self._execute(
                "UPDATE picks SET status=?, result_note=?, settled_at=?, "
                "closing_market_odds=COALESCE(closing_market_odds, ?), "
                "clv_pct=COALESCE(clv_pct, ?) WHERE id=?",
                (status, note, now, round(float(closing_market_odds), 4), clv_pct, pick_id),
            )
        else:
            self._execute(
                "UPDATE picks SET status=?, result_note=?, settled_at=? WHERE id=?",
                (status, note, now, pick_id),
            )

    # ---------- reads ----------
    def fetch(
        self,
        sport: Optional[str] = None,
        league: Optional[str] = None,
        days: Optional[int] = None,
        published_only: Optional[bool] = None,
    ) -> List[Dict[str, Any]]:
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
        if published_only is True:
            q += " AND COALESCE(published, 1) = 1"
        elif published_only is False:
            q += " AND COALESCE(published, 1) = 0"
        q += " ORDER BY match_date DESC, id ASC"
        return self._fetchall(q, args)

    @staticmethod
    def _calibration_metrics(items: List[Dict[str, Any]]) -> tuple:
        graded = [i for i in items if i["status"] in ("won", "lost")]
        if not graded:
            return None, None
        sq_err = 0.0
        ll_sum = 0.0
        for i in graded:
            p = max(1e-4, min(1.0 - 1e-4, float(i["probability"])))
            y = 1.0 if i["status"] == "won" else 0.0
            sq_err += (p - y) ** 2
            ll_sum += y * math.log(p) + (1.0 - y) * math.log(1.0 - p)
        n = len(graded)
        return round(sq_err / n, 4), round(-ll_sum / n, 4)

    @classmethod
    def _agg(cls, rows: List[Dict[str, Any]], key_fn) -> List[Dict[str, Any]]:
        groups: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        for r in rows:
            groups[key_fn(r)].append(r)
        out = []
        for k, items in groups.items():
            won = sum(1 for i in items if i["status"] == "won")
            lost = sum(1 for i in items if i["status"] == "lost")
            graded = won + lost
            brier, log_loss = cls._calibration_metrics(items)
            clv_vals = [float(i["clv_pct"]) for i in items if i.get("clv_pct") is not None]
            out.append({
                "key": k, "won": won, "lost": lost, "pending": sum(1 for i in items if i["status"] == "pending"),
                "hit_rate": round(won / graded * 100, 1) if graded else None,
                "avg_probability": round(sum(i["probability"] for i in items) / len(items) * 100, 1),
                "brier_score": brier,
                "log_loss": log_loss,
                "avg_clv_pct": round(sum(clv_vals) / len(clv_vals), 2) if clv_vals else None,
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

    def get_calibration_temperatures(self, sport: Optional[str] = None) -> Dict[str, float]:
        """Detects historical overconfidence (n >= 20 and avg_pred - hit_rate > 6pp) and returns T in [1.0, 1.45]."""
        q = "SELECT category, probability, status FROM picks WHERE status IN ('won', 'lost')"
        args: List[Any] = []
        if sport:
            q += " AND sport=?"
            args.append(sport)
        rows = self._fetchall(q, args)
        by_cat: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        for r in rows:
            by_cat[r["category"]].append(dict(r))

        temps: Dict[str, float] = {}
        for cat, items in by_cat.items():
            n = len(items)
            if n < 20:
                continue
            avg_pred = sum(float(i["probability"]) for i in items) / n
            hit_rate = sum(1.0 for i in items if i["status"] == "won") / n
            overconf = avg_pred - hit_rate
            if overconf > 0.06:
                temps[cat] = round(min(1.45, 1.0 + (overconf - 0.06) * 2.5), 4)
        return temps

    def get_platt_calibrator(self, sport: Optional[str] = None) -> HierarchicalPlattCalibrator:
        """Fits a hierarchical Platt calibrator on settled picks (optionally scoped by sport)."""
        q = (
            "SELECT sport, category, league, probability, raw_probability, status "
            "FROM picks WHERE status IN ('won', 'lost')"
        )
        args: List[Any] = []
        if sport:
            q += " AND sport=?"
            args.append(sport)
        rows = [dict(r) for r in self._fetchall(q, args)]
        return HierarchicalPlattCalibrator.fit(rows)

    def get_segment_gates(self, sport: Optional[str] = None) -> Dict[tuple, SegmentGateStatus]:
        """Evaluates rolling kill-switch and promotion gates on settled picks."""
        q = "SELECT id, sport, category, probability, match_date, status FROM picks WHERE status IN ('won', 'lost')"
        args: List[Any] = []
        if sport:
            q += " AND sport=?"
            args.append(sport)
        rows = [dict(r) for r in self._fetchall(q, args)]
        return evaluate_segment_gates(rows)

    def get_killed_categories(self, sport: str) -> frozenset[str]:
        """Returns category names currently tripped by the rolling kill-switch for a sport."""
        gates = self.get_segment_gates(sport=sport)
        return frozenset(cat for (_, cat), st in gates.items() if st.killed)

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

    def build_report(
        self,
        sport: Optional[str] = None,
        league: Optional[str] = None,
        days: Optional[int] = None,
        published_only: bool = True,
    ) -> Dict[str, Any]:
        all_rows = self.fetch(sport, league, days, published_only=None)
        shadow_count = sum(1 for r in all_rows if int(r.get("published") if r.get("published") is not None else 1) == 0)
        rows = (
            [r for r in all_rows if int(r.get("published") if r.get("published") is not None else 1) == 1]
            if published_only
            else all_rows
        )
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

        summary_brier, summary_log_loss = self._calibration_metrics(rows)
        summary_clv = [float(r["clv_pct"]) for r in rows if r.get("clv_pct") is not None]
        gates_map = self.get_segment_gates(sport=sport)
        segment_health = [
            {
                "sport": st.sport,
                "category": st.category,
                "n": st.n,
                "hit_rate": round(st.hit_rate * 100.0, 1),
                "avg_pred": round(st.avg_pred * 100.0, 1),
                "ece": st.ece,
                "wilson_lb_80": round(st.wilson_lb_80 * 100.0, 1),
                "status": "KILLED_SHADOW" if st.killed else ("PROMOTE_READY" if st.promote_ready else "ACTIVE"),
                "reason": st.reason,
            }
            for (_, _), st in sorted(gates_map.items(), key=lambda kv: (kv[0][0], -kv[1].n))
        ]

        return {
            "summary": {
                "total": len(rows), "won": won, "lost": lost, "void": void, "pending": pending,
                "graded": len(graded),
                "hit_rate": round(won / len(graded) * 100, 1) if graded else None,
                "avg_predicted_probability": round(avg_pred, 1) if avg_pred is not None else None,
                "brier_score": summary_brier,
                "log_loss": summary_log_loss,
                "avg_clv_pct": round(sum(summary_clv) / len(summary_clv), 2) if summary_clv else None,
                "positive_clv_rate": round(sum(1 for v in summary_clv if v > 0) / len(summary_clv) * 100, 1) if summary_clv else None,
                "clv_sample_size": len(summary_clv),
                "net_units": round(net_units, 2) if graded else 0.0,
                "roi_pct": roi_pct,
                "streak": streak_label,
                "matches": len(matches),
                "shadow_count": shadow_count,
            },
            "won_picks": won_picks[:30],
            "by_category": self._agg(rows, lambda r: r["category"]),
            "by_league": self._agg(rows, lambda r: r["league"]),
            "by_sport": self._agg(rows, lambda r: "NBA" if r["sport"] == "nba" else "FÃºtbol"),
            "by_confidence": self._agg(rows, lambda r: _confidence_bucket(r["probability"])),
            "trend": trend,
            "matches": graded_matches + pending_matches,
            "segment_health": segment_health,
        }

    # --- Personal Bet Tracker (user_bets) ---

    def add_user_bet(self, bet: Dict[str, Any]) -> int:
        now = datetime.now(timezone.utc).isoformat()
        odd = round(max(1.01, float(bet["user_odd"])), 4)
        stake = round(max(0.05, float(bet.get("stake_units") or 1.0)), 3)
        with self._tx() as tx:
            if self.is_postgres:
                cur = tx.execute(
                    """
                    INSERT INTO user_bets
                    (sport, league, match_id, home_team, away_team, match_date,
                     category, market, selection, user_odd, stake_units, status, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?)
                    RETURNING id
                    """,
                    (
                        str(bet["sport"]), str(bet["league"]), int(bet["match_id"]),
                        str(bet["home_team"]), str(bet["away_team"]), str(bet["match_date"]),
                        str(bet["category"]), str(bet["market"]), str(bet["selection"]),
                        odd, stake, now,
                    ),
                )
                row = cur.fetchone()
                return int(row["id"]) if row else 0
            cur = tx.execute(
                """
                INSERT INTO user_bets
                (sport, league, match_id, home_team, away_team, match_date,
                 category, market, selection, user_odd, stake_units, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?)
                """,
                (
                    str(bet["sport"]), str(bet["league"]), int(bet["match_id"]),
                    str(bet["home_team"]), str(bet["away_team"]), str(bet["match_date"]),
                    str(bet["category"]), str(bet["market"]), str(bet["selection"]),
                    odd, stake, now,
                ),
            )
            return int(cur.lastrowid or 0)

    def settle_user_bet(
        self,
        bet_id: int,
        status: str,
        closing_odd: Optional[float] = None,
    ) -> bool:
        st = str(status).lower()
        if st not in ("won", "lost", "void"):
            return False
        rows = self._fetchall("SELECT * FROM user_bets WHERE id=?", (int(bet_id),))
        if not rows:
            return False
        row = dict(rows[0])
        odd = float(row["user_odd"])
        stake = float(row["stake_units"])
        profit = round(stake * (odd - 1.0), 3) if st == "won" else (-round(stake, 3) if st == "lost" else 0.0)
        clv = compute_clv_pct(odd, closing_odd) if closing_odd is not None else row.get("clv_pct")
        now = datetime.now(timezone.utc).isoformat()
        with self._tx() as tx:
            cur = tx.execute(
                "UPDATE user_bets SET status=?, profit_units=?, closing_odd=?, clv_pct=?, settled_at=? WHERE id=?",
                (st, profit, closing_odd if closing_odd is not None else row.get("closing_odd"), clv, now, int(bet_id)),
            )
            return cur.rowcount > 0

    def delete_user_bet(self, bet_id: int) -> bool:
        with self._tx() as tx:
            cur = tx.execute("DELETE FROM user_bets WHERE id=?", (int(bet_id),))
            return cur.rowcount > 0

    def list_user_bets(self, limit: int = 100) -> List[Dict[str, Any]]:
        rows = self._fetchall(
            "SELECT * FROM user_bets ORDER BY created_at DESC, id DESC LIMIT ?",
            (int(limit),),
        )
        return [dict(r) for r in rows]

    def get_user_tracker_summary(self) -> Dict[str, Any]:
        bets = self.list_user_bets(limit=500)
        graded = [b for b in bets if b["status"] in ("won", "lost")]
        won = sum(1 for b in graded if b["status"] == "won")
        lost = sum(1 for b in graded if b["status"] == "lost")
        pending = sum(1 for b in bets if b["status"] == "pending")
        staked = sum(float(b["stake_units"]) for b in graded)
        profit = sum(float(b.get("profit_units") or 0.0) for b in graded)
        clvs = [float(b["clv_pct"]) for b in bets if b.get("clv_pct") is not None]
        return {
            "summary": {
                "total": len(bets),
                "won": won,
                "lost": lost,
                "pending": pending,
                "hit_rate": round((won / len(graded)) * 100.0, 1) if graded else None,
                "staked_units": round(staked, 2),
                "net_units": round(profit, 2),
                "roi_pct": round((profit / staked) * 100.0, 1) if staked > 0 else None,
                "avg_clv_pct": round(sum(clvs) / len(clvs), 2) if clvs else None,
                "clv_sample_size": len(clvs),
            },
            "bets": bets[:100],
        }
