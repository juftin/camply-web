"""Shared notification deployment defaults used independently by API and worker runtimes."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Annotated, ClassVar, Literal
from urllib.parse import urlsplit

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

APNS_PRODUCTION_URL = "https://api.push.apple.com"
# Production Apple Push Notification service HTTP/2 endpoint.

APNS_SANDBOX_URL = "https://api.sandbox.push.apple.com"
# Sandbox Apple Push Notification service HTTP/2 endpoint.

FCM_DEFAULT_API_URL = "https://fcm.googleapis.com"
# Default Firebase Cloud Messaging HTTP v1 API base URL.

FCM_DEFAULT_TOKEN_URL = "https://oauth2.googleapis.com/token"
# Default Google OAuth2 token exchange endpoint for FCM service accounts.

# Supported per-user notification channels.
NotificationProviderName = Literal["pushover", "ntfy", "web_push", "mobile"]

# Fallback contact email used to build a default RFC 8292 VAPID subject.
DEFAULT_VAPID_EMAIL = "admin@camply.local"

# Maximum allowed length for a Web Push endpoint URL.
_MAX_WEB_PUSH_ENDPOINT_LENGTH = 2048


def validate_ntfy_url(value: str) -> str:
    """Normalize HTTP(S) server bases without credentials, queries or fragments."""
    value = value.strip().rstrip("/")
    parsed = urlsplit(value)
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.hostname
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
        or any(char.isspace() or not char.isprintable() for char in value)
    ):
        raise ValueError(
            "Use an HTTP(S) server URL without credentials, query or fragment"
        )
    _ = parsed.port
    return value


def validate_web_push_endpoint(value: str) -> str:
    """Validate an HTTPS push-service endpoint URL without credentials."""
    cleaned = value.strip()
    if not cleaned or len(cleaned) > _MAX_WEB_PUSH_ENDPOINT_LENGTH:
        raise ValueError(
            f"Web Push endpoint must be between 1 and {_MAX_WEB_PUSH_ENDPOINT_LENGTH} characters"
        )
    if any(char.isspace() or not char.isprintable() for char in cleaned):
        raise ValueError("Web Push endpoint must not contain whitespace")
    parsed = urlsplit(cleaned)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username
        or parsed.password
    ):
        raise ValueError(
            "Web Push endpoint must be a valid HTTPS URL without credentials"
        )
    _ = parsed.port
    return cleaned


def validate_vapid_subject(value: str) -> str:
    """Validate an RFC 8292 VAPID ``sub`` claim (``mailto:`` or ``https:`` URI)."""
    cleaned = value.strip()
    if not cleaned or any(char.isspace() or not char.isprintable() for char in cleaned):
        raise ValueError("VAPID subject must be a mailto: or https:// URI")
    if cleaned.startswith("mailto:"):
        address = cleaned[len("mailto:") :]
        if address.count("@") != 1:
            raise ValueError("VAPID mailto: subject must contain a valid email address")
        local, domain = address.split("@", 1)
        if not local or not domain or "." not in domain or not all(domain.split(".")):
            raise ValueError("VAPID mailto: subject must contain a valid email address")
        return cleaned
    parsed = urlsplit(cleaned)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username
        or parsed.password
    ):
        raise ValueError("VAPID subject must be a mailto: or https:// URI")
    _ = parsed.port
    return cleaned


def default_vapid_subject() -> str:
    """Derive a valid RFC 8292 ``mailto:`` subject from environment or default."""
    candidate = os.environ.get("CAMPLY_ADMIN_EMAIL", "").strip()
    if candidate:
        try:
            return validate_vapid_subject(f"mailto:{candidate}")
        except ValueError:
            pass
    return f"mailto:{DEFAULT_VAPID_EMAIL}"


class NtfyConfig(BaseSettings):
    """Public subscription default and optional private publishing override."""

    model_config: ClassVar[SettingsConfigDict] = SettingsConfigDict(
        env_prefix="CAMPLY_NTFY_"
    )
    subscription_url: str = "https://ntfy.sh"
    publish_url: str | None = Field(default=None, repr=False)

    @field_validator("publish_url", mode="before")
    @classmethod
    def empty_publish_url(cls, value: str | None) -> str | None:
        """An empty deployment override uses the public subscription server."""
        return value or None

    @field_validator("subscription_url", "publish_url")
    @classmethod
    def validate_url(cls, value: str | None) -> str | None:
        """Validate deployment URLs using the same rules as custom servers."""
        return validate_ntfy_url(value) if value is not None else None

    def publish_server(self, custom_server: str | None) -> str:
        """Use custom servers for both directions, otherwise apply deployment defaults."""
        return custom_server or self.publish_url or self.subscription_url

    def subscription_server(self, custom_server: str | None) -> str:
        """Expose only a public subscription server to users."""
        return custom_server or self.subscription_url


class WebPushConfig(BaseSettings):
    """Optional explicit VAPID overrides; unset values fall back to DB auto-generation."""

    model_config: ClassVar[SettingsConfigDict] = SettingsConfigDict(
        env_prefix="CAMPLY_VAPID_",
        case_sensitive=False,
    )

    public_key: str | None = None
    """Optional base64url-encoded 65-byte uncompressed P-256 public key."""
    private_key: str | None = Field(default=None, repr=False)
    """Optional base64url 32-byte private scalar or PEM-encoded P-256 private key."""
    subject: str | None = None
    """Optional RFC 8292 subject URI (``mailto:`` or ``https:``)."""

    @field_validator("public_key", "private_key", "subject", mode="before")
    @classmethod
    def empty_to_none(cls, value: str | None) -> str | None:
        """Treat blank environment variables as unset."""
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return value

    @field_validator("subject")
    @classmethod
    def validate_subject(cls, value: str | None) -> str | None:
        """Validate an explicit VAPID subject URI when provided."""
        return validate_vapid_subject(value) if value is not None else None

    @model_validator(mode="after")
    def validate_key_pair_presence(self) -> WebPushConfig:
        """Require either both explicit VAPID keys or neither."""
        if bool(self.public_key) != bool(self.private_key):
            raise ValueError(
                "Set both CAMPLY_VAPID_PUBLIC_KEY and CAMPLY_VAPID_PRIVATE_KEY, "
                "or leave both unset for automatic generation."
            )
        return self

    def resolved_subject(self) -> str:
        """Return configured subject or derive a valid default ``mailto:`` subject."""
        return self.subject or default_vapid_subject()


class ApnsConfig(BaseSettings):
    """Apple Push Notification service (APNs HTTP/2) token-auth configuration."""

    model_config: ClassVar[SettingsConfigDict] = SettingsConfigDict(
        env_prefix="CAMPLY_APNS_",
        case_sensitive=False,
    )

    key_id: str | None = None
    team_id: str | None = None
    bundle_id: str = "com.camply.mobile"
    private_key: str | None = Field(default=None, repr=False)
    private_key_path: str | None = Field(default=None, repr=False)
    use_sandbox: bool = False
    api_url: str | None = None

    @field_validator(
        "key_id",
        "team_id",
        "private_key",
        "private_key_path",
        "api_url",
        mode="before",
    )
    @classmethod
    def _empty_to_none(cls, value: str | None) -> str | None:
        """Treat blank environment strings as unset."""
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return value

    @field_validator("api_url")
    @classmethod
    def _validate_api_url(cls, value: str | None) -> str | None:
        """Validate an optional custom APNs endpoint."""
        return validate_ntfy_url(value) if value is not None else None

    @property
    def effective_api_url(self) -> str:
        """Return the configured APNs base URL for production or sandbox."""
        if self.api_url:
            return self.api_url
        return APNS_SANDBOX_URL if self.use_sandbox else APNS_PRODUCTION_URL

    def load_private_key(self) -> str | None:
        """Return the PEM-encoded ``.p8`` signing key from env or disk."""
        if self.private_key:
            return self.private_key.replace("\\n", "\n")
        if self.private_key_path:
            path = Path(self.private_key_path)
            if path.is_file():
                content = path.read_text(encoding="utf-8").strip()
                return content or None
        return None

    @property
    def is_configured(self) -> bool:
        """Return whether APNs credentials are completely configured."""
        return bool(
            self.key_id
            and self.team_id
            and self.bundle_id.strip()
            and self.load_private_key()
        )


class FcmConfig(BaseSettings):
    """Firebase Cloud Messaging HTTP v1 service-account configuration."""

    model_config: ClassVar[SettingsConfigDict] = SettingsConfigDict(
        env_prefix="CAMPLY_FCM_",
        case_sensitive=False,
    )

    service_account_json: str | None = Field(default=None, repr=False)
    service_account_path: str | None = Field(default=None, repr=False)
    project_id: str | None = None
    token_url: str | None = None
    api_url: str = FCM_DEFAULT_API_URL

    @field_validator(
        "service_account_json",
        "service_account_path",
        "project_id",
        "token_url",
        mode="before",
    )
    @classmethod
    def _empty_to_none(cls, value: str | None) -> str | None:
        """Treat blank environment strings as unset."""
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return value

    @field_validator("api_url", "token_url")
    @classmethod
    def _validate_urls(cls, value: str | None) -> str | None:
        """Validate FCM API and token URLs."""
        return validate_ntfy_url(value) if value is not None else None

    def load_service_account(self) -> dict[str, str] | None:
        """Parse and validate the Google service account credentials."""
        raw: str | None = self.service_account_json
        if not raw and self.service_account_path:
            path = Path(self.service_account_path)
            if path.is_file():
                raw = path.read_text(encoding="utf-8").strip()
        if not raw:
            return None
        try:
            parsed = json.loads(raw)
        except ValueError:
            return None
        if not isinstance(parsed, dict):
            return None
        client_email = parsed.get("client_email")
        private_key = parsed.get("private_key")
        project_id = self.project_id or parsed.get("project_id")
        token_uri = self.token_url or parsed.get("token_uri") or FCM_DEFAULT_TOKEN_URL
        if (
            not isinstance(client_email, str)
            or not client_email.strip()
            or not isinstance(private_key, str)
            or not private_key.strip()
            or not isinstance(project_id, str)
            or not project_id.strip()
            or not isinstance(token_uri, str)
            or not token_uri.strip()
        ):
            return None
        return {
            "client_email": client_email.strip(),
            "private_key": private_key.replace("\\n", "\n"),
            "project_id": project_id.strip(),
            "token_uri": validate_ntfy_url(token_uri),
        }

    @property
    def is_configured(self) -> bool:
        """Return whether FCM service account credentials are completely configured."""
        return self.load_service_account() is not None


def _default_gorush_platforms() -> list[Literal["ios", "android"]]:
    """Default platforms routed through a configured Gorush push gateway."""
    return ["android", "ios"]


class GorushConfig(BaseSettings):
    """Optional Gorush push relay configuration shared by API and worker runtimes."""

    model_config: ClassVar[SettingsConfigDict] = SettingsConfigDict(
        env_prefix="CAMPLY_GORUSH_",
        case_sensitive=False,
    )

    url: str | None = None
    api_key: str | None = Field(default=None, repr=False)
    platforms: Annotated[list[Literal["ios", "android"]], NoDecode] = Field(
        default_factory=_default_gorush_platforms
    )
    ios_topic: str = "com.camply.mobile"

    @field_validator("url", "api_key", mode="before")
    @classmethod
    def _empty_to_none(cls, value: str | None) -> str | None:
        """Treat blank environment strings as unset."""
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return value

    @field_validator("url")
    @classmethod
    def _validate_url(cls, value: str | None) -> str | None:
        """Validate the Gorush base URL without credentials, query, or fragment."""
        return validate_ntfy_url(value) if value is not None else None

    @field_validator("platforms", mode="before")
    @classmethod
    def _parse_platforms(cls, value: object) -> object:
        """Accept either a JSON list or comma-separated platform names."""
        if isinstance(value, str):
            stripped = value.strip()
            if not stripped:
                return []
            if stripped.startswith("["):
                return json.loads(stripped)
            return [
                item.strip().lower() for item in stripped.split(",") if item.strip()
            ]
        return value

    @property
    def is_configured(self) -> bool:
        """Return whether a Gorush relay URL is configured."""
        return bool(self.url and self.platforms)


class MobilePushConfig:
    """Combined APNs (iOS), FCM (Android), and optional Gorush relay configuration."""

    def __init__(
        self,
        apns: ApnsConfig | None = None,
        fcm: FcmConfig | None = None,
        gorush: GorushConfig | None = None,
    ) -> None:
        """Initialize mobile push settings from environment defaults or overrides."""
        self.apns = apns or ApnsConfig()
        self.fcm = fcm or FcmConfig()
        self.gorush = gorush or GorushConfig()

    def configured_platforms(self) -> list[Literal["ios", "android"]]:
        """Return the sorted list of native mobile push platforms enabled on this server."""
        enabled: set[Literal["ios", "android"]] = set()
        if self.fcm.is_configured:
            enabled.add("android")
        if self.apns.is_configured:
            enabled.add("ios")
        if self.gorush.is_configured:
            enabled.update(self.gorush.platforms)
        ordered: list[Literal["ios", "android"]] = []
        if "android" in enabled:
            ordered.append("android")
        if "ios" in enabled:
            ordered.append("ios")
        return ordered

    @property
    def is_configured(self) -> bool:
        """Return whether at least one mobile push transport is configured."""
        return bool(self.configured_platforms())


ntfy_config = NtfyConfig()
web_push_config = WebPushConfig()
mobile_push_config = MobilePushConfig()
