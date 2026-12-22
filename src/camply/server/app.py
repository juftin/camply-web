"""
camply-backend FastAPI Application
"""

from collections.abc import AsyncGenerator, Callable, Mapping
from contextlib import AbstractContextManager, AsyncExitStack, asynccontextmanager
from functools import partial
from typing import Any, TypeVar

import structlog

try:
    from fastapi import APIRouter, FastAPI
except ModuleNotFoundError as exc:
    if exc.name != "fastapi":
        raise
    raise RuntimeError(
        "The API server requires installing 'camply-web[server]'."
    ) from exc
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import Response

from camply.core.provider_reporting import (
    filter_outbound_breadcrumb,
    filter_outbound_span,
    filter_provider_error,
)
from camply.server.__about__ import __application__, __version__
from camply.server.auth import NATIVE_SESSION_TOKEN_HEADER
from camply.server.config import NATIVE_WEBVIEW_ORIGINS, RuntimeMode, backend_config
from camply.server.push_telemetry import (
    filter_push_error,
    protect_push_access_logs,
    sample_push_safe_trace,
)
from camply.server.routers.access import access_router
from camply.server.routers.admin import admin_router
from camply.server.routers.auth_config import auth_config_router, well_known_router
from camply.server.routers.campgrounds import campground_router
from camply.server.routers.health import health_router
from camply.server.routers.me import me_router
from camply.server.routers.providers import provider_router
from camply.server.routers.recreation_areas import recreation_area_router
from camply.server.routers.scans import scan_router
from camply.server.routers.search import search_router
from camply.server.routers.sessions import session_router

logger = structlog.getLogger(__name__)
_Event = TypeVar("_Event", bound=Mapping[str, Any])


def _filter_backend_error(event: _Event, hint: Mapping[str, Any]) -> _Event | None:
    """Apply push privacy rules before sanitizing provider errors."""
    safe = filter_push_error(event, hint)
    return filter_provider_error(safe, hint) if safe is not None else None


# ---------------------------------------------------------------------------
# Sentry initialisation
# ---------------------------------------------------------------------------
capture_exception: Callable[[Exception], object] | None = None
start_span: Callable[..., AbstractContextManager[object]] | None = None
if backend_config.sentry_dsn:
    try:
        import sentry_sdk
    except ModuleNotFoundError as exc:
        if exc.name != "sentry_sdk":
            raise
        raise RuntimeError(
            "CAMPLY_SENTRY_DSN is configured; install 'camply-web[sentry]' to enable reporting."
        ) from exc
    from sentry_sdk.integrations.fastapi import FastApiIntegration
    from sentry_sdk.integrations.logging import ignore_logger, ignore_logger_for_events
    from sentry_sdk.integrations.starlette import StarletteIntegration

    for http_logger in ("httpx", "httpx2"):
        ignore_logger(http_logger)
        ignore_logger_for_events(http_logger)

    sentry_sdk.init(
        dsn=backend_config.sentry_dsn,
        traces_sample_rate=backend_config.sentry_traces_sample_rate,
        traces_sampler=partial(
            sample_push_safe_trace,
            default_sample_rate=backend_config.sentry_traces_sample_rate,
        ),
        trace_propagation_targets=[],
        before_send=_filter_backend_error,
        before_send_span=filter_outbound_span,
        before_breadcrumb=filter_outbound_breadcrumb,
        integrations=[
            StarletteIntegration(),
            FastApiIntegration(),
        ],
        environment=backend_config.environment,
    )
    capture_exception = sentry_sdk.capture_exception
    start_span = sentry_sdk.start_span
    logger.info("Sentry initialized for FastAPI backend")

# ---------------------------------------------------------------------------
# FastAPI application
# ---------------------------------------------------------------------------


@asynccontextmanager
async def runtime_lifespan(application: FastAPI) -> AsyncGenerator[None, None]:
    """Own standalone resources and supervised tasks only while the app is serving."""
    if backend_config.runtime_mode != RuntimeMode.STANDALONE:
        yield
        return
    from camply.db.config import db
    from camply.server.services import local_operations
    from camply.server.standalone import validate_standalone
    from camply.worker.runtime import LocalRunner

    validate_standalone(backend_config, db)
    db.open()
    local = LocalRunner(
        db,
        heartbeat=backend_config.heartbeat_interval,
        cooldown=backend_config.target_cooldown,
        invite_only=backend_config.invite_only,
        capture_exception=capture_exception,
        start_span=start_span,
    )
    local_operations.runner = local
    try:
        await local.start()
        yield
    finally:
        await local.close()
        local_operations.runner = None
        await db.close()


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncGenerator[None, None]:
    """Run hosted push resources alongside the regular Camply runtime."""
    async with AsyncExitStack() as stack:
        if backend_config.push_bridge_origin:
            from camply.server.routers.push_bridge import push_bridge_lifespan

            await stack.enter_async_context(
                push_bridge_lifespan(application, backend_config)
            )
        await stack.enter_async_context(runtime_lifespan(application))
        yield


app = FastAPI(
    lifespan=lifespan,
    title=__application__,
    version=__version__,
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
    redoc_url=None,
)

app.add_middleware(GZipMiddleware, minimum_size=1000)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[*backend_config.cors_origins, *NATIVE_WEBVIEW_ORIGINS],
    allow_origin_regex=backend_config.cors_origin_regex,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=[NATIVE_SESSION_TOKEN_HEADER],
)

if backend_config.runtime_mode == RuntimeMode.DISTRIBUTED:
    from camply.server.metrics import (
        PrometheusMiddleware,
        get_metrics_response,
        refresh_db_gauges,
    )

    app.add_middleware(PrometheusMiddleware)

    @app.get("/metrics")
    async def metrics_endpoint() -> Response:
        """Export real monitoring instruments only in distributed mode."""
        await refresh_db_gauges(force=False)
        return get_metrics_response()


API_ROUTERS: list[APIRouter] = [
    health_router,
    auth_config_router,
    session_router,
    access_router,
    search_router,
    campground_router,
    recreation_area_router,
    provider_router,
    scan_router,
    me_router,
    admin_router,
]

for router in API_ROUTERS:
    app.include_router(router, prefix="/api")

app.include_router(well_known_router)


if backend_config.push_bridge_origin:
    protect_push_access_logs()
    try:
        from camply.server.routers.push_bridge import push_bridge_router
    except ModuleNotFoundError as exc:
        if exc.name not in {"firebase_admin", "redis"}:
            raise
        raise RuntimeError(
            "The hosted push bridge requires 'camply-web[server,distributed,push-bridge]'."
        ) from exc
    app.include_router(push_bridge_router)


if backend_config.runtime_mode == RuntimeMode.STANDALONE:
    from pathlib import Path

    from camply.server.static import attach_frontend

    attach_frontend(
        app, backend_config.frontend_dir or Path(__file__).resolve().parent / "static"
    )


def main() -> None:  # pragma: no cover
    """
    API Server Entry Point
    """
    import uvicorn

    uvicorn.run(
        app="camply.server.app:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
    )


if __name__ == "__main__":
    main()
