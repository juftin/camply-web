"""Keep shared scanning on Celery transport in the existing distributed runtime."""

import asyncio
import datetime as dt
from typing import Literal
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from pydantic import HttpUrl
from sqlalchemy import select

from camply.db.config import DatabaseConfig
from camply.db.coverage import get_or_create_offering_target
from camply.db.models import (
    NotificationOutbox,
    Offering,
    ScanResult,
    UniqueTarget,
    User,
    UserScan,
    WebPushSubscription,
)
from camply.worker.config import worker_config
from camply.worker.notifications.base import NotificationDTO
from camply.worker.notifications.web_push import WebPushDeliveryResult, WebPushProvider
from camply.worker.tasks import heartbeat, notifications, scanner

from .test_outbox import fake_provider


@pytest.mark.anyio
@pytest.mark.parametrize("notification_mode", ["summary", "direct"])
@pytest.mark.parametrize("notification_provider", ["pushover", "ntfy", "web_push"])
async def test_discovery_and_alerts_use_celery(
    local_data: tuple[DatabaseConfig, UniqueTarget, UserScan],
    monkeypatch: pytest.MonkeyPatch,
    notification_mode: Literal["summary", "direct"],
    notification_provider: Literal["pushover", "ntfy", "web_push"],
) -> None:
    """Persist results and publish existing scan/alert contracts without local intents."""
    database, target, scan = local_data
    async with database.get_session() as session:
        user = await session.get(User, scan.user_id)
        assert user is not None
        user.notification_provider = notification_provider
        await session.commit()
    provider = fake_provider(target)
    monkeypatch.setattr(heartbeat, "db", database)
    monkeypatch.setattr(scanner, "db", database)
    monkeypatch.setattr(scanner, "PROVIDERS", {1: provider})
    monkeypatch.setattr(worker_config, "notification_mode", notification_mode)
    monkeypatch.setattr(worker_config, "app_url", HttpUrl("https://example.test/app"))
    lock = AsyncMock()
    lock.acquire.return_value = True
    task = MagicMock()

    with (
        patch.object(heartbeat.celery_app, "send_task") as publish,
        patch.object(scanner, "ValkeyLock", return_value=lock),
    ):
        discovery = await heartbeat._discover_targets_async()
        assert discovery["discovered"] == discovery["enqueued"] == 1
        publish.assert_called_once_with(
            name="search.check_availability",
            kwargs={"target_id": str(target.id)},
            queue="celery",
        )
        publish.reset_mock()

        result = await scanner._check_target_availability_async(task, str(target.id))
        assert result is not None
        assert result["status"] == "success"
        assert result["notifications_sent"] == 1
        publish.assert_called_once()
        alert = publish.call_args.kwargs
        assert alert["name"] == f"notifications.send_{notification_provider}"
        assert alert["queue"] == "celery"
        assert alert["kwargs"]["user_id"] == str(scan.user_id)
        assert alert["kwargs"]["scan_id"] == str(scan.id)
        payload = NotificationDTO.model_validate(alert["kwargs"]["notification"])
        assert payload.booking_url == (
            f"https://example.test/app/dashboard/scans/{scan.id}#results"
            if notification_mode == "summary"
            else "https://example.test/book"
        )

    provider.return_value.find_availabilities.assert_awaited_once()
    lock.acquire.assert_awaited_once_with(
        key=f"lock:target:{target.id}", timeout=worker_config.lock_timeout
    )
    lock.release.assert_awaited_once_with(key=f"lock:target:{target.id}")
    lock.close.assert_awaited_once()
    task.retry.assert_not_called()
    async with database.get_session() as session:
        assert len((await session.scalars(select(ScanResult))).all()) == 1
        stored_target = await session.get(UniqueTarget, target.id)
        assert stored_target is not None and stored_target.last_checked_at is not None
        assert (await session.scalars(select(NotificationOutbox))).all() == []


def test_area_outbox_event_driven_task_execution() -> None:
    """Area outbox is not on Beat; it drains due work and reschedules only when needed."""
    from camply.worker.celery_app import celery_app
    from camply.worker.tasks.notifications import deliver_area_outbox

    assert "area-outbox" not in celery_app.conf.beat_schedule

    with (
        patch("camply.worker.outbox.recover_deliveries", new_callable=AsyncMock) as rec,
        patch(
            "camply.worker.outbox.deliver_next",
            new_callable=AsyncMock,
            side_effect=[{"outcome": "success"}, None],
        ) as nxt,
        patch(
            "camply.worker.outbox.next_area_due",
            new_callable=AsyncMock,
            return_value=None,
        ),
        patch.object(celery_app, "send_task") as send_task,
    ):
        result = deliver_area_outbox()
    assert result == {"delivered": 1}
    rec.assert_awaited_once()
    assert nxt.await_count == 2
    assert all(call.kwargs.get("area_only") is True for call in nxt.await_args_list)
    send_task.assert_not_called()

    retry_at = dt.datetime.now(dt.timezone.utc) + dt.timedelta(seconds=120)
    with (
        patch("camply.worker.outbox.recover_deliveries", new_callable=AsyncMock),
        patch(
            "camply.worker.outbox.deliver_next",
            new_callable=AsyncMock,
            side_effect=[{"outcome": "retry"}, None],
        ),
        patch(
            "camply.worker.outbox.next_area_due",
            new_callable=AsyncMock,
            return_value=retry_at,
        ),
        patch.object(celery_app, "send_task") as send_task,
    ):
        result = deliver_area_outbox()
    assert result == {"delivered": 1}
    send_task.assert_called_once_with(
        name="notifications.send_area_alerts",
        eta=retry_at,
        queue="celery",
    )


@pytest.mark.anyio
@pytest.mark.parametrize("notification_mode", ["summary", "direct"])
async def test_area_scan_dispatches_outbox_task_on_commit(
    local_data: tuple[DatabaseConfig, UniqueTarget, UserScan],
    monkeypatch: pytest.MonkeyPatch,
    notification_mode: Literal["summary", "direct"],
) -> None:
    """Committing a new area outbox window triggers event-driven Celery delivery."""
    from .test_area_alerts import _seed_area_scan

    database, _, _ = local_data
    _, _, targets = await _seed_area_scan(database)
    async with database.get_session() as session:
        await session.execute(ScanResult.__table__.delete())
        await session.commit()

    target_one, target_two = targets

    def area_provider(target: UniqueTarget) -> MagicMock:
        provider_factory = fake_provider(target)
        provider_factory.return_value.find_availabilities.return_value[
            0
        ].available_dates = [
            target.start_date,
            target.start_date + dt.timedelta(days=1),
        ]
        return provider_factory

    monkeypatch.setattr(scanner, "db", database)
    monkeypatch.setattr(scanner, "PROVIDERS", {1: area_provider(target_one)})
    monkeypatch.setattr(worker_config, "notification_mode", notification_mode)
    lock = AsyncMock()
    lock.acquire.return_value = True
    task = MagicMock()

    with (
        patch.object(scanner.celery_app, "send_task") as publish,
        patch.object(scanner, "ValkeyLock", return_value=lock),
    ):
        result = await scanner._check_target_availability_async(
            task, str(target_one.id)
        )

    assert result is not None
    assert result["status"] == "success"
    assert result["notifications_sent"] == 1
    publish.assert_called_once()
    call = publish.call_args.kwargs
    assert call["name"] == "notifications.send_area_alerts"
    assert call["queue"] == "celery"
    if notification_mode == "summary":
        assert "eta" in call and isinstance(call["eta"], dt.datetime)
    else:
        assert "eta" not in call

    # Second campground opening in the same 5s summary window coalesces without
    # scheduling a duplicate task; direct mode dispatches a new task immediately.
    monkeypatch.setattr(scanner, "PROVIDERS", {1: area_provider(target_two)})
    with (
        patch.object(scanner.celery_app, "send_task") as publish_two,
        patch.object(scanner, "ValkeyLock", return_value=lock),
    ):
        result_two = await scanner._check_target_availability_async(
            task, str(target_two.id)
        )
    assert result_two is not None
    assert result_two["status"] == "success"
    if notification_mode == "summary":
        publish_two.assert_not_called()
    else:
        publish_two.assert_called_once_with(
            name="notifications.send_area_alerts",
            queue="celery",
        )


@pytest.mark.anyio
async def test_heartbeat_recovers_overdue_area_outbox(
    local_data: tuple[DatabaseConfig, UniqueTarget, UserScan],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Heartbeat dispatches deliver_area_outbox only when overdue area rows exist."""
    import uuid

    database, target, scan = local_data
    now = dt.datetime.now(dt.timezone.utc)
    async with database.get_session() as session:
        stored_target = await session.get(UniqueTarget, target.id)
        assert stored_target is not None
        stored_target.last_checked_at = now
        session.add(
            NotificationOutbox(
                detection_id=uuid.uuid4(),
                user_id=scan.user_id,
                scan_id=scan.id,
                target_id=None,
                delivery_key="area-summary",
                channel="pushover",
                payload_kind="area",
                scan_revision=scan.definition_revision,
                payload_version=1,
                payload={"candidates": [], "direct": False},
                created_at=now - dt.timedelta(minutes=2),
                next_attempt_at=now - dt.timedelta(minutes=1),
            )
        )
        await session.commit()

    monkeypatch.setattr(heartbeat, "db", database)
    with patch.object(heartbeat.celery_app, "send_task") as publish:
        await heartbeat._discover_targets_async()

    publish.assert_called_once_with(
        name="notifications.send_area_alerts",
        queue="celery",
    )


def test_offering_outbox_event_driven_task_execution() -> None:
    """Offering outbox is not on Beat; it drains due work and reschedules only when needed."""
    from camply.worker.celery_app import celery_app
    from camply.worker.tasks.notifications import deliver_offering_outbox

    assert "deliver-offering-alerts" not in celery_app.conf.beat_schedule

    with (
        patch("camply.worker.outbox.recover_deliveries", new_callable=AsyncMock) as rec,
        patch(
            "camply.worker.outbox.deliver_next",
            new_callable=AsyncMock,
            side_effect=[{"outcome": "success"}, None],
        ) as nxt,
        patch(
            "camply.worker.outbox.next_offering_due",
            new_callable=AsyncMock,
            return_value=None,
        ),
        patch.object(celery_app, "send_task") as send_task,
    ):
        result = deliver_offering_outbox()
    assert result == {"delivered": 1}
    rec.assert_awaited_once()
    assert rec.await_args is not None
    assert rec.await_args.kwargs.get("offering_only") is True
    assert nxt.await_count == 2
    assert all(call.kwargs.get("offering_only") is True for call in nxt.await_args_list)
    send_task.assert_not_called()

    retry_at = dt.datetime.now(dt.timezone.utc) + dt.timedelta(seconds=120)
    with (
        patch("camply.worker.outbox.recover_deliveries", new_callable=AsyncMock),
        patch(
            "camply.worker.outbox.deliver_next",
            new_callable=AsyncMock,
            side_effect=[{"outcome": "retry"}, None],
        ),
        patch(
            "camply.worker.outbox.next_offering_due",
            new_callable=AsyncMock,
            return_value=retry_at,
        ),
        patch.object(celery_app, "send_task") as send_task,
    ):
        result = deliver_offering_outbox()
    assert result == {"delivered": 1}
    send_task.assert_called_once_with(
        name="notifications.send_offering_alerts",
        eta=retry_at,
        queue="celery",
    )


@pytest.mark.anyio
async def test_check_offering_windows_dispatches_only_when_queued(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Offering scanner enqueues delivery only when new offering outbox rows are committed."""
    lock = AsyncMock()
    lock.acquire.return_value = True
    monkeypatch.setattr(scanner, "ValkeyLock", lambda **kwargs: lock)

    with (
        patch.object(
            scanner, "poll_offering_windows", new_callable=AsyncMock, return_value=False
        ),
        patch.object(scanner.celery_app, "send_task") as publish,
    ):
        await scanner._check_offering_windows()
    publish.assert_not_called()

    with (
        patch.object(
            scanner, "poll_offering_windows", new_callable=AsyncMock, return_value=True
        ),
        patch.object(scanner.celery_app, "send_task") as publish,
    ):
        await scanner._check_offering_windows()
    publish.assert_called_once_with(
        name="notifications.send_offering_alerts",
        queue="celery",
    )


@pytest.mark.anyio
async def test_heartbeat_recovers_overdue_offering_outbox(
    local_data: tuple[DatabaseConfig, UniqueTarget, UserScan],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Heartbeat dispatches deliver_offering_outbox only when overdue offering rows exist."""
    import uuid

    from camply.worker.engine.offering_scanner import OFFERING_PAYLOAD_KIND

    database, target, scan = local_data
    now = dt.datetime.now(dt.timezone.utc)
    async with database.get_session() as session:
        stored_target = await session.get(UniqueTarget, target.id)
        assert stored_target is not None
        stored_target.last_checked_at = now
        session.add(
            NotificationOutbox(
                detection_id=uuid.uuid4(),
                user_id=scan.user_id,
                scan_id=scan.id,
                target_id=target.id,
                delivery_key="summary",
                channel="pushover",
                payload_kind=OFFERING_PAYLOAD_KIND,
                scan_revision=scan.definition_revision,
                payload_version=1,
                payload={"metadata": {"opening_ids": [], "summary": True}},
                created_at=now - dt.timedelta(minutes=2),
                next_attempt_at=now - dt.timedelta(minutes=1),
            )
        )
        await session.commit()

    monkeypatch.setattr(heartbeat, "db", database)
    with patch.object(heartbeat.celery_app, "send_task") as publish:
        await heartbeat._discover_targets_async()

    publish.assert_called_once_with(
        name="notifications.send_offering_alerts",
        queue="celery",
    )


@pytest.mark.anyio
@pytest.mark.parametrize("state", ["due", "paused", "cooldown", "expired", "uninvited"])
async def test_heartbeat_dispatches_only_due_offering_windows(
    local_data: tuple[DatabaseConfig, UniqueTarget, UserScan],
    monkeypatch: pytest.MonkeyPatch,
    state: str,
) -> None:
    """Use real database eligibility to decide whether to publish an offering poll."""
    database, target, scan = local_data
    now = dt.datetime.now(dt.UTC)
    day = now.date() + dt.timedelta(days=-1 if state == "expired" else 2)
    async with database.get_session() as session:
        campground = await session.get(UniqueTarget, target.id)
        assert campground is not None
        campground.last_checked_at = now
        offering = Offering(
            provider_id=1,
            kind="scheduled_tour",
            facility_id="456",
            native_id="89",
            name="Synthetic tour",
            facility_name="Synthetic facility",
            timezone="Pacific/Kiritimati" if state == "expired" else "America/Chicago",
            booking_url="https://example.test/book",
        )
        session.add(offering)
        await session.flush()
        window = await get_or_create_offering_target(session, offering, day, day)
        if state == "cooldown":
            window.attempt_started_at = now
            window.attempt_finished_at = now
        user = await session.get(User, scan.user_id)
        assert user is not None
        user.is_invited = state != "uninvited"
        session.add(
            UserScan(
                user_id=scan.user_id,
                target_id=window.id,
                provider_id=1,
                destination_type="scheduled_tour",
                offering_id=offering.id,
                party_size=2,
                destination_name=offering.name,
                start_date=day,
                end_date=day,
                definition_hash="synthetic-tour",
                is_active=state != "paused",
            )
        )
        await session.commit()

    monkeypatch.setattr(heartbeat, "db", database)
    monkeypatch.setattr(worker_config, "invite_only", True)
    with patch.object(heartbeat.celery_app, "send_task") as publish:
        await heartbeat._discover_targets_async()

    if state == "due":
        publish.assert_called_once_with(
            name="search.check_offering_windows", queue="celery"
        )
    else:
        publish.assert_not_called()


@pytest.mark.anyio
async def test_heartbeat_continues_when_offering_check_fails(
    local_data: tuple[DatabaseConfig, UniqueTarget, UserScan],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An offering eligibility failure does not block campsite target discovery."""
    database, target, _scan = local_data
    monkeypatch.setattr(heartbeat, "db", database)
    with (
        patch.object(
            heartbeat,
            "has_due_offering_windows",
            new=AsyncMock(side_effect=RuntimeError("synthetic offering failure")),
        ),
        patch.object(heartbeat.celery_app, "send_task") as publish,
    ):
        result = await heartbeat._discover_targets_async()

    assert result["status"] == "success"
    publish.assert_any_call(
        name="search.check_availability",
        kwargs={"target_id": str(target.id)},
        queue="celery",
    )


@pytest.mark.anyio
async def test_multi_provider_dispatches_all_enabled_celery_tasks(
    local_data: tuple[DatabaseConfig, UniqueTarget, UserScan],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """One detection delivers to both push scopes and queues the other methods."""
    database, target, scan = local_data
    mobile_endpoint = f"https://relay.example.test/api/push/v1/push/{'a' * 32}"
    browser_endpoint = "https://push.example.test/browser"
    async with database.get_session() as session:
        user = await session.get(User, scan.user_id)
        assert user is not None
        user.notification_providers = ["mobile_app", "web_push", "ntfy", "pushover"]
        session.add_all(
            WebPushSubscription(
                user_id=user.id,
                endpoint=endpoint,
                client_type=client_type,
                p256dh="test-key",
                auth="test-auth",
            )
            for endpoint, client_type in (
                (mobile_endpoint, "mobile_app"),
                (browser_endpoint, "browser"),
            )
        )
        await session.commit()

    provider = fake_provider(target)
    monkeypatch.setattr(scanner, "db", database)
    monkeypatch.setattr(scanner, "PROVIDERS", {1: provider})
    monkeypatch.setattr(worker_config, "notification_mode", "summary")
    lock = AsyncMock()
    lock.acquire.return_value = True
    task = MagicMock()

    with (
        patch.object(heartbeat.celery_app, "send_task") as publish,
        patch.object(scanner, "ValkeyLock", return_value=lock),
    ):
        result = await scanner._check_target_availability_async(task, str(target.id))

    assert result is not None
    assert result["notifications_sent"] == 4
    dispatched_names = [call.kwargs["name"] for call in publish.call_args_list]
    assert dispatched_names == [
        "notifications.send_web_push",
        "notifications.send_web_push",
        "notifications.send_ntfy",
        "notifications.send_pushover",
    ]
    push_jobs = publish.call_args_list[:2]
    assert push_jobs[0].kwargs["kwargs"]["channel"] == "mobile_app"
    assert "channel" not in push_jobs[1].kwargs["kwargs"]

    monkeypatch.setattr(notifications, "db", database)
    with patch.object(
        WebPushProvider, "send_to_subscriptions", new_callable=AsyncMock
    ) as send:
        send.side_effect = lambda **kwargs: WebPushDeliveryResult(
            sent_ids=[subscription.id for subscription in kwargs["subscriptions"]]
        )
        for job in push_jobs:
            delivered = await asyncio.to_thread(
                notifications.send_web_push_notification.run, **job.kwargs["kwargs"]
            )
            assert delivered["status"] == "success"

    assert [
        [subscription.endpoint for subscription in call.kwargs["subscriptions"]]
        for call in send.await_args_list
    ] == [[mobile_endpoint], [browser_endpoint]]
