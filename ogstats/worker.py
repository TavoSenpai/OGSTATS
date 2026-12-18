"""Decoupled worker / cron entrypoint: capture pre-match picks and settle due picks outside the HTTP cycle.

Usage:
    python -m ogstats.worker --task [all|capture|settle] [--days-ahead 1] [--dry-run]

Exit codes: 0 = finished (partial provider blocks are reported in the JSON log, not as failures),
1 = fatal DB/config error.
"""

import argparse
import asyncio
import json
import sys
import time
from datetime import timedelta
from typing import Any, Dict, List, Optional

from ogstats.core.config import LEAGUE_CATALOG, get_current_local_date


def _deps():
    # Imported lazily so ``--help`` / ``--dry-run`` never touch the DB or build services.
    from ogstats.presentation.api import dependencies

    return dependencies


async def run_capture(days_ahead: int = 1, concurrency: int = 2, delay_sec: float = 0.35) -> Dict[str, int]:
    """Snapshot pre-match picks for today..today+days_ahead across all football leagues and NBA."""
    deps = _deps()
    today = get_current_local_date()
    end = today + timedelta(days=max(0, days_ahead))
    sem = asyncio.Semaphore(max(1, concurrency))

    async def one(code: str) -> int:
        async with sem:
            try:
                data = await deps.analysis_service.get_league_predictions(
                    code, include_absences=True, from_date=today, to_date=end
                )
                return sum(1 for m in data["matches"] if m["status_state"] == "pre")
            except Exception:
                return 0
            finally:
                if delay_sec > 0:
                    await asyncio.sleep(delay_sec)  # keep the slot briefly to avoid provider 403s

    counts = await asyncio.gather(*[one(code) for code in LEAGUE_CATALOG])
    try:
        nba = await deps.nba_service.get_games(from_date=today, to_date=end)
        nba_n = sum(1 for g in nba["games"] if g["state"] == "pre")
    except Exception:
        nba_n = 0

    return {
        "football_matches_seen": sum(counts),
        "nba_games_seen": nba_n,
        "ledger_total": deps.picks_ledger.build_report()["summary"]["total"],
    }


async def run_settle() -> Dict[str, Any]:
    """Settle every due pending pick and refresh the conviction meta-model if eligible."""
    deps = _deps()
    res = await deps.settlement_service.settle_due()
    try:
        from ogstats.engines.conviction_model import train_conviction_model

        rows = deps.picks_ledger.get_settled_for_conviction()
        train_res = train_conviction_model(rows)
        res["conviction_model"] = {
            "activated": train_res.activated,
            "n": train_res.n,
            "reason": train_res.reason,
            "model_type": train_res.model_type,
            "model_brier": train_res.model_brier,
            "base_brier": train_res.base_brier,
        }
    except Exception:
        pass
    return res


async def run_all(days_ahead: int = 1) -> Dict[str, Any]:
    started = time.time()
    settle = await run_settle()
    capture = await run_capture(days_ahead=days_ahead)
    return {
        "task": "all",
        "duration_sec": round(time.time() - started, 2),
        "settle": settle,
        "capture": capture,
    }


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m ogstats.worker",
        description="OGSTATS worker: capture pre-match picks and settle due picks (cron-friendly).",
    )
    parser.add_argument("--task", choices=["all", "capture", "settle"], default="all", help="Task to run (default: all)")
    parser.add_argument("--days-ahead", type=int, default=1, help="Days ahead to capture, including today (default: 1)")
    parser.add_argument("--concurrency", type=int, default=2, help="Concurrent league requests (default: 2)")
    parser.add_argument("--delay-sec", type=float, default=0.35, help="Pause per league slot in seconds (default: 0.35)")
    parser.add_argument("--dry-run", action="store_true", help="Print the execution plan without hitting DB or providers")
    return parser


def _emit(payload: Dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(payload, ensure_ascii=False, default=str) + "\n")
    sys.stdout.flush()


async def _run(args: argparse.Namespace) -> Dict[str, Any]:
    started = time.time()
    if args.task == "settle":
        result: Dict[str, Any] = {"settle": await run_settle()}
    elif args.task == "capture":
        result = {"capture": await run_capture(args.days_ahead, args.concurrency, args.delay_sec)}
    else:
        settle = await run_settle()
        capture = await run_capture(args.days_ahead, args.concurrency, args.delay_sec)
        result = {"settle": settle, "capture": capture}
    return {"task": args.task, "ok": True, "duration_sec": round(time.time() - started, 2), **result}


def main(argv: Optional[List[str]] = None) -> int:
    args = _build_parser().parse_args(argv)

    if args.dry_run:
        _emit({
            "task": args.task,
            "dry_run": True,
            "days_ahead": args.days_ahead,
            "concurrency": args.concurrency,
            "delay_sec": args.delay_sec,
            "leagues": list(LEAGUE_CATALOG.keys()),
            "steps": ["settle"] * (args.task in ("all", "settle")) + ["capture"] * (args.task in ("all", "capture")),
        })
        return 0

    try:
        _emit(asyncio.run(_run(args)))
        return 0
    except Exception as exc:  # fatal DB / config error
        _emit({"task": args.task, "ok": False, "error": f"{type(exc).__name__}: {exc}"})
        return 1
    finally:
        try:
            ledger = _deps().picks_ledger
            if hasattr(ledger, "close"):
                ledger.close()
        except Exception:
            pass


if __name__ == "__main__":
    sys.exit(main())
