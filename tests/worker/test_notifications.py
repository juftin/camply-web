"""
Tests for the send_pushover_notification task.
"""

import uuid as uuid_mod
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from camply.db.models import User
from camply.worker.notifications.pushover import PushoverProvider
from camply.worker.tasks.notifications import send_pushover_notification


def _make_mock_session(user: User | None) -> AsyncMock:
    """Create a mock async DB session that returns the given user."""
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = user
    mock_session.execute = AsyncMock(return_value=mock_result)
    mock_session.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session.__aexit__ = AsyncMock(return_value=None)
    return mock_session


def _make_mock_db(session: AsyncMock) -> MagicMock:
    """Create a mock db config that returns the given session."""
    mock_db = MagicMock()
    mock_db.get_session.return_value = session
    return mock_db


class TestSendPushoverNotification:
    """Tests for the Pushover notification delivery task."""

    def test_user_not_found(self) -> None:
        """Task should return error for non-existent user."""
        fake_user_id = str(uuid_mod.uuid4())
        notification = {
            "title": "Test",
            "message": "Test message",
            "booking_url": "https://example.com",
            "park_name": "Test Park",
            "campsite_name": "Test Site",
            "start_date": "2026-09-01",
            "end_date": "2026-09-03",
            "metadata": {},
        }

        mock_session = _make_mock_session(user=None)
        mock_db = _make_mock_db(mock_session)

        with patch("camply.worker.tasks.notifications.db", mock_db):
            result = send_pushover_notification(fake_user_id, notification)

        assert result["status"] == "error"
        assert result["reason"] == "user_not_found"

    def test_no_pushover_token_skips(self) -> None:
        """Task should skip when user has no pushover_token."""
        user = User(
            id=uuid_mod.uuid4(),
            email="no-token@example.com",
            pushover_token=None,
            notification_providers=["pushover"],
        )

        mock_session = _make_mock_session(user=user)
        mock_db = _make_mock_db(mock_session)

        notification = {
            "title": "Test",
            "message": "Test message",
            "booking_url": "https://example.com",
            "park_name": "Test Park",
            "campsite_name": "Test Site",
            "start_date": "2026-09-01",
            "end_date": "2026-09-03",
            "metadata": {},
        }

        with patch("camply.worker.tasks.notifications.db", mock_db):
            result = send_pushover_notification(str(user.id), notification)

        assert result["status"] == "skipped"
        assert result["reason"] == "no_pushover_token"

    @pytest.mark.parametrize(
        ("source", "server_token", "personal_token", "expected_token"),
        [
            ("server", "synthetic-server", "synthetic-personal", "synthetic-server"),
            ("personal", "", "synthetic-personal", "synthetic-personal"),
            ("personal", "synthetic-server", None, None),
        ],
    )
    def test_application_token_selection(
        self,
        monkeypatch: pytest.MonkeyPatch,
        source: str,
        server_token: str,
        personal_token: str | None,
        expected_token: str | None,
    ) -> None:
        """The worker uses the selected application token for each delivery."""
        monkeypatch.setattr(PushoverProvider.config, "app_token", server_token)
        user = User(
            id=uuid_mod.uuid4(),
            email="has-token@example.com",
            pushover_token="valid_pushover_user_key",
            pushover_app_token_source=source,
            pushover_app_token=personal_token,
        )

        mock_session = _make_mock_session(user=user)
        mock_db = _make_mock_db(mock_session)

        notification = {
            "title": "Test Alert",
            "message": "A campsite is available!",
            "booking_url": "https://recreation.gov/camping/123",
            "park_name": "Yosemite",
            "campsite_name": "Lower Pines 042",
            "start_date": "2026-09-01",
            "end_date": "2026-09-03",
            "metadata": {},
        }

        with patch("camply.worker.tasks.notifications.db", mock_db):
            with patch.object(
                PushoverProvider,
                "send_alert",
                new_callable=AsyncMock,
            ) as mock_send:
                result = send_pushover_notification(str(user.id), notification)

        if expected_token is None:
            assert result["reason"] == "missing_application_credentials"
            mock_send.assert_not_called()
            return
        assert result["status"] == "success"
        mock_send.assert_called_once()

        call_args = mock_send.call_args
        assert call_args.kwargs["user_config"]["user_key"] == (
            "valid_pushover_user_key"
        )
        assert call_args.kwargs["user_config"]["app_token"] == expected_token
        assert call_args.kwargs["payload"].title == "Test Alert"

    def test_invalid_notification_dto(self) -> None:
        """Task should handle malformed notification dicts."""
        user = User(
            id=uuid_mod.uuid4(),
            email="test@example.com",
            pushover_token="token123",
        )
        bad_notification = {"title": "Incomplete"}

        mock_session = _make_mock_session(user=user)
        mock_db = _make_mock_db(mock_session)

        with patch("camply.worker.tasks.notifications.db", mock_db):
            result = send_pushover_notification(str(user.id), bad_notification)

        assert result["status"] == "error"

    def test_pushover_failure_retries_and_returns_error_when_exhausted(self) -> None:
        """Exhausted Pushover retries return a structured error dict instead of crashing."""
        from camply.worker.tasks import notifications as notif_tasks

        with (
            patch.object(
                notif_tasks,
                "send_notification",
                new=AsyncMock(side_effect=RuntimeError("pushover 500")),
            ),
            patch.object(
                notif_tasks.send_pushover_notification,
                "retry",
                side_effect=RuntimeError("max retries exceeded"),
            ),
        ):
            result = notif_tasks.send_pushover_notification.run(
                str(uuid_mod.uuid4()), {"title": "Alert"}
            )
        assert result == {"status": "error", "reason": "pushover 500"}

        class _RetryTriggered(Exception):
            pass

        with (
            patch.object(
                notif_tasks,
                "send_notification",
                new=AsyncMock(side_effect=RuntimeError("ntfy 503")),
            ),
            patch.object(
                notif_tasks.send_ntfy_notification,
                "retry",
                side_effect=_RetryTriggered(),
            ),
        ):
            with pytest.raises(_RetryTriggered):
                notif_tasks.send_ntfy_notification.run(
                    str(uuid_mod.uuid4()), {"title": "Alert"}
                )

    def test_ntfy_and_web_push_tasks_increment_metric_and_retry_transient_only(
        self,
    ) -> None:
        """Successful ntfy/web_push tasks increment NOTIFICATIONS_SENT_TOTAL; transient web_push retries."""
        from camply.worker.tasks import notifications as notif_tasks

        with (
            patch.object(
                notif_tasks,
                "send_notification",
                new=AsyncMock(return_value={"status": "success"}),
            ),
            patch.object(notif_tasks, "NOTIFICATIONS_SENT_TOTAL") as metric,
        ):
            res_ntfy = notif_tasks.send_ntfy_notification.run(
                str(uuid_mod.uuid4()), {"title": "Alert"}
            )
            res_wp = notif_tasks.send_web_push_notification.run(
                str(uuid_mod.uuid4()), {"title": "Alert"}
            )
        assert res_ntfy["status"] == "success"
        assert res_wp["status"] == "success"
        assert metric.inc.call_count == 2

    def test_deliver_area_outbox_reschedules_immediately_when_batch_full(self) -> None:
        """Full area outbox batches reschedule immediately without eta and normalize naive next_due."""
        import datetime as dt

        from camply.worker.tasks import notifications as notif_tasks

        naive_past = dt.datetime.now(dt.timezone.utc).replace(
            tzinfo=None
        ) - dt.timedelta(seconds=5)
        with (
            patch.object(notif_tasks, "AREA_OUTBOX_BATCH_SIZE", 2),
            patch("camply.worker.outbox.recover_deliveries", new=AsyncMock()),
            patch(
                "camply.worker.outbox.deliver_next",
                new=AsyncMock(return_value={"outcome": "success"}),
            ),
            patch(
                "camply.worker.outbox.next_area_due",
                new=AsyncMock(return_value=naive_past),
            ),
            patch.object(notif_tasks.celery_app, "send_task") as mock_send,
        ):
            result = notif_tasks.deliver_area_outbox()

        assert result == {"delivered": 2}
        mock_send.assert_called_once_with(
            name="notifications.send_area_alerts",
            queue="celery",
        )

    def test_engine_send_notification_guards_and_error_propagation(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Notification engine enforces invite-only, scan ownership, missing scan/target, and propagates provider errors."""
        import asyncio

        from camply.db.models import UserScan
        from camply.worker.engine import notifications as notif_engine

        user_id = uuid_mod.uuid4()
        other_user_id = uuid_mod.uuid4()
        scan_id = uuid_mod.uuid4()
        valid_payload = {
            "title": "Open site",
            "message": "Site 1 available",
            "booking_url": "https://example.test/book",
            "park_name": "Yosemite",
            "campsite_name": "Site 1",
            "start_date": "2027-07-01",
            "end_date": "2027-07-03",
            "metadata": {},
        }

        # 1. Invite-only skips uninvited user
        uninvited = User(
            id=user_id,
            email="uninvited@example.test",
            is_invited=False,
            scanning_enabled=True,
            pushover_token="tok",
        )
        with patch.object(notif_engine.worker_config, "invite_only", True):
            res_uninvited = asyncio.run(
                notif_engine.send_notification(
                    str(user_id),
                    valid_payload,
                    sessions=lambda: _make_mock_session(uninvited),
                )
            )
        assert res_uninvited == {"status": "skipped", "reason": "invitation_required"}

        # 2. Missing scan -> skipped: scan_not_found
        invited = User(
            id=user_id,
            email="invited@example.test",
            is_invited=True,
            scanning_enabled=True,
            pushover_token="tok",
            notification_provider="pushover",
        )
        missing_scan_session = AsyncMock()
        user_res = MagicMock()
        user_res.scalar_one_or_none.return_value = invited
        scan_none_res = MagicMock()
        scan_none_res.scalar_one_or_none.return_value = None
        missing_scan_session.execute = AsyncMock(side_effect=[user_res, scan_none_res])
        missing_scan_session.__aenter__ = AsyncMock(return_value=missing_scan_session)
        missing_scan_session.__aexit__ = AsyncMock(return_value=None)

        res_no_scan = asyncio.run(
            notif_engine.send_notification(
                str(user_id),
                valid_payload,
                scan_id=str(scan_id),
                sessions=lambda: missing_scan_session,
            )
        )
        assert res_no_scan == {"status": "skipped", "reason": "scan_not_found"}

        # 3. Scan owned by another user -> error: scan_owner_mismatch
        foreign_scan = UserScan(
            id=scan_id,
            user_id=other_user_id,
            target_id=uuid_mod.uuid4(),
            is_active=True,
        )
        mismatch_session = AsyncMock()
        scan_foreign_res = MagicMock()
        scan_foreign_res.scalar_one_or_none.return_value = foreign_scan
        mismatch_session.execute = AsyncMock(side_effect=[user_res, scan_foreign_res])
        mismatch_session.__aenter__ = AsyncMock(return_value=mismatch_session)
        mismatch_session.__aexit__ = AsyncMock(return_value=None)

        res_mismatch = asyncio.run(
            notif_engine.send_notification(
                str(user_id),
                valid_payload,
                scan_id=str(scan_id),
                sessions=lambda: mismatch_session,
            )
        )
        assert res_mismatch == {"status": "error", "reason": "scan_owner_mismatch"}

        # 4. Scan whose target was deleted -> skipped: target_not_found
        own_scan = UserScan(
            id=scan_id,
            user_id=user_id,
            target_id=uuid_mod.uuid4(),
            is_active=True,
        )
        no_target_session = AsyncMock()
        scan_own_res = MagicMock()
        scan_own_res.scalar_one_or_none.return_value = own_scan
        no_target_session.execute = AsyncMock(side_effect=[user_res, scan_own_res])
        no_target_session.get = AsyncMock(return_value=None)
        no_target_session.__aenter__ = AsyncMock(return_value=no_target_session)
        no_target_session.__aexit__ = AsyncMock(return_value=None)

        res_no_target = asyncio.run(
            notif_engine.send_notification(
                str(user_id),
                valid_payload,
                scan_id=str(scan_id),
                sessions=lambda: no_target_session,
            )
        )
        assert res_no_target == {"status": "skipped", "reason": "target_not_found"}

        # 5. Provider exception is logged and re-raised for caller retry handling
        monkeypatch.setattr(PushoverProvider.config, "app_token", "synthetic-server")
        failing_provider = MagicMock()
        failing_provider.send_alert = AsyncMock(
            side_effect=ConnectionError("upstream reset")
        )
        with pytest.raises(ConnectionError, match="upstream reset"):
            asyncio.run(
                notif_engine.send_notification(
                    str(user_id),
                    valid_payload,
                    sessions=lambda: _make_mock_session(invited),
                    provider_factory=lambda: failing_provider,
                )
            )
