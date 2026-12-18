"""Ledger that snapshots recommended picks and stores their settled outcomes.

Dual backend: local SQLite (default, dev/CI) or PostgreSQL (Neon/Supabase) when ``DATABASE_URL`` is set.
"""

import json
import math
import os
import sqlite3
import uuid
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
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT UNIQUE NOT NULL,
    name TEXT,
    avatar_url TEXT,
    provider TEXT NOT NULL DEFAULT 'google',
    google_sub TEXT UNIQUE NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    last_login_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_users_google_sub ON users(google_sub);
CREATE TABLE IF NOT EXISTS user_bets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    sport TEXT NOT NULL,
    league TEXT NOT NULL,
    match_id INTEGER NOT NULL,
    home_team TEXT NOT NULL,
    away_team TEXT NOT NULL,
    match_date TEXT NOT NULL,
    category TEXT NOT NULL,
    market TEXT NOT NULL,
    selection TEXT NOT NULL,
    pick_key TEXT,
    spec TEXT,
    parlay_group_id TEXT,
    parlay_title TEXT,
    user_odd REAL NOT NULL,
    stake_units REAL NOT NULL DEFAULT 1.0,
    closing_odd REAL,
    clv_pct REAL,
    status TEXT NOT NULL DEFAULT 'pending',
    result_note TEXT,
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
CREATE TABLE IF NOT EXISTS users (
    id BIGSERIAL PRIMARY KEY,
    email TEXT UNIQUE NOT NULL,
    name TEXT,
    avatar_url TEXT,
    provider TEXT NOT NULL DEFAULT 'google',
    google_sub TEXT UNIQUE NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    last_login_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_users_google_sub ON users(google_sub);
CREATE TABLE IF NOT EXISTS user_bets (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT,
    sport TEXT NOT NULL,
    league TEXT NOT NULL,
    match_id BIGINT NOT NULL,
    home_team TEXT NOT NULL,
    away_team TEXT NOT NULL,
    match_date TEXT NOT NULL,
    category TEXT NOT NULL,
    market TEXT NOT NULL,
    selection TEXT NOT NULL,
    pick_key TEXT,
    spec TEXT,
    parlay_group_id TEXT,
    parlay_title TEXT,
    user_odd DOUBLE PRECISION NOT NULL,
    stake_units DOUBLE PRECISION NOT NULL DEFAULT 1.0,
    closing_odd DOUBLE PRECISION,
    clv_pct DOUBLE PRECISION,
    status TEXT NOT NULL DEFAULT 'pending',
    result_note TEXT,
    profit_units DOUBLE PRECISION,
    created_at TEXT NOT NULL,
    settled_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_user_bets_status ON user_bets(status);
"""

INSERT_COLUMNS = (
    "sport, league, match_id, home_team, away_team, match_date, pick_key, category, market, "
    "selection, probability, raw_probability, fair_odd, confidence, spec, published, "
    "opening_market_odds, closing_market_odds, clv_pct, features_json, ai_selected, created_at"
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
            self._ensure_clv_columns()
            self._ensure_user_bet_columns()
            self._ensure_ai_columns()
        else:
            self.database_url = ""
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
            with self._conn() as c:
                c.executescript(SCHEMA)
            self._ensure_clv_columns()
            self._ensure_user_bet_columns()
            self._ensure_ai_columns()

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

    def _ensure_user_bet_columns(self) -> None:
        extra_cols = ("pick_key", "spec", "result_note", "parlay_group_id", "parlay_title")
        if self.is_postgres:
            with self._pool.connection() as conn:
                conn.execute("ALTER TABLE user_bets ADD COLUMN IF NOT EXISTS user_id BIGINT")
                for col in extra_cols:
                    conn.execute(f"ALTER TABLE user_bets ADD COLUMN IF NOT EXISTS {col} TEXT")
                conn.execute("CREATE INDEX IF NOT EXISTS idx_user_bets_user_status ON user_bets(user_id, status)")
                conn.execute("CREATE INDEX IF NOT EXISTS idx_user_bets_parlay_group ON user_bets(user_id, parlay_group_id)")
        else:
            with self._conn() as c:
                existing = {row[1] for row in c.execute("PRAGMA table_info(user_bets)").fetchall()}
                if "user_id" not in existing:
                    c.execute("ALTER TABLE user_bets ADD COLUMN user_id INTEGER")
                for col in extra_cols:
                    if col not in existing:
                        c.execute(f"ALTER TABLE user_bets ADD COLUMN {col} TEXT")
                c.execute("CREATE INDEX IF NOT EXISTS idx_user_bets_user_status ON user_bets(user_id, status)")
                c.execute("CREATE INDEX IF NOT EXISTS idx_user_bets_parlay_group ON user_bets(user_id, parlay_group_id)")
                c.commit()

    def _ensure_ai_columns(self) -> None:
        if self.is_postgres:
            with self._pool.connection() as conn:
                conn.execute("ALTER TABLE picks ADD COLUMN IF NOT EXISTS features_json TEXT")
                conn.execute("ALTER TABLE picks ADD COLUMN IF NOT EXISTS ai_selected INTEGER DEFAULT 0")
                conn.execute("CREATE INDEX IF NOT EXISTS idx_picks_ai_selected ON picks(ai_selected)")
        else:
            with self._conn() as c:
                existing = {row[1] for row in c.execute("PRAGMA table_info(picks)").fetchall()}
                if "features_json" not in existing:
                    c.execute("ALTER TABLE picks ADD COLUMN features_json TEXT")
                if "ai_selected" not in existing:
                    c.execute("ALTER TABLE picks ADD COLUMN ai_selected INTEGER DEFAULT 0")
                c.execute("CREATE INDEX IF NOT EXISTS idx_picks_ai_selected ON picks(ai_selected)")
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
        placeholders = ",".join(["?"] * 22)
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
                raw_feat = p.get("features_json")
                feat_str = (
                    json.dumps(raw_feat, ensure_ascii=False)
                    if isinstance(raw_feat, dict)
                    else (str(raw_feat) if raw_feat else None)
                )
                ai_sel_val = 1 if p.get("ai_selected") else 0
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
                        feat_str,
                        ai_sel_val,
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

    def mark_ai_selected(self, sport: str, match_id: int, pick_key: str) -> int:
        """Marks an existing ledger row as selected by the AI pick selector (shadow audit)."""
        return self._execute(
            "UPDATE picks SET ai_selected=1 WHERE sport=? AND match_id=? AND pick_key=?",
            (str(sport), int(match_id), str(pick_key)),
        )

    def get_ai_vs_base_summary(self, sport: Optional[str] = None) -> Dict[str, Any]:
        """Compares settled performance of ai_selected=1 vs baseline (ai_selected=0) picks."""
        q = "SELECT probability, status, COALESCE(ai_selected, 0) AS ai_selected FROM picks WHERE status IN ('won', 'lost')"
        args: List[Any] = []
        if sport:
            q += " AND sport=?"
            args.append(sport)
        rows = self._fetchall(q, args)
        ai_rows = [r for r in rows if int(r.get("ai_selected") or 0) == 1]
        base_rows = [r for r in rows if int(r.get("ai_selected") or 0) == 0]

        def _stats(items: List[Dict[str, Any]]) -> Dict[str, Any]:
            if not items:
                return {"n": 0, "hit_rate": None, "brier_score": None, "log_loss": None}
            won = sum(1 for i in items if i["status"] == "won")
            brier, ll = self._calibration_metrics(items)
            return {
                "n": len(items),
                "hit_rate": round((won / len(items)) * 100.0, 1),
                "brier_score": brier,
                "log_loss": ll,
            }

        return {"ai_selected": _stats(ai_rows), "baseline": _stats(base_rows)}

    def get_settled_for_conviction(self, limit: int = 3000) -> List[Dict[str, Any]]:
        return self._fetchall(
            "SELECT id, sport, league, category, match_date, probability, fair_odd, "
            "opening_market_odds, features_json, COALESCE(ai_selected, 0) AS ai_selected, status "
            "FROM picks WHERE status IN ('won', 'lost') "
            "ORDER BY match_date ASC, id ASC LIMIT ?",
            (int(limit),),
        )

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
                "status": (
                    "KILLED_SHADOW"
                    if st.killed
                    else (
                        "INSUFFICIENT_SAMPLE"
                        if st.n < 30
                        else ("PROMOTE_READY" if st.promote_ready else "ACTIVE")
                    )
                ),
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
            "by_sport": self._agg(rows, lambda r: "NBA" if r["sport"] == "nba" else "Fútbol"),
            "by_confidence": self._agg(rows, lambda r: _confidence_bucket(r["probability"])),
            "trend": trend,
            "matches": graded_matches + pending_matches,
            "segment_health": segment_health,
        }

    # --- Users (Google OAuth) ---

    def get_user_by_id(self, user_id: int) -> Optional[Dict[str, Any]]:
        rows = self._fetchall(
            "SELECT id, email, name, avatar_url, provider, google_sub, created_at, updated_at, last_login_at "
            "FROM users WHERE id=?",
            (int(user_id),),
        )
        return dict(rows[0]) if rows else None

    def upsert_google_user(
        self,
        google_sub: str,
        email: str,
        name: Optional[str] = None,
        avatar_url: Optional[str] = None,
    ) -> Dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()
        clean_sub = str(google_sub).strip()
        clean_email = str(email).strip().lower()
        clean_name = (name or "").strip() or None
        clean_avatar = (avatar_url or "").strip() or None

        existing = self._fetchall(
            "SELECT id FROM users WHERE google_sub=? OR email=? LIMIT 1",
            (clean_sub, clean_email),
        )
        if existing:
            uid = int(existing[0]["id"])
            with self._tx() as tx:
                tx.execute(
                    "UPDATE users SET email=?, name=?, avatar_url=?, google_sub=?, updated_at=?, last_login_at=? WHERE id=?",
                    (clean_email, clean_name, clean_avatar, clean_sub, now, now, uid),
                )
            return self.get_user_by_id(uid) or {}

        with self._tx() as tx:
            if self.is_postgres:
                cur = tx.execute(
                    """
                    INSERT INTO users (email, name, avatar_url, provider, google_sub, created_at, updated_at, last_login_at)
                    VALUES (?, ?, ?, 'google', ?, ?, ?, ?)
                    RETURNING id
                    """,
                    (clean_email, clean_name, clean_avatar, clean_sub, now, now, now),
                )
                row = cur.fetchone()
                uid = int(row["id"]) if row else 0
            else:
                cur = tx.execute(
                    """
                    INSERT INTO users (email, name, avatar_url, provider, google_sub, created_at, updated_at, last_login_at)
                    VALUES (?, ?, ?, 'google', ?, ?, ?, ?)
                    """,
                    (clean_email, clean_name, clean_avatar, clean_sub, now, now, now),
                )
                uid = int(cur.lastrowid or 0)
        return self.get_user_by_id(uid) or {}

    # --- Personal Bet Tracker (user_bets) ---

    def _insert_user_bet_tx(
        self,
        tx: _Tx,
        bet: Dict[str, Any],
        uid: Optional[int],
        now: str,
    ) -> int:
        odd = round(max(1.01, float(bet["user_odd"])), 4)
        stake = round(max(0.05, float(bet.get("stake_units") or 1.0)), 3)
        pick_key = str(bet["pick_key"]) if bet.get("pick_key") else None
        parlay_group_id = str(bet["parlay_group_id"]) if bet.get("parlay_group_id") else None
        parlay_title = str(bet["parlay_title"]) if bet.get("parlay_title") else None
        raw_spec = bet.get("spec")
        if isinstance(raw_spec, dict):
            spec_str: Optional[str] = json.dumps(raw_spec, ensure_ascii=False)
        elif raw_spec is not None:
            spec_str = str(raw_spec)
        else:
            spec_str = None

        params = (
            uid, str(bet["sport"]), str(bet["league"]), int(bet["match_id"]),
            str(bet["home_team"]), str(bet["away_team"]), str(bet["match_date"]),
            str(bet["category"]), str(bet["market"]), str(bet["selection"]),
            pick_key, spec_str, parlay_group_id, parlay_title, odd, stake, now,
        )
        if self.is_postgres:
            cur = tx.execute(
                """
                INSERT INTO user_bets
                (user_id, sport, league, match_id, home_team, away_team, match_date,
                 category, market, selection, pick_key, spec, parlay_group_id, parlay_title,
                 user_odd, stake_units, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?)
                RETURNING id
                """,
                params,
            )
            row = cur.fetchone()
            return int(row["id"]) if row else 0
        cur = tx.execute(
            """
            INSERT INTO user_bets
            (user_id, sport, league, match_id, home_team, away_team, match_date,
             category, market, selection, pick_key, spec, parlay_group_id, parlay_title,
             user_odd, stake_units, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?)
            """,
            params,
        )
        return int(cur.lastrowid or 0)

    def add_user_bet(self, bet: Dict[str, Any], user_id: Optional[int] = None) -> int:
        now = datetime.now(timezone.utc).isoformat()
        raw_uid = user_id if user_id is not None else bet.get("user_id")
        uid = int(raw_uid) if raw_uid is not None else None
        parlay_group_id = str(bet["parlay_group_id"]) if bet.get("parlay_group_id") else None
        pick_key = str(bet["pick_key"]) if bet.get("pick_key") else None
        selection = str(bet["selection"]).strip()

        # Deduplicate pending single bets for the same user/sport/match/(pick_key or selection)
        if not parlay_group_id:
            with self._tx() as tx:
                if uid is not None:
                    if pick_key:
                        dup = tx.execute(
                            "SELECT id FROM user_bets WHERE user_id=? AND sport=? AND match_id=? "
                            "AND parlay_group_id IS NULL AND status='pending' AND pick_key=? LIMIT 1",
                            (uid, str(bet["sport"]), int(bet["match_id"]), pick_key),
                        ).fetchone()
                    else:
                        dup = tx.execute(
                            "SELECT id FROM user_bets WHERE user_id=? AND sport=? AND match_id=? "
                            "AND parlay_group_id IS NULL AND status='pending' AND LOWER(selection)=LOWER(?) LIMIT 1",
                            (uid, str(bet["sport"]), int(bet["match_id"]), selection),
                        ).fetchone()
                else:
                    dup = tx.execute(
                        "SELECT id FROM user_bets WHERE user_id IS NULL AND sport=? AND match_id=? "
                        "AND parlay_group_id IS NULL AND status='pending' AND LOWER(selection)=LOWER(?) LIMIT 1",
                        (str(bet["sport"]), int(bet["match_id"]), selection),
                    ).fetchone()
                if dup is not None:
                    return int(dup["id"] if isinstance(dup, dict) else dup[0])
                return self._insert_user_bet_tx(tx, bet, uid, now)

        with self._tx() as tx:
            return self._insert_user_bet_tx(tx, bet, uid, now)

    def add_user_parlay(
        self,
        user_id: int,
        title: str,
        stake_units: float,
        legs: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        group_id = f"parlay_{uuid.uuid4().hex[:12]}"
        now = datetime.now(timezone.utc).isoformat()
        ids: List[int] = []
        # Atomic transaction: either all legs are inserted or none
        with self._tx() as tx:
            for leg in legs:
                bet_payload = {
                    **leg,
                    "stake_units": stake_units,
                    "parlay_group_id": group_id,
                    "parlay_title": title,
                }
                ids.append(self._insert_user_bet_tx(tx, bet_payload, int(user_id), now))
        return {"parlay_group_id": group_id, "ids": ids, "ok": True}

    def delete_user_parlay(self, parlay_group_id: str, user_id: int) -> bool:
        with self._tx() as tx:
            cur = tx.execute(
                "DELETE FROM user_bets WHERE parlay_group_id=? AND user_id=?",
                (str(parlay_group_id), int(user_id)),
            )
            return cur.rowcount > 0

    def due_pending_user_bets(
        self,
        grace_hours: float = 1.4,
        user_id: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        cutoff = datetime.now(timezone.utc) - timedelta(hours=grace_hours)
        if user_id is not None:
            rows = self._fetchall(
                "SELECT * FROM user_bets WHERE status='pending' AND user_id=?",
                (int(user_id),),
            )
        else:
            rows = self._fetchall("SELECT * FROM user_bets WHERE status='pending'")
        due = []
        for r in rows:
            try:
                d = datetime.fromisoformat(str(r["match_date"]).replace("Z", "+00:00"))
                if d.tzinfo is None:
                    d = d.replace(tzinfo=timezone.utc)
            except ValueError:
                continue
            if d <= cutoff:
                due.append(dict(r))
        return due

    def find_settled_pick_for_user_bet(
        self,
        sport: str,
        match_id: int,
        pick_key: Optional[str],
        selection: str,
    ) -> Optional[Dict[str, Any]]:
        rows = self._fetchall(
            "SELECT status, result_note, closing_market_odds, pick_key, selection "
            "FROM picks WHERE sport=? AND match_id=? AND status IN ('won', 'lost', 'void')",
            (str(sport), int(match_id)),
        )
        if not rows:
            return None
        if pick_key:
            for r in rows:
                if str(r.get("pick_key") or "") == str(pick_key):
                    return dict(r)
        norm_sel = (selection or "").strip().lower()
        if norm_sel:
            for r in rows:
                if str(r.get("selection") or "").strip().lower() == norm_sel:
                    return dict(r)
        return None

    def settle_user_bet(
        self,
        bet_id: int,
        status: str,
        closing_odd: Optional[float] = None,
        result_note: Optional[str] = None,
        user_id: Optional[int] = None,
    ) -> bool:
        st = str(status).lower()
        if st not in ("won", "lost", "void"):
            return False
        if user_id is not None:
            rows = self._fetchall(
                "SELECT * FROM user_bets WHERE id=? AND user_id=?",
                (int(bet_id), int(user_id)),
            )
        else:
            rows = self._fetchall("SELECT * FROM user_bets WHERE id=?", (int(bet_id),))
        if not rows:
            return False
        row = dict(rows[0])
        odd = float(row["user_odd"])
        stake = float(row["stake_units"])
        profit = round(stake * (odd - 1.0), 3) if st == "won" else (-round(stake, 3) if st == "lost" else 0.0)
        clv = compute_clv_pct(odd, closing_odd) if closing_odd is not None else row.get("clv_pct")
        note = result_note if result_note is not None else row.get("result_note")
        now = datetime.now(timezone.utc).isoformat()
        with self._tx() as tx:
            if user_id is not None:
                cur = tx.execute(
                    "UPDATE user_bets SET status=?, profit_units=?, closing_odd=?, clv_pct=?, result_note=?, settled_at=? "
                    "WHERE id=? AND user_id=?",
                    (st, profit, closing_odd if closing_odd is not None else row.get("closing_odd"), clv, note, now, int(bet_id), int(user_id)),
                )
            else:
                cur = tx.execute(
                    "UPDATE user_bets SET status=?, profit_units=?, closing_odd=?, clv_pct=?, result_note=?, settled_at=? WHERE id=?",
                    (st, profit, closing_odd if closing_odd is not None else row.get("closing_odd"), clv, note, now, int(bet_id)),
                )
            return cur.rowcount > 0

    def delete_user_bet(self, bet_id: int, user_id: Optional[int] = None) -> bool:
        with self._tx() as tx:
            if user_id is not None:
                cur = tx.execute(
                    "DELETE FROM user_bets WHERE id=? AND user_id=?",
                    (int(bet_id), int(user_id)),
                )
            else:
                cur = tx.execute("DELETE FROM user_bets WHERE id=?", (int(bet_id),))
            return cur.rowcount > 0

    def list_user_bets(self, limit: int = 100, user_id: Optional[int] = None) -> List[Dict[str, Any]]:
        if user_id is not None:
            rows = self._fetchall(
                "SELECT * FROM user_bets WHERE user_id=? ORDER BY created_at DESC, id DESC LIMIT ?",
                (int(user_id), int(limit)),
            )
        else:
            rows = self._fetchall(
                "SELECT * FROM user_bets ORDER BY created_at DESC, id DESC LIMIT ?",
                (int(limit),),
            )
        return [dict(r) for r in rows]

    def get_user_tracker_summary(
        self,
        user_id: Optional[int] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> Dict[str, Any]:
        bets = self.list_user_bets(limit=1000, user_id=user_id)
        singles = [b for b in bets if not b.get("parlay_group_id")]
        parlay_groups: Dict[str, List[Dict[str, Any]]] = {}
        for b in bets:
            gid = b.get("parlay_group_id")
            if gid:
                parlay_groups.setdefault(str(gid), []).append(b)

        # Consolidate parlays at ticket level so stakes/profits aren't multiplied per leg
        parlays_summary: List[Dict[str, Any]] = []
        for gid, legs_rows in parlay_groups.items():
            statuses = [str(x.get("status") or "pending").lower() for x in legs_rows]
            if any(s == "lost" for s in statuses):
                p_status = "lost"
            elif all(s == "void" for s in statuses):
                p_status = "void"
            elif all(s in ("won", "void") for s in statuses) and any(s == "won" for s in statuses):
                p_status = "won"
            else:
                p_status = "pending"

            stake_u = float(legs_rows[0].get("stake_units") or 1.0)
            active_odds = [float(x["user_odd"]) for x in legs_rows if str(x.get("status")) != "void"]
            comb_odd = 1.0
            for o in active_odds:
                comb_odd *= o
            comb_odd = round(comb_odd if active_odds else 1.0, 2)

            if p_status == "won":
                net_p: Optional[float] = round(stake_u * (comb_odd - 1.0), 3)
            elif p_status == "lost":
                net_p = -round(stake_u, 3)
            elif p_status == "void":
                net_p = 0.0
            else:
                net_p = None

            parlays_summary.append({
                "parlay_group_id": gid,
                "title": legs_rows[0].get("parlay_title") or f"Parlay ({len(legs_rows)} selecciones)",
                "stake_units": stake_u,
                "combined_odd": comb_odd,
                "status": p_status,
                "profit_units": net_p,
                "created_at": legs_rows[0].get("created_at"),
                "legs": legs_rows,
            })

        graded_singles = [b for b in singles if b["status"] in ("won", "lost")]
        graded_parlays = [p for p in parlays_summary if p["status"] in ("won", "lost")]
        won = sum(1 for b in graded_singles if b["status"] == "won") + sum(1 for p in graded_parlays if p["status"] == "won")
        lost = sum(1 for b in graded_singles if b["status"] == "lost") + sum(1 for p in graded_parlays if p["status"] == "lost")
        pending = sum(1 for b in singles if b["status"] == "pending") + sum(1 for p in parlays_summary if p["status"] == "pending")
        graded_count = len(graded_singles) + len(graded_parlays)
        staked = sum(float(b["stake_units"]) for b in graded_singles) + sum(float(p["stake_units"]) for p in graded_parlays)
        profit = sum(float(b.get("profit_units") or 0.0) for b in graded_singles) + sum(float(p.get("profit_units") or 0.0) for p in graded_parlays)
        clvs = [float(b["clv_pct"]) for b in bets if b.get("clv_pct") is not None]

        safe_offset = max(0, int(offset))
        safe_limit = max(1, min(500, int(limit)))

        return {
            "summary": {
                "total": len(singles) + len(parlays_summary),
                "won": won,
                "lost": lost,
                "pending": pending,
                "hit_rate": round((won / graded_count) * 100.0, 1) if graded_count else None,
                "staked_units": round(staked, 2),
                "net_units": round(profit, 2),
                "roi_pct": round((profit / staked) * 100.0, 1) if staked > 0 else None,
                "avg_clv_pct": round(sum(clvs) / len(clvs), 2) if clvs else None,
                "clv_sample_size": len(clvs),
            },
            "bets": bets[safe_offset : safe_offset + safe_limit],
            "total_bets_count": len(bets),
            "parlays": parlays_summary,
        }
