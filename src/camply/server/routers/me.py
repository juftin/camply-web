"""
User profile router — ``/api/me`` endpoints.
"""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass
from typing import Any, Literal, cast

import structlog
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from camply.db.models import AccessRequest, WebPushSubscription
from camply.db.models import User as UserDB
from camply.db.models.access_request import AccessRequestStatus
from camply.db.notification_config import (
    NotificationProviderName,
    normalize_notification_providers,
    ntfy_config,
    resolve_web_push_client_type,
)
from camply.notifications.base import NotificationDTO
from camply.notifications.ntfy import (
    NtfyDestinationError,
    NtfyProvider,
    validate_ntfy_destination_literal,
)
from camply.notifications.pushover import PushoverProvider
from camply.notifications.token_crypto import (
    decrypt_notification_token,
    encrypt_notification_token,
    has_token,
)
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
    clear_session_cookies,
    require_invitation,
    require_password_not_expired,
)
from camply.server.config import AuthMode, backend_config
from camply.server.dependencies import SessionDep
from camply.server.schemas import (
    AccountDeleteRequest,
    AccountDeleteResponse,
    AdminMessageCreateRequest,
    AdminMessageCreateResponse,
    AdminMessageListResponse,
    AdminMessageReplyItem,
    AdminMessageReplyRequest,
    AdminMessageThreadResponse,
    MeResponse,
    MessageInboxSort,
    MessageInitiator,
    MeUpdateRequest,
    NotificationTestRequest,
    NotificationTestResponse,
    WebPushConfigResponse,
    WebPushSubscriptionCreateRequest,
    WebPushSubscriptionItem,
    WebPushSubscriptionListResponse,
)
from camply.server.services import messages
from camply.server.services.account_deletion import delete_user_account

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


@dataclass(frozen=True, slots=True)
class ActiveWebPushCounts:
    """Breakdown of non-expired Web Push subscriptions by resolved client runtime."""

    total: int = 0
    mobile_app: int = 0
    pwa: int = 0
    browser: int = 0


async def get_active_web_push_counts(
    session: AsyncSession,
    user_id: uuid.UUID,
) -> ActiveWebPushCounts:
    """Count non-expired Web Push subscriptions owned by ``user_id`` by client type."""
    rows = (
        await session.execute(
            select(
                WebPushSubscription.endpoint,
                WebPushSubscription.client_type,
                WebPushSubscription.device_label,
                WebPushSubscription.user_agent,
            ).where(
                WebPushSubscription.user_id == user_id,
                WebPushSubscription.expired_at.is_(None),
            )
        )
    ).all()
    mobile_app = 0
    pwa = 0
    browser = 0
    for endpoint, client_type, device_label, user_agent in rows:
        resolved = resolve_web_push_client_type(
            endpoint,
            client_type=client_type,
            device_label=device_label,
            user_agent=user_agent,
        )
        if resolved == "mobile_app":
            mobile_app += 1
        elif resolved == "pwa":
            pwa += 1
        else:
            browser += 1
    return ActiveWebPushCounts(
        total=mobile_app + pwa + browser,
        mobile_app=mobile_app,
        pwa=pwa,
        browser=browser,
    )


async def count_active_web_push_subscriptions(
    session: AsyncSession,
    user_id: uuid.UUID,
) -> int:
    """Count non-expired Web Push subscriptions owned by ``user_id``."""
    return (await get_active_web_push_counts(session=session, user_id=user_id)).total


def is_notifications_configured(
    user: CurrentUser | UserDB,
    *,
    active_web_push_count: int,
    active_mobile_app_count: int | None = None,
) -> bool:
    """Return True when any enabled notification method can deliver alerts."""
    enabled = normalize_notification_providers(user.notification_providers)
    if active_mobile_app_count is None:
        push_configured = (
            "mobile_app" in enabled or "web_push" in enabled
        ) and active_web_push_count > 0
    else:
        active_browser_pwa_count = max(
            active_web_push_count - active_mobile_app_count, 0
        )
        push_configured = ("mobile_app" in enabled and active_mobile_app_count > 0) or (
            "web_push" in enabled and active_browser_pwa_count > 0
        )
    return (
        push_configured
        or ("ntfy" in enabled and bool(user.ntfy_topic and user.ntfy_topic.strip()))
        or (
            "pushover" in enabled
            and has_token(user.pushover_token)
            and has_token(
                user.pushover_app_token
                if user.pushover_app_token_source == "personal"
                else PushoverProvider.config.app_token
            )
        )
    )


def build_me_response(
    user: CurrentUser | UserDB,
    invitation_status: InvitationStatus | None,
    *,
    active_web_push_count: int = 0,
    active_web_push_counts: ActiveWebPushCounts | None = None,
) -> MeResponse:
    """
    Build a ``MeResponse`` payload from a user record and invitation status.

    Parameters
    ----------
    user : CurrentUser or UserDB
        Authenticated user model or ORM instance.
    invitation_status : Literal["pending", "approved", "rejected"] or None
        Latest matching access-request status for the user.
    active_web_push_count : int, default=0
        Count of non-expired Web Push subscriptions registered to the user.
    active_web_push_counts : ActiveWebPushCounts or None, default=None
        Optional per-client-type breakdown of active Web Push subscriptions.

    Returns
    -------
    MeResponse
        Serialized user profile response.
    """
    counts = (
        active_web_push_counts
        if active_web_push_counts is not None
        else ActiveWebPushCounts(total=active_web_push_count)
    )
    configured = is_notifications_configured(
        user,
        active_web_push_count=counts.total,
        active_mobile_app_count=counts.mobile_app,
    )
    onboarding_completed = (
        user.notification_onboarding_completed_at is not None or configured
    )
    return MeResponse(
        id=user.id,
        email=user.email,
        is_invited=user.is_invited,
        is_admin=user.is_admin,
        scanning_enabled=user.scanning_enabled,
        pushover_token=None,
        pushover_token_configured=has_token(user.pushover_token),
        pushover_app_token_source=user.pushover_app_token_source,
        pushover_app_token_configured=has_token(user.pushover_app_token),
        notification_providers=normalize_notification_providers(
            user.notification_providers
        ),
        ntfy_default_subscription_url=(
            ntfy_config.subscription_url
            if ntfy_config.subscription_url != "https://ntfy.sh"
            or ntfy_config.publish_url
            else None
        ),
        ntfy_topic=user.ntfy_topic,
        ntfy_server_url=user.ntfy_server_url,
        ntfy_subscription_url=ntfy_config.subscription_server(user.ntfy_server_url),
        ntfy_access_token=None,
        ntfy_access_token_configured=has_token(user.ntfy_access_token),
        notifications_configured=configured,
        active_web_push_count=counts.total,
        active_mobile_app_push_count=counts.mobile_app,
        active_pwa_push_count=counts.pwa,
        active_browser_push_count=counts.browser,
        notification_onboarding_completed=onboarding_completed,
        pushover_configured=has_token(PushoverProvider.config.app_token),
        must_change_password=user.must_change_password,
        invitation_status=invitation_status,
    )


async def serialize_me_response(
    session: AsyncSession,
    user: CurrentUser | UserDB,
) -> MeResponse:
    """Load derived invitation and Web Push readiness data for ``MeResponse``."""
    invitation_status = await get_invitation_status(
        session=session,
        user_id=user.id,
        email=user.email,
    )
    active_web_push_counts = await get_active_web_push_counts(
        session=session,
        user_id=user.id,
    )
    return build_me_response(
        user=user,
        invitation_status=invitation_status,
        active_web_push_counts=active_web_push_counts,
    )


def _profile_updates(
    body: MeUpdateRequest | NotificationTestRequest, current_user: CurrentUser
) -> dict[str, Any]:
    """Clear inherited credentials when a partial update changes the publisher."""
    updates = body.model_dump(exclude_unset=True)
    if updates.get("pushover_app_token_source") is None:
        updates.pop("pushover_app_token_source", None)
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


@me_router.post(
    "/me/messages",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_invitation), Depends(require_password_not_expired)],
)
async def send_admin_message(
    body: AdminMessageCreateRequest,
    current_user: CurrentUserDep,
    session: SessionDep,
) -> AdminMessageCreateResponse:
    """Start a conversation with the instance administrators."""
    return await messages.start_message(
        session, participant_id=current_user.id, body=body
    )


@me_router.get(
    "/me/messages",
    dependencies=[Depends(require_invitation), Depends(require_password_not_expired)],
)
async def list_my_messages(
    current_user: CurrentUserDep,
    session: SessionDep,
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    search: str | None = Query(default=None, max_length=200),
    initiator: MessageInitiator | None = Query(default=None),
    sort: MessageInboxSort = Query(default="activity"),
) -> AdminMessageListResponse:
    """List conversations belonging to the signed-in user."""
    return await messages.list_messages(
        session,
        sender_id=current_user.id,
        limit=limit,
        offset=offset,
        search=search,
        initiator=initiator,
        sort=sort,
    )


@me_router.get(
    "/me/messages/{message_id}",
    dependencies=[Depends(require_invitation), Depends(require_password_not_expired)],
)
async def get_my_message_thread(
    message_id: uuid.UUID,
    current_user: CurrentUserDep,
    session: SessionDep,
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> AdminMessageThreadResponse:
    """Read a conversation belonging to the signed-in user."""
    return await messages.get_thread(
        session, message_id, sender_id=current_user.id, limit=limit, offset=offset
    )


@me_router.post(
    "/me/messages/{message_id}/replies",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_invitation), Depends(require_password_not_expired)],
)
async def reply_to_my_message_thread(
    message_id: uuid.UUID,
    body: AdminMessageReplyRequest,
    current_user: CurrentUserDep,
    session: SessionDep,
) -> AdminMessageReplyItem:
    """Reply to a conversation belonging to the signed-in user."""
    return await messages.reply_to_thread(
        session,
        message_id,
        author_id=current_user.id,
        author_is_admin=False,
        message=body.message,
    )


@me_router.get("/me")
async def get_me(
    current_user: CurrentUserDep,
    session: SessionDep,
) -> MeResponse:
    """Return the authenticated user's profile."""
    return await serialize_me_response(session=session, user=current_user)


# ---------------------------------------------------------------------------
# PATCH  /me
# ---------------------------------------------------------------------------


def _validate_literal_ntfy_server_url(updates: dict[str, Any]) -> None:
    """Reject literal private or reserved IPs when saving a custom ntfy server URL."""
    ntfy_url = updates.get("ntfy_server_url")
    if not (ntfy_url and isinstance(ntfy_url, str)):
        return
    try:
        validate_ntfy_destination_literal(ntfy_url)
    except NtfyDestinationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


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

    updates = _profile_updates(body, current_user)
    _validate_literal_ntfy_server_url(updates)
    onboarding_flag = updates.pop("notification_onboarding_completed", None)
    active_web_push_counts = await get_active_web_push_counts(
        session=session,
        user_id=user.id,
    )
    for field, value in updates.items():
        if field in {"pushover_token", "pushover_app_token", "ntfy_access_token"}:
            setattr(user, field, encrypt_notification_token(value or None))
        elif field == "notification_providers":
            user.notification_providers = [
                str(item) for item in normalize_notification_providers(value)
            ]
        else:
            setattr(user, field, value)

    if (
        onboarding_flag is True
        or is_notifications_configured(
            user,
            active_web_push_count=active_web_push_counts.total,
            active_mobile_app_count=active_web_push_counts.mobile_app,
        )
    ) and user.notification_onboarding_completed_at is None:
        user.notification_onboarding_completed_at = dt.datetime.now(dt.timezone.utc)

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

    return await serialize_me_response(session=session, user=user)


async def _prepare_test_notification(
    target_provider: NotificationProviderName,
    settings: NotificationTestRequest,
    current_user: CurrentUser,
    session: AsyncSession,
) -> tuple[str, list[WebPushTarget], VapidKeyPair | None]:
    """Validate draft settings and load provider credentials before sending a test."""
    topic = settings.ntfy_topic or f"camply-{str(current_user.id)[:7]}"
    if target_provider == "ntfy":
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
        return topic, [], None
    if target_provider in {"mobile_app", "web_push"}:
        web_push_targets = await load_user_web_push_targets(
            session, current_user.id, client_scope=target_provider
        )
        if not web_push_targets:
            detail = (
                "Enable notifications in the Camply mobile app on at least one device before testing."
                if target_provider == "mobile_app"
                else "Enable browser or PWA notifications on at least one device before testing."
            )
            raise HTTPException(status_code=400, detail=detail)
        vapid_keys = await get_or_create_vapid_keys(session)
        return topic, web_push_targets, vapid_keys
    if not settings.pushover_token:
        raise HTTPException(
            status_code=400, detail="Enter a Pushover user key before testing."
        )
    if settings.pushover_app_token_source == "personal":
        if not settings.pushover_app_token:
            raise HTTPException(
                status_code=400,
                detail="Enter a Pushover application token before testing.",
            )
    elif not has_token(PushoverProvider.config.app_token):
        raise HTTPException(
            status_code=503, detail="Pushover is not configured on this server."
        )
    return topic, [], None


async def _deliver_test_notification(
    *,
    target_provider: NotificationProviderName,
    settings: NotificationTestRequest,
    topic: str,
    web_push_targets: list[WebPushTarget],
    vapid_keys: VapidKeyPair | None,
    payload: NotificationDTO,
    session: AsyncSession,
) -> bool:
    """Dispatch one test message through the selected provider."""
    if target_provider == "ntfy":
        return await NtfyProvider().send_accepted(
            {
                "topic": topic,
                "server_url": ntfy_config.publish_server(settings.ntfy_server_url),
                "access_token": settings.ntfy_access_token,
            },
            payload,
        )
    if target_provider in {"mobile_app", "web_push"}:
        assert vapid_keys is not None
        delivery = await WebPushProvider().send_to_subscriptions(
            subscriptions=web_push_targets,
            vapid_keys=vapid_keys,
            payload=payload,
        )
        await prune_and_touch_subscriptions(session, delivery)
        return delivery.accepted
    return await PushoverProvider().send_accepted(
        str(settings.pushover_token),
        payload,
        app_token=settings.pushover_app_token
        if settings.pushover_app_token_source == "personal"
        else None,
    )


def _infer_test_provider(
    body: NotificationTestRequest, current_user: CurrentUser
) -> NotificationProviderName:
    """Resolve which notification method a test request targets."""
    if body.notification_provider is not None:
        return body.notification_provider
    explicit = body.model_fields_set
    if explicit & {"ntfy_topic", "ntfy_server_url", "ntfy_access_token"}:
        return "ntfy"
    if explicit & {"pushover_token", "pushover_app_token", "pushover_app_token_source"}:
        return "pushover"
    enabled = normalize_notification_providers(current_user.notification_providers)
    return enabled[0] if enabled else "pushover"


@me_router.post(
    "/me/notifications/test",
    dependencies=[Depends(require_invitation), Depends(require_password_not_expired)],
)
async def test_notification(
    body: NotificationTestRequest,
    current_user: CurrentUserDep,
    session: SessionDep,
) -> NotificationTestResponse:
    """Send one test using current form values without persisting preferences."""
    if not current_user.scanning_enabled:
        raise HTTPException(
            status_code=403, detail="Notifications are disabled for this account."
        )
    target_provider = _infer_test_provider(body, current_user)
    test_updates = _profile_updates(body, current_user)
    test_updates.pop("notification_onboarding_completed", None)
    resolved_pushover_token = (
        test_updates["pushover_token"]
        if "pushover_token" in test_updates
        else decrypt_notification_token(current_user.pushover_token)
    )
    pushover_app_token_source = test_updates.get(
        "pushover_app_token_source", current_user.pushover_app_token_source
    )
    if (
        target_provider == "pushover"
        and pushover_app_token_source == "personal"
        and "pushover_app_token" not in test_updates
    ):
        try:
            test_updates["pushover_app_token"] = decrypt_notification_token(
                current_user.pushover_app_token
            )
        except ValueError:
            raise HTTPException(
                status_code=400,
                detail="Re-enter your Pushover application token before testing.",
            ) from None
    resolved_ntfy_token = (
        test_updates["ntfy_access_token"]
        if "ntfy_access_token" in test_updates
        else decrypt_notification_token(current_user.ntfy_access_token)
    )
    settings = NotificationTestRequest.model_validate(
        {
            "notification_provider": target_provider,
            "ntfy_server_url": current_user.ntfy_server_url,
            **(
                {"ntfy_topic": current_user.ntfy_topic}
                if current_user.ntfy_topic
                else {}
            ),
            **test_updates,
            "pushover_token": resolved_pushover_token,
            "pushover_app_token_source": pushover_app_token_source,
            "ntfy_access_token": resolved_ntfy_token,
        }
    )
    topic, web_push_targets, vapid_keys = await _prepare_test_notification(
        target_provider=target_provider,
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
        metadata=(
            {"route": "/notifications"}
            if target_provider in {"mobile_app", "web_push"}
            else {}
        ),
    )
    try:
        accepted = await _deliver_test_notification(
            target_provider=target_provider,
            settings=settings,
            topic=topic,
            web_push_targets=web_push_targets,
            vapid_keys=vapid_keys,
            payload=payload,
            session=session,
        )
        if accepted is not True:
            raise ValueError("Provider did not accept the test message")
    except NtfyDestinationError:
        raise HTTPException(
            status_code=400,
            detail="Custom ntfy server address is not allowed.",
        ) from None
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
    return NotificationTestResponse(provider=target_provider)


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
        client_type=resolve_web_push_client_type(
            row.endpoint,
            client_type=row.client_type,
            device_label=row.device_label,
            user_agent=row.user_agent,
        ),
        user_agent=row.user_agent,
        created_at=row.created_at,
        last_used_at=row.last_used_at,
        expired_at=row.expired_at,
        pending_replacement=row.pending_replacement_of is not None,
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
            .where(
                WebPushSubscription.user_id == current_user.id,
                WebPushSubscription.pending_replacement_of.is_(None),
                WebPushSubscription.replaced_by_id.is_(None),
            )
            .order_by(WebPushSubscription.created_at.desc())
        )
    ).all()
    return WebPushSubscriptionListResponse(
        items=[_serialize_subscription(row) for row in rows]
    )


def _update_existing_subscription(
    existing: WebPushSubscription,
    *,
    body: WebPushSubscriptionCreateRequest,
    device_label: str,
    client_type: str,
    user_agent: str | None,
    now: dt.datetime,
) -> None:
    """Refresh an existing Web Push subscription row in place."""
    existing.p256dh = body.p256dh
    existing.auth = body.auth
    existing.device_label = device_label
    existing.client_type = client_type
    existing.user_agent = user_agent
    existing.updated_at = now
    existing.expired_at = None


async def _enable_web_push_on_user(
    session: AsyncSession,
    user_id: uuid.UUID,
    *,
    now: dt.datetime,
    add_provider: bool,
    provider: Literal["mobile_app", "web_push"] = "web_push",
) -> None:
    """Enable ``mobile_app`` or ``web_push`` on fresh enrollment and stamp onboarding completion."""
    with session.no_autoflush:
        user_row = (
            await session.execute(select(UserDB).where(UserDB.id == user_id))
        ).scalar_one_or_none()
        if user_row is None:
            return
        enabled = normalize_notification_providers(user_row.notification_providers)
        if add_provider and provider not in enabled:
            enabled = normalize_notification_providers([*enabled, provider])
            user_row.notification_providers = [str(item) for item in enabled]
        if (
            provider in enabled
            and user_row.notification_onboarding_completed_at is None
        ):
            user_row.notification_onboarding_completed_at = now


def _require_web_push_account(
    user_id: uuid.UUID, expected_account_id: uuid.UUID | None
) -> None:
    """Reject an in-flight notification request from a different account."""
    if expected_account_id is not None and expected_account_id != user_id:
        raise HTTPException(status_code=409, detail="The signed-in account changed")


def _require_refreshable_subscription(
    subscription: WebPushSubscription, user_id: uuid.UUID
) -> None:
    """Allow ordinary refresh only for an owned, non-staged subscription."""
    if subscription.user_id != user_id:
        raise HTTPException(
            status_code=409, detail="Subscription belongs to another account"
        )
    if subscription.pending_replacement_of is not None:
        raise HTTPException(
            status_code=409, detail="Subscription is pending confirmation"
        )
    if subscription.replaced_by_id is not None:
        raise HTTPException(status_code=409, detail="Subscription was replaced")


async def _enforce_web_push_subscription_limit(
    session: AsyncSession,
    user_id: uuid.UUID,
    *,
    replace_subscription_id: uuid.UUID | None = None,
    is_admin: bool = False,
    pending_only: bool = False,
) -> None:
    """Reject enrollments once a non-admin reaches the configured device cap."""
    if is_admin or replace_subscription_id is not None:
        return
    max_subs = backend_config.max_web_push_subscriptions_per_user
    pending_filter = (
        WebPushSubscription.pending_replacement_of.is_not(None)
        if pending_only
        else WebPushSubscription.pending_replacement_of.is_(None)
    )
    count = (
        await session.scalar(
            select(func.count(WebPushSubscription.id)).where(
                WebPushSubscription.user_id == user_id,
                pending_filter,
                WebPushSubscription.replaced_by_id.is_(None),
            )
        )
        or 0
    )
    if count >= max_subs:
        raise HTTPException(
            status_code=409,
            detail={
                "error": "ERR_WEB_PUSH_SUBSCRIPTION_LIMIT",
                "message": (
                    f"You can register at most {max_subs} push notification devices."
                ),
            },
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
    expected_account_id: uuid.UUID | None = None,
) -> WebPushSubscriptionItem:
    """Register or update a Web Push subscription for the authenticated account."""
    _require_web_push_account(current_user.id, expected_account_id)
    raw_ua = request.headers.get("user-agent")
    truncated_ua = raw_ua[:512] if raw_ua else None
    label = body.device_label or _derive_device_label(truncated_ua)
    resolved_client_type = resolve_web_push_client_type(
        body.endpoint,
        client_type=body.client_type,
        device_label=label,
        user_agent=truncated_ua,
    )
    if body.subscription_id is not None and (
        expected_account_id is None
        or resolved_client_type != "mobile_app"
        or body.replace_subscription_id is not None
    ):
        raise HTTPException(
            status_code=422, detail="Expected a hosted native enrollment"
        )
    now = dt.datetime.now(dt.timezone.utc)
    add_provider = body.replace_subscription_id is None

    if body.replace_subscription_id is not None:
        replaced = await session.scalar(
            delete(WebPushSubscription)
            .where(
                WebPushSubscription.id == body.replace_subscription_id,
                WebPushSubscription.user_id == current_user.id,
                WebPushSubscription.pending_replacement_of.is_(None),
                WebPushSubscription.replaced_by_id.is_(None),
            )
            .returning(WebPushSubscription.id)
        )
        if replaced is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Web Push subscription was removed",
            )

    existing = await session.scalar(
        select(WebPushSubscription).where(WebPushSubscription.endpoint == body.endpoint)
    )
    if existing is not None:
        _require_refreshable_subscription(existing, current_user.id)
        if body.subscription_id is not None and existing.id != body.subscription_id:
            raise HTTPException(
                status_code=409, detail="Push enrollment identifier changed"
            )
        _update_existing_subscription(
            existing,
            body=body,
            device_label=label,
            client_type=resolved_client_type,
            user_agent=truncated_ua,
            now=now,
        )
        await _enable_web_push_on_user(
            session,
            current_user.id,
            now=now,
            add_provider=add_provider,
            provider="mobile_app"
            if resolved_client_type == "mobile_app"
            else "web_push",
        )
        await session.commit()
        await session.refresh(existing)
        return _serialize_subscription(existing)

    await _enforce_web_push_subscription_limit(
        session,
        current_user.id,
        replace_subscription_id=body.replace_subscription_id,
        is_admin=current_user.is_admin,
    )

    subscription = WebPushSubscription(
        id=body.subscription_id,
        user_id=current_user.id,
        endpoint=body.endpoint,
        p256dh=body.p256dh,
        auth=body.auth,
        device_label=label,
        client_type=resolved_client_type,
        user_agent=truncated_ua,
        created_at=now,
        updated_at=now,
    )
    session.add(subscription)
    try:
        await _enable_web_push_on_user(
            session,
            current_user.id,
            now=now,
            add_provider=add_provider,
            provider="mobile_app"
            if resolved_client_type == "mobile_app"
            else "web_push",
        )
        await session.commit()
    except IntegrityError:
        await session.rollback()
        if body.replace_subscription_id is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Web Push renewal conflicted with another registration",
            ) from None
        existing = await session.scalar(
            select(WebPushSubscription).where(
                WebPushSubscription.endpoint == body.endpoint
            )
        )
        if body.subscription_id is not None and (
            existing is None or existing.id != body.subscription_id
        ):
            raise HTTPException(
                status_code=409, detail="Push enrollment identifier is already in use"
            ) from None
        if existing is None:  # pragma: no cover - defensive guard
            raise
        _require_refreshable_subscription(existing, current_user.id)
        _update_existing_subscription(
            existing,
            body=body,
            device_label=label,
            client_type=resolved_client_type,
            user_agent=truncated_ua,
            now=now,
        )
        await _enable_web_push_on_user(
            session, current_user.id, now=now, add_provider=add_provider
        )
        await session.commit()
        await session.refresh(existing)
        return _serialize_subscription(existing)

    await session.refresh(subscription)
    return _serialize_subscription(subscription)


@me_router.post(
    "/me/web-push/subscriptions/stage-replacement",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_password_not_expired)],
)
async def stage_native_push_replacement(
    body: WebPushSubscriptionCreateRequest,
    request: Request,
    expected_account_id: uuid.UUID,
    current_user: CurrentUserDep,
    session: SessionDep,
) -> WebPushSubscriptionItem:
    """Create an inactive replacement without modifying the existing subscription."""
    user_id = current_user.id
    _require_web_push_account(user_id, expected_account_id)
    if body.replace_subscription_id is None or body.client_type != "mobile_app":
        raise HTTPException(status_code=422, detail="Expected a native replacement")
    user_agent = (request.headers.get("user-agent") or "")[:512] or None
    label = body.device_label or _derive_device_label(user_agent)
    if (
        resolve_web_push_client_type(
            body.endpoint,
            client_type=body.client_type,
            device_label=label,
            user_agent=user_agent,
        )
        != "mobile_app"
    ):
        raise HTTPException(status_code=422, detail="Expected a native push endpoint")
    now = dt.datetime.now(dt.timezone.utc)
    prior = await session.scalar(
        select(WebPushSubscription).where(
            WebPushSubscription.id == body.replace_subscription_id,
            WebPushSubscription.user_id == user_id,
            WebPushSubscription.client_type == "mobile_app",
            WebPushSubscription.pending_replacement_of.is_(None),
            WebPushSubscription.replaced_by_id.is_(None),
        )
    )
    if prior is None:
        raise HTTPException(status_code=404, detail="Web Push subscription was removed")
    existing = await session.scalar(
        select(WebPushSubscription).where(WebPushSubscription.endpoint == body.endpoint)
    )
    if existing is not None:
        if (
            existing.user_id == user_id
            and (body.subscription_id is None or existing.id == body.subscription_id)
            and existing.pending_replacement_of == prior.id
            and existing.p256dh == body.p256dh
            and existing.auth == body.auth
        ):
            return _serialize_subscription(existing)
        raise HTTPException(
            status_code=409, detail="Push endpoint is already registered"
        )
    await _enforce_web_push_subscription_limit(
        session,
        user_id,
        is_admin=current_user.is_admin,
        pending_only=True,
    )
    pending = WebPushSubscription(
        id=body.subscription_id,
        user_id=user_id,
        endpoint=body.endpoint,
        p256dh=body.p256dh,
        auth=body.auth,
        device_label=label,
        client_type="mobile_app",
        user_agent=user_agent,
        created_at=now,
        updated_at=now,
        expired_at=now,
        pending_replacement_of=prior.id,
    )
    session.add(pending)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise HTTPException(
            status_code=409, detail="Push endpoint is already registered"
        ) from None
    await session.refresh(pending)
    return _serialize_subscription(pending)


@me_router.get("/me/web-push/subscriptions/{subscription_id}")
async def get_web_push_subscription(
    subscription_id: uuid.UUID,
    expected_account_id: uuid.UUID,
    current_user: CurrentUserDep,
    session: SessionDep,
) -> WebPushSubscriptionItem:
    """Verify ownership of a registered or staged subscription without secrets."""
    _require_web_push_account(current_user.id, expected_account_id)
    subscription = await session.scalar(
        select(WebPushSubscription).where(
            WebPushSubscription.id == subscription_id,
            WebPushSubscription.replaced_by_id.is_(None),
            WebPushSubscription.user_id == current_user.id,
        )
    )
    if subscription is None:
        raise HTTPException(status_code=404, detail="Web Push subscription not found")
    return _serialize_subscription(subscription)


@me_router.post(
    "/me/web-push/subscriptions/{subscription_id}/confirm-replacement",
    dependencies=[Depends(require_password_not_expired)],
)
async def confirm_web_push_replacement(
    subscription_id: uuid.UUID,
    expected_account_id: uuid.UUID,
    current_user: CurrentUserDep,
    session: SessionDep,
) -> WebPushSubscriptionItem:
    """Atomically activate a confirmed replacement and retire its predecessor."""
    _require_web_push_account(current_user.id, expected_account_id)
    pending = await session.scalar(
        select(WebPushSubscription).where(
            WebPushSubscription.id == subscription_id,
            WebPushSubscription.replaced_by_id.is_(None),
            WebPushSubscription.user_id == current_user.id,
            WebPushSubscription.client_type == "mobile_app",
        )
    )
    if pending is None:
        raise HTTPException(status_code=404, detail="Web Push subscription was removed")
    prior_id = pending.pending_replacement_of
    if prior_id is None:
        if pending.expired_at is not None:
            raise HTTPException(
                status_code=409, detail="Web Push subscription is inactive"
            )
        return _serialize_subscription(pending)
    activated = await session.scalar(
        update(WebPushSubscription)
        .where(
            WebPushSubscription.id == subscription_id,
            WebPushSubscription.user_id == current_user.id,
            WebPushSubscription.pending_replacement_of == prior_id,
        )
        .values(pending_replacement_of=None, expired_at=None)
        .returning(WebPushSubscription.id)
    )
    if activated is None:
        raise HTTPException(status_code=409, detail="Web Push replacement changed")
    retired = await session.scalar(
        update(WebPushSubscription)
        .where(
            WebPushSubscription.id == prior_id,
            WebPushSubscription.replaced_by_id.is_(None),
            WebPushSubscription.user_id == current_user.id,
        )
        .values(
            replaced_by_id=subscription_id, expired_at=dt.datetime.now(dt.timezone.utc)
        )
        .returning(WebPushSubscription.id)
    )
    if retired is None:
        await session.rollback()
        raise HTTPException(
            status_code=404, detail="Prior Web Push subscription was removed"
        )
    await session.commit()
    await session.refresh(pending)
    return _serialize_subscription(pending)


@me_router.delete(
    "/me/web-push/subscriptions/{subscription_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_password_not_expired)],
)
async def delete_web_push_subscription(
    subscription_id: uuid.UUID,
    current_user: CurrentUserDep,
    session: SessionDep,
    expected_account_id: uuid.UUID | None = None,
) -> Response:
    """Delete one Web Push subscription owned by the authenticated user."""
    _require_web_push_account(current_user.id, expected_account_id)
    target_id: uuid.UUID | None = subscription_id
    while target_id is not None:
        deleted = (
            await session.execute(
                delete(WebPushSubscription)
                .where(
                    WebPushSubscription.id == target_id,
                    WebPushSubscription.user_id == current_user.id,
                )
                .returning(WebPushSubscription.replaced_by_id)
            )
        ).one_or_none()
        if deleted is None:
            if target_id == subscription_id:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Web Push subscription not found",
                )
            break
        target_id = deleted.replaced_by_id
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------------------
# POST /me/delete
# ---------------------------------------------------------------------------


@me_router.post(
    "/me/delete",
    dependencies=[Depends(require_password_not_expired)],
)
async def delete_me(
    body: AccountDeleteRequest,
    request: Request,
    response: Response,
    current_user: CurrentUserDep,
    session: SessionDep,
) -> AccountDeleteResponse:
    """Permanently delete the authenticated user's account and associated data."""
    auth_header = request.headers.get("Authorization", "")
    scheme, _, raw_token = auth_header.partition(" ")
    bearer_token = (
        raw_token.strip() if scheme.lower() == "bearer" and raw_token.strip() else None
    )
    result = await delete_user_account(
        session,
        user_id=current_user.id,
        verify_confirm_email=body.confirm_email,
        verify_password_value=body.current_password,
        bearer_token=bearer_token,
    )
    response.headers["Cache-Control"] = "no-store"
    if backend_config.auth_mode == AuthMode.SESSION:
        clear_session_cookies(response)
    return AccountDeleteResponse(
        status="deleted",
        auth0_identity_deleted=result.auth0_identity_deleted,
    )
