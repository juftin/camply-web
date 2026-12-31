"""Shared notification deployment defaults used independently by API and worker runtimes."""

import json
import os
import re
from collections.abc import Iterable
from typing import Annotated, ClassVar, Literal, cast
from urllib.parse import urlsplit

from pydantic import Field, IPvAnyNetwork, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

# Supported per-user notification channels.
PushoverAppTokenSource = Literal["server", "personal"]
NotificationProviderName = Literal["mobile_app", "web_push", "ntfy", "pushover"]

# Canonical display and dispatch order for enabled notification methods.
NOTIFICATION_PROVIDER_ORDER: tuple[NotificationProviderName, ...] = (
    "mobile_app",
    "web_push",
    "ntfy",
    "pushover",
)

# Supported client runtimes for Web Push subscriptions.
WebPushClientType = Literal["mobile_app", "pwa", "browser"]


def normalize_notification_providers(
    providers: Iterable[str] | None,
) -> list[NotificationProviderName]:
    """Deduplicate and order notification providers canonically, ignoring unknowns."""
    if not providers:
        return []
    selected = {item for item in providers if item in NOTIFICATION_PROVIDER_ORDER}
    return [name for name in NOTIFICATION_PROVIDER_ORDER if name in selected]


# Fallback contact email used to build a default RFC 8292 VAPID subject.
DEFAULT_VAPID_EMAIL = "admin@camply.local"

# Maximum allowed length for a Web Push endpoint URL.
_MAX_WEB_PUSH_ENDPOINT_LENGTH = 2048

# Path prefix of opaque native relay endpoints.
PUSH_RELAY_ENDPOINT_PREFIX = "/api/push/v1/push/"

# The hosted relay expires each issued registration after this lifetime.
NATIVE_PUSH_REGISTRATION_DAYS = 180


def is_native_web_push_endpoint(endpoint: str) -> bool:
    """Identify the hosted relay's opaque subscription wire format."""
    path = urlsplit(endpoint).path
    return (
        path.startswith(PUSH_RELAY_ENDPOINT_PREFIX)
        and re.fullmatch(
            r"[A-Za-z0-9_-]{32}", path.removeprefix(PUSH_RELAY_ENDPOINT_PREFIX)
        )
        is not None
    )


def resolve_web_push_client_type(
    endpoint: str,
    *,
    client_type: str | None = None,
    device_label: str | None = None,
    user_agent: str | None = None,
) -> WebPushClientType:
    """Resolve the authoritative client runtime for a Web Push subscription."""
    if is_native_web_push_endpoint(endpoint):
        return "mobile_app"
    if client_type in {"pwa", "browser"}:
        return cast(WebPushClientType, client_type)
    label_lower = (device_label or "").lower()
    ua_lower = (user_agent or "").lower()
    if (
        "iphone" in label_lower
        or "ipad" in label_lower
        or "iphone" in ua_lower
        or "ipad" in ua_lower
    ):
        return "pwa"
    return "browser"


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
    allowed_private_networks: Annotated[list[IPvAnyNetwork], NoDecode] = Field(
        default_factory=list
    )
    """Explicit destination networks permitted for user-supplied custom ntfy servers."""

    @field_validator("allowed_private_networks", mode="before")
    @classmethod
    def empty_allowed_private_networks(cls, value: object) -> object:
        """Treat blank environment variables as empty and decode JSON CIDR lists."""
        if value is None:
            return []
        if isinstance(value, str):
            stripped = value.strip()
            if not stripped:
                return []
            return json.loads(stripped)
        return value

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
    allowed_private_networks: list[IPvAnyNetwork] = Field(default_factory=list)
    """Explicit destination networks allowed for private push distributors."""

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
    def validate_key_pair_presence(self) -> "WebPushConfig":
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


ntfy_config = NtfyConfig()
web_push_config = WebPushConfig()
