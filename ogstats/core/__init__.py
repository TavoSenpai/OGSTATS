"""Core configuration, constants, and cross-cutting utilities for OGSTATS."""

from .config import settings, LEAGUE_CATALOG, LeagueMetadata, get_current_local_date

__all__ = ["settings", "LEAGUE_CATALOG", "LeagueMetadata", "get_current_local_date"]
