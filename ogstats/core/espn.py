"""Shared ESPN API client helpers with resilient host fallback and browser headers."""

import asyncio
from typing import Any, Dict, List, Optional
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


_LEAGUE_LOGO_FALLBACK: Dict[str, str] = {
    "NBA": "https://a.espncdn.com/i/teamlogos/leagues/500/nba.png",
    "PL": "https://a.espncdn.com/i/leaguelogos/soccer/500-dark/23.png",
    "CL": "https://a.espncdn.com/i/leaguelogos/soccer/500-dark/2.png",
    "EL": "https://a.espncdn.com/i/leaguelogos/soccer/500-dark/2310.png",
    "ECL": "https://a.espncdn.com/i/leaguelogos/soccer/500-dark/20296.png",
    "PD": "https://a.espncdn.com/i/leaguelogos/soccer/500-dark/15.png",
    "SA": "https://a.espncdn.com/i/leaguelogos/soccer/500-dark/12.png",
    "BL1": "https://a.espncdn.com/i/leaguelogos/soccer/500-dark/10.png",
    "FL1": "https://a.espncdn.com/i/leaguelogos/soccer/500-dark/9.png",
    "DED": "https://a.espncdn.com/i/leaguelogos/soccer/500-dark/11.png",
    "PPL": "https://a.espncdn.com/i/leaguelogos/soccer/500-dark/14.png",
    "MX": "https://a.espncdn.com/i/leaguelogos/soccer/500-dark/22.png",
}


def extract_espn_logo(obj: Optional[Dict[str, Any]], prefer_dark: bool = True) -> Optional[str]:
    """Extract the best dark-mode-friendly logo URL from an ESPN team/league object."""
    if not isinstance(obj, dict):
        return None

    logos = obj.get("logos")
    if isinstance(logos, list) and logos:
        candidates: List[tuple[int, str]] = []
        for idx, item in enumerate(logos):
            if not isinstance(item, dict):
                continue
            href = item.get("href")
            if not isinstance(href, str) or not href.strip():
                continue
            rel_raw = item.get("rel") or []
            rels = {str(r).lower() for r in rel_raw} if isinstance(rel_raw, list) else {str(rel_raw).lower()}
            if prefer_dark:
                if "full" in rels and "dark" in rels:
                    rank = 0
                elif "dark" in rels:
                    rank = 1
                elif "full" in rels or "default" in rels:
                    rank = 2
                else:
                    rank = 3 + idx
            else:
                if "full" in rels and "default" in rels and "dark" not in rels:
                    rank = 0
                elif ("default" in rels or "full" in rels) and "dark" not in rels:
                    rank = 1
                else:
                    rank = 2 + idx
            candidates.append((rank, href.strip()))
        if candidates:
            candidates.sort(key=lambda pair: pair[0])
            return candidates[0][1]

    for key in ("logo", "crest", "emblem"):
        val = obj.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
        if isinstance(val, dict):
            href = val.get("href")
            if isinstance(href, str) and href.strip():
                return href.strip()

    return None


def get_league_logo_url(
    league_code: Optional[str],
    leagues_payload: Optional[List[Dict[str, Any]]] = None,
) -> Optional[str]:
    """Extract league logo from ESPN scoreboard `leagues` payload or fall back to standard ESPN CDN."""
    if isinstance(leagues_payload, list) and leagues_payload:
        extracted = extract_espn_logo(leagues_payload[0], prefer_dark=True)
        if extracted:
            return extracted
    code = (league_code or "").strip().upper()
    return _LEAGUE_LOGO_FALLBACK.get(code)
