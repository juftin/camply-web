"""API boundary middleware enforcing rate limits and streaming request body caps."""

from __future__ import annotations

from uuid import UUID

from fastapi import HTTPException, Request
from starlette.requests import ClientDisconnect
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from camply.server.client_ip import (
    rate_limit_subject,
    resolve_client_ip,
    route_path_from_scope,
)
from camply.server.config import BackendConfig, backend_config
from camply.server.metrics import (
    API_BODY_LIMIT_REJECTIONS_TOTAL,
    API_RATE_LIMIT_REJECTIONS_TOTAL,
)
from camply.server.rate_limits import Policy, RateLimits

_PROBES = frozenset({"/api/ping", "/api/health"})
_PUSH_BRIDGE_PREFIX = "/api/push/v1/"
_READ_METHODS = frozenset({"GET", "HEAD"})
_WRITE_METHODS = frozenset({"POST", "PATCH", "PUT", "DELETE"})
_PRIVATE_RESOURCES = frozenset({"admin", "change-password", "logout", "me", "scans"})
_DISCOVERY_RESOURCES = frozenset(
    {"campground", "offerings", "provider", "providers", "rec-area", "search"}
)
_LOGIN_PATHS = frozenset(
    {"/api/login", "/api/login/native-code", "/api/login/exchange"}
)

GENERAL = Policy(scope="general", limit=240, window=60)
DISCOVERY = Policy(scope="discovery", limit=240, window=60)
PRE_AUTH = Policy(scope="pre-auth", limit=240, window=60)
LOGIN = Policy(scope="login", limit=10, window=300)
REQUEST_ACCESS = Policy(scope="request-access", limit=5, window=3600)

WRITE = Policy(scope="write", limit=30, window=60)
MESSAGE_CREATE = Policy(scope="message-create", limit=5, window=3600)
MESSAGE_REPLY = Policy(scope="message-reply", limit=20, window=3600)
TEST_NOTIFICATION = Policy(scope="test-notification", limit=20, window=600)
ACCOUNT_DELETE = Policy(scope="account-delete", limit=3, window=3600)
PASSWORD_CHANGE = Policy(scope="password-change", limit=5, window=900)
PROVIDER_SYNC = Policy(scope="provider-sync", limit=3, window=600)


def ip_policy(method: str, path: str) -> Policy:
    """Classify an API path into a closed IP-scoped rate-limit policy."""
    normalized = path.rstrip("/")
    if method == "POST":
        if normalized in _LOGIN_PATHS:
            return LOGIN
        if normalized == "/api/request-access":
            return REQUEST_ACCESS
    if normalized == "/api/login/native-approval":
        return PRE_AUTH
    resource = normalized.removeprefix("/api/").partition("/")[0]
    if resource in _PRIVATE_RESOURCES:
        return PRE_AUTH
    if resource in _DISCOVERY_RESOURCES and method in _READ_METHODS:
        return DISCOVERY
    return GENERAL


_POST_ACCOUNT_POLICIES: dict[str, Policy] = {
    "/api/me/messages": MESSAGE_CREATE,
    "/api/me/messages/{message_id}/replies": MESSAGE_REPLY,
    "/api/me/notifications/test": TEST_NOTIFICATION,
    "/api/me/delete": ACCOUNT_DELETE,
    "/api/change-password": PASSWORD_CHANGE,
    "/api/admin/operations/sync-providers": PROVIDER_SYNC,
}


def account_policy(method: str, path: str) -> Policy:
    """Classify an authenticated mutation into a closed account-scoped policy."""
    normalized = path.rstrip("/")
    if method == "POST":
        if normalized in _POST_ACCOUNT_POLICIES:
            return _POST_ACCOUNT_POLICIES[normalized]
        if normalized.startswith("/api/me/messages/") and normalized.endswith(
            "/replies"
        ):
            return MESSAGE_REPLY
    return WRITE


async def _enforce_quota(store: RateLimits, policy: Policy, subject: str) -> None:
    """Consume a quota unit or raise HTTP 429 with ``Retry-After``."""
    wait = await store.consume(policy, subject)
    if wait > 0:
        API_RATE_LIMIT_REJECTIONS_TOTAL.labels(scope=policy.scope).inc()
        raise HTTPException(
            status_code=429,
            detail="Too many requests",
            headers={"Retry-After": str(wait), "Cache-Control": "no-store"},
        )


async def enforce_account_quota(
    request: Request,
    user_id: UUID,
    *,
    is_admin: bool,
) -> None:
    """Bound authenticated writes and side effects by verified account ID."""
    if not backend_config.api_rate_limit_enabled:
        return
    if request.method not in _WRITE_METHODS:
        return
    raw_path = route_path_from_scope(request.scope)
    route = request.scope.get("route")
    template = getattr(route, "path_format", None)
    if template:
        path = (
            f"/api{template}"
            if raw_path.startswith("/api/") and not template.startswith("/api/")
            else template
        ).rstrip("/")
    else:
        path = raw_path.rstrip("/")
    if path.startswith("/api/admin/") and not is_admin:
        return
    store: RateLimits | None = getattr(request.app.state, "api_rate_limits", None)
    if store is None:
        return
    policy = account_policy(request.method, path)
    await _enforce_quota(store, policy, str(user_id))


async def _read_bounded_body(request: Request, max_bytes: int) -> bytes:
    """Reject oversized bodies before FastAPI reads or parses them."""
    limit_kib = max(1, max_bytes // 1024)
    too_large = HTTPException(
        status_code=413,
        detail=f"Request body exceeds {limit_kib} KiB",
        headers={"Cache-Control": "no-store"},
    )
    raw_length = request.headers.get("content-length")
    if raw_length is not None:
        try:
            declared = int(raw_length)
        except ValueError:
            declared = 0
        if declared > max_bytes:
            API_BODY_LIMIT_REJECTIONS_TOTAL.inc()
            raise too_large

    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > max_bytes:
            API_BODY_LIMIT_REJECTIONS_TOTAL.inc()
            raise too_large
        body.extend(chunk)
    return bytes(body)


class ApiProtectionMiddleware:
    """Resolve trusted client IP, apply IP rate limits, and bound request body size."""

    def __init__(self, app: ASGIApp, config: BackendConfig) -> None:
        self.app = app
        self.config = config

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Guard ``/api`` requests while keeping probes, OPTIONS, and push relay open."""
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = route_path_from_scope(scope)
        method = str(scope.get("method", ""))
        if path != "/api" and not path.startswith("/api/"):
            await self.app(scope, receive, send)
            return

        request = Request(scope, receive)
        address = resolve_client_ip(request, self.config)
        request.state.camply_client_ip = str(address) if address is not None else None

        if (
            method == "OPTIONS"
            or (path in _PROBES and method in _READ_METHODS)
            or path.startswith(_PUSH_BRIDGE_PREFIX)
        ):
            await self.app(scope, receive, send)
            return

        try:
            if self.config.api_rate_limit_enabled:
                store: RateLimits | None = getattr(
                    request.app.state, "api_rate_limits", None
                )
                if store is not None:
                    await _enforce_quota(
                        store,
                        ip_policy(method, path),
                        rate_limit_subject(address),
                    )
            body: bytes | None = await _read_bounded_body(
                request, self.config.api_max_body_bytes
            )
        except ClientDisconnect:
            return
        except HTTPException as exc:
            response = JSONResponse(
                {"detail": exc.detail},
                status_code=exc.status_code,
                headers=exc.headers,
            )
            await response(scope, receive, send)
            return

        async def replay_body() -> Message:
            """Replay the already-buffered request body once to the downstream app."""
            nonlocal body
            if body is None:
                return await receive()
            message: Message = {
                "type": "http.request",
                "body": body,
                "more_body": False,
            }
            body = None
            return message

        await self.app(scope, replay_body, send)
