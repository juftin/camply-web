"""
Tests for the ``/api/me`` endpoint and auth resolution.

These use FastAPI's synchronous ``TestClient`` which wraps async endpoints.
The default DB is an SQLite file configured by the environment.
"""

import uuid
from typing import Generator
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from camply.server.config import AuthMode

# ---------------------------------------------------------------------------
# Helpers — synthetic JWT payload used when mocking token verification
# ---------------------------------------------------------------------------

_FAKE_AUTH0_SUB = "auth0|63abc123def456"
_FAKE_AUTH0_EMAIL = "testuser@example.com"


def _fake_auth0_payload() -> dict:
    return {
        "sub": _FAKE_AUTH0_SUB,
        "email": _FAKE_AUTH0_EMAIL,
        "email_verified": True,
        "iss": "https://camply-test.us.auth0.com/",
        "aud": "https://api.camply.rocks",
    }


# ---------------------------------------------------------------------------
# Fixtures — switch to Auth0 mode and optionally mock token verification
# ---------------------------------------------------------------------------


@pytest.fixture
def auth0_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    """Override ``CAMPLY_AUTH_MODE`` to ``auth0`` for the test scope."""
    monkeypatch.setattr("camply.server.auth.backend_config.auth_mode", AuthMode.AUTH0)
    monkeypatch.setattr(
        "camply.server.auth.backend_config.auth_mode",
        AuthMode.AUTH0,
    )


@pytest.fixture
def mock_auth0_verify() -> Generator[dict, None, None]:
    """Mock ``_verify_auth0_token`` so tests don't need real Auth0 keys."""
    payload = _fake_auth0_payload()
    patcher = patch(
        "camply.server.auth._verify_auth0_token",
        new=AsyncMock(return_value=payload),
    )
    patcher.start()
    try:
        yield payload
    finally:
        patcher.stop()


# ===========================================================================
# Automatic local-login profile tests
# ===========================================================================


class TestMeEndpoint:
    """Tests for GET/PATCH /api/me."""

    def test_get_me_local_environment(self, test_client: TestClient) -> None:
        """Local development returns the admin without credentials."""
        response = test_client.get("/api/me")
        assert response.status_code == 200
        data = response.json()
        assert "id" in data
        assert data["email"] == "admin@camply.local"
        assert data["is_invited"] is True

    def test_patch_me_pushover_token(self, test_client: TestClient) -> None:
        """PATCH /api/me should encrypt pushover_token and mask it in responses."""
        response = test_client.patch(
            "/api/me",
            json={"pushover_token": "test_token_abc123"},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["pushover_token"] is None
        assert data["pushover_token_configured"] is True
        assert "test_token_abc123" not in response.text

    def test_patch_me_clear_pushover(self, test_client: TestClient) -> None:
        """PATCH /api/me with null should clear the token."""
        set_resp = test_client.patch(
            "/api/me",
            json={"pushover_token": "temp_token"},
        )
        assert set_resp.status_code == 200
        assert set_resp.json()["pushover_token"] is None
        assert set_resp.json()["pushover_token_configured"] is True

        clear_resp = test_client.patch(
            "/api/me",
            json={"pushover_token": None},
        )
        assert clear_resp.status_code == 200
        assert clear_resp.json()["pushover_token"] is None
        assert clear_resp.json()["pushover_token_configured"] is False


class TestProvidersEndpoint:
    """Tests for GET /api/providers."""

    def test_list_providers(self, test_client: TestClient) -> None:
        """Should return a list of providers."""
        response = test_client.get("/api/providers")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)


# ===========================================================================
# Auth0-mode tests
# ===========================================================================


class TestAuth0Mode:
    """Tests for Auth0 JWT authentication."""

    def test_auth0_missing_header_returns_401(
        self,
        auth0_mode: None,
        test_client: TestClient,
    ) -> None:
        """Auth0 mode without a bearer token should return 401."""
        response = test_client.get("/api/me")
        assert response.status_code == 401
        detail = response.json().get("detail", "")
        assert "Missing Authorization header" in detail

    def test_auth0_invalid_token_returns_401(
        self,
        auth0_mode: None,
        test_client: TestClient,
    ) -> None:
        """An invalid or malformed JWT should return 401."""
        response = test_client.get(
            "/api/me",
            headers={"Authorization": "Bearer this.is.not.a.valid.jwt"},
        )
        assert response.status_code == 401

    def test_auth0_valid_token_returns_user(
        self,
        auth0_mode: None,
        mock_auth0_verify: dict,
        test_client: TestClient,
    ) -> None:
        """A valid (mocked) Auth0 JWT should return the user profile."""
        response = test_client.get(
            "/api/me",
            headers={"Authorization": "Bearer valid_mocked_token"},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["email"] == _FAKE_AUTH0_EMAIL
        assert isinstance(uuid.UUID(data["id"]), uuid.UUID)
        # New Auth0 users should not be invited by default
        assert data["is_invited"] is False

    def test_auth0_upserts_user(
        self,
        auth0_mode: None,
        mock_auth0_verify: dict,
        test_client: TestClient,
    ) -> None:
        """
        Auth0 mode should create a DB user on first login and
        return the same user on subsequent requests (upsert).
        """
        # First call — creates the user
        resp1 = test_client.get(
            "/api/me",
            headers={"Authorization": "Bearer first_token"},
        )
        assert resp1.status_code == 200
        user_id_1 = resp1.json()["id"]
        assert resp1.json()["email"] == _FAKE_AUTH0_EMAIL

        # Second call — should reuse the same user (same auth0_id / sub)
        resp2 = test_client.get(
            "/api/me",
            headers={"Authorization": "Bearer second_token"},
        )
        assert resp2.status_code == 200
        assert resp2.json()["id"] == user_id_1

    def test_auth0_can_update_pushover(
        self,
        auth0_mode: None,
        mock_auth0_verify: dict,
        test_client: TestClient,
    ) -> None:
        """Auth0-mode users should be able to set pushover_token."""
        response = test_client.patch(
            "/api/me",
            headers={"Authorization": "Bearer test_token"},
            json={"pushover_token": "po_token_abc"},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["pushover_token"] is None
        assert data["pushover_token_configured"] is True
        assert "po_token_abc" not in response.text

    def test_auth0_public_endpoints_still_open(
        self,
        auth0_mode: None,
        test_client: TestClient,
    ) -> None:
        """Public endpoints like health and providers work without auth."""
        assert test_client.get("/api/health").status_code == 200
        assert test_client.get("/api/providers").status_code == 200

    def test_auth0_expired_token_returns_401(
        self,
        auth0_mode: None,
        test_client: TestClient,
    ) -> None:
        """An expired JWT (simulated via mock) should return 401."""
        from fastapi import HTTPException, status

        with patch(
            "camply.server.auth._verify_auth0_token",
            new=AsyncMock(
                side_effect=HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Token has expired",
                )
            ),
        ):
            response = test_client.get(
                "/api/me",
                headers={"Authorization": "Bearer expired_token"},
            )
        assert response.status_code == 401
        detail = response.json().get("detail", "")
        assert "expired" in detail.lower()

    def test_auth0_invalid_token_format_returns_401(
        self,
        auth0_mode: None,
        test_client: TestClient,
    ) -> None:
        """A malformed token that causes a signing key resolution failure should return 401."""
        from fastapi import HTTPException, status

        with patch(
            "camply.server.auth._verify_auth0_token",
            new=AsyncMock(
                side_effect=HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Unable to resolve signing key",
                )
            ),
        ):
            response = test_client.get(
                "/api/me",
                headers={"Authorization": "Bearer malformed_token"},
            )
        assert response.status_code == 401

    def test_auth0_user_created_via_email_fallback(
        self,
        auth0_mode: None,
        test_client: TestClient,
    ) -> None:
        """When payload has no email, provisioning without verified email returns 403."""
        no_email_sub = "auth0|fallback_only"
        payload_without_email = {
            "sub": no_email_sub,
            "iss": "https://camply-test.us.auth0.com/",
            "aud": "https://api.camply.rocks",
        }

        with patch(
            "camply.server.auth._verify_auth0_token",
            new=AsyncMock(return_value=payload_without_email),
        ):
            response = test_client.get(
                "/api/me",
                headers={"Authorization": "Bearer no_email_token"},
            )
        assert response.status_code == 403
        assert response.json()["detail"]["error"] == "ERR_VERIFIED_EMAIL_REQUIRED"

    def test_auth0_jwks_client_cache_hit(
        self,
        auth0_mode: None,
    ) -> None:
        """Calling _get_jwks_client twice with the same domain returns the cached client."""
        from camply.server.auth import _get_jwks_client, _jwks_client_cache

        # Clear cache
        _jwks_client_cache.clear()

        from camply.server.config import backend_config

        original_domain = backend_config.auth0_domain
        try:
            backend_config.auth0_domain = "cache-test.us.auth0.com"

            client1 = _get_jwks_client()
            client2 = _get_jwks_client()

            # Same object (cached)
            assert client1 is client2
            # Cache has one entry
            assert "cache-test.us.auth0.com" in _jwks_client_cache
        finally:
            backend_config.auth0_domain = original_domain
            _jwks_client_cache.clear()

    def test_auth0_jwks_client_cache_hit_with_config_monkeypatch(
        self,
        auth0_mode: None,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """JWKS client cache uses the domain from backend_config."""
        from camply.server.auth import _jwks_client_cache

        _jwks_client_cache.clear()
        monkeypatch.setattr(
            "camply.server.auth.backend_config.auth0_domain",
            "monkey-domain.us.auth0.com",
        )

        from camply.server.auth import _get_jwks_client

        client = _get_jwks_client()
        assert "monkey-domain.us.auth0.com" in _jwks_client_cache
        assert _jwks_client_cache["monkey-domain.us.auth0.com"] is client

        _jwks_client_cache.clear()


@pytest.mark.parametrize("invite_only", [False, True])
@pytest.mark.parametrize("invited", [False, True])
def test_scan_access_respects_invite_only(
    test_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    invite_only: bool,
    invited: bool,
) -> None:
    """Only invite-only deployments deny authenticated users without an invite."""
    from camply.server.app import app
    from camply.server.auth import CurrentUser, resolve_current_user
    from camply.server.config import backend_config

    monkeypatch.setattr(backend_config, "invite_only", invite_only)
    user = CurrentUser(id=uuid.uuid4(), email="invite@example.com", is_invited=invited)
    app.dependency_overrides[resolve_current_user] = lambda: user
    try:
        response = test_client.get("/api/scans")
    finally:
        app.dependency_overrides.pop(resolve_current_user)
    assert response.status_code == (403 if invite_only and not invited else 200)
    if response.status_code == 403:
        assert response.json()["detail"]["error"] == "ERR_INVITE_REQUIRED"


@pytest.mark.parametrize("method", ["get", "post", "patch", "delete"])
def test_all_scan_operations_require_invitation(
    test_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    method: str,
) -> None:
    """The invitation guard applies to detail, create, update, and delete routes."""
    from camply.server.app import app
    from camply.server.auth import CurrentUser, resolve_current_user
    from camply.server.config import backend_config

    monkeypatch.setattr(backend_config, "invite_only", True)
    user = CurrentUser(id=uuid.uuid4(), email="pending@example.com", is_invited=False)
    app.dependency_overrides[resolve_current_user] = lambda: user
    path = "/api/scans" if method == "post" else f"/api/scans/{uuid.uuid4()}"
    try:
        response = test_client.request(method, path, json={})
        profile = test_client.get("/api/me")
    finally:
        app.dependency_overrides.pop(resolve_current_user)
    assert response.status_code == 403
    assert profile.status_code == 200


def test_auth_config_includes_api_audience(
    test_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Frontend configuration includes the same audience the API validates."""
    from camply.server.config import backend_config

    monkeypatch.setattr(backend_config, "environment", "production")
    monkeypatch.setattr(backend_config, "auth_mode", AuthMode.AUTH0)
    monkeypatch.setattr(backend_config, "auth0_domain", "test.example.com")
    monkeypatch.setattr(backend_config, "auth0_client_id", "test-client")
    monkeypatch.setattr(backend_config, "auth0_mobile_client_id", "test-mobile-client")
    monkeypatch.setattr(
        backend_config,
        "auth0_mobile_callback_url",
        "https://camply.rocks/auth/callback",
    )
    monkeypatch.setattr(backend_config, "auth0_audience", "https://api.example.com")
    monkeypatch.setattr(backend_config, "invite_only", True)
    response = test_client.get("/api/auth-config")
    assert response.status_code == 200
    assert response.json()["auth0_audience"] == "https://api.example.com"
    assert response.json()["auth0_mobile_client_id"] == "test-mobile-client"
    assert (
        response.json()["auth0_mobile_callback_url"]
        == "https://camply.rocks/auth/callback"
    )
    assert response.json()["invite_only"] is True
    assert response.json()["signup_enabled"] is True


def test_auth_config_exposes_frontend_sentry_when_configured(
    test_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Public auth config exposes frontend Sentry settings only when configured."""
    from camply.server.config import backend_config

    monkeypatch.setattr(backend_config, "frontend_sentry_dsn", None)
    unconfigured = test_client.get("/api/auth-config").json()
    assert unconfigured["sentry_dsn"] is None
    assert unconfigured["sentry_environment"] is None
    assert unconfigured["sentry_traces_sample_rate"] == 0.0

    monkeypatch.setattr(
        backend_config, "frontend_sentry_dsn", "https://synthetic@example.invalid/1"
    )
    monkeypatch.setattr(backend_config, "environment", "production")
    monkeypatch.setattr(backend_config, "sentry_traces_sample_rate", 0.0)
    configured = test_client.get("/api/auth-config").json()
    assert configured["sentry_dsn"] == "https://synthetic@example.invalid/1"
    assert configured["sentry_environment"] == "production"
    assert configured["sentry_traces_sample_rate"] == 0.0


def test_android_assetlinks_well_known(
    test_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """/.well-known/assetlinks.json returns 404 when unconfigured and valid JSON when set."""
    from camply.server.config import backend_config

    monkeypatch.setattr(backend_config, "android_app_link_sha256", "")
    assert test_client.get("/.well-known/assetlinks.json").status_code == 404

    monkeypatch.setattr(
        backend_config,
        "android_app_link_sha256",
        "AA:BB:CC, DD:EE:FF",
    )
    response = test_client.get("/.well-known/assetlinks.json")
    assert response.status_code == 200
    assert response.json() == [
        {
            "relation": ["delegate_permission/common.handle_all_urls"],
            "target": {
                "namespace": "android_app",
                "package_name": "com.juftin.camply",
                "sha256_cert_fingerprints": ["AA:BB:CC", "DD:EE:FF"],
            },
        }
    ]


def test_local_environment_auto_login(
    test_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Local development automatically signs in without a local auth mode."""
    from camply.server.config import backend_config

    monkeypatch.setattr(backend_config, "auth_mode", AuthMode.NONE)
    monkeypatch.setattr(backend_config, "invite_only", True)
    response = test_client.get("/api/me")
    assert response.status_code == 200
    assert response.json()["is_invited"] is True
    config = test_client.get("/api/auth-config").json()
    assert config["auto_login"] is True
    assert config["signup_enabled"] is False
    assert test_client.get("/api/scans").status_code == 200


def test_basic_auth_mode_is_removed() -> None:
    """Legacy Basic configuration is rejected rather than enabling credentials."""
    from pydantic import ValidationError

    from camply.server.config import BackendConfig

    with pytest.raises(ValidationError):
        BackendConfig(auth_mode="basic")  # type: ignore[arg-type]


def test_local_auth_mode_is_removed() -> None:
    """The obsolete local mode is rejected rather than silently falling back."""
    from pydantic import ValidationError

    from camply.server.config import BackendConfig

    with pytest.raises(ValidationError):
        BackendConfig(auth_mode="local")  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "missing", ["auth0_domain", "auth0_audience", "auth0_client_id"]
)
def test_auth0_requires_complete_configuration(missing: str) -> None:
    """An incomplete deployed Auth0 setup fails during settings validation."""
    from pydantic import ValidationError

    from camply.server.config import BackendConfig

    values = {
        "environment": "production",
        "auth_mode": "auth0",
        "auth0_domain": "test.example.com",
        "auth0_audience": "https://api.example.com",
        "auth0_client_id": "client",
        missing: None,
    }
    with pytest.raises(ValidationError, match="Auth0 requires"):
        BackendConfig.model_validate(values)


def test_basic_credentials_never_authenticate(
    test_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Legacy Basic credentials cannot authenticate or trigger a browser prompt."""
    monkeypatch.setattr("camply.server.auth.backend_config.auth_mode", AuthMode.AUTH0)
    response = test_client.get(
        "/api/me", headers={"Authorization": "Basic YWRtaW46Y2FtcGx5"}
    )
    assert response.status_code == 401
    assert response.headers.get("www-authenticate", "").lower() != "basic"


def test_openapi_does_not_advertise_basic_auth(test_client: TestClient) -> None:
    """API clients must not be offered an HTTP Basic authentication scheme."""
    schema = test_client.get("/api/openapi.json").json()
    schemes = schema["components"]["securitySchemes"].values()
    assert all(scheme.get("scheme") != "basic" for scheme in schemes)


@pytest.mark.parametrize("path", ["/api/me", "/api/scans"])
def test_deployed_requests_require_application_login(
    test_client: TestClient, monkeypatch: pytest.MonkeyPatch, path: str
) -> None:
    """Deployed protected endpoints never fall back to automatic login."""
    monkeypatch.setattr("camply.server.auth.backend_config.auth_mode", AuthMode.AUTH0)
    response = test_client.get(path)
    assert response.status_code == 401
    assert response.headers.get("www-authenticate", "").lower() != "basic"


class TestNtfySettings:
    """Account-owned settings and safe partial updates."""

    def test_defaults_and_partial_updates(self, test_client: TestClient) -> None:
        user = test_client.get("/api/me").json()
        assert user["ntfy_topic"] == f"camply-{user['id'][:7]}"
        assert user["notification_providers"] == []
        test_client.patch("/api/me", json={"pushover_token": "keep-me"})
        response = test_client.patch(
            "/api/me",
            json={
                "notification_providers": ["ntfy"],
                "ntfy_server_url": "http://ntfy.internal/prefix/",
                "ntfy_access_token": "synthetic",
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert data["ntfy_topic"] == user["ntfy_topic"]
        assert data["ntfy_server_url"] == "http://ntfy.internal/prefix"
        assert data["pushover_token"] is None
        assert data["pushover_token_configured"] is True
        assert "keep-me" not in response.text
        data = test_client.patch("/api/me", json={"pushover_token": None}).json()
        assert data["notification_providers"] == ["ntfy"]
        assert data["pushover_token_configured"] is False
        assert data["ntfy_access_token"] is None
        assert data["ntfy_access_token_configured"] is True

    @pytest.mark.parametrize(
        "server",
        [
            "ftp://example.test",
            "https://user:pass@example.test",
            "https://example.test?token=secret",
            "https://example.test/#fragment",
            "http://",
            "https://example.test:invalid",
        ],
    )
    def test_invalid_server(self, test_client: TestClient, server: str) -> None:
        assert (
            test_client.patch("/api/me", json={"ntfy_server_url": server}).status_code
            == 422
        )

    def test_distinct_topics(self) -> None:
        from camply.db.models import User

        assert (
            User(email="a@example.test").ntfy_topic
            != User(email="b@example.test").ntfy_topic
        )

    def test_private_publisher_with_ntfy_sh_subscriptions(
        self, test_client: TestClient, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Public ntfy.sh subscriptions still expose an application-default choice."""
        from camply.db.notification_config import ntfy_config

        monkeypatch.setattr(ntfy_config, "subscription_url", "https://ntfy.sh")
        monkeypatch.setattr(ntfy_config, "publish_url", "http://ntfy.internal")
        test_client.patch("/api/me", json={"ntfy_server_url": None})
        for response in [
            test_client.get("/api/me"),
            test_client.patch("/api/me", json={"ntfy_server_url": None}),
        ]:
            assert response.status_code == 200
            assert response.json()["ntfy_default_subscription_url"] == "https://ntfy.sh"
            assert "ntfy.internal" not in response.text

    def test_server_changes_clear_tokens_unless_replaced(
        self, test_client: TestClient
    ) -> None:
        """Partial server updates cannot carry the old server's credentials forward."""
        test_client.patch(
            "/api/me",
            json={
                "ntfy_server_url": "https://old.example.test",
                "ntfy_access_token": "synthetic-old",
            },
        )
        response = test_client.patch(
            "/api/me", json={"ntfy_server_url": "https://old.example.test/"}
        )
        assert response.json()["ntfy_access_token"] is None
        assert response.json()["ntfy_access_token_configured"] is True
        response = test_client.patch(
            "/api/me", json={"ntfy_server_url": "https://new.example.test"}
        )
        assert response.json()["ntfy_access_token"] is None
        assert response.json()["ntfy_access_token_configured"] is False
        response = test_client.patch(
            "/api/me",
            json={
                "ntfy_server_url": None,
                "ntfy_access_token": "synthetic-replacement",
            },
        )
        assert response.json()["ntfy_access_token"] is None
        assert response.json()["ntfy_access_token_configured"] is True
        assert "synthetic-replacement" not in response.text

    def test_invalid_notification_provider(self, test_client: TestClient) -> None:
        assert (
            test_client.patch(
                "/api/me", json={"notification_providers": ["unknown"]}
            ).status_code
            == 422
        )

    def test_deployment_defaults_stay_private(
        self, test_client: TestClient, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from camply.db.notification_config import ntfy_config

        monkeypatch.setattr(
            ntfy_config, "subscription_url", "https://push.example.test/public"
        )
        monkeypatch.setattr(
            ntfy_config, "publish_url", "http://ntfy.internal:80/publish"
        )
        test_client.patch("/api/me", json={"ntfy_server_url": None})
        for response in [
            test_client.get("/api/me"),
            test_client.patch("/api/me", json={"notification_providers": ["ntfy"]}),
        ]:
            assert response.status_code == 200
            assert response.json()["ntfy_server_url"] is None
            assert (
                response.json()["ntfy_subscription_url"]
                == "https://push.example.test/public"
            )
            assert "ntfy.internal" not in response.text
            assert (
                response.json()["ntfy_default_subscription_url"]
                == "https://push.example.test/public"
            )
        data = test_client.patch(
            "/api/me", json={"ntfy_server_url": "https://custom.example.test/push/"}
        ).json()
        assert data["ntfy_subscription_url"] == "https://custom.example.test/push"
        assert data["ntfy_server_url"] == "https://custom.example.test/push"
        assert (
            data["ntfy_default_subscription_url"] == "https://push.example.test/public"
        )
        data = test_client.patch(
            "/api/me", json={"pushover_token": "keep-custom"}
        ).json()
        assert data["ntfy_server_url"] == "https://custom.example.test/push"
        response = test_client.patch("/api/me", json={"ntfy_server_url": None})
        assert (
            response.json()["ntfy_subscription_url"]
            == "https://push.example.test/public"
        )
        assert response.json()["ntfy_server_url"] is None
        assert "ntfy.internal" not in response.text

    def test_edit_ntfy_topic_and_preserve_partial_updates(
        self, test_client: TestClient
    ) -> None:
        response = test_client.patch("/api/me", json={"ntfy_topic": "my-camping-topic"})
        assert response.status_code == 200
        assert response.json()["ntfy_topic"] == "my-camping-topic"
        assert test_client.get("/api/me").json()["ntfy_topic"] == "my-camping-topic"
        assert (
            test_client.patch("/api/me", json={"pushover_token": "synthetic"}).json()[
                "ntfy_topic"
            ]
            == "my-camping-topic"
        )

    @pytest.mark.parametrize(
        "topic", ["", None, "has spaces", "with/slash", "a?token=secret", "a" * 65]
    )
    def test_invalid_topic(self, test_client: TestClient, topic: str | None) -> None:
        assert (
            test_client.patch("/api/me", json={"ntfy_topic": topic}).status_code == 422
        )

    def test_duplicate_topic_returns_conflict(self, test_client: TestClient) -> None:
        import asyncio

        from camply.db.models import User
        from tests.server.conftest import maker

        async def seed() -> None:
            async with maker() as session:
                session.add(
                    User(email="topic-owner@example.test", ntfy_topic="already-claimed")
                )
                await session.commit()

        asyncio.run(seed())
        previous = test_client.get("/api/me").json()["ntfy_topic"]
        response = test_client.patch("/api/me", json={"ntfy_topic": "already-claimed"})
        assert response.status_code == 409
        assert test_client.get("/api/me").json()["ntfy_topic"] == previous


class TestAuthSecurityEdgeCases:
    """Verify auth cache bounds, userinfo failure handling, password/session validation, and auto-login."""

    def test_userinfo_cache_evicts_expired_and_enforces_max_entries(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Bounded userinfo cache drops expired entries first, then oldest entries at capacity."""
        from camply.server import auth

        monkeypatch.setattr(auth, "_userinfo_cache", {})
        monkeypatch.setattr(auth, "_USERINFO_MAX_ENTRIES", 2)
        monkeypatch.setattr(auth, "_USERINFO_CACHE_TTL", 60.0)

        now = 1000.0
        monkeypatch.setattr(auth.time, "monotonic", lambda: now)
        auth._cache_userinfo("expired-token", {"email": "old@example.test"})
        now = 1070.0
        assert auth._get_cached_userinfo("expired-token") is None

        # Refill to capacity with 1 expired + 1 live, then add a 3rd to trigger expired cleanup
        auth._userinfo_cache["stale"] = auth._UserInfoCacheEntry(
            claims={"email": "stale@example.test"}, expires_at=now - 1
        )
        auth._cache_userinfo("live-1", {"email": "one@example.test"})
        auth._cache_userinfo("live-2", {"email": "two@example.test"})
        assert "stale" not in auth._userinfo_cache
        assert set(auth._userinfo_cache.keys()) == {"live-1", "live-2"}

        # Adding a 3rd live entry evicts the oldest live entry (FIFO)
        auth._cache_userinfo("live-3", {"email": "three@example.test"})
        assert set(auth._userinfo_cache.keys()) == {"live-2", "live-3"}

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        ("status_code", "body"),
        [
            (502, b"Bad Gateway"),
            (200, b"not-json"),
            (200, b'["list-instead-of-object"]'),
        ],
    )
    async def test_fetch_userinfo_rejects_upstream_errors_and_invalid_payloads(
        self,
        monkeypatch: pytest.MonkeyPatch,
        status_code: int,
        body: bytes,
    ) -> None:
        """Unexpected userinfo status codes or non-object JSON return 503."""
        import httpx2
        from fastapi import HTTPException

        from camply.server import auth

        monkeypatch.setattr(auth, "_userinfo_cache", {})
        monkeypatch.setattr(
            auth.backend_config, "auth0_domain", "tenant.example.auth0.com"
        )
        transport = httpx2.MockTransport(
            lambda _req: httpx2.Response(status_code=status_code, content=body)
        )
        monkeypatch.setattr(auth, "_userinfo_transport", transport)

        with pytest.raises(HTTPException) as exc_info:
            await auth._fetch_userinfo("synthetic-bearer-token")
        assert exc_info.value.status_code == 503

    @pytest.mark.parametrize(
        "malformed_hash",
        ["", "plain-text", "pbkdf2_sha256$only-two", "md5$salt$digest"],
    )
    def test_verify_password_rejects_malformed_hashes(
        self, malformed_hash: str
    ) -> None:
        """Malformed or wrong-algorithm password hashes fail closed."""
        from camply.server.auth import verify_password

        assert verify_password("any-password", malformed_hash) is False

    def test_verify_session_rejects_non_string_jti(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Session cookies with a non-string jti claim are rejected with 401."""
        import datetime as dt

        import jwt
        from fastapi import HTTPException
        from starlette.requests import Request

        from camply.server import auth

        monkeypatch.setattr(
            auth.backend_config, "session_secret", "test-secret-32chars"
        )
        monkeypatch.setattr(auth.backend_config, "login_username", "admin")
        monkeypatch.setattr(auth.backend_config, "login_password", "test-pass")
        token = jwt.encode(
            {
                "sub": str(uuid.uuid4()),
                "csrf": "csrf-tok",
                "credentials": "cred-v1",
                "jti": 12345,
                "exp": dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=1),
            },
            auth.session_signing_key(),
            algorithm="HS256",
        )
        request = Request(
            {
                "type": "http",
                "method": "GET",
                "path": "/api/me",
                "headers": [(b"cookie", f"camply_session={token}".encode())],
            }
        )
        with pytest.raises(HTTPException) as exc_info:
            auth.verify_session(request)
        assert exc_info.value.status_code == 401

    @pytest.mark.asyncio
    async def test_auto_login_restores_demoted_admin_flag(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When auto_login is active, a demoted local admin user regains admin access."""
        from camply.db.models import User
        from camply.server import auth
        from tests.server.conftest import maker

        admin_email = f"demoted-{uuid.uuid4().hex[:8]}@camply.local"
        monkeypatch.setattr(auth.backend_config, "admin_email", admin_email)
        monkeypatch.setattr(auth.backend_config, "auth_mode", AuthMode.NONE)

        async with maker() as session:
            session.add(User(email=admin_email, is_invited=True, is_admin=False))
            await session.commit()

            restored = await auth._get_or_create_admin_user(session)
            assert restored.email == admin_email
            assert restored.is_admin is True

    @pytest.mark.asyncio
    async def test_sync_auth0_email_rolls_back_on_integrity_error(self) -> None:
        """Concurrent email collision during Auth0 email sync rolls back and raises 409."""
        from unittest.mock import MagicMock

        from fastapi import HTTPException
        from sqlalchemy.exc import IntegrityError

        from camply.db.models import User
        from camply.server import auth

        user = User(
            id=uuid.uuid4(),
            auth0_id="auth0|sync-conflict",
            email="before@example.test",
            is_invited=True,
        )
        fake_session = AsyncMock()
        conflict_result = MagicMock()
        conflict_result.scalar_one_or_none.return_value = None
        fake_session.execute.return_value = conflict_result
        fake_session.commit.side_effect = IntegrityError("stmt", {}, Exception("dup"))

        with pytest.raises(HTTPException) as exc_info:
            await auth._sync_existing_auth0_user_email(
                fake_session, user, "taken@example.test"
            )
        assert exc_info.value.status_code == 409
        assert exc_info.value.detail["error"] == "ERR_EMAIL_CONFLICT"
        fake_session.rollback.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_auth0_provision_bootstraps_configured_admin_email(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """First-time Auth0 login matching CAMPLY_ADMIN_EMAIL gets admin and invited access."""
        from camply.server import auth
        from tests.server.conftest import maker

        owner_email = f"owner-{uuid.uuid4().hex[:8]}@example.test"
        other_email = f"camper-{uuid.uuid4().hex[:8]}@example.test"
        monkeypatch.setattr(auth.backend_config, "admin_email", owner_email.upper())

        async with maker() as session:
            owner = await auth._provision_auth0_user(
                session=session,
                auth0_id=f"auth0|owner-{uuid.uuid4().hex[:8]}",
                verified_email=owner_email,
            )
            assert owner.is_admin is True
            assert owner.is_invited is True

            other = await auth._provision_auth0_user(
                session=session,
                auth0_id=f"auth0|other-{uuid.uuid4().hex[:8]}",
                verified_email=other_email,
            )
            assert other.is_admin is False
            assert other.is_invited is False

    @pytest.mark.asyncio
    async def test_auth0_existing_user_promoted_for_configured_admin_email(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """An existing non-admin Auth0 user is promoted when CAMPLY_ADMIN_EMAIL matches."""
        from camply.db.models import User
        from camply.server import auth
        from tests.server.conftest import maker

        owner_email = f"existing-owner-{uuid.uuid4().hex[:8]}@example.test"
        auth0_id = f"auth0|existing-{uuid.uuid4().hex[:8]}"
        monkeypatch.setattr(auth.backend_config, "admin_email", owner_email)

        async with maker() as session:
            existing = User(
                auth0_id=auth0_id,
                email=owner_email,
                is_invited=False,
                is_admin=False,
            )
            session.add(existing)
            await session.commit()
            await session.refresh(existing)

            promoted = await auth._sync_existing_auth0_user_email(
                session=session,
                auth0_user=existing,
                verified_email=owner_email,
            )
            assert promoted.is_admin is True
            assert promoted.is_invited is True

    @pytest.mark.asyncio
    async def test_auth0_default_admin_email_never_bootstraps_admin(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The placeholder default admin@camply.local does not grant Auth0 admin access."""
        from camply.server import auth

        monkeypatch.setattr(auth.backend_config, "admin_email", "admin@camply.local")
        assert auth._is_configured_auth0_admin_email("admin@camply.local") is False
        assert auth._is_configured_auth0_admin_email(None) is False
