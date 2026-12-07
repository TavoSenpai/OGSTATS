"""FastAPI routers registry."""

from . import health, leagues, matches, players, simulator

__all__ = ["health", "leagues", "matches", "players", "simulator"]
