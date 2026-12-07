"""Domain and application exceptions for OGSTATS."""


class OGStatsError(Exception):
    """Base exception for OGSTATS domain errors."""


class LeagueNotFoundError(OGStatsError):
    """Raised when a requested competition code is not supported."""


class MatchNotFoundError(OGStatsError):
    """Raised when a match identifier cannot be found."""


class ExternalProviderError(OGStatsError):
    """Raised when an external open sports API fails or times out."""
