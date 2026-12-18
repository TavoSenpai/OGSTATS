"""Google OAuth ID token verification and HttpOnly JWT session helpers."""

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

import jwt
from fastapi import Depends, HTTPException, Request, Response
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token as google_id_token

from ogstats.core.config import settings

picks_ledger: Any = None

SESSION_COOKIE_NAME = "ogstats_session"
_GOOGLE_ISSUERS = ("accounts.google.com", "https://accounts.google.com")


def _cookie_params() -> Dict[str, Any]:
    raw_ss = (settings.AUTH_COOKIE_SAMESITE or "lax").strip().lower()
    samesite = raw_ss if raw_ss in ("lax", "strict", "none") else "lax"
    secure = bool(settings.is_production or samesite == "none")
    return {"httponly": True, "secure": secure, "samesite": samesite, "path": "/"}


def require_auth_config() -> tuple[str, str]:
    google_client_id = (settings.GOOGLE_CLIENT_ID or "").strip()
    jwt_secret = (settings.AUTH_JWT_SECRET or "").strip()
    if not google_client_id or not jwt_secret:
        raise HTTPException(
            status_code=503,
            detail="Google authentication is not configured on the server",
        )
    return google_client_id, jwt_secret


def verify_google_id_token(credential: str) -> Dict[str, Any]:
    google_client_id, _ = require_auth_config()
    token = (credential or "").strip()
    if not token:
        raise HTTPException(status_code=400, detail="Missing Google credential")
    try:
        info = google_id_token.verify_oauth2_token(
            token,
            google_requests.Request(),
            audience=google_client_id,
        )
    except Exception as exc:
        raise HTTPException(status_code=401, detail="Invalid Google credential") from exc

    if info.get("iss") not in _GOOGLE_ISSUERS:
        raise HTTPException(status_code=401, detail="Invalid Google token issuer")
    if not info.get("email_verified"):
        raise HTTPException(status_code=401, detail="Google email is not verified")
    if not info.get("sub") or not info.get("email"):
        raise HTTPException(status_code=401, detail="Incomplete Google profile claims")

    return {
        "google_sub": str(info["sub"]),
        "email": str(info["email"]).strip().lower(),
        "name": info.get("name"),
        "avatar_url": info.get("picture"),
    }


def create_session_token(user: Dict[str, Any]) -> str:
    _, jwt_secret = require_auth_config()
    now = datetime.now(timezone.utc)
    ttl_days = max(1, int(settings.AUTH_SESSION_DAYS or 14))
    payload = {
        "sub": str(user["id"]),
        "email": str(user["email"]),
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(days=ttl_days)).timestamp()),
    }
    encoded = jwt.encode(payload, jwt_secret, algorithm="HS256")
    return encoded if isinstance(encoded, str) else encoded.decode("utf-8")


def decode_session_token(token: str) -> Optional[Dict[str, Any]]:
    jwt_secret = (settings.AUTH_JWT_SECRET or "").strip()
    if not jwt_secret or not token:
        return None
    try:
        return jwt.decode(token, jwt_secret, algorithms=["HS256"])
    except jwt.PyJWTError:
        return None


def set_session_cookie(response: Response, token: str) -> None:
    ttl_days = max(1, int(settings.AUTH_SESSION_DAYS or 14))
    params = _cookie_params()
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        max_age=ttl_days * 86400,
        **params,
    )


def clear_session_cookie(response: Response) -> None:
    params = _cookie_params()
    response.delete_cookie(key=SESSION_COOKIE_NAME, **params)


def public_user_dict(user: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "id": int(user["id"]),
        "email": user["email"],
        "name": user.get("name"),
        "avatar_url": user.get("avatar_url"),
        "provider": user.get("provider", "google"),
    }


def get_optional_user(request: Request) -> Optional[Dict[str, Any]]:
    token = (request.cookies.get(SESSION_COOKIE_NAME) or "").strip()
    if not token:
        return None
    claims = decode_session_token(token)
    if not claims or not claims.get("sub"):
        return None
    try:
        uid = int(claims["sub"])
    except (TypeError, ValueError):
        return None
    ledger = picks_ledger
    if ledger is None:
        from ogstats.presentation.api.dependencies import picks_ledger as dep_ledger

        ledger = dep_ledger
    user = ledger.get_user_by_id(uid)
    if not user:
        return None
    return public_user_dict(user)


def get_current_user(
    user: Optional[Dict[str, Any]] = Depends(get_optional_user),
) -> Dict[str, Any]:
    if user is None:
        raise HTTPException(status_code=401, detail="Authentication required")
    return user
