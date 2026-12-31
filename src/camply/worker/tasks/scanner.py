"""
Scanner: check_target_availability Celery task.
"""

import asyncio
import datetime
from typing import Any, Literal, Optional

import structlog

from camply.db.config import db
from camply.db.models import UserScan
from camply.providers import PROVIDERS
from camply.worker.celery_app import celery_app
from camply.worker.config import worker_config
from camply.worker.engine.offering_scanner import poll_offering_windows
from camply.worker.engine.scanner import _matches_scan_filters as _matches_scan_filters
from camply.worker.engine.scanner import check_target
from camply.worker.locks import ValkeyLock
from camply.worker.metrics import (
    CAMPGROUND_API_ERRORS_TOTAL,
    LOCK_CONTENTION_TOTAL,
    PROVIDER_CHECKS_TOTAL,
    SCAN_RESULTS_STORED_TOTAL,
    TARGETS_CHECKED_TOTAL,
    UNIQUE_TARGETS_CHECKED,
)
from camply.worker.notifications.base import NotificationDTO

logger = structlog.getLogger(__name__)


def _record_provider_result(provider_id: int, success: bool) -> None:
    """Retain distributed check/error instrumentation outside the common engine."""
    TARGETS_CHECKED_TOTAL.inc()
    UNIQUE_TARGETS_CHECKED.inc()
    PROVIDER_CHECKS_TOTAL.labels(
        provider=str(provider_id), status="success" if success else "error"
    ).inc()
    if not success:
        CAMPGROUND_API_ERRORS_TOTAL.labels(provider=str(provider_id)).inc()


def _dispatch_notification(scan: UserScan, opening: NotificationDTO) -> None:
    """Send the existing Celery notification contract after result commit."""
    celery_app.send_task(
        name="notifications.send_pushover",
        kwargs={
            "user_id": str(scan.user_id),
            "notification": opening.model_dump(mode="json"),
            "scan_id": str(scan.id),
        },
        queue="celery",
    )


def _dispatch_ntfy(scan: UserScan, opening: NotificationDTO) -> None:
    """Enqueue ntfy with an independent retry budget."""
    celery_app.send_task(
        name="notifications.send_ntfy",
        kwargs={
            "user_id": str(scan.user_id),
            "notification": opening.model_dump(mode="json"),
            "scan_id": str(scan.id),
        },
        queue="celery",
    )


def _dispatch_web_push(
    scan: UserScan, opening: NotificationDTO, channel: Literal["mobile_app", "web_push"]
) -> None:
    """Enqueue push delivery with a retry budget for the selected channel."""
    celery_app.send_task(
        name="notifications.send_web_push",
        kwargs={
            "user_id": str(scan.user_id),
            "notification": opening.model_dump(mode="json"),
            "scan_id": str(scan.id),
            # Keep browser jobs readable by workers on the previous release.
            **({"channel": channel} if channel == "mobile_app" else {}),
        },
        queue="celery",
    )


def _dispatch_area_outbox(due: datetime.datetime) -> None:
    """Schedule event-driven area outbox delivery when a new window is committed."""
    now = datetime.datetime.now(tz=datetime.timezone.utc)
    if due.tzinfo is None:
        due = due.replace(tzinfo=datetime.timezone.utc)
    if due > now:
        celery_app.send_task(
            name="notifications.send_area_alerts",
            eta=due,
            queue="celery",
        )
    else:
        celery_app.send_task(
            name="notifications.send_area_alerts",
            queue="celery",
        )


@celery_app.task(
    name="search.check_availability",
    bind=True,
    max_retries=3,
    default_retry_delay=60,
    acks_late=True,
    ignore_result=True,
)
def check_target_availability(self: Any, target_id: str) -> Optional[dict]:
    """
    Check campsite availability for a single UniqueTarget.

    1. Acquire Valkey distributed lock for this target.
    2. Load target + campground from DB.
    3. Instantiate the correct provider and call find_availabilities.
    4. Diff results against existing ScanResults to find new openings.
    5. Store new ScanResults.
    6. Fan out matching UserScans to notification tasks.
    7. Release lock and update last_checked_at.

    Args:
        target_id: UUID string of the UniqueTarget.
    """
    return asyncio.run(_check_target_availability_async(self, target_id))


async def _check_target_availability_async(self: Any, target_id: str) -> Optional[dict]:
    lock_key = f"lock:target:{target_id}"
    lock = ValkeyLock(valkey_url=worker_config.valkey_url)

    try:
        acquired = await lock.acquire(key=lock_key, timeout=worker_config.lock_timeout)
    except Exception:
        logger.warning(
            "Could not connect to Valkey for lock, skipping",
            target_id=target_id,
        )
        LOCK_CONTENTION_TOTAL.labels(outcome="error").inc()
        return {"status": "skipped", "reason": "valkey_unavailable"}

    if not acquired:
        logger.info("Lock not acquired, skipping", target_id=target_id)
        LOCK_CONTENTION_TOTAL.labels(outcome="skipped").inc()
        return {"status": "skipped", "reason": "lock_held"}

    LOCK_CONTENTION_TOTAL.labels(outcome="acquired").inc()

    try:
        result = await check_target(
            target_id,
            sessions=db.get_session,
            registry=PROVIDERS,
            dispatch=_dispatch_notification,
            dispatch_ntfy=_dispatch_ntfy,
            dispatch_web_push=_dispatch_web_push,
            dispatch_area=_dispatch_area_outbox,
            notification_mode=worker_config.notification_mode,
            app_url=str(worker_config.app_url),
            on_provider_result=_record_provider_result,
            terminal_attempt=isinstance(self.request.retries, int)
            and self.request.retries >= self.max_retries,
        )
        if result["status"] == "success":
            SCAN_RESULTS_STORED_TOTAL.inc(result["availabilities_found"])
        return result

    except Exception as exc:
        logger.error(
            "Scanner task failed",
            target_id=target_id,
            error=str(exc),
        )
        raise self.retry(exc=exc) from exc

    finally:
        try:
            await lock.release(key=lock_key)
        except Exception:
            pass
        try:
            await lock.close()
        except Exception:
            pass


@celery_app.task(name="search.check_offering_windows", ignore_result=True)
def check_offering_windows() -> None:
    """Poll due permit and tour windows under one distributed pass lock."""
    asyncio.run(_check_offering_windows())


async def _check_offering_windows() -> None:
    lock = ValkeyLock(valkey_url=worker_config.valkey_url)
    key = "lock:offering-windows"
    try:
        if not await lock.acquire(key=key, timeout=worker_config.lock_timeout):
            return
        try:
            queued = await poll_offering_windows(
                db,
                cooldown=worker_config.target_cooldown,
                invite_only=worker_config.invite_only,
                direct=worker_config.notification_mode == "direct",
                app_url=str(worker_config.app_url),
            )
            if queued:
                celery_app.send_task(
                    name="notifications.send_offering_alerts",
                    queue="celery",
                )
        finally:
            await lock.release(key)
    finally:
        await lock.close()
