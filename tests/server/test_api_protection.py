"""Integration tests for ApiProtectionMiddleware, account quotas, body limits, and docs gating."""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from camply.server import api_protection
from camply.server.app import app
from camply.server.config import BackendConfig, backend_config
from camply.server.rate_limits import MemoryRateLimits, Policy


def test_ip_policy_classification() -> None:
    """Every high-risk and public API path maps to its intended quota policy."""
    assert api_protection.ip_policy("POST", "/api/login") == api_protection.LOGIN
    assert (
        api_protection.ip_policy("POST", "/api/login/native-code")
        == api_protection.LOGIN
    )
    assert (
        api_protection.ip_policy("POST", "/api/login/exchange") == api_protection.LOGIN
    )
    assert (
        api_protection.ip_policy("POST", "/api/request-access")
        == api_protection.REQUEST_ACCESS
    )
    assert (
        api_protection.ip_policy("GET", "/api/search/explore")
        == api_protection.DISCOVERY
    )
    assert (
        api_protection.ip_policy("GET", "/api/campground/1/123")
        == api_protection.DISCOVERY
    )
    assert api_protection.ip_policy("GET", "/api/providers") == api_protection.DISCOVERY
    assert api_protection.ip_policy("GET", "/api/offerings") == api_protection.DISCOVERY
    assert api_protection.ip_policy("GET", "/api/scans") == api_protection.PRE_AUTH
    assert (
        api_protection.ip_policy("POST", "/api/me/messages") == api_protection.PRE_AUTH
    )
    assert api_protection.DISCOVERY == Policy(scope="discovery", limit=240, window=60)
    assert api_protection.TEST_NOTIFICATION == Policy(
        scope="test-notification", limit=20, window=600
    )
    assert api_protection.ip_policy("GET", "/api/auth-config") == api_protection.GENERAL


def test_account_policy_classification() -> None:
    """Account-scoped mutations map to specific anti-spam policies."""
    assert (
        api_protection.account_policy("POST", "/api/me/messages")
        == api_protection.MESSAGE_CREATE
    )
    assert (
        api_protection.account_policy("POST", "/api/me/messages/12345/replies")
        == api_protection.MESSAGE_REPLY
    )
    assert (
        api_protection.account_policy("POST", "/api/me/notifications/test")
        == api_protection.TEST_NOTIFICATION
    )
    assert (
        api_protection.account_policy("POST", "/api/me/delete")
        == api_protection.ACCOUNT_DELETE
    )
    assert (
        api_protection.account_policy("POST", "/api/change-password")
        == api_protection.PASSWORD_CHANGE
    )
    assert (
        api_protection.account_policy("POST", "/api/admin/operations/sync-providers")
        == api_protection.PROVIDER_SYNC
    )
    assert api_protection.account_policy("POST", "/api/scans") == api_protection.WRITE


def test_middleware_rate_limit_preserves_cors_and_exempts_probes(
    test_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Exhausted IP quota returns 429 with Retry-After and CORS; probes stay open."""
    monkeypatch.setattr(api_protection, "DISCOVERY", Policy("discovery", 2, 60))
    headers = {"Origin": "capacitor://localhost"}
    assert test_client.get("/api/providers", headers=headers).status_code == 200
    assert test_client.get("/api/providers", headers=headers).status_code == 200

    blocked = test_client.get("/api/providers", headers=headers)
    assert blocked.status_code == 429
    assert int(blocked.headers["Retry-After"]) >= 1
    assert blocked.headers["Cache-Control"] == "no-store"
    assert blocked.headers["Access-Control-Allow-Origin"] == "capacitor://localhost"
    assert "Retry-After" in blocked.headers["Access-Control-Expose-Headers"]

    # OPTIONS preflight and infrastructure probes remain unaffected.
    preflight = test_client.options(
        "/api/providers",
        headers={
            "Origin": "capacitor://localhost",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert preflight.status_code == 200
    assert test_client.get("/api/ping").status_code == 200
    assert test_client.get("/api/health").status_code == 200


def test_middleware_rejects_declared_and_streamed_oversized_bodies() -> None:
    """Bodies exceeding api_max_body_bytes return 413 before parsing."""
    mini = FastAPI()
    mini.state.api_rate_limits = MemoryRateLimits()
    mini.add_middleware(
        api_protection.ApiProtectionMiddleware,
        config=BackendConfig(api_max_body_bytes=1024),
    )

    @mini.post("/api/echo")
    async def echo() -> dict[str, bool]:
        return {"ok": True}

    client = TestClient(mini)
    assert client.post("/api/echo", content=b"x" * 1024).status_code == 200

    declared = client.post("/api/echo", content=b"x" * 1025)
    assert declared.status_code == 413
    assert declared.headers["Cache-Control"] == "no-store"

    def _chunks() -> Iterator[bytes]:
        yield b"a" * 600
        yield b"b" * 600

    streamed = client.post("/api/echo", content=_chunks())
    assert streamed.status_code == 413


def test_account_quota_blocks_repeated_test_notifications(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Account quotas isolate users across sessions and reject excess side effects."""
    import asyncio

    from fastapi import HTTPException, Request

    monkeypatch.setitem(
        api_protection._POST_ACCOUNT_POLICIES,
        "/api/me/notifications/test",
        Policy(scope="test-notification", limit=1, window=600),
    )
    user_id = uuid.uuid4()
    req = Request(
        {
            "type": "http",
            "method": "POST",
            "path": "/api/me/notifications/test",
            "headers": [],
            "app": app,
        }
    )
    asyncio.run(api_protection.enforce_account_quota(req, user_id, is_admin=False))
    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(api_protection.enforce_account_quota(req, user_id, is_admin=False))
    assert exc_info.value.status_code == 429
    assert exc_info.value.headers is not None
    assert int(exc_info.value.headers["Retry-After"]) >= 1


def test_docs_exposed_defaults_to_debug_and_supports_override() -> None:
    """OpenAPI and Swagger UI follow CAMPLY_DEBUG unless explicitly overridden."""
    assert BackendConfig(debug=True).docs_exposed is True
    assert BackendConfig(debug=False).docs_exposed is False
    assert BackendConfig(debug=False, expose_api_docs=True).docs_exposed is True
    assert BackendConfig(debug=True, expose_api_docs=False).docs_exposed is False
    assert backend_config.docs_exposed in (True, False)


def test_password_async_helpers_delegate_to_thread() -> None:
    """PBKDF2 hashing and verification run off the event loop via asyncio.to_thread."""
    import asyncio

    from camply.server.auth import hash_password_async, verify_password_async

    async def _run() -> None:
        with patch(
            "camply.server.auth.asyncio.to_thread", new_callable=AsyncMock
        ) as tt:
            tt.return_value = "pbkdf2_sha256$salt$hash"
            await hash_password_async("synthetic-pass")
            tt.assert_awaited_once()

            tt.reset_mock()
            tt.return_value = True
            assert await verify_password_async("synthetic-pass", "h") is True
            tt.assert_awaited_once()

    asyncio.run(_run())
