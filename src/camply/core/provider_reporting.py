"""Classify and sanitize booking-provider failures without importing the Sentry SDK."""

import json
from collections.abc import Mapping
from dataclasses import dataclass
from http import HTTPStatus
from typing import Any, Literal, TypeVar, cast, get_args
from urllib.parse import urlsplit

import httpx2

from camply.providers.errors import (
    CircuitBreakerOpenError,
    InvalidProviderResponseError,
    ProviderRateLimitedError,
)

_Payload = TypeVar("_Payload", bound=Mapping[str, Any])
_OPERATION = Literal["availability", "catalog_sync"]
_Reason = Literal[
    "upstream_5xx",
    "unexpected_status",
    "timeout",
    "connection_error",
    "invalid_response",
    "rate_limited",
    "circuit_open",
]
# Bounded failure categories shared by reporting, metrics, and task history.
PROVIDER_FAILURE_REASONS: tuple[str, ...] = get_args(_Reason)


@dataclass(frozen=True)
class ProviderFailure:
    """Bounded context attached to an exception while it crosses a runtime boundary."""

    provider_id: int
    operation: _OPERATION
    reason: _Reason
    status: int | None = None

    @property
    def reportable(self) -> bool:
        """Keep throttling and open circuits in operational telemetry."""
        return self.reason not in {"rate_limited", "circuit_open"}


def mark_provider_failure(
    error: Exception, *, provider_id: int, operation: _OPERATION
) -> bool:
    """Record recognized upstream failures without replacing the original exception."""
    status = (
        error.response.status_code
        if isinstance(error, httpx2.HTTPStatusError)
        else None
    )
    if status == HTTPStatus.TOO_MANY_REQUESTS or isinstance(
        error, ProviderRateLimitedError
    ):
        reason = "rate_limited"
    elif isinstance(error, CircuitBreakerOpenError):
        reason = "circuit_open"
    elif isinstance(error, httpx2.HTTPStatusError) and error.response.is_server_error:
        reason = "upstream_5xx"
    elif isinstance(error, httpx2.HTTPStatusError):
        reason = "unexpected_status"
    elif isinstance(error, (TimeoutError, httpx2.TimeoutException)):
        reason = "timeout"
    elif isinstance(error, (httpx2.NetworkError, httpx2.RemoteProtocolError)):
        reason = "connection_error"
    elif isinstance(
        error,
        (httpx2.DecodingError, json.JSONDecodeError, InvalidProviderResponseError),
    ):
        reason = "invalid_response"
    else:
        return False
    error.__dict__["_camply_provider_failure"] = ProviderFailure(
        provider_id, operation, reason, status
    )
    return True


def provider_failure(error: BaseException | None) -> ProviderFailure | None:
    """Read the safe classification from an exception at the job boundary."""
    failure = getattr(error, "_camply_provider_failure", None)
    return failure if isinstance(failure, ProviderFailure) else None


def filter_provider_error(event: _Payload, hint: Mapping[str, Any]) -> _Payload | None:
    """Convert a captured provider exception into an allowlisted Issue event."""
    exc_info = hint.get("exc_info")
    failure = provider_failure(exc_info[1]) if exc_info else None
    if failure is None:
        return event
    if not failure.reportable:
        return None

    tags = {
        "provider_id": str(failure.provider_id),
        "provider_operation": failure.operation,
        "provider_failure": failure.reason,
    }
    if failure.status is not None:
        tags["http.status_code"] = str(failure.status)
    safe = {
        key: event[key]
        for key in (
            "event_id",
            "timestamp",
            "platform",
            "environment",
            "release",
            "sdk",
        )
        if key in event
    }
    trace = event.get("contexts", {}).get("trace", {})
    trace_ids = {key: trace[key] for key in ("trace_id", "span_id") if key in trace}
    if trace_ids:
        safe["contexts"] = {"trace": trace_ids}
    safe.update(
        level="error",
        message=f"Booking provider {failure.provider_id} {failure.operation}: {failure.reason}",
        tags=tags,
        fingerprint=[
            "booking_provider",
            str(failure.provider_id),
            failure.operation,
            failure.reason,
        ],
    )
    return cast("_Payload", safe)


def _origin_and_hostname(url: object) -> tuple[str, str]:
    """Extract HTTP origin fields without including credentials or path components."""
    if isinstance(url, str):
        try:
            parsed = urlsplit(url)
            if parsed.scheme in {"http", "https"} and (host := parsed.hostname):
                authority = f"[{host}]" if ":" in host else host
                if parsed.port is not None:
                    authority = f"{authority}:{parsed.port}"
                return f"{parsed.scheme}://{authority}", host
        except ValueError:
            pass
    return "", ""


def filter_outbound_span(span: _Payload, _hint: object) -> _Payload:
    """Retain only safe method, destination, status and instrumentation on HTTP spans."""
    attrs = span.get("attributes", {})
    if attrs.get("sentry.op") not in {"http.client", "http.client.stream"}:
        return span
    origin, hostname = _origin_and_hostname(attrs.get("url.full") or attrs.get("url"))
    safe = {
        key: attrs[key]
        for key in (
            "sentry.op",
            "sentry.origin",
            "http.request.method",
            "http.response.status_code",
            "http.status_code",
        )
        if key in attrs
    }
    if hostname:
        safe.update({"server.address": hostname, "url.full": origin})
    name = " ".join((safe.get("http.request.method", "HTTP"), hostname)).strip()
    return cast("_Payload", {**span, "name": name, "attributes": safe})


def filter_outbound_breadcrumb(breadcrumb: _Payload, _hint: object) -> _Payload:
    """Keep HTTP breadcrumbs with origin and status only."""
    if breadcrumb.get("type") != "http":
        return breadcrumb
    data = breadcrumb.get("data", {})
    origin, _ = _origin_and_hostname(data.get("url"))
    fields = {
        key: breadcrumb[key]
        for key in ("type", "category", "level", "timestamp")
        if key in breadcrumb
    }
    return cast(
        "_Payload",
        {
            **fields,
            "data": {
                "url": origin,
                **{
                    key: data[key]
                    for key in (
                        "http.method",
                        "http.status_code",
                        "http.response.status_code",
                    )
                    if key in data
                },
            },
        },
    )
