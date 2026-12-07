"""Shared cache for live sports schedules, standings, and referee assignments.

Dual backend: Upstash/Redis when ``REDIS_URL`` is set, otherwise local SQLite + bounded in-memory L1.
If Redis is configured but unreachable, calls degrade silently to the local fallback.
"""

import json
import os
import sqlite3
import threading
import time
from collections import OrderedDict
from pathlib import Path
from typing import Any, Optional, Tuple

CACHE_DB_PATH = Path(__file__).resolve().parents[3] / "data" / "fixtures_cache.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS cache_entries (
    cache_key TEXT PRIMARY KEY,
    payload TEXT NOT NULL,
    updated_at REAL NOT NULL
);
"""

# Redis retention (EX) in seconds. "Fresh" windows stay controlled by callers via ``max_age_sec``.
STALE_RETENTION_SEC = 86400            # live / today / upcoming schedules: 24h stale fallback
CLOSED_BOXSCORE_TTL_SEC = 604800       # closed boxscores (espn_box:*): 7 days
REDIS_RETRY_COOLDOWN_SEC = 30.0        # skip Redis after a transient failure


def default_ttl_for_key(key: str) -> int:
    """Redis retention by key family (live/future: 24h, closed boxscores: 7d)."""
    if key.startswith("espn_box:"):
        return CLOSED_BOXSCORE_TTL_SEC
    return STALE_RETENTION_SEC


class FixturesCache:
    def __init__(
        self,
        db_path: Optional[Path] = None,
        redis_url: Optional[str] = None,
        key_prefix: str = "ogstats:cache:",
        max_entries: int = 512,
    ) -> None:
        # An explicit db_path (isolated tests) disables Redis unless redis_url is passed explicitly.
        url = redis_url if redis_url is not None else (os.getenv("REDIS_URL", "") if db_path is None else "")
        url = (url or "").strip()

        self.db_path = Path(db_path) if db_path else CACHE_DB_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._conn() as c:
            c.executescript(SCHEMA)

        self.key_prefix = key_prefix
        self.max_entries = max_entries
        self._l1: "OrderedDict[str, Tuple[float, str]]" = OrderedDict()
        self._lock = threading.Lock()
        self._redis: Any = None
        self._redis_down_until = 0.0

        if url:
            try:
                import redis

                self._redis = redis.Redis.from_url(
                    url,
                    decode_responses=True,
                    socket_connect_timeout=2.0,
                    socket_timeout=2.0,
                )
            except Exception:
                self._redis = None

    @property
    def uses_redis(self) -> bool:
        return self._redis is not None

    def _conn(self) -> sqlite3.Connection:
        return sqlite3.connect(self.db_path, timeout=10)

    # ---------- redis helpers (never raise) ----------
    def _redis_ready(self) -> bool:
        return self._redis is not None and time.time() >= self._redis_down_until

    def _redis_failed(self) -> None:
        self._redis_down_until = time.time() + REDIS_RETRY_COOLDOWN_SEC

    def _redis_read(self, key: str) -> Optional[Tuple[float, str]]:
        if not self._redis_ready():
            return None
        try:
            raw = self._redis.get(f"{self.key_prefix}{key}")
        except Exception:
            self._redis_failed()
            return None
        if not raw:
            return None
        try:
            envelope = json.loads(raw)
            return float(envelope["ts"]), json.dumps(envelope["v"])
        except Exception:
            return None

    def _redis_write(self, key: str, serialized_value: str, ts: float, ex: int) -> bool:
        if not self._redis_ready():
            return False
        try:
            envelope = '{"ts": %r, "v": %s}' % (ts, serialized_value)
            self._redis.set(f"{self.key_prefix}{key}", envelope, ex=max(1, int(ex)))
            return True
        except Exception:
            self._redis_failed()
            return False

    # ---------- local fallback (L1 memory + SQLite) ----------
    def _local_read(self, key: str) -> Optional[Tuple[float, str]]:
        with self._lock:
            hit = self._l1.get(key)
            if hit is not None:
                self._l1.move_to_end(key)
                return hit
        with self._conn() as c:
            row = c.execute(
                "SELECT payload, updated_at FROM cache_entries WHERE cache_key=?", (key,)
            ).fetchone()
        if not row:
            return None
        entry = (float(row[1]), row[0])
        self._l1_set(key, entry)
        return entry

    def _l1_set(self, key: str, entry: Tuple[float, str]) -> None:
        with self._lock:
            self._l1[key] = entry
            self._l1.move_to_end(key)
            while len(self._l1) > self.max_entries:
                self._l1.popitem(last=False)

    def _local_write(self, key: str, serialized: str, ts: float) -> None:
        with self._conn() as c:
            c.execute(
                "INSERT OR REPLACE INTO cache_entries (cache_key, payload, updated_at) VALUES (?, ?, ?)",
                (key, serialized, ts),
            )
        self._l1_set(key, (ts, serialized))

    # ---------- public API (unchanged contract) ----------
    def _read(self, key: str) -> Optional[Tuple[float, str]]:
        entry = self._redis_read(key)
        if entry is not None:
            return entry
        return self._local_read(key)

    def _within(self, key: str, max_age_sec: float) -> Any | None:
        entry = self._read(key)
        if not entry:
            return None
        ts, payload_str = entry
        if (time.time() - ts) <= max_age_sec:
            try:
                return json.loads(payload_str)
            except Exception:
                return None
        return None

    def get_fresh(self, key: str, max_age_sec: float) -> Any | None:
        return self._within(key, max_age_sec)

    def get_stale(self, key: str, max_stale_sec: float = 86400.0) -> Any | None:
        return self._within(key, max_stale_sec)

    def put(
        self,
        key: str,
        value: Any,
        ttl_sec: Optional[int] = None,
        stale_ttl_sec: Optional[int] = None,
    ) -> None:
        """Store ``value``. Redis retention (EX) = ``stale_ttl_sec`` > ``ttl_sec`` > default for the key family."""
        try:
            serialized = json.dumps(value)
        except Exception:
            return
        ts = time.time()
        ex = stale_ttl_sec or ttl_sec or default_ttl_for_key(key)
        if self._redis_write(key, serialized, ts, ex):
            self._l1_set(key, (ts, serialized))
            return
        self._local_write(key, serialized, ts)
