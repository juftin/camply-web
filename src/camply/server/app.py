"""
camply-backend FastAPI Application
"""

from collections.abc import AsyncGenerator
from contextlib import AsyncExitStack, asynccontextmanager
from functools import partial

import structlog

try:
    from fastapi import APIRouter, FastAPI
except ModuleNotFoundError as exc:
    if exc.name != "fastapi":
        raise
    raise RuntimeError(
        "The API server requires installing 'camply-web[server]'."
    ) from exc
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.requests import Request
from fastapi.responses import Response

from camply.server.__about__ import __application__, __version__
from camply.server.api_protection import ApiProtectionMiddleware
from camply.server.config import RuntimeMode, backend_config
from camply.server.push_telemetry import (
    filter_push_error,
    protect_push_access_logs,
    sample_push_safe_trace,
)
from camply.server.rate_limits import build_rate_limits
from camply.server.routers.access import access_router
from camply.server.routers.admin import admin_router
from camply.server.routers.auth_config import auth_config_router, well_known_router
from camply.server.routers.campgrounds import campground_router
from camply.server.routers.health import health_router
from camply.server.routers.location import location_router
from camply.server.routers.me import me_router
from camply.server.routers.offerings import offering_router
from camply.server.routers.providers import provider_router
from camply.server.routers.recreation_areas import recreation_area_router
from camply.server.routers.scans import scan_router
from camply.server.routers.search import search_router
from camply.server.routers.sessions import session_router
from camply.server.services.search_cache import close_search_cache

logger = structlog.getLogger(__name__)

# ---------------------------------------------------------------------------
# Sentry initialisation
# ---------------------------------------------------------------------------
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
    from sentry_sdk.integrations.starlette import StarletteIntegration

    sentry_sdk.init(
        dsn=backend_config.sentry_dsn,
        traces_sample_rate=backend_config.sentry_traces_sample_rate,
        traces_sampler=partial(
            sample_push_safe_trace,
            default_sample_rate=backend_config.sentry_traces_sample_rate,
        ),
        before_send=filter_push_error,
        integrations=[
            StarletteIntegration(),
            FastApiIntegration(),
        ],
        environment=backend_config.environment,
    )
    logger.info("Sentry initialized for FastAPI backend")

# ---------------------------------------------------------------------------
# FastAPI application
# ---------------------------------------------------------------------------


@asynccontextmanager
async def runtime_lifespan(application: FastAPI) -> AsyncGenerator[None, None]:
    """Own database pool resources and, in standalone mode, supervised worker tasks."""
    from camply.db.config import db

    if backend_config.runtime_mode != RuntimeMode.STANDALONE:
        db.open()
        try:
            yield
        finally:
            await db.close()
        return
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
        try:
            yield
        finally:
            rate_limits = getattr(application.state, "api_rate_limits", None)
            if rate_limits is not None:
                await rate_limits.close()
            await close_search_cache()


app = FastAPI(
    lifespan=lifespan,
    title=__application__,
    version=__version__,
    docs_url="/api/docs" if backend_config.docs_exposed else None,
    openapi_url="/api/openapi.json" if backend_config.docs_exposed else None,
    redoc_url=None,
)
app.state.api_rate_limits = build_rate_limits(backend_config)


@app.exception_handler(RequestValidationError)
async def redact_notification_token_errors(
    request: Request, exc: RequestValidationError
) -> Response:
    """Keep rejected notification credentials out of validation responses."""
    token_fields = {"pushover_token", "pushover_app_token", "ntfy_access_token"}
    errors = [
        {key: value for key, value in error.items() if key not in {"input", "ctx"}}
        if token_fields.intersection(error["loc"])
        else error
        for error in exc.errors()
    ]
    return await request_validation_exception_handler(
        request, RequestValidationError(errors)
    )


app.add_middleware(GZipMiddleware, minimum_size=1000)
app.add_middleware(ApiProtectionMiddleware, config=backend_config)
app.add_middleware(
    CORSMiddleware,
    allow_origins=backend_config.cors_origins,
    allow_origin_regex=backend_config.cors_origin_regex,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Retry-After"],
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
    location_router,
    auth_config_router,
    session_router,
    access_router,
    search_router,
    campground_router,
    recreation_area_router,
    provider_router,
    scan_router,
    offering_router,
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
