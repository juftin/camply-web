"""
Notification delivery Celery tasks.
"""

import asyncio
import datetime
from typing import Any, Literal, Optional

import structlog

from camply.db.config import db
from camply.worker.celery_app import celery_app
from camply.worker.config import worker_config
from camply.worker.engine.notifications import send_notification
from camply.worker.engine.push_expiry_reminders import send_expiry_reminders
from camply.worker.metrics import (
    NOTIFICATIONS_OUTCOMES_TOTAL,
    NOTIFICATIONS_SENT_TOTAL,
)
from camply.worker.notifications.pushover import PushoverProvider
from camply.worker.notifications.web_push import WebPushTransientError
from camply.worker.outbox_dispatch import (
    WAKE_TOKEN_HEADER,
    accept_outbox_wakeup,
    schedule_outbox,
)

logger = structlog.getLogger(__name__)

AREA_OUTBOX_BATCH_SIZE = 100
("""Maximum area outbox intents consumed per Celery task invocation.""")

OFFERING_OUTBOX_BATCH_SIZE = 100
("""Maximum offering outbox intents consumed per Celery task invocation.""")


@celery_app.task(name="notifications.prune_native_push", ignore_result=True)
def prune_native_push() -> None:
    """Apply shared delivery, device, and identity retention."""
    from camply.worker.outbox import prune_finished

    asyncio.run(prune_finished(db))


@celery_app.task(
    name="notifications.send_native_push_expiry_reminders", ignore_result=True
)
def send_native_push_expiry_reminders() -> None:
    """Check for native registrations in the reminder window."""
    asyncio.run(send_expiry_reminders(db, invite_only=worker_config.invite_only))


@celery_app.task(
    name="notifications.send_pushover",
    bind=True,
    max_retries=3,
    default_retry_delay=120,
    ignore_result=True,
)
def send_pushover_notification(
    self: Any,
    user_id: str,
    notification: dict,
    scan_id: Optional[str] = None,
) -> dict:
    """
    Send a Pushover notification to a specific user.

    Args:
        user_id: UUID string of the User.
        notification: Serialized NotificationDTO dict.
        scan_id: Optional UUID string of originating UserScan.
    """
    return asyncio.run(
        _send_pushover_notification_async(self, user_id, notification, scan_id)
    )


def _record_notification_outcome(channel: str, status: str) -> None:
    """Record normalized notification delivery outcomes alongside legacy sent totals."""
    normalized = (
        "success"
        if status == "success"
        else "skipped"
        if status == "skipped"
        else "error"
    )
    NOTIFICATIONS_OUTCOMES_TOTAL.labels(channel=channel, outcome=normalized).inc()
    if normalized == "success":
        NOTIFICATIONS_SENT_TOTAL.inc()


async def _send_pushover_notification_async(
    self: Any, user_id: str, notification: dict, scan_id: Optional[str] = None
) -> dict:
    """Apply Celery retry and metric policy around the shared delivery operation."""
    try:
        result = await send_notification(
            user_id,
            notification,
            scan_id,
            sessions=db.get_session,
            provider_factory=PushoverProvider,
        )
        _record_notification_outcome("pushover", str(result.get("status", "error")))
        return result
    except Exception as exc:
        _record_notification_outcome("pushover", "error")
        try:
            raise self.retry(exc=exc)
        except Exception:
            return {"status": "error", "reason": str(exc)}


@celery_app.task(
    name="notifications.send_ntfy",
    bind=True,
    max_retries=3,
    default_retry_delay=120,
    ignore_result=True,
)
def send_ntfy_notification(
    self: Any,
    user_id: str,
    notification: dict,
    scan_id: Optional[str] = None,
) -> dict:
    """Deliver ntfy independently of the legacy Pushover task."""
    try:
        result = asyncio.run(
            send_notification(
                user_id,
                notification,
                scan_id,
                sessions=db.get_session,
                channel="ntfy",
            )
        )
        _record_notification_outcome("ntfy", str(result.get("status", "error")))
        return result
    except Exception:
        _record_notification_outcome("ntfy", "error")
        raise self.retry(exc=RuntimeError("ntfy delivery failed")) from None


@celery_app.task(
    name="notifications.send_web_push",
    bind=True,
    max_retries=3,
    default_retry_delay=120,
    ignore_result=True,
)
def send_web_push_notification(
    self: Any,
    user_id: str,
    notification: dict,
    scan_id: Optional[str] = None,
    *,
    channel: Literal["mobile_app", "web_push"] = "web_push",
) -> dict:
    """Deliver push to the selected channel and retry transient failures."""
    try:
        result = asyncio.run(
            send_notification(
                user_id,
                notification,
                scan_id,
                sessions=db.get_session,
                channel=channel,
            )
        )
        _record_notification_outcome(channel, str(result.get("status", "error")))
        return result
    except WebPushTransientError:
        _record_notification_outcome(channel, "error")
        raise self.retry(
            exc=RuntimeError(f"{channel} transient delivery failed")
        ) from None
    except Exception:
        _record_notification_outcome(channel, "error")
        raise


@celery_app.task(name="notifications.send_area_alerts", bind=True, ignore_result=True)
def deliver_area_outbox(self: Any) -> dict:
    """Consume bounded area work on demand and reschedule only if work remains."""
    wake_token = (self.request.headers or {}).get(WAKE_TOKEN_HEADER)
    if not accept_outbox_wakeup("notifications.send_area_alerts", wake_token):
        return {"delivered": 0}
    from camply.worker.outbox import deliver_next, next_area_due, recover_deliveries

    async def consume() -> tuple[int, datetime.datetime | None]:
        """Recover expired claims, process a bounded page, and check remaining work."""
        await recover_deliveries(db)
        count = 0
        for _ in range(AREA_OUTBOX_BATCH_SIZE):
            result = await deliver_next(
                db, invite_only=worker_config.invite_only, area_only=True
            )
            if result is None:
                break
            _record_notification_outcome(
                "area_outbox", str(result.get("outcome", "error"))
            )
            count += 1
        return count, await next_area_due(db)

    delivered, next_due = asyncio.run(consume())
    if next_due is not None:
        now = datetime.datetime.now(tz=datetime.timezone.utc)
        if next_due.tzinfo is None:
            next_due = next_due.replace(tzinfo=datetime.timezone.utc)
        if next_due <= now and delivered >= AREA_OUTBOX_BATCH_SIZE:
            schedule_outbox("notifications.send_area_alerts")
        else:
            schedule_outbox(
                "notifications.send_area_alerts",
                due=max(next_due, now + datetime.timedelta(seconds=1)),
            )
    return {"delivered": delivered}


@celery_app.task(
    name="notifications.send_offering_alerts", bind=True, ignore_result=True
)
def deliver_offering_outbox(self: Any) -> dict:
    """Consume bounded offering work on demand and reschedule only if work remains."""
    wake_token = (self.request.headers or {}).get(WAKE_TOKEN_HEADER)
    if not accept_outbox_wakeup("notifications.send_offering_alerts", wake_token):
        return {"delivered": 0}
    from camply.worker.outbox import (
        deliver_next,
        next_offering_due,
        recover_deliveries,
    )

    async def consume() -> tuple[int, datetime.datetime | None]:
        """Recover expired claims, process a bounded page, and check remaining work."""
        await recover_deliveries(db, offering_only=True)
        count = 0
        for _ in range(OFFERING_OUTBOX_BATCH_SIZE):
            result = await deliver_next(
                db, offering_only=True, invite_only=worker_config.invite_only
            )
            if result is None:
                break
            count += 1
        return count, await next_offering_due(db)

    delivered, next_due = asyncio.run(consume())
    if next_due is not None:
        now = datetime.datetime.now(tz=datetime.timezone.utc)
        if next_due.tzinfo is None:
            next_due = next_due.replace(tzinfo=datetime.timezone.utc)
        if next_due <= now and delivered >= OFFERING_OUTBOX_BATCH_SIZE:
            schedule_outbox("notifications.send_offering_alerts")
        else:
            schedule_outbox(
                "notifications.send_offering_alerts",
                due=max(next_due, now + datetime.timedelta(seconds=1)),
            )
    return {"delivered": delivered}
