"""Pick performance reports: capture, settle, and aggregate in-app statistics."""

import hmac
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from pydantic import BaseModel, Field

from ogstats.core.auth import get_current_user
from ogstats.core.config import settings
from ogstats.presentation.api.dependencies import picks_ledger, settlement_service
from ogstats.worker import run_capture

router = APIRouter(prefix="/api/reports", tags=["Reportes de Picks"])


def require_admin_token(
    x_admin_token: Optional[str] = Header(default=None, alias="X-Admin-Token"),
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
) -> None:
    """Fail-closed admin authentication accepting X-Admin-Token or Authorization: Bearer <token>."""
    expected = (settings.ADMIN_TOKEN or "").strip()
    if not expected:
        raise HTTPException(
            status_code=503,
            detail="Admin endpoints disabled: ADMIN_TOKEN is not configured",
        )
    provided = (x_admin_token or "").strip()
    if not provided and authorization:
        auth_raw = authorization.strip()
        if auth_raw.lower().startswith("bearer "):
            provided = auth_raw[7:].strip()
    if not provided or not hmac.compare_digest(
        provided.encode("utf-8"), expected.encode("utf-8")
    ):
        raise HTTPException(status_code=401, detail="Invalid or missing admin token")


@router.get("/picks")
async def picks_report(
    sport: Optional[str] = Query(None, description="football | nba"),
    league: Optional[str] = None,
    days: Optional[int] = Query(None, ge=1, le=3650),
    auto_settle: bool = True,
    published_only: bool = Query(True, description="Exclude shadow-mode picks from published metrics"),
    include_shadow: Optional[bool] = Query(None, description="Include shadow/pruned picks (overrides published_only when set)"),
):
    # AUTO_SETTLE_ON_READ=false (cron-driven production) keeps `settlement: null` without calling the provider.
    settled = await settlement_service.settle_due() if (auto_settle and settings.AUTO_SETTLE_ON_READ) else None
    effective_published_only = (not include_shadow) if include_shadow is not None else published_only
    report = picks_ledger.build_report(sport, league, days, published_only=effective_published_only)
    report["settlement"] = settled
    return report


@router.post("/settle", dependencies=[Depends(require_admin_token)])
async def settle_picks():
    return await settlement_service.settle_due()


@router.post("/capture", dependencies=[Depends(require_admin_token)])
async def capture_today_picks():
    """Snapshots pre-match picks for today + tomorrow across all football leagues and NBA."""
    return await run_capture(days_ahead=1, concurrency=3, delay_sec=0.0)


class UserBetCreate(BaseModel):
    sport: str
    league: str
    match_id: int
    home_team: str
    away_team: str
    match_date: str
    category: str
    market: str
    selection: str
    user_odd: float = Field(..., gt=1.01)
    stake_units: float = Field(1.0, gt=0.05, le=100.0)
    pick_key: Optional[str] = None
    spec: Optional[Dict[str, Any]] = None


class UserBetSettle(BaseModel):
    status: str = Field(..., pattern="^(won|lost|void)$")
    closing_odd: Optional[float] = Field(None, gt=1.01)


class UserParlayCreate(BaseModel):
    title: str = Field(..., min_length=2, max_length=120)
    stake_units: float = Field(1.0, gt=0.05, le=100.0)
    legs: List[UserBetCreate] = Field(..., min_length=2, max_length=6)


@router.get("/tracker")
async def get_user_tracker(
    auto_settle: bool = True,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    user: dict = Depends(get_current_user),
):
    uid = int(user["id"])
    if auto_settle and settings.AUTO_SETTLE_ON_READ:
        await settlement_service.settle_due_user_bets(user_id=uid)
    return picks_ledger.get_user_tracker_summary(user_id=uid, limit=limit, offset=offset)


@router.post("/tracker")
async def add_user_tracker_bet(
    payload: UserBetCreate,
    user: dict = Depends(get_current_user),
):
    bet_id = picks_ledger.add_user_bet(payload.model_dump(), user_id=int(user["id"]))
    return {"id": bet_id, "ok": True}


@router.patch("/tracker/{bet_id}")
async def settle_user_tracker_bet(
    bet_id: int,
    payload: UserBetSettle,
    user: dict = Depends(get_current_user),
):
    ok = picks_ledger.settle_user_bet(
        bet_id,
        payload.status,
        closing_odd=payload.closing_odd,
        user_id=int(user["id"]),
    )
    if not ok:
        raise HTTPException(status_code=404, detail="Bet not found")
    return {"ok": True}


@router.delete("/tracker/{bet_id}")
async def delete_user_tracker_bet(
    bet_id: int,
    user: dict = Depends(get_current_user),
):
    ok = picks_ledger.delete_user_bet(bet_id, user_id=int(user["id"]))
    if not ok:
        raise HTTPException(status_code=404, detail="Bet not found")
    return {"ok": True}


@router.post("/tracker/parlay")
async def add_user_tracker_parlay(
    payload: UserParlayCreate,
    user: dict = Depends(get_current_user),
):
    return picks_ledger.add_user_parlay(
        user_id=int(user["id"]),
        title=payload.title,
        stake_units=payload.stake_units,
        legs=[leg.model_dump() for leg in payload.legs],
    )


@router.delete("/tracker/parlay/{parlay_group_id}")
async def delete_user_tracker_parlay(
    parlay_group_id: str,
    user: dict = Depends(get_current_user),
):
    ok = picks_ledger.delete_user_parlay(parlay_group_id, user_id=int(user["id"]))
    if not ok:
        raise HTTPException(status_code=404, detail="Parlay not found")
    return {"ok": True}
