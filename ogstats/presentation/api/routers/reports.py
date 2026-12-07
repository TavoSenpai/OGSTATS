"""Pick performance reports: capture, settle, and aggregate in-app statistics."""

import hmac
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query

from ogstats.core.config import settings
from ogstats.presentation.api.dependencies import picks_ledger, settlement_service
from ogstats.worker import run_capture

router = APIRouter(prefix="/api/reports", tags=["Reportes de Picks"])


def require_admin_token(
    x_admin_token: Optional[str] = Header(default=None, alias="X-Admin-Token"),
) -> None:
    """Fail-closed admin authentication for mutation endpoints."""
    expected = (settings.ADMIN_TOKEN or "").strip()
    if not expected:
        raise HTTPException(
            status_code=503,
            detail="Admin endpoints disabled: ADMIN_TOKEN is not configured",
        )
    provided = (x_admin_token or "").strip()
    if not provided or not hmac.compare_digest(
        provided.encode("utf-8"), expected.encode("utf-8")
    ):
        raise HTTPException(status_code=401, detail="Invalid or missing X-Admin-Token")


@router.get("/picks")
async def picks_report(
    sport: Optional[str] = Query(None, description="football | nba"),
    league: Optional[str] = None,
    days: Optional[int] = Query(None, ge=1, le=3650),
    auto_settle: bool = True,
):
    # AUTO_SETTLE_ON_READ=false (cron-driven production) keeps `settlement: null` without calling the provider.
    settled = await settlement_service.settle_due() if (auto_settle and settings.AUTO_SETTLE_ON_READ) else None
    report = picks_ledger.build_report(sport, league, days)
    report["settlement"] = settled
    return report


@router.post("/settle", dependencies=[Depends(require_admin_token)])
async def settle_picks():
    return await settlement_service.settle_due()


@router.post("/capture", dependencies=[Depends(require_admin_token)])
async def capture_today_picks():
    """Snapshots pre-match picks for today + tomorrow across all football leagues and NBA."""
    return await run_capture(days_ahead=1, concurrency=3, delay_sec=0.0)
