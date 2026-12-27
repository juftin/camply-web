"""RFC 8291 (aes128gcm) + RFC 8292 (VAPID ES256) Web Push delivery provider."""

from __future__ import annotations

import asyncio
import base64
import datetime as dt
import hashlib
import hmac
import ipaddress
import json
import socket
import time
import uuid
from collections.abc import Awaitable, Callable, Sequence
from contextlib import AsyncExitStack
from dataclasses import dataclass, field
from http import HTTPStatus
from typing import Any, Literal
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import getproxies, proxy_bypass

import httpx2
import structlog
from sqlalchemy import and_, delete, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from camply.db.models.web_push import WebPushSubscription, WebPushVapidKey
from camply.db.notification_config import (
    NATIVE_PUSH_REGISTRATION_DAYS,
    PUSH_RELAY_ENDPOINT_PREFIX,
    WebPushConfig,
    is_native_web_push_endpoint,
    validate_web_push_endpoint,
    web_push_config,
)
from camply.notifications.base import BaseNotificationProvider, NotificationDTO

try:
    from cryptography.exceptions import InvalidKey
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
    from pywebpush import WebPusher, WebPushException

    _HAS_CRYPTOGRAPHY = True
except ModuleNotFoundError as exc:  # pragma: no cover - exercised in base-only wheel
    if exc.name not in {"cryptography", "pywebpush"}:
        raise
    _HAS_CRYPTOGRAPHY = False

logger = structlog.getLogger(__name__)

# RFC 8188 / RFC 8291 / RFC 8292 Web Push protocol and payload bounds.
_MAX_PLAINTEXT_BYTES = 2900 - 103  # Bridge limit minus header, delimiter and tag.
_P256_PRIVATE_BYTES = 32
_P256_UNCOMPRESSED_PUBLIC_BYTES = 65
_UNCOMPRESSED_POINT_PREFIX = 0x04
_AUTH_SECRET_BYTES = 16
_HTTPS_DEFAULT_PORT = 443
_VAPID_TTL_SECONDS = 12 * 3600
PUSH_MESSAGE_TTL_SECONDS = 86400
_NATIVE_PUSH_EXPIRY_GRACE = dt.timedelta(days=30)
_MAX_TITLE_CHARS = 120
_MAX_BODY_CHARS = 1200
_COMPACT_ROUTE_BYTES = 128
_COMPACT_TAG_BYTES = 128
_REQUEST_TIMEOUT = 10.0


class WebPushError(Exception):
    """Base error for Web Push delivery failures."""


class WebPushDestinationError(WebPushError):
    """A push endpoint resolved outside the allowed destination networks."""


async def resolve_web_push_addresses(url: httpx2.URL) -> tuple[str, ...]:
    """Resolve vetted addresses for pinned HTTPS connection attempts."""
    async with asyncio.timeout(_REQUEST_TIMEOUT):
        records = await asyncio.get_running_loop().getaddrinfo(
            url.host, url.port or _HTTPS_DEFAULT_PORT, type=socket.SOCK_STREAM
        )
    addresses = []
    for record in records:
        address = ipaddress.ip_address(record[4][0])
        if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped:
            address = address.ipv4_mapped
        if (
            address.is_global
            and not address.is_multicast
            and not (
                isinstance(address, ipaddress.IPv6Address) and address.is_site_local
            )
        ) or any(
            address in network for network in web_push_config.allowed_private_networks
        ):
            addresses.append(str(address))
    if not addresses:
        raise WebPushDestinationError(
            "Push service address is outside the allowed networks"
        )
    return tuple(dict.fromkeys(addresses))


class WebPushTransientError(WebPushError):
    """Retryable upstream push-service failure (429, 5xx, transport, timeout)."""


class WebPushPermanentError(WebPushError):
    """Non-retryable Web Push failure (all endpoints expired or permanently rejected)."""


@dataclass(frozen=True, slots=True)
class VapidKeyPair:
    """Resolved VAPID ECDSA P-256 credentials used to authenticate Web Push calls."""

    public_key: str
    """Unpadded base64url-encoded 65-byte uncompressed P-256 public key."""
    private_key: str = field(repr=False)
    """Unpadded base64url-encoded 32-byte private scalar or PEM private key."""
    subject: str
    """RFC 8292 ``sub`` claim URI (``mailto:`` or ``https:``)."""


@dataclass(frozen=True, slots=True)
class WebPushTarget:
    """Plain subscription snapshot decoupled from SQLAlchemy session state."""

    id: uuid.UUID
    """Database identifier of the ``web_push_subscriptions`` row."""
    endpoint: str = field(repr=False)
    """Bearer HTTPS push service endpoint URL."""
    p256dh: str = field(repr=False)
    """Base64url-encoded client ECDH P-256 public key."""
    auth: str = field(repr=False)
    """Base64url-encoded 16-byte authentication secret."""


@dataclass(slots=True)
class WebPushDeliveryResult:
    """Outcome summary for a multi-subscription Web Push fan-out attempt."""

    sent_ids: list[uuid.UUID] = field(default_factory=list)
    """Subscription IDs accepted with an HTTP 2xx response."""
    expired_ids: list[uuid.UUID] = field(default_factory=list)
    """Subscription IDs that returned HTTP 404 or 410."""
    transient_failures: int = 0
    """Count of subscriptions that failed with a retryable error."""
    permanent_failures: int = 0
    """Count of subscriptions that failed permanently (excluding 404/410)."""

    @property
    def accepted(self) -> bool:
        """Return True when at least one subscription accepted the push message."""
        return len(self.sent_ids) > 0

    @property
    def should_retry(self) -> bool:
        """Return True when nothing was accepted and a transient failure occurred."""
        return not self.accepted and self.transient_failures > 0


def _require_cryptography() -> None:
    """Ensure the optional ``cryptography`` dependency is available before crypto use."""
    if not _HAS_CRYPTOGRAPHY:
        raise RuntimeError(
            "Web Push notifications require installing 'camply-web[server]' "
            "or 'camply-web[distributed]'."
        )


def b64url_encode(data: bytes) -> str:
    """Encode raw bytes as unpadded URL-safe base64 per RFC 7515 / RFC 8292."""
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def b64url_decode(value: str) -> bytes:
    """Decode padded or unpadded URL-safe base64, rejecting invalid characters."""
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("Base64url value must not be empty")
    padded = cleaned + "=" * (-len(cleaned) % 4)
    try:
        return base64.urlsafe_b64decode(padded.encode("ascii"))
    except (ValueError, UnicodeEncodeError) as exc:
        raise ValueError("Invalid base64url encoding") from exc


def validate_p256_public_key(key_b64: str) -> bytes:
    """Validate and decode a 65-byte uncompressed P-256 public key."""
    _require_cryptography()
    raw = b64url_decode(key_b64)
    if (
        len(raw) != _P256_UNCOMPRESSED_PUBLIC_BYTES
        or raw[0] != _UNCOMPRESSED_POINT_PREFIX
    ):
        raise ValueError("Public key must be a 65-byte uncompressed P-256 point")
    try:
        ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), raw)
    except ValueError as exc:
        raise ValueError("Public key is not a valid P-256 curve point") from exc
    return raw


def validate_auth_secret(auth_b64: str) -> bytes:
    """Validate and decode a 16-byte Web Push authentication secret."""
    raw = b64url_decode(auth_b64)
    if len(raw) != _AUTH_SECRET_BYTES:
        raise ValueError("Auth secret must decode to exactly 16 bytes")
    return raw


def load_vapid_private_key(raw_or_pem: str) -> Any:
    """Load an ECDSA P-256 private key from raw base64url scalar or PEM text."""
    _require_cryptography()
    cleaned = raw_or_pem.strip()
    if cleaned.startswith("-----BEGIN "):
        key = serialization.load_pem_private_key(cleaned.encode("utf-8"), password=None)
        if not isinstance(key, ec.EllipticCurvePrivateKey) or not isinstance(
            key.curve, ec.SECP256R1
        ):
            raise ValueError(
                "VAPID private key PEM must use the P-256 (SECP256R1) curve"
            )
        return key
    raw = b64url_decode(cleaned)
    if len(raw) != _P256_PRIVATE_BYTES:
        raise ValueError(
            "VAPID private key must be a 32-byte base64url scalar or P-256 PEM"
        )
    private_value = int.from_bytes(raw, "big")
    try:
        return ec.derive_private_key(private_value, ec.SECP256R1())
    except ValueError as exc:
        raise ValueError("Invalid P-256 private scalar") from exc


def generate_vapid_keypair(*, subject: str | None = None) -> VapidKeyPair:
    """Generate a fresh ECDSA P-256 VAPID keypair in unpadded base64url format."""
    _require_cryptography()
    private_key = ec.generate_private_key(ec.SECP256R1())
    private_bytes = private_key.private_numbers().private_value.to_bytes(
        _P256_PRIVATE_BYTES, "big"
    )
    public_bytes = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.X962,
        format=serialization.PublicFormat.UncompressedPoint,
    )
    return VapidKeyPair(
        public_key=b64url_encode(public_bytes),
        private_key=b64url_encode(private_bytes),
        subject=subject or web_push_config.resolved_subject(),
    )


def resolve_env_vapid_keys(config: WebPushConfig | None = None) -> VapidKeyPair | None:
    """Return validated environment-configured VAPID keys when explicitly supplied."""
    cfg = config or web_push_config
    if not cfg.public_key and not cfg.private_key:
        return None
    if not cfg.public_key or not cfg.private_key:
        raise ValueError(
            "Set both CAMPLY_VAPID_PUBLIC_KEY and CAMPLY_VAPID_PRIVATE_KEY, "
            "or leave both unset for automatic generation."
        )
    private_key = load_vapid_private_key(cfg.private_key)
    expected_public = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.X962,
        format=serialization.PublicFormat.UncompressedPoint,
    )
    provided_public = validate_p256_public_key(cfg.public_key)
    if not hmac.compare_digest(expected_public, provided_public):
        raise ValueError(
            "CAMPLY_VAPID_PUBLIC_KEY does not match CAMPLY_VAPID_PRIVATE_KEY"
        )
    return VapidKeyPair(
        public_key=b64url_encode(provided_public),
        private_key=cfg.private_key,
        subject=cfg.resolved_subject(),
    )


async def get_or_create_vapid_keys(
    session: AsyncSession,
    *,
    config: WebPushConfig | None = None,
) -> VapidKeyPair:
    """Resolve explicit env VAPID keys or lazily auto-generate and persist in DB."""
    cfg = config or web_push_config
    env_keys = resolve_env_vapid_keys(cfg)
    if env_keys is not None:
        return env_keys

    existing = await session.scalar(
        select(WebPushVapidKey).where(WebPushVapidKey.id == 1)
    )
    if existing is not None:
        return VapidKeyPair(
            public_key=existing.public_key,
            private_key=existing.private_key,
            subject=cfg.subject or existing.subject,
        )

    generated = generate_vapid_keypair(subject=cfg.resolved_subject())
    try:
        async with session.begin_nested():
            session.add(
                WebPushVapidKey(
                    id=1,
                    public_key=generated.public_key,
                    private_key=generated.private_key,
                    subject=generated.subject,
                )
            )
            await session.flush()
    except IntegrityError:
        winner = await session.scalar(
            select(WebPushVapidKey).where(WebPushVapidKey.id == 1)
        )
        if winner is None:  # pragma: no cover - defensive guard
            raise
        return VapidKeyPair(
            public_key=winner.public_key,
            private_key=winner.private_key,
            subject=cfg.subject or winner.subject,
        )

    await session.commit()
    logger.info("Auto-generated and persisted VAPID keypair for Web Push")
    return generated


def encrypt_web_push_payload(
    plaintext: bytes, *, endpoint: str, p256dh: str, auth: str
) -> bytes:
    """Produce a single RFC 8291 record using pywebpush."""
    _require_cryptography()
    if len(plaintext) > _MAX_PLAINTEXT_BYTES:
        raise ValueError("Web Push payload exceeds the relay size limit")
    pusher = WebPusher({"endpoint": endpoint, "keys": {"p256dh": p256dh, "auth": auth}})
    return bytes(pusher.encode(plaintext, content_encoding="aes128gcm")["body"])


def _vapid_audience(endpoint: str) -> str:
    """Extract RFC 8292 ``aud`` origin (scheme + host + optional non-default port)."""
    parsed = urlsplit(validate_web_push_endpoint(endpoint))
    host = parsed.hostname or ""
    if ":" in host:
        host = f"[{host}]"
    port = parsed.port
    if port is not None and port != _HTTPS_DEFAULT_PORT:
        return f"{parsed.scheme}://{host}:{port}"
    return f"{parsed.scheme}://{host}"


def build_vapid_headers(
    endpoint: str,
    vapid_keys: VapidKeyPair,
    *,
    expiration: int | None = None,
) -> dict[str, str]:
    """
    Create RFC 8292 ``Authorization: vapid t=..., k=...`` header for an endpoint.

    Parameters
    ----------
    endpoint : str
        Destination push-service HTTPS endpoint URL.
    vapid_keys : VapidKeyPair
        Application server VAPID keypair and subject.
    expiration : int, optional
        Optional Unix epoch expiration timestamp (defaults to now + 12 hours).

    Returns
    -------
    dict[str, str]
        HTTP headers dictionary containing the ``Authorization`` header.
    """
    _require_cryptography()
    exp = (
        expiration if expiration is not None else int(time.time()) + _VAPID_TTL_SECONDS
    )
    header_json = json.dumps(
        {"typ": "JWT", "alg": "ES256"}, separators=(",", ":")
    ).encode("utf-8")
    claims_json = json.dumps(
        {
            "aud": _vapid_audience(endpoint),
            "exp": exp,
            "sub": vapid_keys.subject,
        },
        separators=(",", ":"),
    ).encode("utf-8")
    signing_input = f"{b64url_encode(header_json)}.{b64url_encode(claims_json)}"

    private_key = load_vapid_private_key(vapid_keys.private_key)
    der_signature = private_key.sign(
        signing_input.encode("ascii"), ec.ECDSA(hashes.SHA256())
    )
    r_val, s_val = decode_dss_signature(der_signature)
    raw_signature = r_val.to_bytes(32, "big") + s_val.to_bytes(32, "big")
    jwt_token = f"{signing_input}.{b64url_encode(raw_signature)}"

    return {
        "Authorization": f"vapid t={jwt_token}, k={vapid_keys.public_key}",
    }


def _truncate(text: str, limit: int) -> str:
    """Truncate long text cleanly with an ellipsis."""
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "…"


def _safe_relative_route(value: Any) -> str | None:
    """Accept only root-relative same-origin paths (starting with ``/``, not ``//``)."""
    if not isinstance(value, str):
        return None
    cleaned = value.strip()
    if (
        cleaned.startswith("/")
        and not cleaned.startswith("//")
        and "\\" not in cleaned
        and not any(char.isspace() or not char.isprintable() for char in cleaned)
    ):
        return cleaned
    return None


def resolve_notification_route(
    payload: NotificationDTO, *, scan_id: str | None = None
) -> str:
    """Derive a safe same-origin frontend route for service-worker click navigation."""
    explicit_route = _safe_relative_route(payload.metadata.get("route"))
    if explicit_route is not None:
        return explicit_route

    resolved_scan_id = scan_id or payload.metadata.get("scan_id")
    if isinstance(resolved_scan_id, str) and resolved_scan_id.strip():
        route = f"/dashboard/scans/{resolved_scan_id.strip()}"
        params: dict[str, str] = {}
        for key in ("campground_id", "campsite_id"):
            value = payload.metadata.get(key)
            if isinstance(value, str) and value.strip():
                params[key] = value.strip()
        if params:
            # ``quote_via=quote`` keeps spaces as ``%20`` so the frontend
            # route allowlist can validate percent-encoded ids.
            route = f"{route}?{urlencode(params, quote_via=quote)}"
        return f"{route}#results"

    relative_booking = _safe_relative_route(payload.booking_url)
    if relative_booking is not None:
        return relative_booking

    if payload.booking_url:
        parsed = urlsplit(payload.booking_url)
        if parsed.path.startswith("/dashboard/"):
            suffix = f"?{parsed.query}" if parsed.query else ""
            fragment = f"#{parsed.fragment}" if parsed.fragment else ""
            return f"{parsed.path}{suffix}{fragment}"

    return "/"


def build_web_push_payload(
    payload: NotificationDTO,
    *,
    scan_id: str | None = None,
    subscription_id: uuid.UUID | None = None,
    registration_id: str | None = None,
) -> bytes:
    """Serialize a notification with the registration ID for native recipients."""
    resolved_scan_id = scan_id or (
        str(payload.metadata["scan_id"]) if payload.metadata.get("scan_id") else None
    )
    target_url = resolve_notification_route(payload, scan_id=resolved_scan_id)
    tag = f"camply-scan-{resolved_scan_id}" if resolved_scan_id else "camply-alert"
    tap_context = (
        {"subscription_id": str(subscription_id), "registration_id": registration_id}
        if subscription_id and registration_id
        else {}
    )
    body = {
        **tap_context,
        "title": _truncate(payload.title or "Camply Alert", _MAX_TITLE_CHARS),
        "body": _truncate(payload.message or "", _MAX_BODY_CHARS),
        "icon": "/icons/notification-icon-192.png",
        "badge": "/icons/badge-96.png",
        "tag": tag,
        "renotify": True,
        "url": target_url,
        "data": {
            "url": target_url,
            "scan_id": resolved_scan_id,
            "park_name": payload.park_name,
            "booking_url": payload.booking_url,
        },
    }
    encoded = json.dumps(body, separators=(",", ":"), ensure_ascii=False).encode()
    if len(encoded) <= _MAX_PLAINTEXT_BYTES:
        return encoded
    # Keep the route and a shorter description when optional metadata is large.
    route = target_url if len(target_url.encode()) <= _COMPACT_ROUTE_BYTES else "/"
    if len(tag.encode()) > _COMPACT_TAG_BYTES:
        tag = hashlib.sha256(tag.encode()).hexdigest()
    compact = {
        **tap_context,
        "title": body["title"],
        "body": _truncate(payload.message or "", 220),
        "url": route,
        "data": {"url": route},
        "tag": tag,
    }
    return json.dumps(compact, separators=(",", ":"), ensure_ascii=False).encode()


async def load_user_web_push_targets(
    session: AsyncSession,
    user_id: uuid.UUID,
    *,
    client_scope: Literal["mobile_app", "web_push"] | None = None,
) -> list[WebPushTarget]:
    """Load plain subscription snapshots for one user ordered newest first."""
    rows = (
        await session.scalars(
            select(WebPushSubscription)
            .where(
                WebPushSubscription.user_id == user_id,
                WebPushSubscription.expired_at.is_(None),
            )
            .order_by(WebPushSubscription.created_at.desc())
        )
    ).all()
    if client_scope == "mobile_app":
        rows = [row for row in rows if is_native_web_push_endpoint(row.endpoint)]
    elif client_scope == "web_push":
        rows = [row for row in rows if not is_native_web_push_endpoint(row.endpoint)]
    return [
        WebPushTarget(
            id=row.id,
            endpoint=row.endpoint,
            p256dh=row.p256dh,
            auth=row.auth,
        )
        for row in rows
    ]


async def prune_and_touch_subscriptions(
    session: AsyncSession, result: WebPushDeliveryResult
) -> None:
    """Expire native enrollments, delete dead browsers, and touch successful rows."""
    changed = False
    if result.expired_ids:
        expired = (
            await session.execute(
                select(WebPushSubscription.id, WebPushSubscription.endpoint).where(
                    WebPushSubscription.id.in_(result.expired_ids)
                )
            )
        ).all()
        native_ids = [
            row.id for row in expired if is_native_web_push_endpoint(row.endpoint)
        ]
        browser_ids = [
            row.id for row in expired if not is_native_web_push_endpoint(row.endpoint)
        ]
        if native_ids:
            await session.execute(
                update(WebPushSubscription)
                .where(WebPushSubscription.id.in_(native_ids))
                .values(expired_at=dt.datetime.now(dt.timezone.utc))
            )
        if browser_ids:
            await session.execute(
                delete(WebPushSubscription).where(
                    WebPushSubscription.id.in_(browser_ids)
                )
            )
        changed = True
    if result.sent_ids:
        now = dt.datetime.now(dt.timezone.utc)
        await session.execute(
            update(WebPushSubscription)
            .where(WebPushSubscription.id.in_(result.sent_ids))
            .values(last_used_at=now)
        )
        changed = True
    if changed:
        await session.commit()


async def prune_stale_native_subscriptions(session: AsyncSession) -> None:
    """Delete expired or abandoned native enrollments after the renewal window."""
    now = dt.datetime.now(dt.timezone.utc)
    stale = or_(
        WebPushSubscription.expired_at <= now - _NATIVE_PUSH_EXPIRY_GRACE,
        and_(
            WebPushSubscription.expired_at.is_(None),
            WebPushSubscription.created_at
            <= now
            - dt.timedelta(days=NATIVE_PUSH_REGISTRATION_DAYS)
            - _NATIVE_PUSH_EXPIRY_GRACE,
        ),
    )
    candidates = await session.execute(
        select(WebPushSubscription.id, WebPushSubscription.endpoint).where(
            stale,
            WebPushSubscription.endpoint.contains(PUSH_RELAY_ENDPOINT_PREFIX),
        )
    )
    native_ids = [
        row.id for row in candidates if is_native_web_push_endpoint(row.endpoint)
    ]
    if native_ids:
        await session.execute(
            delete(WebPushSubscription).where(
                WebPushSubscription.id.in_(native_ids), stale
            )
        )


class WebPushProvider(BaseNotificationProvider):
    """Deliver encrypted Web Push notifications across all of a user's devices."""

    def __init__(self, transport: httpx2.AsyncBaseTransport | None = None) -> None:
        self._transport = transport

    @property
    def provider_id(self) -> str:
        """Unique channel slug matching ``User.notification_provider``."""
        return "web_push"

    async def send_alert(
        self, user_config: dict[str, Any], payload: NotificationDTO
    ) -> None:
        """Deliver to subscriptions in ``user_config`` and raise on total failure."""
        subscriptions: Sequence[WebPushTarget] = user_config["subscriptions"]
        vapid_keys: VapidKeyPair = user_config["vapid_keys"]
        scan_id: str | None = user_config.get("scan_id")
        result = await self.send_to_subscriptions(
            subscriptions=subscriptions,
            vapid_keys=vapid_keys,
            payload=payload,
            scan_id=scan_id,
        )
        if result.accepted:
            return
        if result.should_retry:
            raise WebPushTransientError("Web Push delivery failed with transient error")
        raise WebPushPermanentError("Web Push delivery was permanently rejected")

    async def send_to_subscriptions(
        self,
        subscriptions: Sequence[WebPushTarget],
        vapid_keys: VapidKeyPair,
        payload: NotificationDTO,
        *,
        scan_id: str | None = None,
    ) -> WebPushDeliveryResult:
        """Fan out an encrypted Web Push message to all subscriptions for a user."""
        _require_cryptography()
        result = WebPushDeliveryResult()
        if not subscriptions:
            return result

        plaintext = build_web_push_payload(payload, scan_id=scan_id)

        proxies = getproxies()
        https_proxy = proxies.get("https") or proxies.get("all")
        if https_proxy and "://" not in https_proxy:
            https_proxy = f"http://{https_proxy}"

        # Use the transport directly because client logs and traces include the
        # full request URL. Reuse the transport for each proxy route in the fan-out.
        async with AsyncExitStack() as stack:
            transports: dict[tuple[str | None, str], httpx2.AsyncBaseTransport] = {}

            async def send_request(request: httpx2.Request) -> httpx2.Response:
                if self._transport is not None:
                    return await self._transport.handle_async_request(request)
                url = request.url
                addresses = await resolve_web_push_addresses(url)
                proxy = https_proxy
                if proxy and proxy_bypass(url.netloc.decode("ascii")):
                    proxy = None
                # A connection to a shared IP must stay tied to the original TLS name.
                route = (proxy, url.host)
                if route not in transports:
                    transports[route] = await stack.enter_async_context(
                        httpx2.AsyncHTTPTransport(proxy=proxy)
                    )
                request.headers["Host"] = url.netloc.decode("ascii")
                request.extensions["sni_hostname"] = url.host
                connect_deadline = time.monotonic() + _REQUEST_TIMEOUT
                for index, address in enumerate(addresses[:-1]):
                    remaining = max(0.0, connect_deadline - time.monotonic())
                    request.extensions["timeout"]["connect"] = remaining / (
                        len(addresses) - index
                    )
                    request.url = url.copy_with(host=address)
                    try:
                        return await transports[route].handle_async_request(request)
                    except (httpx2.ConnectError, httpx2.ConnectTimeout):
                        # Only connection failures are safe to retry with a different IP.
                        continue
                request.url = url.copy_with(host=addresses[-1])
                request.extensions["timeout"]["connect"] = max(
                    0.0, connect_deadline - time.monotonic()
                )
                return await transports[route].handle_async_request(request)

            for sub in subscriptions:
                await self._send_single(
                    send_request=send_request,
                    sub=sub,
                    vapid_keys=vapid_keys,
                    plaintext=(
                        build_web_push_payload(
                            payload,
                            scan_id=scan_id,
                            subscription_id=sub.id,
                            registration_id=urlsplit(sub.endpoint).path.rsplit("/", 1)[
                                -1
                            ],
                        )
                        if is_native_web_push_endpoint(sub.endpoint)
                        else plaintext
                    ),
                    result=result,
                )

        return result

    async def _send_single(
        self,
        *,
        send_request: Callable[[httpx2.Request], Awaitable[httpx2.Response]],
        sub: WebPushTarget,
        vapid_keys: VapidKeyPair,
        plaintext: bytes,
        result: WebPushDeliveryResult,
    ) -> None:
        """Encrypt, sign, and POST a single subscription; classify its outcome."""
        try:
            endpoint = validate_web_push_endpoint(sub.endpoint)
            encrypted_body = encrypt_web_push_payload(
                plaintext,
                endpoint=endpoint,
                p256dh=sub.p256dh,
                auth=sub.auth,
            )
            headers = {
                **build_vapid_headers(endpoint, vapid_keys),
                "Content-Encoding": "aes128gcm",
                "Content-Type": "application/octet-stream",
                "TTL": str(PUSH_MESSAGE_TTL_SECONDS),
                "Urgency": "high",
            }
            request = httpx2.Request(
                "POST",
                endpoint,
                content=encrypted_body,
                headers=headers,
                extensions={"timeout": httpx2.Timeout(_REQUEST_TIMEOUT).as_dict()},
            )
        except (ValueError, InvalidKey, WebPushException, httpx2.InvalidURL) as exc:
            logger.warning(
                "Invalid Web Push subscription material; marking permanently failed",
                subscription_id=str(sub.id),
                error_type=type(exc).__name__,
            )
            result.permanent_failures += 1
            return

        try:
            response = await send_request(request)
            await response.aclose()
        except WebPushDestinationError:
            logger.warning("Blocked Web Push destination", subscription_id=str(sub.id))
            result.permanent_failures += 1
            return
        except (httpx2.TransportError, OSError, TimeoutError) as exc:
            logger.warning(
                "Transient Web Push transport failure",
                subscription_id=str(sub.id),
                error_type=type(exc).__name__,
            )
            result.transient_failures += 1
            return

        status_code = response.status_code
        if HTTPStatus.OK <= status_code < HTTPStatus.MULTIPLE_CHOICES:
            result.sent_ids.append(sub.id)
        elif status_code in {HTTPStatus.NOT_FOUND, HTTPStatus.GONE}:
            logger.info(
                "Pruning expired Web Push subscription",
                subscription_id=str(sub.id),
                status_code=status_code,
            )
            result.expired_ids.append(sub.id)
        elif (
            status_code == HTTPStatus.TOO_MANY_REQUESTS
            or status_code >= HTTPStatus.INTERNAL_SERVER_ERROR
        ):
            logger.warning(
                "Transient Web Push upstream rejection",
                subscription_id=str(sub.id),
                status_code=status_code,
            )
            result.transient_failures += 1
        else:
            logger.warning(
                "Permanent Web Push upstream rejection",
                subscription_id=str(sub.id),
                status_code=status_code,
            )
            result.permanent_failures += 1
