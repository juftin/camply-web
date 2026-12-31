"""Persist retries and acknowledge standalone alerts only after accepted delivery."""

import asyncio
import datetime as dt
import sqlite3
import time
import uuid
from collections.abc import Awaitable, Callable
from functools import partial
from http import HTTPStatus
from typing import Any, cast
from zoneinfo import ZoneInfo

import httpx2
from pydantic import ValidationError
from sqlalchemy import delete, func, select, true, update
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncSession

from camply.db.config import DatabaseConfig
from camply.db.models import (
    DeletedIdentity,
    NotificationOutbox,
    Offering,
    OfferingCheck,
    Provider,
    UniqueTarget,
    User,
    UserScan,
)
from camply.db.notification_config import (
    normalize_notification_providers,
)
from camply.db.notification_config import (
    ntfy_config as ntfy_defaults,
)
from camply.db.offering_availability import opening_matches, read_offering_snapshot
from camply.notifications.token_crypto import decrypt_notification_token, has_token
from camply.notifications.web_push import prune_stale_native_subscriptions
from camply.worker.config import worker_config
from camply.worker.engine.alerts import matching_opening, summarize_openings
from camply.worker.engine.area_alerts import current_area_payload
from camply.worker.engine.offering_scanner import (
    OFFERING_PAYLOAD_KIND,
    opening_notification,
)
from camply.worker.notifications.base import NotificationDTO
from camply.worker.notifications.ntfy import NtfyProvider
from camply.worker.notifications.pushover import PushoverProvider
from camply.worker.notifications.web_push import (
    VapidKeyPair,
    WebPushProvider,
    WebPushTarget,
    get_or_create_vapid_keys,
    load_user_web_push_targets,
    prune_and_touch_subscriptions,
)

MAX_ATTEMPTS = 4
("""Persisted send budget, including interrupted attempts.""")


class _OfferingAvailabilityPending(Exception):
    """The last known opening matches, but a failed check makes it stale."""


class _OfferingAvailabilityChanged(Exception):
    """A check committed while the queued opening was being validated."""


class MissingCredentials(Exception):
    """Delivery cannot be attempted until the owner configures application credentials."""


def is_sqlite_busy(error: OperationalError) -> bool:
    """Retry only SQLite lock contention; other storage faults must fail readiness."""
    code = getattr(error.orig, "sqlite_errorcode", 0)
    return code & 0xFF in {sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED}


async def finish_delivery(
    database: DatabaseConfig, row_id: uuid.UUID, *, outcome: str, reason: str
) -> bool:
    """Persist an external outcome, retrying busy writes without sending again."""
    while True:
        try:
            async with database.get_session() as session:
                row = await session.get(
                    NotificationOutbox, row_id, with_for_update=True
                )
                if row is None or (
                    row.payload_kind == OFFERING_PAYLOAD_KIND
                    and row.status != "sending"
                ):
                    return False
                row.status = {
                    "success": "sent",
                    "retry": "retry",
                    "failure": "failed",
                    "skipped": "skipped",
                }[outcome]
                row.error_category = None if outcome == "success" else reason
                now = dt.datetime.now(dt.timezone.utc)
                row.next_attempt_at = now + dt.timedelta(seconds=120)
                row.finished_at = None if outcome == "retry" else now
                await session.commit()
                return True
        except OperationalError as error:
            if not is_sqlite_busy(error):
                raise
            await asyncio.sleep(0.25)


async def send_accepted(
    user_key: str, payload: NotificationDTO, *, app_token: str | None = None
) -> bool:
    """Use current application credentials and verify the upstream response body."""
    provider = PushoverProvider()
    if not has_token(provider.config.app_token if app_token is None else app_token):
        raise MissingCredentials
    return await provider.send_accepted(user_key, payload, app_token=app_token)


def current_payload(
    payload: NotificationDTO, scan: UserScan, target: UniqueTarget, today: dt.date
) -> NotificationDTO | None:
    """Clip past/out-of-range nights using UTC, then apply the current scan filters."""
    if "openings" not in payload.metadata:
        return matching_opening(payload, scan, target, today)
    matching = [
        current
        for item in payload.metadata["openings"]
        if (
            current := matching_opening(
                NotificationDTO.model_validate(item), scan, target, today
            )
        )
        is not None
    ]
    return (
        summarize_openings(matching, scan, target, app_url=str(worker_config.app_url))
        if matching
        else None
    )


async def prune_finished(database: DatabaseConfig) -> None:
    """Remove old terminal deliveries, expired identity tombstones, and stale native push registrations."""
    now = dt.datetime.now(dt.timezone.utc)
    async with database.get_session() as session:
        await session.execute(
            delete(NotificationOutbox).where(
                NotificationOutbox.finished_at < now - dt.timedelta(hours=24)
            )
        )
        await session.execute(
            delete(DeletedIdentity).where(DeletedIdentity.expires_at < now)
        )
        await prune_stale_native_subscriptions(session)
        await session.commit()


async def next_area_due(database: DatabaseConfig) -> dt.datetime | None:
    """Return the earliest next_attempt_at for any pending or retryable area row."""
    return await next_delivery_due(database, payload_kind="area")


async def next_delivery_due(
    database: DatabaseConfig, *, payload_kind: str | None = None
) -> dt.datetime | None:
    """Find when the next pending or retryable alert can be delivered."""
    stmt = select(func.min(NotificationOutbox.next_attempt_at)).where(
        NotificationOutbox.status.in_(["pending", "retry"])
    )
    if payload_kind is not None:
        stmt = stmt.where(NotificationOutbox.payload_kind == payload_kind)
    async with database.get_session() as session:
        return await session.scalar(stmt)


async def has_overdue_area_outbox(database: DatabaseConfig) -> bool:
    """Return whether any area outbox row is overdue for delivery or claim recovery."""
    now = dt.datetime.now(dt.timezone.utc)
    async with database.get_session() as session:
        rows = (
            await session.scalars(
                select(NotificationOutbox.id)
                .where(
                    NotificationOutbox.payload_kind == "area",
                    NotificationOutbox.status.in_(["pending", "retry", "sending"]),
                    NotificationOutbox.next_attempt_at <= now,
                )
                .limit(1)
            )
        ).all()
        return bool(rows)


async def next_offering_due(database: DatabaseConfig) -> dt.datetime | None:
    """Return the earliest next_attempt_at for any pending or retryable offering row."""
    return await next_delivery_due(database, payload_kind=OFFERING_PAYLOAD_KIND)


async def has_overdue_offering_outbox(database: DatabaseConfig) -> bool:
    """Return whether any offering outbox row is overdue for delivery or claim recovery."""
    now = dt.datetime.now(dt.timezone.utc)
    async with database.get_session() as session:
        rows = (
            await session.scalars(
                select(NotificationOutbox.id)
                .where(
                    NotificationOutbox.payload_kind == OFFERING_PAYLOAD_KIND,
                    NotificationOutbox.status.in_(["pending", "retry", "sending"]),
                    NotificationOutbox.next_attempt_at <= now,
                )
                .limit(1)
            )
        ).all()
        return bool(rows)


async def recover_deliveries(
    database: DatabaseConfig, *, offering_only: bool = False
) -> None:
    """Recover interrupted attempts, respecting the finite persisted retry budget."""
    now = dt.datetime.now(dt.timezone.utc)
    async with database.get_session() as session:
        stmt = (
            select(NotificationOutbox)
            .where(NotificationOutbox.status == "sending")
            .with_for_update(skip_locked=True)
        )
        if offering_only:
            stmt = stmt.where(NotificationOutbox.payload_kind == OFFERING_PAYLOAD_KIND)
        rows = (await session.scalars(stmt)).all()
        for row in rows:
            if (
                row.payload_kind in {"area", OFFERING_PAYLOAD_KIND}
                and row.next_attempt_at.replace(tzinfo=dt.timezone.utc) > now
            ):
                continue
            row.status = "failed" if row.attempt_count >= MAX_ATTEMPTS else "retry"
            row.error_category = "interrupted_delivery"
            row.next_attempt_at = now
            row.finished_at = now if row.status == "failed" else None
        await session.commit()


async def delivery_outcome(
    send: Callable[[str, NotificationDTO], Awaitable[bool]],
    token: str,
    payload: NotificationDTO,
) -> tuple[str, str]:
    """Classify upstream acceptance, permanent rejection, and transient failures."""
    try:
        accepted = await asyncio.wait_for(send(token, payload), timeout=30)
        outcome, reason = (
            ("success", "accepted")
            if accepted is True
            else ("failure", "delivery_not_accepted")
        )
    except MissingCredentials:
        outcome, reason = "skipped", "missing_app_credentials"
    except httpx2.HTTPStatusError as exc:
        transient = (
            exc.response.status_code == HTTPStatus.TOO_MANY_REQUESTS
            or exc.response.status_code >= HTTPStatus.INTERNAL_SERVER_ERROR
        )
        outcome, reason = (
            ("retry", "upstream_transient")
            if transient
            else ("failure", "upstream_rejected")
        )
    except (httpx2.TransportError, TimeoutError):
        outcome, reason = "retry", "transport_error"
    except (ValueError, TypeError):
        outcome, reason = "failure", "invalid_response"
    except Exception:
        outcome, reason = "failure", "delivery_error"
    return outcome, reason


async def _current_offering_payload(
    session: AsyncSession,
    row: NotificationOutbox,
    scan: UserScan,
    target: UniqueTarget,
    now: dt.datetime,
) -> NotificationDTO | None:
    if scan.definition_revision != row.scan_revision or scan.offering_id is None:
        return None
    offering = await session.get(Offering, scan.offering_id)
    if offering is None or not offering.active or not offering.monitorable:
        return None
    provider = await session.get(Provider, offering.provider_id)
    if provider is None or not provider.enabled:
        return None
    check, rows = await read_offering_snapshot(session, target.id, offering.id)
    if check is None:
        if scan.end_date < now.astimezone(ZoneInfo(offering.timezone)).date():
            return None
        raise _OfferingAvailabilityPending
    requested = NotificationDTO.model_validate(row.payload)
    opening_ids = set(requested.metadata["opening_ids"])
    matches = [
        opening
        for opening in rows
        if opening.native_key in opening_ids
        and opening_matches(opening, offering, scan, now)
    ]
    if not matches:
        return None
    if check.failed:
        raise _OfferingAvailabilityPending

    # A conditional write holds the check through the claim on PostgreSQL and SQLite.
    current = await session.scalar(
        update(OfferingCheck)
        .where(
            OfferingCheck.target_id == target.id,
            OfferingCheck.offering_id == offering.id,
            OfferingCheck.last_checked_at == check.last_checked_at,
            OfferingCheck.failed.is_(False),
        )
        .values(failed=False)
        .returning(OfferingCheck.offering_id)
        .execution_options(synchronize_session=False)
    )
    if current is None:
        raise _OfferingAvailabilityChanged
    return opening_notification(
        offering,
        scan,
        matches,
        str(worker_config.app_url),
        summary=requested.metadata["summary"],
    )


async def _resolve_delivery_candidate(
    session: AsyncSession,
    row: NotificationOutbox,
    *,
    now: dt.datetime,
    invite_only: bool,
) -> tuple[NotificationDTO | None, str, str, dict[str, Any], str | None]:
    """Load current scan/user eligibility and revalidate the queued payload."""
    outcome, reason = "skipped", "scan_ineligible"
    payload: NotificationDTO | None = None
    user = await session.get(User, row.user_id) if row.user_id else None
    scan = await session.get(UserScan, row.scan_id) if row.scan_id else None
    target = await session.get(UniqueTarget, row.target_id) if row.target_id else None
    if (
        user
        and scan
        and (target or row.payload_kind == "area")
        and scan.user_id == user.id
        and (
            row.payload_kind == "area"
            or (target is not None and scan.target_id == target.id)
        )
        and row.channel in normalize_notification_providers(user.notification_providers)
        and user.scanning_enabled
        and scan.is_active
        and (not invite_only or user.is_invited)
    ):
        try:
            payload = (
                await current_area_payload(
                    session,
                    row,
                    today=now.date(),
                    app_url=str(worker_config.app_url),
                )
                if row.payload_kind == "area"
                else await _current_offering_payload(
                    session, row, scan, cast(UniqueTarget, target), now
                )
                if row.payload_kind == OFFERING_PAYLOAD_KIND
                else current_payload(
                    NotificationDTO.model_validate(row.payload),
                    scan,
                    cast(UniqueTarget, target),
                    now.date(),
                )
            )
        except (ValidationError, ValueError, KeyError, TypeError):
            outcome, reason = "failure", "invalid_payload"
    ntfy_access_token = (
        decrypt_notification_token(user.ntfy_access_token)
        if user and row.channel == "ntfy" and payload is not None
        else None
    )
    config: dict[str, Any] = (
        {
            "topic": user.ntfy_topic,
            "server_url": ntfy_defaults.publish_server(user.ntfy_server_url),
            "access_token": ntfy_access_token,
        }
        if user
        else {}
    )
    token: str | None
    if user and row.channel in {"mobile_app", "web_push"}:
        if payload is not None:
            targets = await load_user_web_push_targets(
                session, user.id, client_scope=row.channel
            )
            if targets:
                vapid_keys = await get_or_create_vapid_keys(session)
                config = {
                    "targets": targets,
                    "vapid_keys": vapid_keys,
                }
                token = str(user.id)
            else:
                token = None
        else:
            token = None
    elif user and row.channel == "ntfy":
        token = (
            user.ntfy_topic
            if "ntfy" in normalize_notification_providers(user.notification_providers)
            else None
        )
    else:
        token = (
            decrypt_notification_token(user.pushover_token)
            if user and payload is not None
            else None
        )
        if (
            user
            and payload is not None
            and user.pushover_app_token_source == "personal"
        ):
            try:
                config["app_token"] = (
                    decrypt_notification_token(user.pushover_app_token) or ""
                )
            except ValueError:
                return None, "failure", "invalid_application_credentials", config, token
    if payload is not None and not token:
        payload = None
        reason = "missing_user_credentials"
    return payload, outcome, reason, config, token


async def _deliver_outbox_payload(
    database: DatabaseConfig,
    *,
    channel: str,
    config: dict[str, Any],
    token: str,
    payload: NotificationDTO,
    scan_id: uuid.UUID | None,
    send: Callable[[str, NotificationDTO], Awaitable[bool]] | None,
) -> tuple[str, str]:
    """Dispatch one claimed outbox payload through its selected channel."""
    if channel in {"mobile_app", "web_push"}:
        targets: list[WebPushTarget] = config.get("targets", [])
        vapid_keys: VapidKeyPair = config["vapid_keys"]
        try:
            delivery = await asyncio.wait_for(
                WebPushProvider().send_to_subscriptions(
                    subscriptions=targets,
                    vapid_keys=vapid_keys,
                    payload=payload,
                    scan_id=str(scan_id) if scan_id else None,
                ),
                timeout=30,
            )
        except TimeoutError:
            return "retry", "transport_error"
        except Exception:
            return "failure", "delivery_error"
        if delivery.expired_ids or delivery.sent_ids:
            async with database.get_session() as cleanup_session:
                await prune_and_touch_subscriptions(cleanup_session, delivery)
        if delivery.accepted:
            return "success", "accepted"
        if delivery.should_retry:
            return "retry", "upstream_transient"
        return "failure", "upstream_rejected"

    async def send_ntfy(_token: str, dto: NotificationDTO) -> bool:
        return await NtfyProvider().send_accepted(config, dto)

    sender = (
        send_ntfy
        if channel == "ntfy"
        else send or partial(send_accepted, app_token=config.get("app_token"))
    )
    return await delivery_outcome(sender, token, payload)


async def deliver_next(
    database: DatabaseConfig,
    *,
    invite_only: bool = False,
    send: Callable[[str, NotificationDTO], Awaitable[bool]] | None = None,
    area_only: bool = False,
    offering_only: bool = False,
) -> dict[str, Any] | None:
    """Consume one due intent without holding a transaction across network delivery."""
    started = time.monotonic()
    now = dt.datetime.now(dt.timezone.utc)
    payload: NotificationDTO | None = None
    channel = "pushover"
    delivery_config: dict[str, Any] = {}
    token: str | None = None
    job_id = uuid.UUID(int=0)
    attempt = 0
    target_id: uuid.UUID | None = None
    scan_id: uuid.UUID | None = None
    outcome, reason = "skipped", "scan_ineligible"
    claimed_row = False
    deferred = False
    async with database.get_session() as session:
        for _ in range(5):
            now = dt.datetime.now(dt.timezone.utc)
            row = (
                await session.scalars(
                    select(NotificationOutbox)
                    .where(
                        NotificationOutbox.status.in_(["pending", "retry"]),
                        NotificationOutbox.next_attempt_at <= now,
                        NotificationOutbox.payload_kind == "area"
                        if area_only
                        else NotificationOutbox.payload_kind == OFFERING_PAYLOAD_KIND
                        if offering_only
                        else true(),
                    )
                    .order_by(NotificationOutbox.next_attempt_at, NotificationOutbox.id)
                    .limit(1)
                )
            ).first()
            if row is None:
                return None
            try:
                (
                    payload,
                    outcome,
                    reason,
                    delivery_config,
                    token,
                ) = await _resolve_delivery_candidate(
                    session, row, now=now, invite_only=invite_only
                )
            except _OfferingAvailabilityChanged:
                await session.rollback()
                continue
            except _OfferingAvailabilityPending:
                # Wait for a fresh check without consuming a delivery attempt.
                await session.execute(
                    update(NotificationOutbox)
                    .where(
                        NotificationOutbox.id == row.id,
                        NotificationOutbox.status.in_(["pending", "retry"]),
                        NotificationOutbox.payload_version == row.payload_version,
                        NotificationOutbox.attempt_count == row.attempt_count,
                        NotificationOutbox.next_attempt_at <= now,
                    )
                    .values(next_attempt_at=now + dt.timedelta(seconds=15))
                    .execution_options(synchronize_session=False)
                )
                await session.commit()
                deferred = True
                continue
            channel = row.channel
            changes = (
                {
                    "status": "sending",
                    "attempt_count": row.attempt_count + 1,
                    "next_attempt_at": now + dt.timedelta(seconds=45),
                }
                if payload is not None
                else {
                    "status": "failed" if outcome == "failure" else "skipped",
                    "error_category": reason,
                    "finished_at": now,
                }
            )
            claimed = await session.execute(
                update(NotificationOutbox)
                .where(
                    NotificationOutbox.id == row.id,
                    NotificationOutbox.status == row.status,
                    NotificationOutbox.payload_version == row.payload_version,
                    NotificationOutbox.attempt_count == row.attempt_count,
                    NotificationOutbox.next_attempt_at <= now,
                )
                .values(**changes)
                .returning(NotificationOutbox.id)
                .execution_options(synchronize_session=False)
            )
            if claimed.scalar_one_or_none() is None:
                await session.rollback()
                continue
            await session.refresh(row)
            job_id, attempt, target_id, scan_id = (
                row.id,
                row.attempt_count,
                row.target_id,
                row.scan_id,
            )
            await session.commit()
            claimed_row = True
            break
    if not claimed_row:
        return {"outcome": "deferred"} if deferred else None
    if payload is not None:
        outcome, reason = await _deliver_outbox_payload(
            database,
            channel=channel,
            config=delivery_config,
            token=str(token),
            payload=payload,
            scan_id=scan_id,
            send=send,
        )
        if outcome == "retry" and attempt >= MAX_ATTEMPTS:
            outcome = "failure"
        if not await finish_delivery(database, job_id, outcome=outcome, reason=reason):
            return None
    entity_type = "target" if target_id else ("scan" if scan_id else None)
    entity_id = target_id or scan_id
    return {
        "task_id": str(job_id),
        "attempt": max(1, attempt),
        "outcome": outcome,
        "reason": reason,
        "duration_ms": (time.monotonic() - started) * 1000,
        "entity_type": entity_type,
        "entity_id": str(entity_id) if entity_id else None,
    }
