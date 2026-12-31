"""Standalone detection and delivery must survive restarts without false success."""

import asyncio
import datetime as dt
import sqlite3
from typing import Any, Literal
from unittest.mock import AsyncMock, MagicMock

import httpx2
import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError

from camply.db.config import DatabaseConfig
from camply.db.models import (
    NotificationOutbox,
    ScanResult,
    UniqueTarget,
    User,
    UserScan,
)
from camply.providers.dto import CampsiteDTO, CampsiteType
from camply.worker.engine.scanner import check_target
from camply.worker.outbox import (
    MissingCredentials,
    deliver_next,
    delivery_outcome,
    prune_finished,
    recover_deliveries,
)


def fake_provider(target: UniqueTarget) -> Any:
    """Produce a synthetic adapter that exposes only the real engine contract."""
    today = dt.datetime.now(dt.timezone.utc).date()
    provider = AsyncMock()
    provider.find_availabilities.return_value = [
        CampsiteDTO(
            campsite_id="site",
            campsite_name="Synthetic site",
            campsite_type=CampsiteType.TENT,
            capacity=4,
            available_dates=[
                today - dt.timedelta(days=1),
                today,
                today + dt.timedelta(days=1),
            ],
            is_electric=False,
            is_accessible=False,
        )
    ]
    factory = MagicMock(return_value=provider)
    factory.get_campground_url.return_value = "https://example.test/book"
    return factory


@pytest.mark.anyio
async def test_atomic_detection_and_unchanged_result_dedup(
    local_data: tuple[DatabaseConfig, UniqueTarget, UserScan],
) -> None:
    """Retain one intent per detection rather than alerting on unchanged results."""
    database, target, scan = local_data
    registry = {1: fake_provider(target)}
    await check_target(
        str(target.id),
        sessions=database.get_session,
        registry=registry,
        persistent=True,
    )
    await check_target(
        str(target.id),
        sessions=database.get_session,
        registry=registry,
        persistent=True,
    )
    async with database.get_session() as session:
        rows = (await session.scalars(select(NotificationOutbox))).all()
        assert len(rows) == 1
        assert rows[0].scan_id == scan.id


@pytest.mark.anyio
async def test_delivery_clips_expired_nights_and_requires_acceptance(
    local_data: tuple[DatabaseConfig, UniqueTarget, UserScan],
) -> None:
    """Reapply minimum stay after the UTC cutoff, and require explicit acceptance."""
    database, target, _ = local_data
    await check_target(
        str(target.id),
        sessions=database.get_session,
        registry={1: fake_provider(target)},
        persistent=True,
    )
    send = AsyncMock(return_value=True)
    result = await deliver_next(database, send=send)
    assert result is not None
    assert result["outcome"] == "success"
    payload = send.call_args.args[1]
    metadata = payload.metadata["openings"][0]["metadata"]
    today = dt.datetime.now(dt.timezone.utc).date()
    assert metadata["available_dates"] == [
        today.isoformat(),
        (today + dt.timedelta(days=1)).isoformat(),
    ]


@pytest.mark.anyio
@pytest.mark.parametrize("app_token", ["synthetic-personal-app", "enc:v1:unreadable"])
async def test_pending_alert_uses_current_personal_pushover_token(
    local_data: tuple[DatabaseConfig, UniqueTarget, UserScan],
    monkeypatch: pytest.MonkeyPatch,
    app_token: str,
) -> None:
    """Standalone delivery uses the saved selection at send time."""
    from unittest.mock import patch

    from camply.worker import outbox as outbox_mod

    database, target, scan = local_data
    await check_target(
        str(target.id),
        sessions=database.get_session,
        registry={1: fake_provider(target)},
        persistent=True,
    )
    async with database.get_session() as session:
        user = await session.get(User, scan.user_id)
        assert user is not None
        user.pushover_app_token_source = "personal"
        user.pushover_app_token = app_token
        await session.commit()

    monkeypatch.setattr(outbox_mod.PushoverProvider.config, "app_token", "")
    with patch.object(
        outbox_mod.PushoverProvider, "send_accepted", new=AsyncMock(return_value=True)
    ) as send:
        result = await deliver_next(database)
    assert result is not None
    if app_token == "enc:v1:unreadable":
        assert result["outcome"] == "failure"
        assert result["reason"] == "invalid_application_credentials"
        send.assert_not_awaited()
        assert await deliver_next(database) is None
    else:
        assert result["outcome"] == "success"
        assert send.call_args.kwargs["app_token"] == app_token


@pytest.mark.anyio
async def test_edited_filters_skip_pending_alert(
    local_data: tuple[DatabaseConfig, UniqueTarget, UserScan],
) -> None:
    """The current scan, not its detection-time filters, controls delivery."""
    database, target, scan = local_data
    await check_target(
        str(target.id),
        sessions=database.get_session,
        registry={1: fake_provider(target)},
        persistent=True,
    )
    async with database.get_session() as session:
        current = await session.get(UserScan, scan.id)
        assert current is not None
        current.min_stay_length = 3
        await session.commit()
    send = AsyncMock(return_value=True)
    result = await deliver_next(database, send=send)
    assert result is not None and result["outcome"] == "skipped"
    send.assert_not_awaited()


@pytest.mark.anyio
async def test_accepted_delivery_survives_write_contention(
    local_data: tuple[DatabaseConfig, UniqueTarget, UserScan],
) -> None:
    """Retry a busy acknowledgment without repeating an accepted external send."""
    database, target, _ = local_data
    await check_target(
        str(target.id),
        sessions=database.get_session,
        registry={1: fake_provider(target)},
        persistent=True,
    )
    writer = sqlite3.connect(database.HOST)

    async def accepted(*args: object) -> bool:
        """Hold a competing writer past the connection's busy timeout."""
        writer.execute("BEGIN IMMEDIATE")
        release = asyncio.get_running_loop().call_later(1.25, writer.rollback)
        releases.append(release)
        return True

    releases: list[asyncio.TimerHandle] = []
    send = AsyncMock(side_effect=accepted)
    try:
        result = await asyncio.wait_for(deliver_next(database, send=send), timeout=4)
        assert result is not None and result["outcome"] == "success"
        send.assert_awaited_once()
        async with database.get_session() as session:
            row = (await session.scalars(select(NotificationOutbox))).one()
            assert row.status == "sent" and row.attempt_count == 1
    finally:
        for release in releases:
            release.cancel()
        writer.close()


@pytest.mark.anyio
@pytest.mark.parametrize("mode", ["summary", "direct"])
async def test_durable_alert_modes_revalidate_each_site(
    local_data: tuple[DatabaseConfig, UniqueTarget, UserScan],
    mode: Literal["summary", "direct"],
) -> None:
    """Group durable summaries per scan and remove sites excluded before delivery."""
    database, target, scan = local_data
    provider = fake_provider(target)
    first = provider.return_value.find_availabilities.return_value[0]
    provider.return_value.find_availabilities.return_value.append(
        first.model_copy(update={"campsite_id": "electric", "is_electric": True})
    )
    await check_target(
        str(target.id),
        sessions=database.get_session,
        registry={1: provider},
        persistent=True,
        notification_mode=mode,
        app_url="https://synthetic.example/prefix",
    )
    async with database.get_session() as session:
        rows = (await session.scalars(select(NotificationOutbox))).all()
        assert len(rows) == (1 if mode == "summary" else 2)
        if mode == "summary":
            assert rows[0].payload["metadata"]["new_campsite_count"] == 2
            assert (
                rows[0].payload["booking_url"]
                == f"https://synthetic.example/prefix/dashboard/scans/{scan.id}#results"
            )
        current = await session.get(UserScan, scan.id)
        assert current is not None
        current.require_electric = True
        await session.commit()
    send = AsyncMock(return_value=True)
    while await deliver_next(database, send=send) is not None:
        pass
    send.assert_awaited_once()
    payload = send.call_args.args[1]
    if mode == "summary":
        assert payload.metadata["new_campsite_count"] == 1
        assert payload.metadata["openings"][0]["metadata"]["campsite_id"] == "electric"
    else:
        assert payload.metadata["campsite_id"] == "electric"


@pytest.mark.anyio
async def test_failed_intent_insert_rolls_back_detection(
    local_data: tuple[DatabaseConfig, UniqueTarget, UserScan],
) -> None:
    """A failed outbox write cannot commit results that would suppress the next alert."""
    database, target, _ = local_data
    async with database.get_session() as session:
        await session.execute(
            text(
                "CREATE TRIGGER reject_intent BEFORE INSERT ON notification_outbox BEGIN SELECT RAISE(ABORT, 'synthetic failure'); END"
            )
        )
        await session.commit()
    with pytest.raises(IntegrityError):
        await check_target(
            str(target.id),
            sessions=database.get_session,
            registry={1: fake_provider(target)},
            persistent=True,
        )
    async with database.get_session() as session:
        assert (await session.scalars(select(ScanResult))).all() == []
        current = await session.get(UniqueTarget, target.id)
        assert current is not None and current.last_checked_at is None
        assert (await session.scalars(select(NotificationOutbox))).all() == []


@pytest.mark.anyio
@pytest.mark.parametrize(
    "status,expected", [(400, "failure"), (429, "retry"), (500, "retry")]
)
async def test_http_delivery_classification(status: int, expected: str) -> None:
    """Only rate limits and server errors qualify for another send attempt."""
    response = httpx2.Response(
        status, request=httpx2.Request("POST", "https://example.test")
    )
    send = AsyncMock(
        side_effect=httpx2.HTTPStatusError(
            "synthetic", request=response.request, response=response
        )
    )
    outcome, _ = await delivery_outcome(send, "synthetic", MagicMock())
    assert outcome == expected


@pytest.mark.anyio
@pytest.mark.parametrize(
    "error,expected",
    [
        (MissingCredentials(), "skipped"),
        (ValueError(), "failure"),
        (httpx2.ReadTimeout("synthetic"), "retry"),
    ],
)
async def test_delivery_error_classification(error: Exception, expected: str) -> None:
    """Missing configuration and malformed responses cannot be reported as delivered."""
    outcome, _ = await delivery_outcome(
        AsyncMock(side_effect=error), "synthetic", MagicMock()
    )
    assert outcome == expected


@pytest.mark.anyio
async def test_four_send_budget_and_terminal_retention(
    local_data: tuple[DatabaseConfig, UniqueTarget, UserScan],
) -> None:
    """Four transient failures terminate delivery and old terminal rows are pruned."""
    database, target, _ = local_data
    await check_target(
        str(target.id),
        sessions=database.get_session,
        registry={1: fake_provider(target)},
        persistent=True,
    )
    send = AsyncMock(side_effect=httpx2.ConnectError("synthetic"))
    for attempt in range(1, 5):
        result = await deliver_next(database, send=send)
        assert result is not None and result["attempt"] == attempt
        assert result["outcome"] == ("failure" if attempt == 4 else "retry")
        async with database.get_session() as session:
            row = (await session.scalars(select(NotificationOutbox))).one()
            row.next_attempt_at = dt.datetime.now(dt.timezone.utc) - dt.timedelta(
                seconds=1
            )
            await session.commit()
    assert await deliver_next(database, send=send) is None
    await prune_finished(database)
    async with database.get_session() as session:
        row = (await session.scalars(select(NotificationOutbox))).one()
        row.finished_at = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=25)
        await session.commit()
    await prune_finished(database)
    async with database.get_session() as session:
        assert (await session.scalars(select(NotificationOutbox))).all() == []


@pytest.mark.anyio
async def test_retry_and_interrupted_budget(
    local_data: tuple[DatabaseConfig, UniqueTarget, UserScan],
) -> None:
    """Transient errors persist retries and interrupted attempts cannot loop forever."""
    database, target, _ = local_data
    await check_target(
        str(target.id),
        sessions=database.get_session,
        registry={1: fake_provider(target)},
        persistent=True,
    )
    send = AsyncMock(side_effect=httpx2.ConnectError("synthetic"))
    result = await deliver_next(database, send=send)
    assert result is not None and result["outcome"] == "retry"
    async with database.get_session() as session:
        row = (await session.scalars(select(NotificationOutbox))).one()
        assert row.attempt_count == 1
        row.status = "sending"
        row.attempt_count = 4
        await session.commit()
    await recover_deliveries(database)
    async with database.get_session() as session:
        row = (await session.scalars(select(NotificationOutbox))).one()
        assert row.status == "failed"
        assert row.finished_at is not None


@pytest.mark.anyio
async def test_noop_delivery_is_not_success(
    local_data: tuple[DatabaseConfig, UniqueTarget, UserScan],
) -> None:
    """A legacy adapter returning without sending must not acknowledge an alert."""
    database, target, _ = local_data
    await check_target(
        str(target.id),
        sessions=database.get_session,
        registry={1: fake_provider(target)},
        persistent=True,
    )
    result = await deliver_next(database, send=AsyncMock(return_value=None))
    assert result is not None and result["outcome"] == "failure"


@pytest.mark.anyio
@pytest.mark.parametrize(
    "change", ["pause", "suspend", "delete", "uninvite", "missing_token", "relink"]
)
async def test_current_subscription_eligibility(
    local_data: tuple[DatabaseConfig, UniqueTarget, UserScan], change: str
) -> None:
    """Queued delivery must honor changes made after the opening was detected."""
    database, target, scan = local_data
    await check_target(
        str(target.id),
        sessions=database.get_session,
        registry={1: fake_provider(target)},
        persistent=True,
    )
    async with database.get_session() as session:
        current = await session.get(UserScan, scan.id)
        assert current is not None
        user = await session.get(User, current.user_id)
        assert user is not None
        if change == "pause":
            current.is_active = False
        elif change == "suspend":
            user.scanning_enabled = False
        elif change == "delete":
            await session.delete(current)
        elif change == "uninvite":
            user.is_invited = False
        elif change == "missing_token":
            user.pushover_token = None
        else:
            other = UniqueTarget(
                provider_id=target.provider_id,
                campground_id=target.campground_id,
                start_date=target.start_date,
                end_date=target.end_date + dt.timedelta(days=1),
            )
            session.add(other)
            await session.flush()
            current.target_id = other.id
        await session.commit()
    send = AsyncMock(return_value=True)
    result = await deliver_next(database, send=send, invite_only=True)
    assert result is not None and result["outcome"] == "skipped"
    send.assert_not_awaited()


@pytest.mark.anyio
async def test_outbox_marks_corrupt_payload_as_permanent_failure(
    local_data: tuple[DatabaseConfig, UniqueTarget, UserScan],
) -> None:
    """Corrupted stored outbox JSON fails permanently as invalid_payload instead of retrying forever."""
    import uuid

    database, target, scan = local_data
    now = dt.datetime.now(dt.timezone.utc)
    async with database.get_session() as session:
        session.add(
            NotificationOutbox(
                detection_id=uuid.uuid4(),
                user_id=scan.user_id,
                scan_id=scan.id,
                target_id=target.id,
                delivery_key="corrupt-payload-key",
                channel="pushover",
                payload={"broken": True},
                status="pending",
                next_attempt_at=now - dt.timedelta(seconds=1),
                created_at=now,
            )
        )
        await session.commit()

    send = AsyncMock(return_value=True)
    result = await deliver_next(database, send=send)
    assert result is not None
    assert result["outcome"] == "failure"
    assert result["reason"] == "invalid_payload"
    send.assert_not_awaited()


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("effect", "expected"),
    [
        (TimeoutError(), ("retry", "transport_error")),
        (RuntimeError("crypto error"), ("failure", "delivery_error")),
        (
            "transient",
            ("retry", "upstream_transient"),
        ),
        (
            "permanent",
            ("failure", "upstream_rejected"),
        ),
    ],
)
async def test_deliver_outbox_payload_web_push_error_classification(
    local_data: tuple[DatabaseConfig, UniqueTarget, UserScan],
    effect: object,
    expected: tuple[str, str],
) -> None:
    """Web Push outbox delivery maps timeout, exception, transient, and permanent outcomes accurately."""
    from unittest.mock import patch

    from camply.notifications.base import NotificationDTO
    from camply.notifications.web_push import WebPushDeliveryResult
    from camply.worker import outbox as outbox_mod

    database, _target, scan = local_data
    dto = NotificationDTO(
        title="Alert",
        message="Site open",
        booking_url="https://example.test/book",
        park_name="Park",
        campsite_name="Site 1",
        start_date=dt.date(2027, 7, 1),
        end_date=dt.date(2027, 7, 2),
    )

    if effect == "transient":
        mock_send = AsyncMock(return_value=WebPushDeliveryResult(transient_failures=1))
    elif effect == "permanent":
        mock_send = AsyncMock(return_value=WebPushDeliveryResult(permanent_failures=1))
    else:
        mock_send = AsyncMock(side_effect=effect)

    with patch.object(outbox_mod.WebPushProvider, "send_to_subscriptions", mock_send):
        outcome = await outbox_mod._deliver_outbox_payload(
            database,
            channel="web_push",
            config={"targets": [], "vapid_keys": MagicMock()},
            token=str(scan.user_id),
            payload=dto,
            scan_id=scan.id,
            send=AsyncMock(return_value=True),
        )
    assert outcome == expected


@pytest.mark.anyio
async def test_outbox_helpers_missing_row_non_busy_error_credentials_and_area_recovery(
    local_data: tuple[DatabaseConfig, UniqueTarget, UserScan],
) -> None:
    """Verify finish_delivery, send_accepted, next_area_due, recover_deliveries, and generic error handling."""
    import uuid
    from unittest.mock import patch

    from sqlalchemy.exc import OperationalError

    from camply.db.models import NotificationOutbox
    from camply.notifications.base import NotificationDTO
    from camply.worker import outbox as outbox_mod

    database, target, scan = local_data

    # finish_delivery returns False when the outbox row no longer exists
    assert (
        await outbox_mod.finish_delivery(
            database, uuid.uuid4(), outcome="success", reason="accepted"
        )
        is False
    )

    # finish_delivery re-raises non-SQLite-busy OperationalError immediately
    non_busy = OperationalError("SELECT 1", {}, Exception("disk full"))
    with (
        patch.object(type(database), "get_session", side_effect=non_busy),
        pytest.raises(OperationalError),
    ):
        await outbox_mod.finish_delivery(
            database, uuid.uuid4(), outcome="success", reason="accepted"
        )

    # send_accepted checks app_token and delegates when configured
    dto = NotificationDTO(
        title="Alert",
        message="Site open",
        booking_url="https://example.test/book",
        park_name="Park",
        campsite_name="Site 1",
        start_date=dt.date(2027, 7, 1),
        end_date=dt.date(2027, 7, 2),
    )
    fake_provider = MagicMock()
    fake_provider.config.app_token = None
    with (
        patch.object(outbox_mod, "PushoverProvider", return_value=fake_provider),
        pytest.raises(outbox_mod.MissingCredentials),
    ):
        await outbox_mod.send_accepted("user-key", dto)

    fake_provider.config.app_token = "synthetic-app-token"
    fake_provider.send_accepted = AsyncMock(return_value=True)
    with patch.object(outbox_mod, "PushoverProvider", return_value=fake_provider):
        assert await outbox_mod.send_accepted("user-key", dto) is True

    # delivery_outcome classifies unexpected RuntimeError as delivery_error
    async def _boom(_token: str, _payload: NotificationDTO) -> bool:
        raise RuntimeError("unexpected boom")

    assert await outbox_mod.delivery_outcome(_boom, "tok", dto) == (
        "failure",
        "delivery_error",
    )

    # next_area_due & recover_deliveries skip future-scheduled area rows in sending state
    now = dt.datetime.now(dt.timezone.utc)
    future_due = now + dt.timedelta(minutes=5)
    async with database.get_session() as session:
        area_pending = NotificationOutbox(
            id=uuid.uuid4(),
            detection_id=uuid.uuid4(),
            delivery_key=f"area-pending-{uuid.uuid4().hex}",
            user_id=scan.user_id,
            scan_id=scan.id,
            target_id=target.id,
            channel="pushover",
            payload_kind="area",
            status="pending",
            payload={},
            attempt_count=0,
            next_attempt_at=future_due,
            created_at=now,
        )
        area_sending = NotificationOutbox(
            id=uuid.uuid4(),
            detection_id=uuid.uuid4(),
            delivery_key=f"area-sending-{uuid.uuid4().hex}",
            user_id=scan.user_id,
            scan_id=scan.id,
            target_id=target.id,
            channel="pushover",
            payload_kind="area",
            status="sending",
            payload={},
            attempt_count=1,
            next_attempt_at=future_due,
            created_at=now,
        )
        session.add_all([area_pending, area_sending])
        await session.commit()
        sending_id = area_sending.id

    due = await outbox_mod.next_area_due(database)
    assert due is not None
    await outbox_mod.recover_deliveries(database)
    async with database.get_session() as session:
        refreshed = await session.get(NotificationOutbox, sending_id)
        assert refreshed is not None
        assert refreshed.status == "sending"
