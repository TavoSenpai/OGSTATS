"""Timezone utilities for multi-user, UTC-first date projection."""

from datetime import date, datetime, timezone
from typing import Optional
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def canonical_tz_name(tz_name: Optional[str] = None) -> str:
    """Returns a valid IANA timezone name, or 'Local' to use the server's local OS timezone."""
    if tz_name:
        cleaned = tz_name.strip()
        if cleaned and cleaned != "Local":
            try:
                ZoneInfo(cleaned)
                return cleaned
            except (ZoneInfoNotFoundError, Exception):
                pass
    try:
        local_tz = datetime.now().astimezone().tzinfo
        key = getattr(local_tz, "key", None)
        if key:
            ZoneInfo(key)
            return key
    except Exception:
        pass
    return "Local"


def resolve_timezone(tz_name: Optional[str] = None) -> timezone | ZoneInfo:
    """Resolves an IANA timezone string to a tzinfo object safely (falls back to OS local tz)."""
    if tz_name:
        cleaned = tz_name.strip()
        if cleaned and cleaned != "Local":
            try:
                return ZoneInfo(cleaned)
            except (ZoneInfoNotFoundError, Exception):
                pass
    try:
        local_tz = datetime.now().astimezone().tzinfo
        if local_tz is not None:
            return local_tz
    except Exception:
        pass
    return timezone.utc


def user_today(tz_name: Optional[str] = None) -> date:
    """Returns today's calendar date in the user's requested timezone."""
    tz = resolve_timezone(tz_name)
    return datetime.now(timezone.utc).astimezone(tz).date()


def utc_iso_to_user_date(iso_str: str, tz_name: Optional[str] = None) -> date:
    """Converts an ISO-8601 UTC timestamp to the calendar date in the user's timezone."""
    cleaned = iso_str.strip()
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    dt = datetime.fromisoformat(cleaned)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    tz = resolve_timezone(tz_name)
    return dt.astimezone(tz).date()


def utc_iso_to_user_time(iso_str: str, tz_name: Optional[str] = None) -> str:
    """Converts an ISO-8601 UTC timestamp to local HH:MM string in the user's timezone."""
    if not iso_str or not str(iso_str).strip():
        return ""
    try:
        cleaned = str(iso_str).strip()
        if cleaned.endswith("Z"):
            cleaned = cleaned[:-1] + "+00:00"
        dt = datetime.fromisoformat(cleaned)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        tz = resolve_timezone(tz_name)
        return dt.astimezone(tz).strftime("%H:%M")
    except Exception:
        return ""
