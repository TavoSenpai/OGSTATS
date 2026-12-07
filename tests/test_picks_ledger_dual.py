"""PicksLedger dual-backend tests (SQLite behaviour + PostgreSQL URL handling, no live PG required)."""

from ogstats.infrastructure.repositories.picks_ledger import PicksLedger, normalize_database_url


def _picks():
    return [
        {"id": "p1", "category": "Goles", "market": "Over 2.5", "selection": "Más de 2.5", "probability": 0.62, "fair_odd": 1.61},
        {"id": "p2", "category": "BTTS", "market": "BTTS", "selection": "Sí", "probability": 0.58, "fair_odd": 1.72},
    ]


def test_normalize_database_url_scheme_and_ssl():
    assert normalize_database_url("postgres://u:p@db.neon.tech/app") == "postgresql://u:p@db.neon.tech/app?sslmode=require"
    assert normalize_database_url("postgresql://u:p@localhost:5432/app") == "postgresql://u:p@localhost:5432/app"
    assert normalize_database_url("postgresql://u:p@host/app?sslmode=disable").endswith("sslmode=disable")


def test_sqlite_backend_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://ignored@example.com/db")
    ledger = PicksLedger(db_path=tmp_path / "ledger.db")  # explicit db_path forces SQLite
    assert ledger.is_postgres is False

    assert ledger.record_match_picks("football", "PL", 1, "A", "B", "2026-01-01T12:00:00Z", _picks()) == 2
    assert ledger.record_match_picks("football", "PL", 1, "A", "B", "2026-01-01T12:00:00Z", _picks()) == 0
    assert ledger.has_match("football", 1) is True

    stored = ledger.get_match_picks("football", 1)
    assert len(stored) == 2 and stored[0]["status"] == "pending"

    assert len(ledger.due_pending()) == 2
    ledger.set_result(stored[0]["id"], "won", "ok")
    report = ledger.build_report()
    assert report["summary"]["total"] == 2 and report["summary"]["won"] == 1
