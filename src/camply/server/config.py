"""
Backend Application Configuration via pydantic-settings.
"""

import json
from enum import Enum
from ipaddress import ip_network
from pathlib import Path
from typing import Annotated, ClassVar, Literal, Optional
from urllib.parse import urlsplit

from pydantic import Field, IPvAnyNetwork, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

DEFAULT_TRUSTED_PROXY_CIDRS: tuple[str, ...] = (
    "127.0.0.0/8",
    "::1/128",
    "10.0.0.0/8",
    "172.16.0.0/12",
    "192.168.0.0/16",
    "100.64.0.0/10",
    "fc00::/7",
)


class TrustedProxyMode(str, Enum):
    """Select how the API derives visitor IP addresses behind proxies."""

    DIRECT = "direct"
    CLOUDFLARE = "cloudflare"
    FORWARDED = "forwarded"


class AuthMode(str, Enum):
    """Owner-selected authentication: automatic login, sessions, or Auth0."""

    NONE = "none"
    SESSION = "session"
    AUTH0 = "auth0"


class RuntimeMode(str, Enum):
    """Select a distributed deployment or one self-contained Python process."""

    DISTRIBUTED = "distributed"
    STANDALONE = "standalone"


class BackendConfig(BaseSettings):
    """Configuration for the FastAPI backend application."""

    _MIN_SESSION_SECRET_LENGTH: ClassVar[int] = 32
    """Minimum configured signing-secret length for shared-account sessions."""

    model_config: ClassVar[SettingsConfigDict] = SettingsConfigDict(
        env_prefix="CAMPLY_",
        case_sensitive=False,
    )

    # Deployment environment
    environment: str = "local"
    debug: bool = True
    expose_api_docs: bool | None = None
    """Expose /api/docs and /api/openapi.json (defaults to CAMPLY_DEBUG when unset)."""
    runtime_mode: RuntimeMode = RuntimeMode.DISTRIBUTED
    """Execution mode, independent of authentication and environment."""
    frontend_dir: Optional[Path] = None
    """Built asset override; otherwise use assets bundled with the backend."""
    geoip_db_path: Optional[Path] = None
    """Optional path to a MaxMind/DB-IP City MMDB file for /api/location lookups."""

    # Proxy trust & abuse prevention
    trusted_proxy_mode: TrustedProxyMode = TrustedProxyMode.DIRECT
    """Client IP derivation mode: direct, cloudflare, or forwarded."""
    trusted_proxy_cidrs: Annotated[list[IPvAnyNetwork], NoDecode] = Field(
        default_factory=lambda: [
            ip_network(cidr) for cidr in DEFAULT_TRUSTED_PROXY_CIDRS
        ]
    )
    """Peer IP ranges permitted to supply forwarding headers."""
    api_rate_limit_enabled: bool = True
    """Enable API IP and account rate limiting."""
    api_rate_limit_storage: Literal["auto", "valkey", "memory"] = "auto"
    """Rate-limit backend: auto (Valkey when distributed), valkey, or memory."""
    rate_limit_valkey_url: str | None = Field(default=None, repr=False)
    """Optional Valkey URL override for rate limits and alert cooldowns."""
    cache_valkey_url: str | None = Field(default=None, repr=False)
    """Optional Valkey URL override for ephemeral search and catalog caches."""
    api_max_body_bytes: int = Field(default=131072, ge=1024)
    """Maximum allowed request body size in bytes for regular API routes (128 KiB)."""

    # Authentication
    auth_mode: AuthMode = AuthMode.NONE
    invite_only: bool = False
    """Require an invitation before users can manage scans."""
    max_active_scans_per_user: int = Field(default=5, ge=1)
    """Maximum active scans per non-admin user; admins are unlimited."""
    max_total_scans_per_user: int = Field(default=25, ge=1)
    """Maximum total saved scans (active + paused) per non-admin user."""
    max_scan_window_days: int = Field(default=365, ge=1)
    """Maximum allowed date span in days between check-in and check-out for non-admin users."""
    max_active_targets_per_user: int = Field(default=100, ge=1)
    """Maximum active expanded campground targets per non-admin user."""
    max_web_push_subscriptions_per_user: int = Field(default=15, ge=1)
    """Maximum registered Web Push subscriptions per non-admin user."""
    access_request_alert_cooldown_seconds: int = Field(default=300, ge=0)
    """Minimum interval between admin push alerts for new access requests (0 disables)."""
    auth0_domain: Optional[str] = None
    auth0_audience: Optional[str] = None
    auth0_client_id: Optional[str] = None
    auth0_mobile_client_id: Optional[str] = None
    auth0_mobile_callback_url: Optional[str] = None
    """Optional HTTPS App Link / Universal Link callback URL for native mobile Auth0 login."""
    auth0_management_client_id: Optional[str] = None
    """Optional Auth0 M2M client ID for deleting external Auth0 user identities."""
    auth0_management_client_secret: Optional[str] = Field(default=None, repr=False)
    """Optional Auth0 M2M client secret for Management API user deletion."""
    auth0_management_audience: Optional[str] = None
    """Optional Auth0 Management API audience override (defaults to https://<auth0_domain>/api/v2/)."""
    android_app_link_sha256: str = ""
    """Comma-separated SHA-256 signing certificate fingerprints for /.well-known/assetlinks.json."""
    android_app_link_package: str = "com.juftin.camply"
    """Android application package name for /.well-known/assetlinks.json."""
    admin_email: str = "admin@camply.local"
    login_username: Optional[str] = None
    """Shared account username for in-app session login."""
    login_password: Optional[str] = Field(default=None, repr=False)
    """Shared account password, supplied through environment configuration."""
    session_secret: Optional[str] = Field(default=None, repr=False)
    """Signing secret for session cookies; at least 32 characters."""
    session_max_age: int = Field(default=2592000, ge=1)
    """Absolute cookie-session lifetime in seconds (30 days by default)."""
    session_cookie_secure: bool = True
    """Require HTTPS for session cookies; disable explicitly for local HTTP."""

    # Sentry
    sentry_dsn: Optional[str] = None
    frontend_sentry_dsn: Optional[str] = None
    sentry_traces_sample_rate: float = 0.0

    # Prometheus multiprocess
    prometheus_multiproc_dir: Optional[str] = None

    # Operations & Prometheus / VictoriaMetrics monitoring dependencies
    valkey_url: str = "redis://localhost:6379/0"
    prometheus_url: str = "http://localhost:9090"
    prometheus_extra_filter: Optional[str] = None
    """Optional PromQL label matcher (e.g. 'namespace="camply"') injected into Trends queries."""

    # Hosted mobile push relay
    push_bridge_origin: str | None = None
    push_bridge_ios_app_id: str | None = None
    push_bridge_android_app_id: str | None = None
    push_bridge_valkey_url: str | None = Field(default=None, repr=False)

    @model_validator(mode="after")
    def validate_push_bridge(self) -> "BackendConfig":
        """Enable the hosted relay with an HTTPS origin and at least one app ID."""
        if not self.push_bridge_origin:
            return self
        origin = urlsplit(self.push_bridge_origin)
        if (
            origin.scheme != "https"
            or not origin.hostname
            or origin.username
            or origin.password
            or origin.path not in ("", "/")
            or origin.query
            or origin.fragment
        ):
            raise ValueError("CAMPLY_PUSH_BRIDGE_ORIGIN must be an HTTPS origin")
        if not self.push_bridge_ios_app_id and not self.push_bridge_android_app_id:
            raise ValueError(
                "At least one hosted push bridge Firebase app ID is required"
            )
        host = origin.hostname
        if ":" in host:
            host = f"[{host}]"
        port = f":{origin.port}" if origin.port not in (None, 443) else ""
        self.push_bridge_origin = f"https://{host}{port}"
        return self

    # Worker timing mirrors (heartbeat & cooldown)
    heartbeat_interval: int = Field(
        default=300,
        gt=0,
        description="Interval in seconds for periodic campsite availability discovery (defaults to 300s = 5m).",
    )
    """Heartbeat interval in seconds for target discovery and availability searching."""
    target_cooldown: int = Field(
        default=55,
        gt=0,
        description="How stale a target must be before re-checking in seconds.",
    )
    """Minimum seconds elapsed before a previously checked target is re-scanned."""

    # CORS
    cors_origins: list[str] = [
        "http://localhost:5173",
        "https://camply.rocks",
    ]
    """Allowed CORS origins list."""
    cors_origin_regex: Optional[str] = (
        r"^(https?://(localhost|127\.0\.0\.1|0\.0\.0\.0|100\.\d{1,3}\.\d{1,3}\.\d{1,3}|.*\.ts\.net)(:\d+)?"
        r"|https://(?:[a-z0-9-]+\.)?camply-81r\.pages\.dev)$"
    )
    """Trust local/Tailscale origins and HTTPS deployments of the camply Pages project."""

    @field_validator("trusted_proxy_cidrs", mode="before")
    @classmethod
    def _default_empty_trusted_proxy_cidrs(cls, value: object) -> object:
        """Treat blank env overrides as defaults and decode JSON CIDR lists."""
        if value is None:
            return [ip_network(cidr) for cidr in DEFAULT_TRUSTED_PROXY_CIDRS]
        if isinstance(value, str):
            stripped = value.strip()
            if not stripped:
                return [ip_network(cidr) for cidr in DEFAULT_TRUSTED_PROXY_CIDRS]
            return json.loads(stripped)
        return value

    @field_validator(
        "rate_limit_valkey_url",
        "cache_valkey_url",
        "expose_api_docs",
        mode="before",
    )
    @classmethod
    def _empty_optional_to_none(cls, value: object) -> object:
        """Normalize empty Compose/env strings to None for optional overrides."""
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @property
    def docs_exposed(self) -> bool:
        """Return True when OpenAPI JSON and Swagger UI should be mounted."""
        return self.expose_api_docs if self.expose_api_docs is not None else self.debug

    @property
    def auto_login(self) -> bool:
        """Use the shared admin identity when automatic login is selected."""
        return self.auth_mode == AuthMode.NONE

    @property
    def signup_enabled(self) -> bool:
        """Offer account registration only when Auth0 handles login."""
        return self.auth_mode == AuthMode.AUTH0

    @property
    def auth0_management_enabled(self) -> bool:
        """Return True when Auth0 Management API user deletion is configured."""
        return self.auth_mode == AuthMode.AUTH0 and bool(
            self.auth0_domain
            and self.auth0_management_client_id
            and self.auth0_management_client_secret
        )

    @model_validator(mode="after")
    def validate_auth_config(self) -> "BackendConfig":
        """Reject incomplete configuration for the selected authentication mode."""
        mgmt_id = (self.auth0_management_client_id or "").strip() or None
        mgmt_secret = (self.auth0_management_client_secret or "").strip() or None
        mgmt_audience = (self.auth0_management_audience or "").strip() or None
        self.auth0_management_client_id = mgmt_id
        self.auth0_management_client_secret = mgmt_secret
        self.auth0_management_audience = mgmt_audience
        if bool(mgmt_id) != bool(mgmt_secret):
            raise ValueError(
                "Auth0 Management API requires both client ID and client secret"
            )
        if not self.auto_login and self.auth_mode == AuthMode.AUTH0:
            if not all((self.auth0_domain, self.auth0_audience, self.auth0_client_id)):
                raise ValueError("Auth0 requires domain, audience, and client ID")
        if self.auth_mode == AuthMode.SESSION:
            if not self.login_username or not self.login_password:
                raise ValueError("Session login requires username and password")
            if (
                not self.session_secret
                or len(self.session_secret) < self._MIN_SESSION_SECRET_LENGTH
            ):
                raise ValueError(
                    "Session login requires a signing secret of at least 32 characters"
                )
        return self


backend_config = BackendConfig()
