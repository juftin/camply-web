"""Deliver campsite alerts directly to iOS (APNs HTTP/2) and Android (FCM HTTP v1)."""

from __future__ import annotations

import hashlib
import time
from collections.abc import Sequence
from dataclasses import dataclass, field
from http import HTTPStatus
from typing import Any, Literal, TypedDict

import httpx2
import jiter
import structlog

from camply.db.notification_config import MobilePushConfig, mobile_push_config
from camply.notifications.base import BaseNotificationProvider, NotificationDTO

logger = structlog.getLogger(__name__)

FCM_MESSAGING_SCOPE = "https://www.googleapis.com/auth/firebase.messaging"
# OAuth2 scope required by the FCM HTTP v1 API.

ANDROID_ALERT_CHANNEL_ID = "camply_alerts"
# High-importance Android notification channel created by MainActivity.

_APNS_TOKEN_TTL_SECONDS = 2700  # 45 minutes (Apple allows up to 60 minutes)
_FCM_TOKEN_REFRESH_BUFFER_SECONDS = 60
_MAX_PUSH_TOKEN_LENGTH = 512
_APNS_INVALID_REASONS = frozenset(
    {
        "BadDeviceToken",
        "Unregistered",
        "DeviceTokenNotForTopic",
    }
)
_FCM_INVALID_ERROR_CODES = frozenset(
    {
        "UNREGISTERED",
        "SENDER_ID_MISMATCH",
    }
)
_GORUSH_INVALID_TOKEN_MARKERS = (
    "unregistered",
    "notregistered",
    "baddevicetoken",
    "devicetokennotfortopic",
    "invalidregistration",
    "mismatchsenderid",
    "sender_id_mismatch",
    "not a valid fcm registration token",
)
_GORUSH_TRANSIENT_ERROR_MARKERS = (
    "unavailable",
    "timeout",
    "toomanyrequests",
    "too many requests",
    "internal",
    "502",
    "503",
    "504",
    "429",
)

_apns_jwt_cache: dict[tuple[str, str, str], tuple[str, float]] = {}
_fcm_token_cache: dict[tuple[str, str, str], tuple[str, float]] = {}


class MobileDeviceTarget(TypedDict):
    """Minimal platform and push token tuple needed for native push delivery."""

    platform: Literal["ios", "android"]
    push_token: str


@dataclass
class MobilePushDeliveryResult:
    """Aggregated outcome of delivering a notification across a user's mobile devices."""

    delivered: int = 0
    invalid_tokens: list[str] = field(default_factory=list)
    transient_errors: int = 0
    permanent_errors: int = 0
    unconfigured_platforms: set[str] = field(default_factory=set)

    @property
    def accepted(self) -> bool:
        """Return true when at least one registered device accepted the push."""
        return self.delivered > 0


class MobilePushTransientError(RuntimeError):
    """Raised when mobile push delivery failed only due to retryable upstream errors."""


class MobilePushNotConfiguredError(RuntimeError):
    """Raised when the server lacks APNs/FCM credentials for the target device platforms."""


def clear_token_caches() -> None:
    """Reset in-memory APNs JWT and FCM OAuth2 caches (used in tests and key rotations)."""
    _apns_jwt_cache.clear()
    _fcm_token_cache.clear()


def _load_jwt_module() -> Any:
    """Import PyJWT and cryptography lazily so base CLI installs stay optional-free."""
    try:
        import cryptography  # noqa: F401
        import jwt
    except ModuleNotFoundError as exc:
        raise RuntimeError(
            "Mobile push delivery requires installing 'camply-web[server]' or "
            "'camply-web[distributed]'."
        ) from exc
    return jwt


def _hash_secret(secret: str) -> str:
    """Hash signing keys into a non-reversible cache key component."""
    return hashlib.sha256(secret.encode("utf-8")).hexdigest()[:16]


def _is_valid_token_string(token: str) -> bool:
    """Reject empty tokens or values containing whitespace, slashes, or control chars."""
    return bool(
        token
        and len(token) <= _MAX_PUSH_TOKEN_LENGTH
        and "/" not in token
        and "?" not in token
        and "#" not in token
        and not any(char.isspace() or not char.isprintable() for char in token)
    )


def build_push_data(payload: NotificationDTO) -> dict[str, str]:
    """Extract stringified tap-routing fields from a ``NotificationDTO``."""
    data: dict[str, str] = {}
    scan_id = payload.metadata.get("scan_id")
    if isinstance(scan_id, str) and scan_id.strip():
        clean_scan_id = scan_id.strip()
        data["scan_id"] = clean_scan_id
        data["route"] = f"/dashboard/scans/{clean_scan_id}#results"
    if payload.booking_url:
        data["booking_url"] = payload.booking_url
    return data


def _extract_apns_reason(content: bytes) -> str | None:
    """Parse APNs error JSON reason string when available."""
    if not content:
        return None
    try:
        body = jiter.from_json(content)
    except ValueError:
        return None
    if isinstance(body, dict) and isinstance(body.get("reason"), str):
        return body["reason"]
    return None


def _extract_fcm_error_info(
    content: bytes,
) -> tuple[str | None, str | None, str | None]:
    """Return ``(error_code, status, message)`` from an FCM HTTP v1 error response."""
    if not content:
        return None, None, None
    try:
        body = jiter.from_json(content)
    except ValueError:
        return None, None, None
    if not isinstance(body, dict):
        return None, None, None
    error = body.get("error")
    if not isinstance(error, dict):
        return None, None, None
    status_value = error.get("status") if isinstance(error.get("status"), str) else None
    message = error.get("message") if isinstance(error.get("message"), str) else None
    error_code: str | None = None
    details = error.get("details")
    if isinstance(details, list):
        for item in details:
            if isinstance(item, dict) and isinstance(item.get("errorCode"), str):
                error_code = item["errorCode"]
                break
    return error_code, status_value, message


def _is_fcm_invalid_token_error(
    status_code: int, error_code: str | None, status: str | None, message: str | None
) -> bool:
    """Identify FCM HTTP v1 responses indicating a permanently invalid registration token."""
    if error_code in _FCM_INVALID_ERROR_CODES:
        return True
    if status_code == HTTPStatus.NOT_FOUND and status == "NOT_FOUND":
        return True
    if status_code == HTTPStatus.BAD_REQUEST and message:
        lower = message.lower()
        if "registration token" in lower and "not a valid" in lower:
            return True
    return False


def _classify_gorush_error(
    error_message: str,
) -> Literal["invalid_token", "transient", "permanent"]:
    """Classify a Gorush per-token error string into stale, transient, or permanent."""
    lower = error_message.lower()
    if any(marker in lower for marker in _GORUSH_INVALID_TOKEN_MARKERS):
        return "invalid_token"
    if any(marker in lower for marker in _GORUSH_TRANSIENT_ERROR_MARKERS):
        return "transient"
    return "permanent"


class MobilePushProvider(BaseNotificationProvider):
    """Send native push alerts via Gorush relay or direct APNs HTTP/2 and FCM HTTP v1."""

    def __init__(
        self,
        *,
        config: MobilePushConfig | None = None,
        apns_client: httpx2.AsyncClient | None = None,
        fcm_client: httpx2.AsyncClient | None = None,
        gorush_client: httpx2.AsyncClient | None = None,
    ) -> None:
        """Create a provider with optional deployment config and HTTP client overrides."""
        self._config = config or mobile_push_config
        self._apns_client = apns_client
        self._fcm_client = fcm_client
        self._gorush_client = gorush_client

    @property
    def provider_id(self) -> str:
        """Unique notification provider slug."""
        return "mobile"

    def _get_apns_jwt(self) -> str:
        """Return a cached ES256 provider JWT for APNs token-based auth."""
        apns = self._config.apns
        private_key = apns.load_private_key()
        if not apns.key_id or not apns.team_id or not private_key:
            raise MobilePushNotConfiguredError("APNs credentials are not configured.")
        cache_key = (apns.key_id, apns.team_id, _hash_secret(private_key))
        now = time.time()
        cached = _apns_jwt_cache.get(cache_key)
        if cached is not None and now - cached[1] < _APNS_TOKEN_TTL_SECONDS:
            return cached[0]
        jwt_mod = _load_jwt_module()
        token = str(
            jwt_mod.encode(
                {"iss": apns.team_id, "iat": int(now)},
                private_key,
                algorithm="ES256",
                headers={"kid": apns.key_id},
            )
        )
        _apns_jwt_cache[cache_key] = (token, now)
        return token

    async def _get_fcm_access_token(
        self, client: httpx2.AsyncClient
    ) -> tuple[str, str]:
        """Return ``(project_id, oauth2_access_token)`` for FCM HTTP v1."""
        account = self._config.fcm.load_service_account()
        if account is None:
            raise MobilePushNotConfiguredError("FCM credentials are not configured.")
        cache_key = (
            account["client_email"],
            account["project_id"],
            account["token_uri"],
        )
        now = time.time()
        cached = _fcm_token_cache.get(cache_key)
        if cached is not None and cached[1] - now > _FCM_TOKEN_REFRESH_BUFFER_SECONDS:
            return account["project_id"], cached[0]

        jwt_mod = _load_jwt_module()
        now_int = int(now)
        assertion = str(
            jwt_mod.encode(
                {
                    "iss": account["client_email"],
                    "scope": FCM_MESSAGING_SCOPE,
                    "aud": account["token_uri"],
                    "iat": now_int,
                    "exp": now_int + 3600,
                },
                account["private_key"],
                algorithm="RS256",
            )
        )
        response = await client.post(
            url=account["token_uri"],
            data={
                "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
                "assertion": assertion,
            },
            timeout=10.0,
            follow_redirects=False,
        )
        response.raise_for_status()
        body = jiter.from_json(response.content)
        if not isinstance(body, dict) or not isinstance(body.get("access_token"), str):
            raise ValueError(
                "FCM token endpoint returned an invalid access token payload"
            )
        expires_in = body.get("expires_in")
        ttl = int(expires_in) if isinstance(expires_in, (int, float)) else 3600
        access_token = body["access_token"]
        _fcm_token_cache[cache_key] = (access_token, now + max(ttl, 60))
        return account["project_id"], access_token

    @staticmethod
    def _classify_apns_response(
        response: httpx2.Response,
    ) -> Literal["delivered", "invalid_token", "transient", "permanent"]:
        """Classify an APNs HTTP/2 status and body into a delivery outcome."""
        if response.status_code == HTTPStatus.OK:
            return "delivered"
        reason = _extract_apns_reason(response.content)
        if response.status_code == HTTPStatus.GONE or (
            response.status_code == HTTPStatus.BAD_REQUEST
            and reason in _APNS_INVALID_REASONS
        ):
            return "invalid_token"
        if (
            response.status_code == HTTPStatus.FORBIDDEN
            and reason == "ExpiredProviderToken"
        ):
            _apns_jwt_cache.clear()
            return "transient"
        if (
            response.status_code == HTTPStatus.TOO_MANY_REQUESTS
            or response.status_code >= HTTPStatus.INTERNAL_SERVER_ERROR
        ):
            return "transient"
        logger.warning(
            "APNs rejected mobile push notification",
            status_code=response.status_code,
            reason=reason,
        )
        return "permanent"

    async def _send_apns_one(
        self,
        client: httpx2.AsyncClient,
        push_token: str,
        payload: NotificationDTO,
        data_fields: dict[str, str],
    ) -> Literal["delivered", "invalid_token", "transient", "permanent"]:
        """Send one alert to APNs HTTP/2 and classify the response."""
        if not _is_valid_token_string(push_token):
            return "invalid_token"
        apns = self._config.apns
        auth_jwt = self._get_apns_jwt()
        url = f"{apns.effective_api_url.rstrip('/')}/3/device/{push_token}"
        headers = {
            "authorization": f"bearer {auth_jwt}",
            "apns-topic": apns.bundle_id,
            "apns-push-type": "alert",
            "apns-priority": "10",
            "content-type": "application/json",
        }
        body: dict[str, Any] = {
            "aps": {
                "alert": {
                    "title": payload.title,
                    "body": payload.message,
                },
                "sound": "default",
            },
            **data_fields,
        }
        try:
            response = await client.post(
                url=url,
                json=body,
                headers=headers,
                timeout=10.0,
                follow_redirects=False,
            )
        except (httpx2.TransportError, TimeoutError):
            return "transient"
        return self._classify_apns_response(response)

    @staticmethod
    def _classify_fcm_response(
        response: httpx2.Response,
    ) -> Literal["delivered", "invalid_token", "transient", "permanent"]:
        """Classify an FCM HTTP v1 status and body into a delivery outcome."""
        if response.status_code == HTTPStatus.OK:
            try:
                parsed = jiter.from_json(response.content)
            except ValueError:
                return "permanent"
            return (
                "delivered"
                if isinstance(parsed, dict) and bool(parsed.get("name"))
                else "permanent"
            )
        if response.status_code == HTTPStatus.UNAUTHORIZED:
            _fcm_token_cache.clear()
            return "transient"
        error_code, status_value, message_text = _extract_fcm_error_info(
            response.content
        )
        if _is_fcm_invalid_token_error(
            response.status_code, error_code, status_value, message_text
        ):
            return "invalid_token"
        if (
            response.status_code == HTTPStatus.TOO_MANY_REQUESTS
            or response.status_code >= HTTPStatus.INTERNAL_SERVER_ERROR
        ):
            return "transient"
        logger.warning(
            "FCM rejected mobile push notification",
            status_code=response.status_code,
            error_code=error_code,
            status=status_value,
        )
        return "permanent"

    async def _send_fcm_one(
        self,
        client: httpx2.AsyncClient,
        push_token: str,
        payload: NotificationDTO,
        data_fields: dict[str, str],
    ) -> Literal["delivered", "invalid_token", "transient", "permanent"]:
        """Send one alert to FCM HTTP v1 and classify the response."""
        if not _is_valid_token_string(push_token):
            return "invalid_token"
        try:
            project_id, access_token = await self._get_fcm_access_token(client)
        except (httpx2.TransportError, TimeoutError):
            return "transient"
        except httpx2.HTTPStatusError as exc:
            return (
                "transient"
                if exc.response.status_code == HTTPStatus.TOO_MANY_REQUESTS
                or exc.response.status_code >= HTTPStatus.INTERNAL_SERVER_ERROR
                else "permanent"
            )

        url = (
            f"{self._config.fcm.api_url.rstrip('/')}"
            f"/v1/projects/{project_id}/messages:send"
        )
        message: dict[str, Any] = {
            "token": push_token,
            "notification": {
                "title": payload.title,
                "body": payload.message,
            },
            "android": {
                "priority": "HIGH",
                "notification": {
                    "channel_id": ANDROID_ALERT_CHANNEL_ID,
                },
            },
        }
        if data_fields:
            message["data"] = data_fields
        try:
            response = await client.post(
                url=url,
                json={"message": message},
                headers={"Authorization": f"Bearer {access_token}"},
                timeout=10.0,
                follow_redirects=False,
            )
        except (httpx2.TransportError, TimeoutError):
            return "transient"
        return self._classify_fcm_response(response)

    def _build_gorush_notifications(
        self,
        ios_tokens: Sequence[str],
        android_tokens: Sequence[str],
        payload: NotificationDTO,
        data_fields: dict[str, str],
    ) -> list[dict[str, Any]]:
        """Build Gorush ``/api/push`` notification entries for iOS and Android batches."""
        notifications: list[dict[str, Any]] = []
        if ios_tokens:
            ios_entry: dict[str, Any] = {
                "tokens": list(ios_tokens),
                "platform": 1,
                "title": payload.title,
                "message": payload.message,
                "topic": self._config.gorush.ios_topic,
                "sound": "default",
                "priority": "high",
            }
            if data_fields:
                ios_entry["data"] = data_fields
            notifications.append(ios_entry)
        if android_tokens:
            android_entry: dict[str, Any] = {
                "tokens": list(android_tokens),
                "platform": 2,
                "title": payload.title,
                "message": payload.message,
                "sound": "default",
                "priority": "high",
                "notification": {
                    "title": payload.title,
                    "body": payload.message,
                    "android_channel_id": ANDROID_ALERT_CHANNEL_ID,
                },
            }
            if data_fields:
                android_entry["data"] = data_fields
            notifications.append(android_entry)
        return notifications

    @staticmethod
    def _split_valid_tokens(
        tokens: Sequence[str], result: MobilePushDeliveryResult
    ) -> list[str]:
        """Return well-formed tokens and record malformed ones as invalid."""
        valid: list[str] = []
        for token in tokens:
            if _is_valid_token_string(token):
                valid.append(token)
            else:
                result.invalid_tokens.append(token)
        return valid

    async def _deliver_gorush_batch(
        self,
        client: httpx2.AsyncClient,
        ios_tokens: Sequence[str],
        android_tokens: Sequence[str],
        payload: NotificationDTO,
        data_fields: dict[str, str],
        result: MobilePushDeliveryResult,
    ) -> None:
        """Send batched iOS/Android alerts through Gorush and classify per-token outcomes."""
        valid_ios = self._split_valid_tokens(ios_tokens, result)
        valid_android = self._split_valid_tokens(android_tokens, result)
        all_valid = [*valid_ios, *valid_android]
        if not all_valid:
            return

        gorush = self._config.gorush
        if not gorush.url:
            raise MobilePushNotConfiguredError("Gorush URL is not configured.")
        headers = {"Content-Type": "application/json"}
        if gorush.api_key:
            headers["Authorization"] = f"Bearer {gorush.api_key}"
        notifications = self._build_gorush_notifications(
            valid_ios, valid_android, payload, data_fields
        )
        try:
            response = await client.post(
                url=f"{gorush.url.rstrip('/')}/api/push",
                json={"notifications": notifications},
                headers=headers,
                timeout=10.0,
                follow_redirects=False,
            )
        except (httpx2.TransportError, TimeoutError):
            result.transient_errors += len(all_valid)
            return

        if response.status_code != HTTPStatus.OK:
            self._record_gorush_http_failure(
                response.status_code, len(all_valid), result
            )
            return

        self._apply_gorush_response(response.content, all_valid, result)

    @staticmethod
    def _record_gorush_http_failure(
        status_code: int, count: int, result: MobilePushDeliveryResult
    ) -> None:
        """Classify a non-200 HTTP response from Gorush."""
        if (
            status_code == HTTPStatus.TOO_MANY_REQUESTS
            or status_code >= HTTPStatus.INTERNAL_SERVER_ERROR
        ):
            result.transient_errors += count
            return
        result.permanent_errors += count
        logger.warning("Gorush rejected mobile push batch", status_code=status_code)

    def _apply_gorush_response(
        self,
        content: bytes,
        sent_tokens: Sequence[str],
        result: MobilePushDeliveryResult,
    ) -> None:
        """Parse Gorush ``/api/push`` JSON response and update ``result``."""
        try:
            body = jiter.from_json(content)
        except ValueError:
            result.permanent_errors += len(sent_tokens)
            return
        if not isinstance(body, dict) or body.get("success") != "ok":
            result.permanent_errors += len(sent_tokens)
            return

        failed_by_token: dict[
            str, Literal["invalid_token", "transient", "permanent"]
        ] = {}
        logs = body.get("logs")
        if isinstance(logs, list):
            for entry in logs:
                if not isinstance(entry, dict):
                    continue
                token = entry.get("token")
                error_msg = entry.get("error")
                log_type = entry.get("type")
                if isinstance(token, str) and (
                    (isinstance(error_msg, str) and error_msg.strip())
                    or log_type == "failed-push"
                ):
                    failed_by_token[token] = _classify_gorush_error(
                        error_msg if isinstance(error_msg, str) else ""
                    )

        counts = body.get("counts")
        if not failed_by_token and counts == 0:
            result.permanent_errors += len(sent_tokens)
            return

        for token in sent_tokens:
            failure = failed_by_token.get(token)
            if failure is not None:
                self._record_outcome(failure, token, result)
            else:
                result.delivered += 1

    async def _send_gorush_tokens(
        self,
        ios_tokens: Sequence[str],
        android_tokens: Sequence[str],
        payload: NotificationDTO,
        data_fields: dict[str, str],
        result: MobilePushDeliveryResult,
    ) -> None:
        """Deliver Gorush-routed tokens using the injected or default async client."""
        if self._gorush_client is not None:
            await self._deliver_gorush_batch(
                self._gorush_client,
                ios_tokens,
                android_tokens,
                payload,
                data_fields,
                result,
            )
            return
        async with httpx2.AsyncClient() as gorush_client:
            await self._deliver_gorush_batch(
                gorush_client,
                ios_tokens,
                android_tokens,
                payload,
                data_fields,
                result,
            )

    async def _send_direct_ios(
        self,
        ios_tokens: Sequence[str],
        payload: NotificationDTO,
        data_fields: dict[str, str],
        result: MobilePushDeliveryResult,
    ) -> None:
        """Deliver iOS tokens directly over APNs HTTP/2."""
        if not self._config.apns.is_configured:
            result.unconfigured_platforms.add("ios")
            return
        if self._apns_client is not None:
            await self._deliver_apns_batch(
                self._apns_client, ios_tokens, payload, data_fields, result
            )
            return
        async with httpx2.AsyncClient(http2=True) as apns_client:
            await self._deliver_apns_batch(
                apns_client, ios_tokens, payload, data_fields, result
            )

    async def _send_direct_android(
        self,
        android_tokens: Sequence[str],
        payload: NotificationDTO,
        data_fields: dict[str, str],
        result: MobilePushDeliveryResult,
    ) -> None:
        """Deliver Android tokens directly over FCM HTTP v1."""
        if not self._config.fcm.is_configured:
            result.unconfigured_platforms.add("android")
            return
        if self._fcm_client is not None:
            await self._deliver_fcm_batch(
                self._fcm_client, android_tokens, payload, data_fields, result
            )
            return
        async with httpx2.AsyncClient() as fcm_client:
            await self._deliver_fcm_batch(
                fcm_client, android_tokens, payload, data_fields, result
            )

    async def send_to_devices(
        self,
        devices: Sequence[MobileDeviceTarget],
        payload: NotificationDTO,
    ) -> MobilePushDeliveryResult:
        """Deliver one alert across all registered iOS and Android devices."""
        result = MobilePushDeliveryResult()
        if not devices:
            return result

        data_fields = build_push_data(payload)
        ios_tokens = [d["push_token"] for d in devices if d["platform"] == "ios"]
        android_tokens = [
            d["push_token"] for d in devices if d["platform"] == "android"
        ]

        gorush = self._config.gorush
        gorush_ios = (
            ios_tokens if gorush.is_configured and "ios" in gorush.platforms else []
        )
        gorush_android = (
            android_tokens
            if gorush.is_configured and "android" in gorush.platforms
            else []
        )
        if gorush_ios or gorush_android:
            await self._send_gorush_tokens(
                gorush_ios, gorush_android, payload, data_fields, result
            )
            if gorush_ios:
                ios_tokens = []
            if gorush_android:
                android_tokens = []

        if ios_tokens:
            await self._send_direct_ios(ios_tokens, payload, data_fields, result)
        if android_tokens:
            await self._send_direct_android(
                android_tokens, payload, data_fields, result
            )

        return result

    async def _deliver_apns_batch(
        self,
        client: httpx2.AsyncClient,
        tokens: Sequence[str],
        payload: NotificationDTO,
        data_fields: dict[str, str],
        result: MobilePushDeliveryResult,
    ) -> None:
        """Deliver to each iOS token and accumulate outcomes into ``result``."""
        for token in tokens:
            outcome = await self._send_apns_one(client, token, payload, data_fields)
            self._record_outcome(outcome, token, result)

    async def _deliver_fcm_batch(
        self,
        client: httpx2.AsyncClient,
        tokens: Sequence[str],
        payload: NotificationDTO,
        data_fields: dict[str, str],
        result: MobilePushDeliveryResult,
    ) -> None:
        """Deliver to each Android token and accumulate outcomes into ``result``."""
        for token in tokens:
            outcome = await self._send_fcm_one(client, token, payload, data_fields)
            self._record_outcome(outcome, token, result)

    @staticmethod
    def _record_outcome(
        outcome: Literal["delivered", "invalid_token", "transient", "permanent"],
        token: str,
        result: MobilePushDeliveryResult,
    ) -> None:
        """Accumulate a single device's delivery outcome."""
        if outcome == "delivered":
            result.delivered += 1
        elif outcome == "invalid_token":
            result.invalid_tokens.append(token)
        elif outcome == "transient":
            result.transient_errors += 1
        else:
            result.permanent_errors += 1

    async def send_accepted(
        self, user_config: dict[str, Any], payload: NotificationDTO
    ) -> bool:
        """Deliver to devices in ``user_config`` and require at least one acceptance."""
        devices: Sequence[MobileDeviceTarget] = user_config.get("devices", [])
        if not devices:
            return False
        result = await self.send_to_devices(devices, payload)
        if result.accepted:
            return True
        if result.transient_errors > 0:
            raise MobilePushTransientError(
                "Mobile push delivery failed transiently; retryable"
            )
        if (
            result.unconfigured_platforms
            and result.permanent_errors == 0
            and not result.invalid_tokens
        ):
            raise MobilePushNotConfiguredError(
                "Mobile push transport is not configured for registered devices"
            )
        return False

    async def send_alert(
        self, user_config: dict[str, Any], payload: NotificationDTO
    ) -> None:
        """Deliver a mobile push alert and raise when no device accepted it."""
        if not await self.send_accepted(user_config, payload):
            raise ValueError("Mobile push delivery was not accepted by any device")
