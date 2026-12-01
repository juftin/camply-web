"""
User profile router — ``/api/me`` endpoints.
"""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any, Literal, cast

import structlog
from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import delete, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from camply.db.models import AccessRequest, MobileDevice
from camply.db.models import User as UserDB
from camply.db.models.access_request import AccessRequestStatus
from camply.db.notification_config import mobile_push_config, ntfy_config
from camply.notifications.base import NotificationDTO
from camply.notifications.mobile import MobileDeviceTarget, MobilePushProvider
from camply.notifications.ntfy import NtfyProvider
from camply.notifications.pushover import PushoverProvider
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

    for field, value in _profile_updates(body, current_user).items():
        setattr(user, field, (value or None) if field == "pushover_token" else value)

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


async def _validate_test_settings(
    settings: MeUpdateRequest,
    *,
    topic: str,
    current_user: CurrentUser,
    session: AsyncSession,
) -> list[MobileDeviceTarget]:
    """Validate draft test settings and return target mobile devices when testing mobile."""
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
        return []
    if settings.notification_provider == "mobile":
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
            {"platform": row.platform, "push_token": row.push_token}
            for row in device_rows
        ]
        await session.rollback()
        if not mobile_devices:
            raise HTTPException(
                status_code=400,
                detail="Register a mobile device in the Camply app before testing.",
            )
        if not any(
            device["platform"] in configured_platforms for device in mobile_devices
        ):
            raise HTTPException(
                status_code=503,
                detail="Mobile push is not configured for your registered device platform.",
            )
        return mobile_devices
    if not settings.pushover_token:
        raise HTTPException(
            status_code=400, detail="Enter a Pushover user key before testing."
        )
    if not PushoverProvider.config.app_token:
        raise HTTPException(
            status_code=503, detail="Pushover is not configured on this server."
        )
    return []


async def _dispatch_test_message(
    settings: MeUpdateRequest,
    *,
    topic: str,
    mobile_devices: list[MobileDeviceTarget],
    payload: NotificationDTO,
    current_user: CurrentUser,
    session: AsyncSession,
) -> bool:
    """Deliver one test notification through the chosen provider."""
    if settings.notification_provider == "ntfy":
        return await NtfyProvider().send_accepted(
            {
                "topic": topic,
                "server_url": ntfy_config.publish_server(settings.ntfy_server_url),
                "access_token": settings.ntfy_access_token,
            },
            payload,
        )
    if settings.notification_provider == "mobile":
        delivery = await MobilePushProvider().send_to_devices(mobile_devices, payload)
        if delivery.invalid_tokens:
            await session.execute(
                delete(MobileDevice).where(
                    MobileDevice.user_id == current_user.id,
                    MobileDevice.push_token.in_(delivery.invalid_tokens),
                )
            )
            await session.commit()
        return delivery.accepted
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
    topic = settings.ntfy_topic or f"camply-{str(current_user.id)[:7]}"
    mobile_devices = await _validate_test_settings(
        settings,
        topic=topic,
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
    )
    try:
        accepted = await _dispatch_test_message(
            settings,
            topic=topic,
            mobile_devices=mobile_devices,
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
