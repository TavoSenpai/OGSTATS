"""Authentication endpoints: Google Sign-In, current session check, and logout."""

import asyncio
from typing import Optional

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field

from ogstats.core.auth import (
    clear_session_cookie,
    create_session_token,
    get_optional_user,
    public_user_dict,
    set_session_cookie,
    verify_google_id_token,
)
from ogstats.core.config import settings
from ogstats.presentation.api.dependencies import picks_ledger
from ogstats.presentation.api.limiter import limiter

router = APIRouter(prefix="/api/auth", tags=["Autenticación"])


class GoogleLoginRequest(BaseModel):
    credential: str = Field(..., min_length=10, max_length=8192)


@router.post("/google")
@limiter.limit(settings.RATE_LIMIT_HEAVY)
async def google_login(
    request: Request,
    payload: GoogleLoginRequest,
    response: Response,
):
    profile = await asyncio.to_thread(verify_google_id_token, payload.credential)
    user = picks_ledger.upsert_google_user(
        google_sub=profile["google_sub"],
        email=profile["email"],
        name=profile.get("name"),
        avatar_url=profile.get("avatar_url"),
    )
    token = create_session_token(user)
    set_session_cookie(response, token)
    return {"ok": True, "user": public_user_dict(user)}


@router.get("/me")
async def auth_me(user: Optional[dict] = Depends(get_optional_user)):
    return {
        "authenticated": user is not None,
        "user": user,
    }


@router.post("/logout")
async def logout(response: Response):
    clear_session_cookie(response)
    return {"ok": True}
