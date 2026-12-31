"""Range sharing and durable notification state for facility polls."""

import asyncio
import datetime as dt
import uuid
from collections.abc import Awaitable, Callable
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy import select

from camply.db.config import DatabaseConfig
from camply.db.coverage import get_or_create_offering_target
from camply.db.models import (
    NotificationOutbox,
    Offering,
    OpeningSnapshot,
    UniqueTarget,
    User,
    UserScan,
)
from camply.providers.recreation_gov.offerings import RecreationOpening
from camply.providers.recreation_gov.provider import RecreationGovProvider
from camply.worker.engine.offering_scanner import poll_offering_windows
from camply.worker.outbox import deliver_next


@pytest.mark.anyio
@pytest.mark.parametrize("direct", [True, False])
async def test_overlapping_tour_windows_and_reopen(
    local_data: tuple[DatabaseConfig, UniqueTarget, UserScan],
    monkeypatch: pytest.MonkeyPatch,
    direct: bool,
) -> None:
    database, _, old_scan = local_data
    first = dt.datetime.now(dt.UTC).date() + dt.timedelta(days=2)
    second = first + dt.timedelta(days=1)
    async with database.get_session() as session:
        offering = Offering(
            provider_id=1,
            kind="scheduled_tour",
            facility_id="456",
            native_id="89",
            name="Broadway Tour",
            facility_name="Mammoth Cave",
            timezone="America/Chicago",
            booking_url="https://www.recreation.gov/ticket/456/ticket/89",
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
        offering_id="89",
        native_key="departure",
        local_date=second,
        remaining=3,
        unit="tickets",
    )
    persistent = RecreationOpening(
        offering_id="89",
        native_key="still-open",
        local_date=second,
        remaining=3,
        unit="tickets",
    )
    mock = AsyncMock(
        side_effect=[
            {(first, "89"): [], (second, "89"): [opening, persistent]},
            {(first, "89"): [], (second, "89"): [opening, persistent]},
            {(first, "89"): None, (second, "89"): [opening, persistent]},
            {(first, "89"): [], (second, "89"): [persistent]},
            {(first, "89"): [], (second, "89"): [opening, persistent]},
        ]
    )
    monkeypatch.setattr(RecreationGovProvider, "fetch_tour_dates", mock)
    wake = MagicMock()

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
            direct=direct,
            app_url="https://example.test",
            on_alerts_queued=wake,
        )
        if attempt == 0:
            wake.assert_called_once_with()
        if attempt == 2:
            async with database.get_session() as session:
                targets = (
                    await session.scalars(
                        select(UniqueTarget).where(
                            UniqueTarget.kind == "scheduled_tour"
                        )
                    )
                ).all()
                assert {
                    target.start_date: target.attempt_error_category
                    for target in targets
                } == {
                    first: "provider_error",
                    second: None,
                }
    assert mock.await_count == 5
    assert all(call.kwargs["facility_id"] == "456" for call in mock.await_args_list)
    assert all(
        call.args[0] == {first: {"89"}, second: {"89"}} for call in mock.await_args_list
    )
    async with database.get_session() as session:
        rows = (await session.scalars(select(NotificationOutbox))).all()
        pending = [row for row in rows if row.status == "pending"]
        assert len(pending) == 4
        by_opening = [row.payload["metadata"]["opening_ids"] for row in pending]
        assert by_opening.count(["departure"]) == 2
        assert by_opening.count(["still-open"]) == 2
        assert len((await session.scalars(select(OpeningSnapshot))).all()) == 4

    send = AsyncMock(return_value=True)
    for _ in range(4):
        result = await deliver_next(database, offering_only=True, send=send)
        assert result is not None and result["outcome"] == "success"
    assert await deliver_next(database, offering_only=True, send=send) is None
    assert send.await_count == 4
    assert [
        call.args[1].metadata["opening_ids"] for call in send.await_args_list
    ].count(["departure"]) == 2


@pytest.mark.anyio
async def test_superseded_attempt_does_not_replace_snapshot(
    local_data: tuple[DatabaseConfig, UniqueTarget, UserScan],
) -> None:
    from uuid import uuid4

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
        {},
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


@pytest.fixture
def offering_runtime(
    local_data: tuple[DatabaseConfig, UniqueTarget, UserScan],
    monkeypatch: pytest.MonkeyPatch,
    runtime: str,
) -> tuple[Callable[[], Awaitable[None]], Callable[[], Awaitable[None]]]:
    """Run real polling and delivery entry points with test-owned infrastructure."""
    from camply.worker import runtime as local_runtime
    from camply.worker.tasks import notifications, scanner

    database, _, _ = local_data
    monkeypatch.setattr(notifications, "db", database)
    monkeypatch.setattr(scanner, "db", database)
    monkeypatch.setattr(scanner.celery_app, "send_task", lambda *args, **kwargs: None)
    monkeypatch.setattr(
        scanner,
        "ValkeyLock",
        lambda **kwargs: SimpleNamespace(
            acquire=AsyncMock(return_value=True), release=AsyncMock(), close=AsyncMock()
        ),
    )
    monkeypatch.setattr(scanner.worker_config, "target_cooldown", 0)

    async def poll() -> None:
        if runtime == "distributed":
            await asyncio.to_thread(scanner.check_offering_windows.run)
            return
        runner = local_runtime.LocalRunner(database, heartbeat=0, cooldown=0)
        real_poll = local_runtime.poll_offering_windows

        async def poll_once(*args, **kwargs) -> None:
            await real_poll(*args, **kwargs)
            runner.stopping = True

        with monkeypatch.context() as context:
            context.setattr(local_runtime, "poll_offering_windows", poll_once)
            await runner._offerings()

    async def drain() -> None:
        if runtime == "distributed":
            await asyncio.to_thread(notifications.deliver_offering_outbox.run)
            return
        runner = local_runtime.LocalRunner(database, heartbeat=0, cooldown=0)

        async def stop_when_idle(*args, **kwargs):
            result = await deliver_next(*args, **kwargs)
            if result is None:
                raise asyncio.CancelledError
            return result

        with monkeypatch.context() as context:
            context.setattr(local_runtime, "deliver_next", stop_when_idle)
            with pytest.raises(asyncio.CancelledError):
                await runner._notifications()

    return poll, drain


@pytest.mark.anyio
@pytest.mark.parametrize("recovery", ["matching", "sold_out", "paused"])
@pytest.mark.parametrize("runtime", ["standalone", "distributed"])
async def test_scheduled_alert_survives_failed_check(
    local_data: tuple[DatabaseConfig, UniqueTarget, UserScan],
    monkeypatch: pytest.MonkeyPatch,
    recovery: str,
    offering_runtime: tuple[
        Callable[[], Awaitable[None]], Callable[[], Awaitable[None]]
    ],
) -> None:
    """Recover the same committed intent without spending attempts on provider failures."""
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
                {(day, "92"): [opening]},
                {(day, "92"): None},
                {(day, "92"): [] if recovery == "sold_out" else [opening]},
            ]
        ),
    )
    sender = AsyncMock(return_value=("success", "accepted"))
    monkeypatch.setattr("camply.worker.outbox._deliver_outbox_payload", sender)

    poll, drain = offering_runtime
    await poll()
    await poll()
    await drain()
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
    await drain()
    await drain()
    async with database.get_session() as session:
        row = (await session.scalars(select(NotificationOutbox))).one()
        assert row.id == delivery_id
        assert row.status == ("sent" if recovery == "matching" else "skipped")
    assert sender.await_count == (1 if recovery == "matching" else 0)


@pytest.mark.anyio
async def test_permit_zone_added_during_fetch_waits_for_its_own_check(
    local_data: tuple[DatabaseConfig, UniqueTarget, UserScan],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A shared window cannot confirm availability for an unrequested division."""
    from camply.server.routers.offering_scans import offering_response
    from camply.server.routers.scans import _load

    database, _, old_scan = local_data
    day = dt.datetime.now(dt.UTC).date() + dt.timedelta(days=2)

    async def add_scan(native_id: str) -> UserScan:
        async with database.get_session() as session:
            offering = Offering(
                provider_id=1,
                kind="wilderness_permit",
                facility_id="233261",
                native_id=native_id,
                name=f"Zone {native_id}",
                facility_name="Desolation Wilderness",
                timezone="America/Los_Angeles",
                booking_url="https://www.recreation.gov/permits/233261",
            )
            session.add(offering)
            await session.flush()
            target = await get_or_create_offering_target(session, offering, day, day)
            scan = UserScan(
                user_id=old_scan.user_id,
                target_id=target.id,
                provider_id=1,
                destination_type=offering.kind,
                offering_id=offering.id,
                party_size=2,
                destination_name=offering.name,
                start_date=day,
                end_date=day,
                definition_hash=f"zone-{native_id}",
            )
            session.add(scan)
            await session.commit()
            return scan

    first = await add_scan("first")
    scans = [first]

    poll_number = 0

    async def fetch(dates, now, *, facility_id):
        assert facility_id == "233261"
        nonlocal poll_number
        poll_number += 1
        if len(scans) == 1:
            assert dates == {day: {"first"}}
            scans.append(await add_scan("late"))
        return {
            (date, native_id): (
                None
                if poll_number == 3 and native_id == "late"
                else [
                    RecreationOpening(
                        offering_id=native_id,
                        native_key=day.isoformat(),
                        local_date=day,
                        remaining=3,
                        unit="people",
                    )
                ]
            )
            for date, ids in dates.items()
            for native_id in ids
        }

    monkeypatch.setattr(
        RecreationGovProvider, "fetch_permit_dates", AsyncMock(side_effect=fetch)
    )
    for expected in ("pending", "success", "failed", "success"):
        await poll_offering_windows(
            database,
            cooldown=0,
            invite_only=False,
            direct=True,
            app_url="https://example.test",
        )
        async with database.get_session() as session:
            for saved, status in zip(scans, ("success", expected), strict=True):
                scan = await _load(session, saved.id, saved.user_id)
                response, openings = await offering_response(session, scan)
                assert response.check_status == status
                assert (response.last_checked_at is None) == (status == "pending")
                assert (scan.observed_definition_revision is None) == (
                    status == "pending"
                )
                assert len(openings) == (0 if status == "pending" else 1)
                if openings:
                    assert openings[0].is_stale is (status == "failed")


@pytest.mark.anyio
async def test_offering_drain_continues_past_deferred_batch(
    local_data: tuple[DatabaseConfig, UniqueTarget, UserScan],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A full batch of stale deliveries cannot hide a later due alert."""
    from camply.worker.outbox import _OfferingAvailabilityPending
    from camply.worker.tasks import notifications

    database, _, scan = local_data
    now = dt.datetime.now(dt.UTC)
    async with database.get_session() as session:
        for offset in range(6):
            session.add(
                NotificationOutbox(
                    detection_id=uuid.uuid4(),
                    scan_id=scan.id,
                    delivery_key=str(offset),
                    payload={},
                    payload_kind="offering",
                    next_attempt_at=now - dt.timedelta(seconds=6 - offset),
                    created_at=now,
                )
            )
        await session.commit()
    resolver = AsyncMock(
        side_effect=[
            *(_OfferingAvailabilityPending() for _ in range(5)),
            (None, "skipped", "scan_ineligible", {}, None),
        ]
    )
    monkeypatch.setattr("camply.worker.outbox._resolve_delivery_candidate", resolver)
    monkeypatch.setattr(notifications, "db", database)
    send_task = MagicMock()
    monkeypatch.setattr(notifications.celery_app, "send_task", send_task)
    await asyncio.to_thread(notifications.deliver_offering_outbox.run)
    assert resolver.await_count == 6
    send_task.assert_called_once()
    assert send_task.call_args.kwargs["name"] == "notifications.send_offering_alerts"
    assert send_task.call_args.kwargs["queue"] == "celery"
    assert "eta" in send_task.call_args.kwargs
    async with database.get_session() as session:
        rows = (await session.scalars(select(NotificationOutbox))).all()
        assert sum(row.status == "skipped" for row in rows) == 1


@pytest.mark.anyio
async def test_unfinished_facility_claim_survives_cooldown(
    local_data: tuple[DatabaseConfig, UniqueTarget, UserScan],
) -> None:
    """An unfinished provider request retains its claim past the normal cooldown."""
    from camply.worker.engine.offering_scanner import _claim_facility

    database, target, _ = local_data
    now = dt.datetime.now(dt.UTC)
    windows = [(target, {target.start_date}, {"92"})]
    assert len(await _claim_facility(database, windows, now, 55)) == 1
    assert not await _claim_facility(
        database, windows, now + dt.timedelta(seconds=56), 55
    )
    assert (
        len(
            await _claim_facility(
                database, windows, now + dt.timedelta(seconds=121), 55
            )
        )
        == 1
    )
