"""Range sharing and durable notification state for facility polls."""

import datetime as dt
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import select

from camply.db.coverage import get_or_create_offering_target
from camply.db.models import (
    NotificationOutbox,
    Offering,
    OpeningSnapshot,
    User,
    UserScan,
)
from camply.providers.recreation_gov.offerings import RecreationOpening
from camply.providers.recreation_gov.provider import RecreationGovProvider
from camply.worker.engine.offering_scanner import poll_offering_windows
from camply.worker.outbox import deliver_next


@pytest.mark.anyio
async def test_overlapping_tour_windows_and_reopen(local_data, monkeypatch):
    database, _, old_scan = local_data
    first = dt.datetime.now(dt.UTC).date() + dt.timedelta(days=2)
    second = first + dt.timedelta(days=1)
    async with database.get_session() as session:
        offering = Offering(
            provider_id=1,
            kind="scheduled_tour",
            facility_id="234640",
            native_id="92",
            name="Broadway Tour",
            facility_name="Mammoth Cave",
            timezone="America/Chicago",
            booking_url="https://www.recreation.gov/ticket/234640/ticket/92",
        )
        session.add(offering)
        await session.flush()
        for start, end, party in ((first, second, 2), (second, second, 4)):
            target = await get_or_create_offering_target(session, offering, start, end)
            session.add(
                UserScan(
                    user_id=old_scan.user_id,
                    target_id=target.id,
                    provider_id=1,
                    destination_type="scheduled_tour",
                    offering_id=offering.id,
                    party_size=party,
                    destination_name=offering.name,
                    start_date=start,
                    end_date=end,
                    definition_hash=f"tour-{party}",
                )
            )
        offering_id = offering.id
        await session.commit()

    opening = RecreationOpening(
        offering_id="92",
        native_key="departure",
        local_date=second,
        remaining=3,
        unit="tickets",
    )
    mock = AsyncMock(
        side_effect=[
            {first: [], second: [opening]},
            {first: [], second: [opening]},
            {first: None, second: None},
            {first: [], second: []},
            {first: [], second: [opening]},
        ]
    )
    monkeypatch.setattr(RecreationGovProvider, "fetch_tour_dates", mock)

    for attempt in range(5):
        if attempt == 1:
            async with database.get_session() as session:
                late_user = User(email="late@example.test", pushover_token="synthetic")
                session.add(late_user)
                await session.flush()
                selected = await session.get(Offering, offering_id)
                assert selected is not None
                target = await get_or_create_offering_target(
                    session, selected, first, second
                )
                session.add(
                    UserScan(
                        user_id=late_user.id,
                        target_id=target.id,
                        provider_id=1,
                        destination_type="scheduled_tour",
                        offering_id=selected.id,
                        party_size=3,
                        destination_name=selected.name,
                        start_date=first,
                        end_date=second,
                        definition_hash="late-tour",
                    )
                )
                await session.commit()
        await poll_offering_windows(
            database,
            cooldown=0,
            invite_only=False,
            direct=True,
            app_url="https://example.test",
        )
    assert mock.await_count == 5
    assert all(call.args[0] == {first, second} for call in mock.await_args_list)
    async with database.get_session() as session:
        rows = (await session.scalars(select(NotificationOutbox))).all()
        assert len(rows) == 4
        assert all(
            row.status == "pending" and row.delivery_key == "departure" for row in rows
        )
        matches = (await session.scalars(select(OpeningSnapshot))).all()
        assert len(matches) == 2

    send = AsyncMock(return_value=True)
    for _ in range(4):
        result = await deliver_next(database, offering_only=True, send=send)
        assert result is not None and result["outcome"] == "success"
    assert await deliver_next(database, offering_only=True, send=send) is None
    assert send.await_count == 4


@pytest.mark.anyio
async def test_superseded_attempt_does_not_replace_snapshot(local_data):
    from uuid import uuid4

    from camply.db.models import UniqueTarget
    from camply.worker.engine.offering_scanner import _publish

    database, _, _ = local_data
    now = dt.datetime.now(dt.UTC)
    newest_attempt = uuid4()
    async with database.get_session() as session:
        target = UniqueTarget(
            provider_id=1,
            kind="wilderness_permit",
            facility_id="233261",
            start_date=now.date(),
            end_date=now.date(),
            attempt_id=newest_attempt,
            attempt_started_at=now,
        )
        session.add(target)
        await session.commit()
    await _publish(
        database,
        target,
        uuid4(),
        [],
        invite_only=False,
        direct=True,
        app_url="https://example.test",
    )
    async with database.get_session() as session:
        current = await session.get(UniqueTarget, target.id)
        assert current is not None
        assert current.attempt_id == newest_attempt
        assert current.last_checked_at is None
        assert current.attempt_finished_at is None


@pytest.mark.anyio
@pytest.mark.parametrize("recovery", ["matching", "sold_out", "paused"])
async def test_scheduled_alert_survives_failed_check(local_data, monkeypatch, recovery):
    """Recover the same committed intent without spending attempts on provider failures."""
    import asyncio

    from camply.worker.tasks import notifications

    database, _, old_scan = local_data
    day = dt.datetime.now(dt.UTC).date() + dt.timedelta(days=2)
    async with database.get_session() as session:
        offering = Offering(
            provider_id=1,
            kind="scheduled_tour",
            facility_id="234640",
            native_id="92",
            name="Broadway Tour",
            facility_name="Mammoth Cave",
            timezone="America/Chicago",
            booking_url="https://www.recreation.gov/ticket/234640/ticket/92",
        )
        session.add(offering)
        await session.flush()
        target = await get_or_create_offering_target(session, offering, day, day)
        scan = UserScan(
            user_id=old_scan.user_id,
            target_id=target.id,
            provider_id=1,
            destination_type="scheduled_tour",
            offering_id=offering.id,
            party_size=2,
            destination_name=offering.name,
            start_date=day,
            end_date=day,
            definition_hash="recovery-tour",
        )
        session.add(scan)
        await session.commit()

    opening = RecreationOpening(
        offering_id="92",
        native_key="departure",
        local_date=day,
        remaining=3,
        unit="tickets",
    )
    monkeypatch.setattr(
        RecreationGovProvider,
        "fetch_tour_dates",
        AsyncMock(
            side_effect=[
                {day: [opening]},
                {day: None},
                {day: [] if recovery == "sold_out" else [opening]},
            ]
        ),
    )
    monkeypatch.setattr(notifications, "db", database)
    sender = AsyncMock(return_value=("success", "accepted"))
    monkeypatch.setattr("camply.worker.outbox._deliver_outbox_payload", sender)

    async def poll():
        await poll_offering_windows(
            database,
            cooldown=0,
            invite_only=False,
            direct=True,
            app_url="https://example.test",
        )

    await poll()
    await poll()
    await asyncio.to_thread(notifications.deliver_offering_outbox.run)
    sender.assert_not_awaited()
    async with database.get_session() as session:
        row = (await session.scalars(select(NotificationOutbox))).one()
        assert row.status == "pending"
        assert row.attempt_count == 0
        assert row.finished_at is None
        assert row.next_attempt_at.replace(tzinfo=dt.UTC) > dt.datetime.now(dt.UTC)
        delivery_id = row.id
        row.next_attempt_at = dt.datetime.now(dt.UTC)
        if recovery == "paused":
            current = await session.get(UserScan, scan.id)
            assert current is not None
            current.is_active = False
        await session.commit()

    if recovery != "paused":
        await poll()
    await asyncio.to_thread(notifications.deliver_offering_outbox.run)
    await asyncio.to_thread(notifications.deliver_offering_outbox.run)
    async with database.get_session() as session:
        row = (await session.scalars(select(NotificationOutbox))).one()
        assert row.id == delivery_id
        assert row.status == ("sent" if recovery == "matching" else "skipped")
    assert sender.await_count == (1 if recovery == "matching" else 0)
