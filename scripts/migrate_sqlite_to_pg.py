"""Idempotent migration of the local SQLite picks ledger into PostgreSQL (Neon / Supabase).

Usage:
    python scripts/migrate_sqlite_to_pg.py [--sqlite-path data/picks_ledger.db] [--database-url URL] [--dry-run]

Re-running is safe: existing picks are never duplicated, and picks that are still ``pending`` in
PostgreSQL are promoted when the SQLite copy has already been settled.
"""

import argparse
import json
import os
import sqlite3
import sys
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ogstats.infrastructure.repositories.picks_ledger import (  # noqa: E402
    DB_PATH,
    PG_SCHEMA,
    normalize_database_url,
)

COLUMNS = [
    "sport", "league", "match_id", "home_team", "away_team", "match_date", "pick_key", "category",
    "market", "selection", "probability", "fair_odd", "confidence", "spec", "status", "result_note",
    "created_at", "settled_at",
]

UPSERT_SQL = (
    f"INSERT INTO picks ({', '.join(COLUMNS)}) VALUES ({', '.join(['%s'] * len(COLUMNS))}) "
    "ON CONFLICT (sport, match_id, pick_key) DO UPDATE SET "
    "status = EXCLUDED.status, result_note = EXCLUDED.result_note, settled_at = EXCLUDED.settled_at "
    "WHERE picks.status = 'pending' AND EXCLUDED.status <> 'pending' "
    "RETURNING (xmax = 0) AS inserted"
)


def read_sqlite_rows(sqlite_path: Path) -> List[Dict[str, Any]]:
    if not sqlite_path.is_file():
        raise FileNotFoundError(f"SQLite ledger not found: {sqlite_path}")
    conn = sqlite3.connect(sqlite_path, timeout=10)
    conn.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in conn.execute("SELECT * FROM picks ORDER BY id ASC").fetchall()]
    finally:
        conn.close()


def migrate(sqlite_path: Path, database_url: str, dry_run: bool, batch_size: int = 200) -> Dict[str, int]:
    rows = read_sqlite_rows(sqlite_path)
    summary = {"sqlite_rows": len(rows), "inserted": 0, "updated": 0, "pg_total": 0}
    if dry_run:
        return summary

    import psycopg

    with psycopg.connect(normalize_database_url(database_url)) as conn:
        for statement in PG_SCHEMA.split(";"):
            if statement.strip():
                conn.execute(statement)
        conn.commit()

        for start in range(0, len(rows), batch_size):
            with conn.transaction():
                for row in rows[start:start + batch_size]:
                    values = [row.get(col) for col in COLUMNS]
                    result = conn.execute(UPSERT_SQL, values).fetchone()
                    if result is None:
                        continue  # conflict without promotable change -> untouched
                    if result[0]:
                        summary["inserted"] += 1
                    else:
                        summary["updated"] += 1

        summary["pg_total"] = conn.execute("SELECT COUNT(*) FROM picks").fetchone()[0]
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="Migrate OGSTATS picks ledger from SQLite to PostgreSQL.")
    parser.add_argument("--sqlite-path", default=str(DB_PATH), help="Path to SQLite ledger (default: data/picks_ledger.db)")
    parser.add_argument("--database-url", default=os.getenv("DATABASE_URL", ""), help="PostgreSQL URL (default: env DATABASE_URL)")
    parser.add_argument("--dry-run", action="store_true", help="Read SQLite and report counts without writing to PostgreSQL")
    args = parser.parse_args()

    if not args.dry_run and not args.database_url:
        print("error: --database-url or DATABASE_URL is required (use --dry-run to skip)", file=sys.stderr)
        return 2

    try:
        summary = migrate(Path(args.sqlite_path), args.database_url, args.dry_run)
    except Exception as exc:  # noqa: BLE001 - CLI boundary
        print(f"error: {exc}", file=sys.stderr)
        return 1

    print(json.dumps({"dry_run": args.dry_run, **summary}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
