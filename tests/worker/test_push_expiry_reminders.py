"""Native push expiry warnings and suppression using real SQLite subscriptions."""

import asyncio
import datetime as dt
import uuid
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import select

from camply.db.config import DatabaseConfig
from camply.db.coverage import get_or_create_offering_target
from camply.db.models import Offering, UniqueTarget, User, UserScan, WebPushSubscription
from camply.notifications.web_push import (
    WebPushDeliveryResult,
    resolve_notification_route,
)
from camply.worker.engine.push_expiry_reminders import send_expiry_reminders


def _subscription(
    scan: UserScan, now: dt.datetime, *, age: int, native: bool = True
) -> WebPushSubscription:
    """Create a synthetic target without real notification credentials."""
    path = "/api/push/v1/push/" if native else "/browser/"
    return WebPushSubscription(
        id=uuid.uuid4(),
        user_id=scan.user_id,
        endpoint=f"https://push.example.test{path}{uuid.uuid4().hex}",
        p256dh="synthetic-key",
        auth="synthetic-auth",
        client_type="mobile_app" if native else "browser",
        created_at=now - dt.timedelta(days=age),
    )


@pytest.fixture
def sender(monkeypatch: pytest.MonkeyPatch) -> AsyncMock:
    """Intercept the targeted send and simulate relay acceptance."""
    delivery = AsyncMock()
    delivery.side_effect = lambda **kwargs: WebPushDeliveryResult(
        sent_ids=[kwargs["subscriptions"][0].id]
    )
    monkeypatch.setattr(
        "camply.worker.engine.push_expiry_reminders.WebPushProvider.send_to_subscriptions",
        delivery,
    )
    return delivery


@pytest.mark.anyio
async def test_reminder_targets_only_the_last_phone_once(
    local_data: tuple[DatabaseConfig, UniqueTarget, UserScan], sender: AsyncMock
) -> None:
    """Concurrent passes, expired phones and paused browser destinations do not duplicate delivery."""
    database, _, scan = local_data
    now = dt.datetime.now(dt.timezone.utc)
    phone = _subscription(scan, now, age=173)
    async with database.get_session() as session:
        user = await session.get_one(User, scan.user_id)
        user.notification_providers = ["mobile_app", "pushover"]
        user.pushover_token = None
        session.add_all(
            [
                phone,
                _subscription(scan, now, age=180),
                _subscription(scan, now, age=900, native=False),
            ]
        )
        await session.commit()

    await asyncio.gather(
        *(send_expiry_reminders(database, now=now, invite_only=False) for _ in range(2))
    )
    await send_expiry_reminders(database, now=now, invite_only=False)

    sender.assert_awaited_once()
    call = sender.await_args
    assert call is not None
    assert [target.id for target in call.kwargs["subscriptions"]] == [phone.id]
    assert resolve_notification_route(call.kwargs["payload"]) == "/notifications"
    async with database.get_session() as session:
        sent = await session.scalars(
            select(WebPushSubscription.id).where(
                WebPushSubscription.expiry_reminder_attempted_at.is_not(None)
            )
        )
        assert list(sent) == [phone.id]


@pytest.mark.anyio
async def test_reminder_counts_a_tour_on_its_last_bookable_day(
    local_data: tuple[DatabaseConfig, UniqueTarget, UserScan], sender: AsyncMock
) -> None:
    """A same-day offering watch remains eligible through its local end date."""
    database, _, scan = local_data
    now = dt.datetime.now(dt.timezone.utc)
    phone = _subscription(scan, now, age=177)
    async with database.get_session() as session:
        user = await session.get_one(User, scan.user_id)
        user.notification_providers = ["mobile_app"]
        saved_scan = await session.get_one(UserScan, scan.id)
        saved_scan.is_active = False
        offering = Offering(
            provider_id=1,
            kind="scheduled_tour",
            facility_id="synthetic",
            native_id="tour",
            name="Synthetic tour",
            facility_name="Synthetic park",
            timezone="UTC",
            booking_url="https://provider.example.test/tour",
        )
        session.add(offering)
        await session.flush()
        today = now.date()
        target = await get_or_create_offering_target(session, offering, today, today)
        session.add_all(
            [
                phone,
                UserScan(
                    user_id=user.id,
                    target_id=target.id,
                    provider_id=offering.provider_id,
                    destination_type=offering.kind,
                    offering_id=offering.id,
                    party_size=1,
                    start_date=today,
                    end_date=today,
                    definition_hash="synthetic-tour",
                ),
            ]
        )
        await session.commit()

    await send_expiry_reminders(database, now=now, invite_only=False)

    sender.assert_awaited_once()


@pytest.mark.anyio
@pytest.mark.parametrize(
    "reason",
    [
        "early",
        "timed-out",
        "expired",
        "staged",
        "renewed",
        "other-phone",
        "browser",
        "ntfy",
        "pushover",
        "paused-alerts",
        "paused-scan",
        "past-scan",
        "suspended",
        "uninvited",
    ],
)
async def test_reminder_skips_ineligible_phones(
    local_data: tuple[DatabaseConfig, UniqueTarget, UserScan],
    sender: AsyncMock,
    reason: str,
) -> None:
    """Suppress notices outside the window or when alerts remain covered."""
    database, _, scan = local_data
    now = dt.datetime.now(dt.timezone.utc)
    age = {"early": 172, "timed-out": 180, "renewed": 0}.get(reason, 175)
    phone = _subscription(scan, now, age=age)
    async with database.get_session() as session:
        user = await session.get_one(User, scan.user_id)
        user.notification_providers = (
            [] if reason == "paused-alerts" else ["mobile_app"]
        )
        user.scanning_enabled = reason != "suspended"
        user.is_invited = reason != "uninvited"
        saved_scan = await session.get_one(UserScan, scan.id)
        saved_scan.is_active = reason != "paused-scan"
        if reason == "past-scan":
            saved_scan.end_date = now.date() - dt.timedelta(days=2)
            saved_scan.start_date = now.date() - dt.timedelta(days=3)
        if reason == "expired":
            phone.expired_at = now
        if reason == "staged":
            phone.pending_replacement_of = uuid.uuid4()
        if reason == "other-phone":
            session.add(_subscription(scan, now, age=25))
        if reason == "browser":
            user.notification_providers = ["mobile_app", "web_push"]
            session.add(_subscription(scan, now, age=900, native=False))
        if reason == "ntfy":
            user.notification_providers = ["mobile_app", "ntfy"]
            user.ntfy_topic = "synthetic-topic"
        if reason == "pushover":
            user.notification_providers = ["mobile_app", "pushover"]
        session.add(phone)
        await session.commit()

    await send_expiry_reminders(database, now=now, invite_only=True)

    sender.assert_not_awaited()
    async with database.get_session() as session:
        saved = await session.get_one(WebPushSubscription, phone.id)
        assert saved.expiry_reminder_attempted_at is None


@pytest.mark.anyio
@pytest.mark.parametrize("gone", [True, False])
async def test_reminder_does_not_repeat_after_an_unaccepted_send(
    local_data: tuple[DatabaseConfig, UniqueTarget, UserScan],
    sender: AsyncMock,
    gone: bool,
) -> None:
    """Keep the attempt after an ambiguous failure and record known relay expiry."""
    database, _, scan = local_data
    now = dt.datetime.now(dt.timezone.utc)
    phone = _subscription(scan, now, age=179)
    async with database.get_session() as session:
        user = await session.get_one(User, scan.user_id)
        user.notification_providers = ["mobile_app"]
        session.add(phone)
        await session.commit()
    sender.side_effect = None
    sender.return_value = (
        WebPushDeliveryResult(expired_ids=[phone.id])
        if gone
        else WebPushDeliveryResult(transient_failures=1)
    )

    await send_expiry_reminders(database, now=now, invite_only=False)
    await send_expiry_reminders(database, now=now, invite_only=False)

    sender.assert_awaited_once()
    async with database.get_session() as session:
        saved = await session.get_one(WebPushSubscription, phone.id)
        assert saved.expiry_reminder_attempted_at is not None
        assert (saved.expired_at is not None) is gone
