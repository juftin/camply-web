"""Unit tests for worker notification delivery outcome Prometheus metrics."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from camply.worker.metrics import (
    NOTIFICATIONS_OUTCOMES_TOTAL,
    NOTIFICATIONS_SENT_TOTAL,
)
from camply.worker.notifications.web_push import WebPushTransientError
from camply.worker.tasks import notifications as notification_tasks


def _outcome_value(channel: str, outcome: str) -> float:
    """Read the current counter value for a given channel and outcome label pair."""
    return float(
        NOTIFICATIONS_OUTCOMES_TOTAL.labels(
            channel=channel, outcome=outcome
        )._value.get()
    )


def _sent_total() -> float:
    """Read the current legacy camply_notifications_sent_total counter value."""
    return float(NOTIFICATIONS_SENT_TOTAL._value.get())


@pytest.mark.asyncio
async def test_pushover_records_success_skipped_and_error_outcomes() -> None:
    """Pushover task increments outcome counter and preserves legacy sent counter."""
    sent_before = _sent_total()
    ok_before = _outcome_value("pushover", "success")
    skip_before = _outcome_value("pushover", "skipped")
    err_before = _outcome_value("pushover", "error")

    fake_task = MagicMock()
    fake_task.retry.side_effect = RuntimeError("max retries")

    with patch.object(
        notification_tasks,
        "send_notification",
        new=AsyncMock(return_value={"status": "success"}),
    ):
        await notification_tasks._send_pushover_notification_async(
            fake_task, "u1", {"title": "Open"}, "s1"
        )

    with patch.object(
        notification_tasks,
        "send_notification",
        new=AsyncMock(return_value={"status": "skipped"}),
    ):
        await notification_tasks._send_pushover_notification_async(
            fake_task, "u1", {"title": "Open"}, "s1"
        )

    with patch.object(
        notification_tasks,
        "send_notification",
        new=AsyncMock(side_effect=RuntimeError("boom")),
    ):
        result = await notification_tasks._send_pushover_notification_async(
            fake_task, "u1", {"title": "Open"}, "s1"
        )
        assert result["status"] == "error"

    assert _sent_total() == sent_before + 1
    assert _outcome_value("pushover", "success") == ok_before + 1
    assert _outcome_value("pushover", "skipped") == skip_before + 1
    assert _outcome_value("pushover", "error") == err_before + 1


def test_ntfy_and_web_push_record_outcomes() -> None:
    """ntfy and web_push tasks record success, skipped, and error outcomes."""
    sent_before = _sent_total()
    ntfy_ok = _outcome_value("ntfy", "success")
    ntfy_err = _outcome_value("ntfy", "error")
    wp_skip = _outcome_value("web_push", "skipped")
    wp_err = _outcome_value("web_push", "error")

    with patch.object(
        notification_tasks,
        "send_notification",
        new=AsyncMock(return_value={"status": "success"}),
    ):
        notification_tasks.send_ntfy_notification.run("u1", {"title": "Open"}, "s1")

    with (
        patch.object(
            notification_tasks,
            "send_notification",
            new=AsyncMock(side_effect=RuntimeError("network down")),
        ),
        patch.object(
            notification_tasks.send_ntfy_notification,
            "retry",
            side_effect=RuntimeError("retried"),
        ),
    ):
        with pytest.raises(RuntimeError, match="retried"):
            notification_tasks.send_ntfy_notification.run("u1", {"title": "Open"}, "s1")

    with patch.object(
        notification_tasks,
        "send_notification",
        new=AsyncMock(return_value={"status": "skipped"}),
    ):
        notification_tasks.send_web_push_notification.run("u1", {"title": "Open"}, "s1")

    with (
        patch.object(
            notification_tasks,
            "send_notification",
            new=AsyncMock(side_effect=WebPushTransientError("429")),
        ),
        patch.object(
            notification_tasks.send_web_push_notification,
            "retry",
            side_effect=RuntimeError("wp retried"),
        ),
    ):
        with pytest.raises(RuntimeError, match="wp retried"):
            notification_tasks.send_web_push_notification.run(
                "u1", {"title": "Open"}, "s1"
            )

    assert _sent_total() == sent_before + 1
    assert _outcome_value("ntfy", "success") == ntfy_ok + 1
    assert _outcome_value("ntfy", "error") == ntfy_err + 1
    assert _outcome_value("web_push", "skipped") == wp_skip + 1
    assert _outcome_value("web_push", "error") == wp_err + 1


def test_area_outbox_records_outcomes() -> None:
    """Area outbox consumer records success, skipped, and error outcomes."""
    sent_before = _sent_total()
    ok_before = _outcome_value("area_outbox", "success")
    skip_before = _outcome_value("area_outbox", "skipped")
    err_before = _outcome_value("area_outbox", "error")

    results: list[dict[str, Any] | None] = [
        {"outcome": "success"},
        {"outcome": "skipped"},
        {"outcome": "error"},
        None,
    ]

    with (
        patch(
            "camply.worker.outbox.recover_deliveries",
            new=AsyncMock(return_value=None),
        ),
        patch(
            "camply.worker.outbox.deliver_next",
            new=AsyncMock(side_effect=results),
        ),
        patch(
            "camply.worker.outbox.next_area_due",
            new=AsyncMock(return_value=None),
        ),
    ):
        res = notification_tasks.deliver_area_outbox.run()
        assert res == {"delivered": 3}

    assert _sent_total() == sent_before + 1
    assert _outcome_value("area_outbox", "success") == ok_before + 1
    assert _outcome_value("area_outbox", "skipped") == skip_before + 1
    assert _outcome_value("area_outbox", "error") == err_before + 1
