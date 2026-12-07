"""Compatibility ASGI entrypoint forwarding to the Clean Architecture presentation layer."""

from ogstats.presentation.api.app import app

__all__ = ["app"]
