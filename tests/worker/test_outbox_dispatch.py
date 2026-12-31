"""Verify distributed outbox reservations against an isolated Valkey when configured."""

import datetime as dt
import os
import uuid
from unittest.mock import Mock

import pytest
import redis

from camply.worker import outbox_dispatch


@pytest.mark.parametrize("publish_fails", [False, True])
def test_outbox_reserves_earliest_pending_delivery(
    monkeypatch: pytest.MonkeyPatch, publish_fails: bool
) -> None:
    """Only the earliest live token can drain; failed publishing releases the reservation."""
    url = os.environ.get("CAMPLY_TEST_OUTBOX_VALKEY_URL")
    if not url:
        pytest.skip("CAMPLY_TEST_OUTBOX_VALKEY_URL requires an isolated Valkey")

    monkeypatch.setattr(outbox_dispatch.worker_config, "valkey_url", url)
    task = "notifications.send_area_alerts"
    key = f"{outbox_dispatch._key(task)}:{uuid.uuid4().hex}"
    monkeypatch.setattr(outbox_dispatch, "_key", lambda _task: key)
    publish = Mock()
    monkeypatch.setattr(outbox_dispatch.celery_app, "send_task", publish)
    with redis.Redis.from_url(url) as client:
        client.delete(key)
        try:
            later = dt.datetime.now(dt.UTC) + dt.timedelta(minutes=2)
            outbox_dispatch.schedule_outbox(task, due=later)
            obsolete = publish.call_args.kwargs["headers"][
                outbox_dispatch.WAKE_TOKEN_HEADER
            ]
            outbox_dispatch.schedule_outbox(task, due=later)
            assert publish.call_count == 1

            if publish_fails:
                publish.side_effect = RuntimeError("synthetic publish failure")
                with pytest.raises(RuntimeError, match="synthetic publish failure"):
                    outbox_dispatch.schedule_outbox(task)
                assert client.get(key) is None
                publish.side_effect = None

            outbox_dispatch.schedule_outbox(task)
            current = publish.call_args.kwargs["headers"][
                outbox_dispatch.WAKE_TOKEN_HEADER
            ]
            outbox_dispatch.schedule_outbox(task)
            assert publish.call_count == (3 if publish_fails else 2)
            assert not outbox_dispatch.accept_outbox_wakeup(task, obsolete)
            assert outbox_dispatch.accept_outbox_wakeup(task, current)
            assert not outbox_dispatch.accept_outbox_wakeup(task, current)
        finally:
            client.delete(key)


def test_outbox_dispatch_falls_back_when_coordination_is_unavailable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Existing notifications still dispatch if the reservation cannot be made."""
    monkeypatch.setattr(
        outbox_dispatch, "_client", Mock(side_effect=redis.ConnectionError("synthetic"))
    )
    publish = Mock()
    monkeypatch.setattr(outbox_dispatch.celery_app, "send_task", publish)
    task = "notifications.send_offering_alerts"
    outbox_dispatch.schedule_outbox(task)
    publish.assert_called_once_with(name=task, queue="celery")
    assert outbox_dispatch.accept_outbox_wakeup(task, None)
    assert outbox_dispatch.accept_outbox_wakeup(task, "a-token")


@pytest.mark.parametrize(
    "task_name", ["deliver_area_outbox", "deliver_offering_outbox"]
)
def test_superseded_celery_message_skips_delivery(
    monkeypatch: pytest.MonkeyPatch, task_name: str
) -> None:
    """Use the transport header to reject a superseded wake-up before querying the DB."""
    from camply.worker.tasks import notifications

    accept = Mock(return_value=False)
    monkeypatch.setattr(notifications, "accept_outbox_wakeup", accept)
    task = getattr(notifications, task_name)
    result = task.apply(headers={outbox_dispatch.WAKE_TOKEN_HEADER: "obsolete"})
    assert result.get() == {"delivered": 0}
    accept.assert_called_once_with(task.name, "obsolete")


def test_outbox_force_replaces_reservation_and_failure_releases(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Heartbeat recovery uses forced reservation; failed publish rolls it back."""
    fake_client = Mock()
    fake_client.__enter__ = Mock(return_value=fake_client)
    fake_client.__exit__ = Mock(return_value=False)
    fake_client.eval.return_value = 1
    monkeypatch.setattr(outbox_dispatch, "_client", lambda: fake_client)
    publish = Mock()
    monkeypatch.setattr(outbox_dispatch.celery_app, "send_task", publish)
    task = "notifications.send_area_alerts"

    outbox_dispatch.schedule_outbox(task, force=True)
    assert fake_client.eval.call_args.args[0] == outbox_dispatch._RESERVE_FORCE
    token = publish.call_args.kwargs["headers"][outbox_dispatch.WAKE_TOKEN_HEADER]
    assert token

    publish.side_effect = RuntimeError("synthetic publish failure")
    with pytest.raises(RuntimeError, match="synthetic publish failure"):
        outbox_dispatch.schedule_outbox(task)
    assert fake_client.eval.call_args.args[0] == outbox_dispatch._TAKE_RESERVATION
