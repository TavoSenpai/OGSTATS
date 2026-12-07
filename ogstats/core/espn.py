"""Shared ESPN API client helpers with resilient host fallback and browser headers."""

import asyncio
from typing import Optional
import httpx

ESPN_HOSTS = (
    "https://site.web.api.espn.com",
    "https://site.api.espn.com",
)

ESPN_BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json",
}


async def espn_get(
    client: httpx.AsyncClient,
    path: str,
    *,
    sem: Optional[asyncio.Semaphore] = None,
) -> Optional[httpx.Response]:
    """GET an ESPN API path across mirror hosts with browser headers, returning the first HTTP 200."""
    rel = path if path.startswith("/") else f"/{path}"
    last_resp: Optional[httpx.Response] = None
    for host in ESPN_HOSTS:
        url = f"{host}{rel}"
        try:
            if sem is not None:
                async with sem:
                    resp = await client.get(url, headers=ESPN_BROWSER_HEADERS)
            else:
                resp = await client.get(url, headers=ESPN_BROWSER_HEADERS)
            last_resp = resp
            if resp.status_code == 200:
                return resp
            if resp.status_code not in (403, 429, 500, 502, 503, 504):
                return resp
        except Exception:
            continue
    return last_resp
