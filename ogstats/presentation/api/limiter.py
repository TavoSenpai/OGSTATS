"""Application-wide SlowAPI rate limiter (Redis-backed when REDIS_URL is set, in-memory otherwise)."""

from slowapi import Limiter
from slowapi.util import get_remote_address

from ogstats.core.config import settings

limiter = Limiter(
    key_func=get_remote_address,
    default_limits=[settings.RATE_LIMIT_DEFAULT],
    storage_uri=settings.REDIS_URL or "memory://",
)
