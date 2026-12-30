"""Warn active scanners when their last alert destination is about to expire."""

import datetime as dt
import uuid
from zoneinfo import ZoneInfo

import structlog
from sqlalchemy import ColumnElement, and_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from camply.db import eligibility
from camply.db.config import DatabaseConfig
from camply.db.coverage import subscriber_condition
from camply.db.models import (
    Campground,
    Offering,
    Provider,
    UniqueTarget,
    User,
    UserScan,
    WebPushSubscription,
)
from camply.db.notification_config import (
    NATIVE_PUSH_REGISTRATION_DAYS,
    PUSH_RELAY_ENDPOINT_PREFIX,
    is_native_web_push_endpoint,
    normalize_notification_providers,
)
from camply.notifications.base import NotificationDTO
from camply.notifications.web_push import (
    VapidKeyPair,
    WebPushProvider,
    WebPushTarget,
    get_or_create_vapid_keys,
    prune_and_touch_subscriptions,
)

logger = structlog.get_logger(__name__)

_REGISTRATION_LIFETIME = dt.timedelta(days=NATIVE_PUSH_REGISTRATION_DAYS)
_REMINDER_WINDOW = dt.timedelta(days=7)


def _due(now: dt.datetime) -> ColumnElement[bool]:
    """Select unclaimed, active registrations in the last seven days of relay life."""
    return and_(
        WebPushSubscription.created_at > now - _REGISTRATION_LIFETIME,
        WebPushSubscription.created_at
        <= now - _REGISTRATION_LIFETIME + _REMINDER_WINDOW,
        WebPushSubscription.expired_at.is_(None),
        WebPushSubscription.pending_replacement_of.is_(None),
        WebPushSubscription.expiry_reminder_attempted_at.is_(None),
    )


async def _has_active_scan(
    session: AsyncSession, user_id: uuid.UUID, *, now: dt.datetime
) -> bool:
    """Check unexpired campground coverage and permit or tour windows in local time."""
    active = (
        UserScan.user_id == user_id,
        UserScan.is_active.is_(True),
        UserScan.end_date >= eligibility.earliest_unexpired_date(now=now),
    )
    camping = await session.execute(
        select(UserScan.end_date, Campground.latitude, Campground.longitude)
        .select_from(UserScan)
        .join(UniqueTarget, subscriber_condition())
        .join(
            Campground,
            (Campground.id == UniqueTarget.campground_id)
            & (Campground.provider_id == UniqueTarget.provider_id),
        )
        .where(*active)
    )
    if any(
        not eligibility.scan_has_expired(end_date, latitude=lat, longitude=lon, now=now)
        for end_date, lat, lon in camping
    ):
        return True
    offerings = await session.execute(
        select(UserScan.end_date, Offering.timezone)
        .join(Offering, Offering.id == UserScan.offering_id)
        .join(Provider, Provider.id == Offering.provider_id)
        .where(
            *active,
            Offering.active.is_(True),
            Offering.monitorable.is_(True),
            Provider.enabled.is_(True),
        )
    )
    return any(
        end_date >= eligibility.local_today(tz=ZoneInfo(timezone), now=now)
        for end_date, timezone in offerings
    )


async def _claim_reminder(
    session: AsyncSession,
    subscription_id: uuid.UUID,
    *,
    now: dt.datetime,
    invite_only: bool,
) -> tuple[WebPushTarget, VapidKeyPair] | None:
    """Recheck eligibility and commit a single attempt before contacting the relay."""
    row = await session.scalar(
        select(WebPushSubscription).where(
            WebPushSubscription.id == subscription_id, _due(now)
        )
    )
    if row is None or not is_native_web_push_endpoint(row.endpoint):
        return None
    user = await session.get(User, row.user_id)
    if (
        user is None
        or not user.scanning_enabled
        or (invite_only and not user.is_invited)
    ):
        return None
    enabled = normalize_notification_providers(user.notification_providers)
    if (
        "mobile_app" not in enabled
        or ("ntfy" in enabled and (user.ntfy_topic or "").strip())
        or ("pushover" in enabled and (user.pushover_token or "").strip())
    ):
        return None
    alternatives = await session.execute(
        select(
            WebPushSubscription.endpoint,
            WebPushSubscription.created_at > now - _REGISTRATION_LIFETIME,
        ).where(
            WebPushSubscription.user_id == user.id,
            WebPushSubscription.id != subscription_id,
            WebPushSubscription.expired_at.is_(None),
            WebPushSubscription.pending_replacement_of.is_(None),
        )
    )
    if any(
        live_native if is_native_web_push_endpoint(endpoint) else "web_push" in enabled
        for endpoint, live_native in alternatives
    ) or not await _has_active_scan(session, user.id, now=now):
        return None

    vapid_keys = await get_or_create_vapid_keys(session)
    claimed = await session.scalar(
        update(WebPushSubscription)
        .where(WebPushSubscription.id == subscription_id, _due(now))
        .values(expiry_reminder_attempted_at=now)
        .returning(WebPushSubscription.id)
        .execution_options(synchronize_session=False)
    )
    if claimed is None:
        return None
    target = WebPushTarget(
        id=row.id, endpoint=row.endpoint, p256dh=row.p256dh, auth=row.auth
    )
    await session.commit()
    return target, vapid_keys


async def send_expiry_reminders(
    database: DatabaseConfig, *, invite_only: bool, now: dt.datetime | None = None
) -> None:
    """Warn each still-eligible phone with at most one delivery attempt per registration."""
    async with database.get_session() as session:
        candidates = list(
            await session.scalars(
                select(WebPushSubscription.id).where(
                    WebPushSubscription.endpoint.contains(PUSH_RELAY_ENDPOINT_PREFIX),
                    _due(now or eligibility.utc_now()),
                )
            )
        )
    for subscription_id in candidates:
        checked_at = now or eligibility.utc_now()
        async with database.get_session() as session:
            reminder = await _claim_reminder(
                session, subscription_id, now=checked_at, invite_only=invite_only
            )
        if reminder is None:
            continue

        target, vapid_keys = reminder
        delivery = await WebPushProvider().send_to_subscriptions(
            subscriptions=[target],
            vapid_keys=vapid_keys,
            payload=NotificationDTO(
                title="Camply alerts expire soon",
                message="Open Camply on this phone to keep getting campsite alerts.",
                booking_url="/notifications",
                park_name="",
                campsite_name="",
                start_date=checked_at.date(),
                end_date=checked_at.date(),
            ),
        )
        if not delivery.accepted:
            logger.info(
                "Native push expiry reminder not accepted",
                subscription_id=str(subscription_id),
            )
        if delivery.expired_ids or delivery.sent_ids:
            async with database.get_session() as session:
                await prune_and_touch_subscriptions(session, delivery)
