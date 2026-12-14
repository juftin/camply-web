"""
Provider HTTP transport configuration and cooldown observer hooks.

This module uses only base package dependencies so CLI, standalone, and
distributed worker runtimes share one transport configuration and observability
surface without pulling optional server or monitoring packages into
``camply.providers``.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import ClassVar, Literal

import structlog
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

logger = structlog.getLogger(__name__)

DEFAULT_PROVIDER_MAX_CONCURRENCY = 4
DEFAULT_PROVIDER_MIN_INTERVAL_SECONDS = 0.0
DEFAULT_PROVIDER_MAX_COOLDOWN_SECONDS = 60.0

TransportEventKind = Literal["cooldown_wait"]


class ProviderTransportConfig(BaseSettings):
    """
    Environment-driven configuration for provider cooldown and pacing.

    All settings use the ``CAMPLY_`` environment variable prefix (case-insensitive).
    """

    model_config: ClassVar[SettingsConfigDict] = SettingsConfigDict(
        env_prefix="CAMPLY_",
        case_sensitive=False,
        hide_input_in_errors=True,
    )

    provider_max_concurrency: int = Field(
        default=DEFAULT_PROVIDER_MAX_CONCURRENCY, ge=0
    )
    """Maximum concurrent in-flight HTTP requests per provider (0 disables cap)."""

    provider_min_interval_seconds: float = Field(
        default=DEFAULT_PROVIDER_MIN_INTERVAL_SECONDS, ge=0.0, le=60.0
    )
    """Optional minimum start spacing in seconds between requests to a provider."""

    provider_max_cooldown_seconds: float = Field(
        default=DEFAULT_PROVIDER_MAX_COOLDOWN_SECONDS, gt=0.0, le=600.0
    )
    """Maximum single cooldown wait duration in seconds."""


@dataclass(frozen=True)
class TransportEvent:
    """
    Lightweight, credential-free telemetry event emitted by provider transports.

    Parameters
    ----------
    kind : TransportEventKind
        Event discriminator (``cooldown_wait``).
    provider : str
        Concrete provider class name (e.g., ``RecreationGovProvider``).
    reason : str
        Low-cardinality reason code (e.g., ``429``).
    delay_seconds : float, optional
        Wait duration in seconds (default ``0.0``).
    """

    kind: TransportEventKind
    provider: str
    reason: str
    delay_seconds: float = 0.0


TransportObserver = Callable[[TransportEvent], None]

_transport_observers: list[TransportObserver] = []


def register_transport_observer(observer: TransportObserver) -> None:
    """
    Register a callback to receive ``TransportEvent`` notifications.

    Duplicate registrations of the same callable are ignored.
    """
    if observer not in _transport_observers:
        _transport_observers.append(observer)


def unregister_transport_observer(observer: TransportObserver) -> None:
    """Remove a previously registered transport observer if present."""
    try:
        _transport_observers.remove(observer)
    except ValueError:
        pass


def emit_transport_event(event: TransportEvent) -> None:
    """Dispatch *event* to all registered observers, isolating observer errors."""
    for observer in tuple(_transport_observers):
        try:
            observer(event)
        except Exception as exc:
            logger.debug(
                "Transport observer raised an exception",
                observer=getattr(observer, "__name__", type(observer).__name__),
                error=type(exc).__name__,
            )
