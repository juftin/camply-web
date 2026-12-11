"""
User profile router — ``/api/me`` endpoints.
"""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass, field
from typing import Any, Literal, cast

import structlog
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import delete, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from camply.db.models import AccessRequest, MobileDevice, WebPushSubscription
from camply.db.models import User as UserDB
from camply.db.models.access_request import AccessRequestStatus
from camply.db.notification_config import mobile_push_config, ntfy_config
from camply.notifications.base import NotificationDTO
from camply.notifications.mobile import MobileDeviceTarget, MobilePushProvider
from camply.notifications.ntfy import NtfyProvider
from camply.notifications.pushover import PushoverProvider
from camply.notifications.web_push import (
    VapidKeyPair,
    WebPushProvider,
    WebPushTarget,
    get_or_create_vapid_keys,
    load_user_web_push_targets,
    prune_and_touch_subscriptions,
)
from camply.server.auth import (
    CurrentUser,
    CurrentUserDep,
    require_invitation,
    require_password_not_expired,
)
from camply.server.dependencies import SessionDep
from camply.server.schemas import (
    MeResponse,
    MeUpdateRequest,
    MobileDeviceItem,
    MobileDeviceListResponse,
    MobileDeviceRegisterRequest,
    MobileDeviceUnregisterRequest,
    NotificationTestResponse,
    WebPushConfigResponse,
    WebPushSubscriptionCreateRequest,
    WebPushSubscriptionItem,
    WebPushSubscriptionListResponse,
)

logger = structlog.getLogger(__name__)

me_router = APIRouter(tags=["me"])

InvitationStatus = Literal["pending", "approved", "rejected"]
# Allowed invitation status values exposed on user profiles.

_VALID_INVITATION_STATUSES: frozenset[str] = frozenset(
    {
        AccessRequestStatus.PENDING.value,
        AccessRequestStatus.APPROVED.value,
        AccessRequestStatus.REJECTED.value,
    }
)


async def get_invitation_status(
    session: AsyncSession,
    user_id: uuid.UUID,
    email: str,
) -> InvitationStatus | None:
    """
    Return the latest access-request status linked to or matching the user.

    Parameters
    ----------
    session : AsyncSession
        Active database session.
    user_id : uuid.UUID
        Authenticated user identifier.
    email : str
        Authenticated user email address.

    Returns
    -------
    Literal["pending", "approved", "rejected"] or None
        Most recent matching access-request status, or None if absent.
    """
    normalized_email = email.strip().lower()
    status_value = await session.scalar(
        select(AccessRequest.status)
        .where(
            or_(
                AccessRequest.user_id == user_id,
                func.lower(AccessRequest.email) == normalized_email,
            )
        )
        .order_by(AccessRequest.updated_at.desc(), AccessRequest.created_at.desc())
        .limit(1)
    )
    if status_value in _VALID_INVITATION_STATUSES:
        return cast(InvitationStatus, status_value)
    return None


def build_me_response(
    user: CurrentUser | UserDB,
    invitation_status: InvitationStatus | None,
) -> MeResponse:
    """
    Build a ``MeResponse`` payload from a user record and invitation status.

    Parameters
    ----------
    user : CurrentUser or UserDB
        Authenticated user model or ORM instance.
    invitation_status : Literal["pending", "approved", "rejected"] or None
        Latest matching access-request status for the user.

    Returns
    -------
    MeResponse
        Serialized user profile response.
    """
    return MeResponse(
        id=user.id,
        email=user.email,
        is_invited=user.is_invited,
        is_admin=user.is_admin,
        scanning_enabled=user.scanning_enabled,
        pushover_token=user.pushover_token,
        notification_provider=user.notification_provider,
        ntfy_default_subscription_url=(
            ntfy_config.subscription_url
            if ntfy_config.subscription_url != "https://ntfy.sh"
            or ntfy_config.publish_url
            else None
        ),
        ntfy_topic=user.ntfy_topic,
        ntfy_server_url=user.ntfy_server_url,
        ntfy_subscription_url=ntfy_config.subscription_server(user.ntfy_server_url),
        ntfy_access_token=user.ntfy_access_token,
        mobile_push_platforms=mobile_push_config.configured_platforms(),
        must_change_password=user.must_change_password,
        invitation_status=invitation_status,
    )


def _profile_updates(
    body: MeUpdateRequest, current_user: CurrentUser
) -> dict[str, Any]:
    """Clear inherited credentials when a partial update changes the publisher."""
    updates = body.model_dump(exclude_unset=True)
    if (
        "ntfy_server_url" in updates
        and "ntfy_access_token" not in updates
        and ntfy_config.publish_server(updates["ntfy_server_url"])
        != ntfy_config.publish_server(current_user.ntfy_server_url)
    ):
        updates["ntfy_access_token"] = None
    return updates


# ---------------------------------------------------------------------------
# GET /me
# ---------------------------------------------------------------------------


@me_router.get("/me")
async def get_me(
    current_user: CurrentUserDep,
    session: SessionDep,
) -> MeResponse:
    """Return the authenticated user's profile."""
    invitation_status = await get_invitation_status(
        session=session,
        user_id=current_user.id,
        email=current_user.email,
    )
    return build_me_response(user=current_user, invitation_status=invitation_status)


# ---------------------------------------------------------------------------
# PATCH  /me
# ---------------------------------------------------------------------------


@me_router.patch("/me")
async def update_me(
    body: MeUpdateRequest,
    current_user: CurrentUserDep,
    session: SessionDep,
) -> MeResponse:
    """Update the authenticated user's profile (pushover_token, …)."""
    if current_user.must_change_password:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "error": "ERR_PASSWORD_CHANGE_REQUIRED",
                "message": "Password change required before proceeding.",
            },
        )

    result = await session.execute(select(UserDB).where(UserDB.id == current_user.id))
    user = result.scalar_one_or_none()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )

    for attr, value in _profile_updates(body, current_user).items():
        setattr(user, attr, (value or None) if attr == "pushover_token" else value)

    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        if "ntfy_topic" not in str(exc.orig):
            raise
        raise HTTPException(
            status_code=409,
            detail="That ntfy topic is already in use. Choose another topic.",
        ) from exc
    await session.refresh(user)

    invitation_status = await get_invitation_status(
        session=session,
        user_id=user.id,
        email=user.email,
    )
    return build_me_response(user=user, invitation_status=invitation_status)


@dataclass(frozen=True, slots=True)
class _PreparedTestNotification:
    """Validated provider inputs loaded before delivering a test notification."""

    topic: str
    web_push_targets: list[WebPushTarget] = field(default_factory=list)
    vapid_keys: VapidKeyPair | None = None
    mobile_devices: list[MobileDeviceTarget] = field(default_factory=list)


async def _load_mobile_test_devices(
    current_user: CurrentUser,
    session: AsyncSession,
) -> list[MobileDeviceTarget]:
    """Validate server mobile push config and load the user's registered devices."""
    configured_platforms = set(mobile_push_config.configured_platforms())
    if not configured_platforms:
        raise HTTPException(
            status_code=503,
            detail="Mobile push notifications are not configured on this server.",
        )
    device_rows = (
        await session.scalars(
            select(MobileDevice).where(MobileDevice.user_id == current_user.id)
        )
    ).all()
    mobile_devices: list[MobileDeviceTarget] = [
        {"platform": row.platform, "push_token": row.push_token} for row in device_rows
    ]
    await session.rollback()
    if not mobile_devices:
        raise HTTPException(
            status_code=400,
            detail="Register a mobile device in the Camply app before testing.",
        )
    if not any(device["platform"] in configured_platforms for device in mobile_devices):
        raise HTTPException(
            status_code=503,
            detail="Mobile push is not configured for your registered device platform.",
        )
    return mobile_devices


async def _prepare_test_notification(
    settings: MeUpdateRequest,
    current_user: CurrentUser,
    session: AsyncSession,
) -> _PreparedTestNotification:
    """Validate draft settings and load provider credentials before sending a test."""
    topic = settings.ntfy_topic or f"camply-{str(current_user.id)[:7]}"
    if settings.notification_provider == "ntfy":
        claimed = await session.scalar(
            select(UserDB.id).where(
                UserDB.ntfy_topic == topic, UserDB.id != current_user.id
            )
        )
        await session.rollback()
        if claimed is not None:
            raise HTTPException(
                status_code=409,
                detail="That ntfy topic is already in use. Choose another topic.",
            )
        return _PreparedTestNotification(topic=topic)
    if settings.notification_provider == "mobile":
        mobile_devices = await _load_mobile_test_devices(current_user, session)
        return _PreparedTestNotification(topic=topic, mobile_devices=mobile_devices)
    if settings.notification_provider == "web_push":
        web_push_targets = await load_user_web_push_targets(session, current_user.id)
        if not web_push_targets:
            raise HTTPException(
                status_code=400,
                detail="Enable browser notifications on at least one device before testing.",
            )
        vapid_keys = await get_or_create_vapid_keys(session)
        return _PreparedTestNotification(
            topic=topic, web_push_targets=web_push_targets, vapid_keys=vapid_keys
        )
    if not settings.pushover_token:
        raise HTTPException(
            status_code=400, detail="Enter a Pushover user key before testing."
        )
    if not PushoverProvider.config.app_token:
        raise HTTPException(
            status_code=503, detail="Pushover is not configured on this server."
        )
    return _PreparedTestNotification(topic=topic)


async def _deliver_test_notification(
    *,
    settings: MeUpdateRequest,
    prepared: _PreparedTestNotification,
    payload: NotificationDTO,
    current_user: CurrentUser,
    session: AsyncSession,
) -> bool:
    """Dispatch one test message through the selected provider."""
    if settings.notification_provider == "ntfy":
        return await NtfyProvider().send_accepted(
            {
                "topic": prepared.topic,
                "server_url": ntfy_config.publish_server(settings.ntfy_server_url),
                "access_token": settings.ntfy_access_token,
            },
            payload,
        )
    if settings.notification_provider == "mobile":
        delivery = await MobilePushProvider().send_to_devices(
            prepared.mobile_devices, payload
        )
        if delivery.invalid_tokens:
            await session.execute(
                delete(MobileDevice).where(
                    MobileDevice.user_id == current_user.id,
                    MobileDevice.push_token.in_(delivery.invalid_tokens),
                )
            )
            await session.commit()
        return delivery.accepted
    if settings.notification_provider == "web_push":
        assert prepared.vapid_keys is not None
        web_delivery = await WebPushProvider().send_to_subscriptions(
            subscriptions=prepared.web_push_targets,
            vapid_keys=prepared.vapid_keys,
            payload=payload,
        )
        await prune_and_touch_subscriptions(session, web_delivery)
        return web_delivery.accepted
    return await PushoverProvider().send_accepted(str(settings.pushover_token), payload)


@me_router.post(
    "/me/notifications/test",
    dependencies=[Depends(require_invitation), Depends(require_password_not_expired)],
)
async def test_notification(
    body: MeUpdateRequest,
    current_user: CurrentUserDep,
    session: SessionDep,
) -> NotificationTestResponse:
    """Send one test using current form values without persisting preferences."""
    if not current_user.scanning_enabled:
        raise HTTPException(
            status_code=403, detail="Notifications are disabled for this account."
        )
    settings = MeUpdateRequest.model_validate(
        {
            "notification_provider": current_user.notification_provider,
            "pushover_token": current_user.pushover_token,
            "ntfy_server_url": current_user.ntfy_server_url,
            "ntfy_access_token": current_user.ntfy_access_token,
            **(
                {"ntfy_topic": current_user.ntfy_topic}
                if current_user.ntfy_topic
                else {}
            ),
            **_profile_updates(body, current_user),
        }
    )
    prepared = await _prepare_test_notification(
        settings=settings,
        current_user=current_user,
        session=session,
    )

    today = dt.datetime.now(dt.timezone.utc).date()
    payload = NotificationDTO(
        title="Camply test notification",
        message="Your Camply notifications are working.",
        booking_url="",
        url_title="Open Camply",
        park_name="Notification test",
        campsite_name="Test",
        start_date=today,
        end_date=today + dt.timedelta(days=1),
        metadata={"route": "/profile"}
        if settings.notification_provider == "web_push"
        else {},
    )
    try:
        accepted = await _deliver_test_notification(
            settings=settings,
            prepared=prepared,
            payload=payload,
            current_user=current_user,
            session=session,
        )
        if accepted is not True:
            raise ValueError("Provider did not accept the test message")
    except Exception as exc:
        logger.warning(
            "Test notification failed",
            user_id=str(current_user.id),
            error_type=type(exc).__name__,
        )
        raise HTTPException(
            status_code=502,
            detail="Could not send the test notification. Check the selected provider settings and try again.",
        ) from None
    return NotificationTestResponse(provider=settings.notification_provider)


# ---------------------------------------------------------------------------
# Mobile push device registrations — /me/devices
# ---------------------------------------------------------------------------


def _serialize_device(device: MobileDevice) -> MobileDeviceItem:
    """Serialize a registered device without exposing its raw push token."""
    return MobileDeviceItem(
        id=device.id,
        platform=device.platform,
        device_name=device.device_name,
        created_at=device.created_at,
        last_seen_at=device.last_seen_at,
    )


@me_router.get("/me/devices")
async def list_my_devices(
    current_user: CurrentUserDep,
    session: SessionDep,
) -> MobileDeviceListResponse:
    """List registered native mobile devices for the authenticated user."""
    rows = (
        await session.scalars(
            select(MobileDevice)
            .where(MobileDevice.user_id == current_user.id)
            .order_by(MobileDevice.last_seen_at.desc(), MobileDevice.created_at.desc())
        )
    ).all()
    return MobileDeviceListResponse(items=[_serialize_device(row) for row in rows])


@me_router.post(
    "/me/devices",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_password_not_expired)],
)
async def register_my_device(
    body: MobileDeviceRegisterRequest,
    current_user: CurrentUserDep,
    session: SessionDep,
) -> MobileDeviceItem:
    """Register or refresh an APNs/FCM push token for the authenticated user."""
    now = dt.datetime.now(dt.timezone.utc)
    existing = await session.scalar(
        select(MobileDevice).where(MobileDevice.push_token == body.push_token)
    )
    if existing is not None:
        existing.user_id = current_user.id
        existing.platform = body.platform
        if body.device_name is not None:
            existing.device_name = body.device_name
        existing.updated_at = now
        existing.last_seen_at = now
        device = existing
    else:
        device = MobileDevice(
            user_id=current_user.id,
            platform=body.platform,
            push_token=body.push_token,
            device_name=body.device_name,
            created_at=now,
            updated_at=now,
            last_seen_at=now,
        )
        session.add(device)
    await session.commit()
    await session.refresh(device)
    return _serialize_device(device)


@me_router.post(
    "/me/devices/unregister",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_password_not_expired)],
)
async def unregister_my_device(
    body: MobileDeviceUnregisterRequest,
    current_user: CurrentUserDep,
    session: SessionDep,
) -> Response:
    """Remove a push token owned by the authenticated user (e.g. on sign-out)."""
    await session.execute(
        delete(MobileDevice).where(
            MobileDevice.user_id == current_user.id,
            MobileDevice.push_token == body.push_token,
        )
    )
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@me_router.delete(
    "/me/devices/{device_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_password_not_expired)],
)
async def delete_my_device(
    device_id: uuid.UUID,
    current_user: CurrentUserDep,
    session: SessionDep,
) -> Response:
    """Delete one registered mobile device owned by the authenticated user."""
    device = await session.scalar(
        select(MobileDevice).where(
            MobileDevice.id == device_id,
            MobileDevice.user_id == current_user.id,
        )
    )
    if device is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Mobile device not found",
        )
    await session.delete(device)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------------------
# Web Push configuration & subscriptions
# ---------------------------------------------------------------------------

# Ordered User-Agent token groups mapped to browser names.
_BROWSER_MARKERS: tuple[tuple[tuple[str, ...], str], ...] = (
    (("Edg/", "EdgiOS/"), "Edge"),
    (("Firefox/", "FxiOS/"), "Firefox"),
    (("Chrome/", "CriOS/"), "Chrome"),
    (("Safari/",), "Safari"),
)

# Ordered User-Agent token groups mapped to platform names.
_PLATFORM_MARKERS: tuple[tuple[tuple[str, ...], str], ...] = (
    (("iPhone",), "iPhone"),
    (("iPad",), "iPad"),
    (("Android",), "Android"),
    (("Macintosh", "Mac OS X"), "macOS"),
    (("Windows",), "Windows"),
    (("Linux",), "Linux"),
)


def _match_marker(
    user_agent: str, markers: tuple[tuple[tuple[str, ...], str], ...]
) -> str | None:
    """Return the first label whose token group appears in ``user_agent``."""
    for tokens, label in markers:
        if any(token in user_agent for token in tokens):
            return label
    return None


def _derive_device_label(user_agent: str | None) -> str:
    """Build a concise browser/platform label from a User-Agent header."""
    if not user_agent:
        return "Browser"
    browser = _match_marker(user_agent, _BROWSER_MARKERS) or "Browser"
    platform = _match_marker(user_agent, _PLATFORM_MARKERS)
    return f"{browser} on {platform}" if platform else browser


def _serialize_subscription(row: WebPushSubscription) -> WebPushSubscriptionItem:
    """Serialize a Web Push subscription without exposing ``p256dh`` or ``auth``."""
    return WebPushSubscriptionItem(
        id=row.id,
        endpoint=row.endpoint,
        device_label=row.device_label,
        user_agent=row.user_agent,
        created_at=row.created_at,
        last_used_at=row.last_used_at,
    )


@me_router.get("/me/web-push/config")
async def get_web_push_config(
    _current_user: CurrentUserDep,
    session: SessionDep,
) -> WebPushConfigResponse:
    """Return the public VAPID key, auto-generating and persisting on first use."""
    keys = await get_or_create_vapid_keys(session)
    return WebPushConfigResponse(vapid_public_key=keys.public_key)


@me_router.get("/me/web-push/subscriptions")
async def list_web_push_subscriptions(
    current_user: CurrentUserDep,
    session: SessionDep,
) -> WebPushSubscriptionListResponse:
    """List registered browsers/devices for the current user without secrets."""
    rows = (
        await session.scalars(
            select(WebPushSubscription)
            .where(WebPushSubscription.user_id == current_user.id)
            .order_by(WebPushSubscription.created_at.desc())
        )
    ).all()
    return WebPushSubscriptionListResponse(
        items=[_serialize_subscription(row) for row in rows]
    )


@me_router.post(
    "/me/web-push/subscriptions",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_password_not_expired)],
)
async def register_web_push_subscription(
    body: WebPushSubscriptionCreateRequest,
    request: Request,
    current_user: CurrentUserDep,
    session: SessionDep,
) -> WebPushSubscriptionItem:
    """Register or re-register a browser push subscription, transferring ownership if needed."""
    raw_ua = request.headers.get("user-agent")
    truncated_ua = raw_ua[:512] if raw_ua else None
    label = body.device_label or _derive_device_label(truncated_ua)
    now = dt.datetime.now(dt.timezone.utc)

    existing = await session.scalar(
        select(WebPushSubscription).where(WebPushSubscription.endpoint == body.endpoint)
    )
    if existing is not None:
        existing.user_id = current_user.id
        existing.p256dh = body.p256dh
        existing.auth = body.auth
        existing.device_label = label
        existing.user_agent = truncated_ua
        existing.updated_at = now
        await session.commit()
        await session.refresh(existing)
        return _serialize_subscription(existing)

    subscription = WebPushSubscription(
        user_id=current_user.id,
        endpoint=body.endpoint,
        p256dh=body.p256dh,
        auth=body.auth,
        device_label=label,
        user_agent=truncated_ua,
        created_at=now,
        updated_at=now,
    )
    session.add(subscription)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        existing = await session.scalar(
            select(WebPushSubscription).where(
                WebPushSubscription.endpoint == body.endpoint
            )
        )
        if existing is None:  # pragma: no cover - defensive guard
            raise
        existing.user_id = current_user.id
        existing.p256dh = body.p256dh
        existing.auth = body.auth
        existing.device_label = label
        existing.user_agent = truncated_ua
        existing.updated_at = now
        await session.commit()
        await session.refresh(existing)
        return _serialize_subscription(existing)

    await session.refresh(subscription)
    return _serialize_subscription(subscription)


@me_router.delete(
    "/me/web-push/subscriptions/{subscription_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_password_not_expired)],
)
async def delete_web_push_subscription(
    subscription_id: uuid.UUID,
    current_user: CurrentUserDep,
    session: SessionDep,
) -> Response:
    """Delete one Web Push subscription owned by the authenticated user."""
    subscription = await session.scalar(
        select(WebPushSubscription).where(
            WebPushSubscription.id == subscription_id,
            WebPushSubscription.user_id == current_user.id,
        )
    )
    if subscription is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Web Push subscription not found",
        )
    await session.delete(subscription)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
