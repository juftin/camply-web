"""Keep opaque hosted push endpoint identifiers out of server telemetry."""

import logging
from collections.abc import Mapping
from typing import Any, TypeVar
from urllib.parse import urlsplit

from camply.db.notification_config import PUSH_RELAY_ENDPOINT_PREFIX

Event = TypeVar("Event", bound=Mapping[str, Any])


def _is_sensitive_push_path(path: str) -> bool:
    return path.startswith(PUSH_RELAY_ENDPOINT_PREFIX) or path in {
        "/api/push/v1/register",
        "/api/me/web-push/subscriptions",
    }


def filter_push_error(event: Event, _hint: object) -> Event | None:
    """Exclude requests carrying relay or subscription credentials from reporting."""
    url = event.get("request", {}).get("url")
    if isinstance(url, str) and _is_sensitive_push_path(urlsplit(url).path):
        return None
    return event


def sample_push_safe_trace(
    context: Mapping[str, Any], *, default_sample_rate: float
) -> float:
    """Exclude sensitive push requests while retaining trace sampling elsewhere."""
    if _is_sensitive_push_path(context.get("asgi_scope", {}).get("path", "")):
        return 0.0
    parent_sampled = context.get("parent_sampled")
    return default_sample_rate if parent_sampled is None else float(parent_sampled)


class PushRelayAccessFilter(logging.Filter):
    """Suppress access records carrying a relay endpoint identifier."""

    def filter(self, record: logging.LogRecord) -> bool:
        """Retain ordinary requests and omit opaque relay endpoint paths."""
        return PUSH_RELAY_ENDPOINT_PREFIX not in record.getMessage()


def protect_push_access_logs() -> None:
    """Install the same endpoint filter in the supported backend server loggers."""
    for name in ("uvicorn.access", "gunicorn.access"):
        logger = logging.getLogger(name)
        if not any(isinstance(item, PushRelayAccessFilter) for item in logger.filters):
            logger.addFilter(PushRelayAccessFilter())
