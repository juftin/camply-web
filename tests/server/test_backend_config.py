"""
Unit tests for BackendConfig timing and interval settings.
"""

import pytest

from camply.server.config import AuthMode, BackendConfig


class TestBackendConfigTiming:
    """
    Test suite for BackendConfig timing intervals and environment overrides.
    """

    def test_default_timing_intervals(self) -> None:
        """
        Verify default timing values for heartbeat interval and target cooldown.

        Heartbeat interval should default to 300 seconds (5 minutes).
        Target cooldown should default to 55 seconds.
        """
        config = BackendConfig()
        assert config.heartbeat_interval == 300
        assert config.target_cooldown == 55

    def test_heartbeat_interval_from_camply_heartbeat_interval_env(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """
        Verify CAMPLY_HEARTBEAT_INTERVAL environment variable overrides default.

        Parameters
        ----------
        monkeypatch : pytest.MonkeyPatch
            Pytest fixture to temporarily set environment variables.
        """
        monkeypatch.setenv("CAMPLY_HEARTBEAT_INTERVAL", "180")
        config = BackendConfig()
        assert config.heartbeat_interval == 180

    def test_target_cooldown_from_env(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """
        Verify CAMPLY_TARGET_COOLDOWN environment variable overrides default.

        Parameters
        ----------
        monkeypatch : pytest.MonkeyPatch
            Pytest fixture to temporarily set environment variables.
        """
        monkeypatch.setenv("CAMPLY_TARGET_COOLDOWN", "120")
        config = BackendConfig()
        assert config.target_cooldown == 120

    def test_explicit_keyword_arguments(self) -> None:
        """
        Verify BackendConfig initialization via keyword arguments.
        """
        config_heartbeat = BackendConfig(heartbeat_interval=150)
        assert config_heartbeat.heartbeat_interval == 150


class TestBackendConfigAuth0Management:
    """Tests for optional Auth0 Management API configuration validation."""

    def test_empty_strings_normalized_without_error(self) -> None:
        """Empty Compose placeholders do not trigger partial-credential errors."""
        config = BackendConfig(
            auth_mode=AuthMode.AUTH0,
            auth0_domain="tenant.example.test",
            auth0_audience="https://api.example.test",
            auth0_client_id="spa-client",
            auth0_management_client_id="",
            auth0_management_client_secret="",
            auth0_management_audience="   ",
        )
        assert config.auth0_management_client_id is None
        assert config.auth0_management_client_secret is None
        assert config.auth0_management_audience is None
        assert config.auth0_management_enabled is False

    def test_partial_management_credentials_rejected(self) -> None:
        """Setting only one of client ID or client secret fails validation."""
        with pytest.raises(ValueError, match="both client ID and client secret"):
            BackendConfig(
                auth_mode=AuthMode.AUTH0,
                auth0_domain="tenant.example.test",
                auth0_audience="https://api.example.test",
                auth0_client_id="spa-client",
                auth0_management_client_id="mgmt-client",
            )
        with pytest.raises(ValueError, match="both client ID and client secret"):
            BackendConfig(
                auth_mode=AuthMode.AUTH0,
                auth0_domain="tenant.example.test",
                auth0_audience="https://api.example.test",
                auth0_client_id="spa-client",
                auth0_management_client_secret="mgmt-secret",
            )

    def test_management_enabled_only_in_auth0_mode_with_both_credentials(self) -> None:
        """Management API deletion is active only in auth0 mode with complete M2M credentials."""
        enabled = BackendConfig(
            auth_mode=AuthMode.AUTH0,
            auth0_domain="tenant.example.test",
            auth0_audience="https://api.example.test",
            auth0_client_id="spa-client",
            auth0_management_client_id="mgmt-client",
            auth0_management_client_secret="mgmt-secret",
            auth0_management_audience="https://canonical.example.test/api/v2/",
        )
        assert enabled.auth0_management_enabled is True
        assert (
            enabled.auth0_management_audience
            == "https://canonical.example.test/api/v2/"
        )

        disabled_session = BackendConfig(
            auth_mode=AuthMode.SESSION,
            login_username="admin",
            login_password="secret",
            session_secret="x" * 32,
            auth0_domain="tenant.example.test",
            auth0_management_client_id="mgmt-client",
            auth0_management_client_secret="mgmt-secret",
        )
        assert disabled_session.auth0_management_enabled is False


class TestBackendConfigAbusePrevention:
    """Verify NoDecode CIDR parsing and blank env override normalization."""

    def test_empty_env_overrides_fall_back_safely(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Blank Compose env placeholders normalize to defaults or None."""
        from ipaddress import ip_network

        from camply.server.config import DEFAULT_TRUSTED_PROXY_CIDRS

        monkeypatch.setenv("CAMPLY_TRUSTED_PROXY_CIDRS", "   ")
        monkeypatch.setenv("CAMPLY_RATE_LIMIT_VALKEY_URL", "")
        monkeypatch.setenv("CAMPLY_CACHE_VALKEY_URL", "   ")
        monkeypatch.setenv("CAMPLY_EXPOSE_API_DOCS", "")

        config = BackendConfig()
        assert config.trusted_proxy_cidrs == [
            ip_network(cidr) for cidr in DEFAULT_TRUSTED_PROXY_CIDRS
        ]
        assert config.rate_limit_valkey_url is None
        assert config.cache_valkey_url is None
        assert config.expose_api_docs is None

    def test_trusted_proxy_cidrs_json_env_override(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """JSON CIDR arrays parse cleanly with NoDecode enabled."""
        from ipaddress import ip_network

        monkeypatch.setenv(
            "CAMPLY_TRUSTED_PROXY_CIDRS", '["10.0.0.0/8","192.168.0.0/16"]'
        )
        config = BackendConfig()
        assert config.trusted_proxy_cidrs == [
            ip_network("10.0.0.0/8"),
            ip_network("192.168.0.0/16"),
        ]
