"""
Prometheus metrics instrumentation for the FastAPI backend.

Uses prometheus_client multiprocess mode for gunicorn multi-worker
compatibility. Each worker writes metrics to a file in
PROMETHEUS_MULTIPROC_DIR; the /metrics endpoint aggregates them.
"""

import os
import time
from collections.abc import Awaitable, Callable, Mapping
from typing import Any

from camply.db.notification_config import PUSH_RELAY_ENDPOINT_PREFIX
from camply.server.client_ip import route_path_from_scope


def _resolve_multiproc_dir() -> str | None:
    """Return the configured Prometheus multiprocess directory, if non-empty."""
    return (
        os.environ.get("CAMPLY_PROMETHEUS_MULTIPROC_DIR")
        or os.environ.get("PROMETHEUS_MULTIPROC_DIR")
        or os.environ.get("prometheus_multiproc_dir")
        or None
    )


# Must configure the multiprocess directory BEFORE prometheus_client is first
# imported — the library checks env key presence at import time.
_multiproc_dir = _resolve_multiproc_dir()
if _multiproc_dir:
    if not os.environ.get("PROMETHEUS_MULTIPROC_DIR"):
        os.environ["PROMETHEUS_MULTIPROC_DIR"] = _multiproc_dir
    os.makedirs(_multiproc_dir, exist_ok=True)
else:
    for _env_key in ("PROMETHEUS_MULTIPROC_DIR", "prometheus_multiproc_dir"):
        if os.environ.get(_env_key) == "":
            os.environ.pop(_env_key, None)

import prometheus_client  # noqa: E402
import structlog  # noqa: E402
from fastapi import Response  # noqa: E402
from fastapi.routing import APIRoute  # noqa: E402
from prometheus_client import Counter, Gauge, Histogram  # noqa: E402
from prometheus_client.multiprocess import MultiProcessCollector  # noqa: E402

logger = structlog.getLogger(__name__)

# ---------------------------------------------------------------------------
# Metric definitions
# ---------------------------------------------------------------------------

METRICS_PREFIX = "camply"

HTTP_REQUESTS_TOTAL = Counter(
    f"{METRICS_PREFIX}_http_requests_total",
    "Total HTTP requests",
    labelnames=["method", "endpoint", "status"],
)

HTTP_REQUEST_DURATION_SECONDS = Histogram(
    f"{METRICS_PREFIX}_http_request_duration_seconds",
    "HTTP request duration in seconds",
    labelnames=["method", "endpoint"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0),
)

ACTIVE_USERS = Gauge(
    f"{METRICS_PREFIX}_active_users",
    "Number of active users in the database",
    multiprocess_mode="mostrecent",
)

TOTAL_SCANS = Gauge(
    f"{METRICS_PREFIX}_total_scans",
    "Total number of user scans",
    multiprocess_mode="mostrecent",
)

ACTIVE_SCANS = Gauge(
    f"{METRICS_PREFIX}_active_scans",
    "Number of currently active scans",
    multiprocess_mode="mostrecent",
)

TOTAL_UNIQUE_TARGETS = Gauge(
    f"{METRICS_PREFIX}_total_unique_targets",
    "Total number of unique targets",
    multiprocess_mode="mostrecent",
)

TOTAL_SEARCH_REQUESTS = Counter(
    f"{METRICS_PREFIX}_total_search_requests",
    "Total number of search requests",
)

SEARCH_DURATION_SECONDS = Histogram(
    f"{METRICS_PREFIX}_search_duration_seconds",
    "Search request duration in seconds",
    buckets=(0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0),
)

SEARCH_CACHE_REQUESTS_TOTAL = Counter(
    f"{METRICS_PREFIX}_search_cache_requests_total",
    "Total number of search cache lookups by outcome",
    labelnames=("result",),
)

API_RATE_LIMIT_REJECTIONS_TOTAL = Counter(
    f"{METRICS_PREFIX}_api_rate_limit_rejections_total",
    "Total API requests rejected by rate limiting",
    labelnames=("scope",),
)

API_BODY_LIMIT_REJECTIONS_TOTAL = Counter(
    f"{METRICS_PREFIX}_api_body_limit_rejections_total",
    "Total API requests rejected for exceeding the body size limit",
)

API_RATE_LIMIT_FALLBACKS_TOTAL = Counter(
    f"{METRICS_PREFIX}_api_rate_limit_fallbacks_total",
    "Total rate-limit checks degraded to in-process memory limits",
)

ACCESS_REQUESTS_TOTAL = Counter(
    f"{METRICS_PREFIX}_access_requests_total",
    "Total number of early access requests",
)

USERS_CREATED_TOTAL = Counter(
    f"{METRICS_PREFIX}_users_created_total",
    "Total registered users created",
)

SCANS_CREATED_TOTAL = Counter(
    f"{METRICS_PREFIX}_scans_created_total",
    "Total user scans created",
)

REGISTERED_USERS_TOTAL = Gauge(
    f"{METRICS_PREFIX}_registered_users_total",
    "Total registered users in the database",
    multiprocess_mode="mostrecent",
)

ELIGIBLE_SCANS = Gauge(
    f"{METRICS_PREFIX}_eligible_scans",
    "Number of eligible scans (active scan and user scanning enabled)",
    multiprocess_mode="mostrecent",
)

ELIGIBLE_TARGETS = Gauge(
    f"{METRICS_PREFIX}_eligible_targets",
    "Number of distinct targets with at least one eligible scan subscriber",
    multiprocess_mode="mostrecent",
)


# ---------------------------------------------------------------------------
# DB-backed gauge refresh
# ---------------------------------------------------------------------------

# Minimum interval between repeated DB-backed gauge refreshes per worker process.
DB_GAUGE_CACHE_TTL_SECONDS: float = 30.0

_db_gauge_refresh_state: dict[str, float] = {}


async def refresh_db_gauges(*, force: bool = True) -> None:
    """
    Query the database for current gauge values and update Prometheus gauges.

    Parameters
    ----------
    force : bool
        When ``False``, skip querying PostgreSQL if this process refreshed
        within ``DB_GAUGE_CACHE_TTL_SECONDS``. Keeps multi-replica ``/metrics``
        scrapes lightweight while direct callers remain immediate.
    """
    now = time.monotonic()
    last_refresh = _db_gauge_refresh_state.get("last")
    if (
        not force
        and last_refresh is not None
        and (now - last_refresh) < DB_GAUGE_CACHE_TTL_SECONDS
    ):
        return
    try:
        from sqlalchemy import and_, func, select

        from camply.db.config import db
        from camply.db.coverage import subscriber_condition
        from camply.db.eligibility import eligible_scan_condition
        from camply.db.models import UniqueTarget, User, UserScan

        async with db.get_session() as session:
            # Active users (registered users)
            user_count_result = await session.execute(
                select(func.count()).select_from(User)
            )
            user_count = user_count_result.scalar() or 0
            ACTIVE_USERS.set(user_count)
            REGISTERED_USERS_TOTAL.set(user_count)

            # Total scans
            scan_count_result = await session.execute(
                select(func.count()).select_from(UserScan)
            )
            scan_count = scan_count_result.scalar() or 0
            TOTAL_SCANS.set(scan_count)

            # Active scans (saved-active)
            active_scan_result = await session.execute(
                select(func.count())
                .select_from(UserScan)
                .where(
                    UserScan.is_active == True  # noqa: E712
                )
            )
            active_scan_count = active_scan_result.scalar() or 0
            ACTIVE_SCANS.set(active_scan_count)

            # Eligible scans (saved-active AND user scanning enabled)
            eligible_scan_result = await session.execute(
                select(func.count())
                .select_from(UserScan)
                .join(User, UserScan.user_id == User.id)
                .where(
                    and_(
                        UserScan.is_active.is_(True),
                        User.scanning_enabled.is_(True),
                    )
                )
            )
            eligible_scan_count = eligible_scan_result.scalar() or 0
            ELIGIBLE_SCANS.set(eligible_scan_count)

            # Total unique targets
            target_count_result = await session.execute(
                select(func.count()).select_from(UniqueTarget)
            )
            target_count = target_count_result.scalar() or 0
            TOTAL_UNIQUE_TARGETS.set(target_count)

            # Eligible unique targets (with at least 1 eligible subscriber)
            eligible_targets_result = await session.execute(
                select(func.count(func.distinct(UniqueTarget.id)))
                .select_from(UniqueTarget)
                .join(UserScan, subscriber_condition())
                .join(User, User.id == UserScan.user_id)
                .where(eligible_scan_condition())
            )
            eligible_targets_count = eligible_targets_result.scalar() or 0
            ELIGIBLE_TARGETS.set(eligible_targets_count)
            _db_gauge_refresh_state["last"] = time.monotonic()

    except Exception:
        logger.exception("Failed to refresh DB-backed Prometheus gauges")


# ---------------------------------------------------------------------------
# Metrics middleware
# ---------------------------------------------------------------------------


_HTTP_METHODS = frozenset(
    {
        "GET",
        "HEAD",
        "OPTIONS",
        "POST",
        "PUT",
        "PATCH",
        "DELETE",
        "TRACE",
        "CONNECT",
    }
)


class PrometheusMiddleware:
    """
    FastAPI middleware that instruments every HTTP request.

    Records request count (by method, endpoint, status) and duration
    (by method, endpoint). Skips the /metrics endpoint itself to avoid
    self-instrumentation noise.
    """

    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(
        self,
        scope: dict[str, Any],
        receive: Callable[[], Awaitable[dict[str, Any]]],
        send: Callable[[dict[str, Any]], Awaitable[None]],
    ) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = route_path_from_scope(scope)
        method = str(scope.get("method", ""))
        if method not in _HTTP_METHODS:
            method = "OTHER"

        if path == "/metrics":
            await self.app(scope, receive, send)
            return

        start = time.monotonic()

        status_code = 500

        async def _send(message: dict[str, Any]) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, _send)
        finally:
            duration = time.monotonic() - start
            endpoint = _resolve_endpoint_label(scope, path)

            HTTP_REQUESTS_TOTAL.labels(
                method=method,
                endpoint=endpoint,
                status=str(status_code),
            ).inc()
            HTTP_REQUEST_DURATION_SECONDS.labels(
                method=method,
                endpoint=endpoint,
            ).observe(duration)


def _resolve_endpoint_label(scope: Mapping[str, Any], path: str) -> str:
    """Return a bounded Prometheus endpoint label for an ASGI request."""
    if path.startswith(PUSH_RELAY_ENDPOINT_PREFIX):
        return f"{PUSH_RELAY_ENDPOINT_PREFIX}:endpoint"
    route = scope.get("route")
    endpoint = getattr(route, "path_format", None) or "/unmatched"
    if (
        isinstance(route, APIRoute)
        and path.startswith("/api/")
        and not endpoint.startswith("/api/")
    ):
        endpoint = f"/api{endpoint}"
    return endpoint


# ---------------------------------------------------------------------------
# /metrics endpoint handler
# ---------------------------------------------------------------------------


def get_metrics_response() -> Response:
    """
    Produce the Prometheus metrics response.

    Uses MultiProcessCollector to aggregate metrics from all gunicorn
    workers when PROMETHEUS_MULTIPROC_DIR is configured; falls back to
    the default global registry otherwise.
    """
    multiproc_dir = _resolve_multiproc_dir()
    if multiproc_dir:
        registry = prometheus_client.CollectorRegistry()
        MultiProcessCollector(registry)
    else:
        registry = prometheus_client.REGISTRY

    data = prometheus_client.generate_latest(registry)
    return Response(
        content=data,
        media_type="text/plain; charset=utf-8",
    )
