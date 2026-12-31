"""Shared facility checks and durable alert detection for non-camping watches."""

import asyncio
import datetime as dt
import uuid
from collections import defaultdict
from collections.abc import Callable, Iterator
from zoneinfo import ZoneInfo

from sqlalchemy import ColumnElement, Select, delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from camply.db.config import DatabaseConfig
from camply.db.data.providers import RecreationDotGov
from camply.db.models import (
    NotificationOutbox,
    Offering,
    OfferingCheck,
    OpeningSnapshot,
    Provider,
    UniqueTarget,
    User,
    UserScan,
)
from camply.db.notification_config import normalize_notification_providers
from camply.db.offering_availability import opening_matches
from camply.providers.recreation_gov.offerings import RecreationOpening
from camply.providers.recreation_gov.provider import RecreationGovProvider
from camply.worker.engine.catalog import close_provider
from camply.worker.notifications.base import NotificationDTO

_POLL_LIMIT = 100
_FETCH_TIMEOUT = 90
_CLAIM_TIMEOUT = 120
_MAX_BATCH_DATES = 7
_ALERT_DATE_LIMIT = 3
OFFERING_PAYLOAD_KIND = "offering"


def opening_notification(
    offering: Offering,
    scan: UserScan,
    rows: list[OpeningSnapshot],
    app_url: str,
    *,
    summary: bool,
) -> NotificationDTO:
    """Render the current matches using existing delivery channels."""
    label = "Tour" if offering.kind == "scheduled_tour" else "Wilderness permit"
    dates = [
        dt.datetime.fromisoformat(row.starts_at)
        .astimezone(ZoneInfo(offering.timezone))
        .strftime("%b %d, %I:%M %p %Z")
        if row.starts_at
        else row.local_date.strftime("%b %d")
        for row in rows
    ]
    visible_dates = ", ".join(dates[:_ALERT_DATE_LIMIT])
    if len(dates) > _ALERT_DATE_LIMIT:
        visible_dates += f" and {len(dates) - _ALERT_DATE_LIMIT} more"
    return NotificationDTO(
        title=f"{label} available: {offering.name}",
        message=f"{offering.name} · {offering.facility_name} · " + visible_dates,
        booking_url=(
            f"{app_url.rstrip('/')}/dashboard/scans/{scan.id}#results"
            if summary
            else offering.booking_url
        ),
        url_title="View scan" if summary else "Book on Recreation.gov",
        park_name=offering.facility_name,
        campsite_name=offering.name,
        start_date=min(row.local_date for row in rows),
        end_date=max(row.local_date for row in rows),
        metadata={"opening_ids": [row.native_key for row in rows], "summary": summary},
    )


async def _subscribers(
    session: AsyncSession, target_id: uuid.UUID, *, invite_only: bool
) -> list[tuple[UserScan, User, Offering]]:
    stmt = (
        select(UserScan, User, Offering)
        .join(User, User.id == UserScan.user_id)
        .join(Offering, Offering.id == UserScan.offering_id)
        .where(
            UserScan.target_id == target_id,
            UserScan.is_active.is_(True),
            User.scanning_enabled.is_(True),
            Offering.active.is_(True),
            Offering.monitorable.is_(True),
        )
        .with_for_update(of=UserScan)
    )
    if invite_only:
        stmt = stmt.where(User.is_invited.is_(True))
    return [tuple(row) for row in (await session.execute(stmt)).all()]


async def _invalidate_lost_openings(
    session: AsyncSession, scan: UserScan, lost: set[str], now: dt.datetime
) -> None:
    """Remove lost matches from durable intents before their IDs can reopen."""
    intents = await session.scalars(
        select(NotificationOutbox)
        .where(
            NotificationOutbox.scan_id == scan.id,
            NotificationOutbox.payload_kind == OFFERING_PAYLOAD_KIND,
            NotificationOutbox.scan_revision == scan.definition_revision,
            NotificationOutbox.status.in_(["pending", "retry", "sending"]),
        )
        .with_for_update()
    )
    for intent in intents:
        metadata = intent.payload.get("metadata", {})
        opening_ids = metadata.get("opening_ids", [])
        remaining = [key for key in opening_ids if key not in lost]
        if len(remaining) == len(opening_ids):
            continue
        intent.payload_version += 1
        if remaining:
            intent.payload = {
                **intent.payload,
                "metadata": {**metadata, "opening_ids": remaining},
            }
        else:
            intent.status = "skipped"
            intent.finished_at = now
            intent.error_category = "opening_lost"


async def _record_matches(
    session: AsyncSession,
    scan: UserScan,
    user: User,
    offering: Offering,
    rows: list[OpeningSnapshot],
    *,
    now: dt.datetime,
    direct: bool,
    app_url: str,
) -> bool:
    matched = [row for row in rows if opening_matches(row, offering, scan, now)]
    previous = (
        set(scan.last_matching_openings or [])
        if scan.observed_definition_revision == scan.definition_revision
        else set()
    )
    current = {row.native_key for row in matched}
    lost = previous - current
    if lost:
        await _invalidate_lost_openings(session, scan, lost, now)
    scan.last_matching_openings = sorted(current)
    scan.observed_definition_revision = scan.definition_revision
    new = [row for row in matched if row.native_key not in previous]
    if not new:
        return False
    queued = False
    detection_id = uuid.uuid4()
    for channel in normalize_notification_providers(user.notification_providers):
        for batch in ([row] for row in new) if direct else [new]:
            session.add(
                NotificationOutbox(
                    detection_id=detection_id,
                    user_id=user.id,
                    scan_id=scan.id,
                    target_id=scan.target_id,
                    channel=channel,
                    delivery_key=batch[0].native_key if direct else "summary",
                    payload=opening_notification(
                        offering, scan, batch, app_url, summary=not direct
                    ).model_dump(mode="json"),
                    payload_kind=OFFERING_PAYLOAD_KIND,
                    scan_revision=scan.definition_revision,
                    created_at=now,
                    next_attempt_at=now,
                )
            )
            queued = True
    return queued


async def _publish(
    database: DatabaseConfig,
    target: UniqueTarget,
    attempt: uuid.UUID,
    availability: dict[str, list[RecreationOpening] | None],
    *,
    invite_only: bool,
    direct: bool,
    app_url: str,
    on_alerts_queued: Callable[[], None] | None = None,
) -> bool:
    """Publish complete offering windows and preserve only failed offerings' snapshots."""
    now = dt.datetime.now(dt.UTC)
    complete = {
        native_id for native_id, rows in availability.items() if rows is not None
    }
    async with database.get_session() as session:
        result = await session.execute(
            update(UniqueTarget)
            .where(UniqueTarget.id == target.id, UniqueTarget.attempt_id == attempt)
            .values(
                attempt_finished_at=now,
                attempt_error_category="provider_error"
                if len(complete) < len(availability)
                else None,
                **({"last_checked_at": now} if complete else {}),
            )
            .returning(UniqueTarget.id)
        )
        if result.scalar_one_or_none() is None:
            return False
        catalog = await session.scalars(
            select(Offering).where(
                Offering.provider_id == target.provider_id,
                Offering.kind == target.kind,
                Offering.facility_id == target.facility_id,
                Offering.native_id.in_(availability),
            )
        )
        successful: dict[uuid.UUID, list[OpeningSnapshot]] = {}
        for offering in catalog:
            # Acquire the check before touching queued alerts, as delivery does.
            check = await session.get(
                OfferingCheck, (target.id, offering.id), with_for_update=True
            )
            if check is None:
                check = OfferingCheck(target_id=target.id, offering_id=offering.id)
                session.add(check)
            openings = availability[offering.native_id]
            check.failed = openings is None
            if openings is None:
                continue
            check.last_checked_at = now
            successful[offering.id] = [
                OpeningSnapshot(
                    target_id=target.id,
                    offering_id=offering.id,
                    native_key=item.native_key,
                    local_date=item.local_date,
                    remaining=item.remaining,
                    unit=item.unit,
                    observed_at=now,
                    starts_at=item.starts_at.isoformat() if item.starts_at else None,
                    closes_at=item.closes_at.isoformat() if item.closes_at else None,
                )
                for item in openings
            ]
        queued = False
        if successful:
            await session.execute(
                delete(OpeningSnapshot).where(
                    OpeningSnapshot.target_id == target.id,
                    OpeningSnapshot.offering_id.in_(successful),
                )
            )
            for rows in successful.values():
                session.add_all(rows)
            for scan, user, offering in await _subscribers(
                session, target.id, invite_only=invite_only
            ):
                if offering.id in successful:
                    queued = (
                        await _record_matches(
                            session,
                            scan,
                            user,
                            offering,
                            successful[offering.id],
                            now=now,
                            direct=direct,
                            app_url=app_url,
                        )
                        or queued
                    )
        await session.commit()
        if queued and on_alerts_queued is not None:
            on_alerts_queued()
        return queued


_ClaimedWindow = tuple[UniqueTarget, uuid.UUID, set[dt.date], set[str]]


def _due_attempt(now: dt.datetime, cooldown: int) -> ColumnElement[bool]:
    """Keep active claims protected through the bounded provider request."""
    started = UniqueTarget.attempt_started_at
    finished = UniqueTarget.attempt_finished_at
    return (
        started.is_(None)
        | (finished.is_not(None) & (started < now - dt.timedelta(seconds=cooldown)))
        | (started < now - dt.timedelta(seconds=max(cooldown, _CLAIM_TIMEOUT)))
    )


_Window = tuple[UniqueTarget, set[dt.date], set[str]]


def _due_windows_query(
    now: dt.datetime, cooldown: int, *, invite_only: bool
) -> Select[UniqueTarget, str, str]:
    """Share SQL eligibility between heartbeat dispatch and provider polling."""
    stmt = (
        select(UniqueTarget, Offering.timezone, Offering.native_id)
        .join(UserScan, UserScan.target_id == UniqueTarget.id)
        .join(User, User.id == UserScan.user_id)
        .join(Offering, Offering.id == UserScan.offering_id)
        .join(Provider, Provider.id == UniqueTarget.provider_id)
        .where(
            UserScan.is_active.is_(True),
            User.scanning_enabled.is_(True),
            Offering.active.is_(True),
            Offering.monitorable.is_(True),
            Provider.enabled.is_(True),
            UniqueTarget.provider_id == RecreationDotGov.id,
            UniqueTarget.provider_id == Offering.provider_id,
            UniqueTarget.kind == Offering.kind,
            UniqueTarget.facility_id == Offering.facility_id,
            UniqueTarget.end_date >= now.date() - dt.timedelta(days=1),
            _due_attempt(now, cooldown),
        )
    )
    if invite_only:
        stmt = stmt.where(User.is_invited.is_(True))
    return stmt


async def has_due_offering_windows(
    database: DatabaseConfig, *, cooldown: int, invite_only: bool
) -> bool:
    """Stop at the first eligible window that still has a local date to poll."""
    now = dt.datetime.now(dt.UTC)
    stmt = _due_windows_query(now, cooldown, invite_only=invite_only).with_only_columns(
        UniqueTarget.start_date, UniqueTarget.end_date, Offering.timezone
    )
    async with database.get_session() as session:
        rows = await session.stream(stmt)
        try:
            async for start, end, tz in rows:
                if end >= max(start, now.astimezone(ZoneInfo(tz)).date()):
                    return True
        finally:
            await rows.close()
    return False


async def _due_windows(
    database: DatabaseConfig,
    now: dt.datetime,
    cooldown: int,
    *,
    invite_only: bool,
) -> dict[tuple[str, str, str], list[_Window]]:
    groups: dict[tuple[str, str, str], list[_Window]] = defaultdict(list)
    async with database.get_session() as session:
        stmt = (
            _due_windows_query(now, cooldown, invite_only=invite_only)
            .distinct()
            .order_by(
                UniqueTarget.attempt_started_at.asc().nulls_first(), UniqueTarget.id
            )
        )
        due = (await session.execute(stmt)).all()
        targets: dict[uuid.UUID, tuple[UniqueTarget, str, set[dt.date], set[str]]] = {}
        for target, tz, native_id in due:
            today = now.astimezone(ZoneInfo(tz)).date()
            start = max(today, target.start_date)
            if target.end_date < start or target.facility_id is None:
                continue
            dates = {
                start + dt.timedelta(days=i)
                for i in range((target.end_date - start).days + 1)
            }
            targets.setdefault(target.id, (target, tz, dates, set()))[3].add(native_id)
        for target, tz, dates, native_ids in list(targets.values())[:_POLL_LIMIT]:
            if target.facility_id is None:
                continue
            groups[target.kind, target.facility_id, tz].append(
                (target, dates, native_ids)
            )
    return groups


async def _claim_facility(
    database: DatabaseConfig, windows: list[_Window], now: dt.datetime, cooldown: int
) -> list[_ClaimedWindow]:
    """Claim only the windows whose facility will be fetched next."""
    claimed_windows = []
    async with database.get_session() as session:
        for target, dates, native_ids in windows:
            attempt = uuid.uuid4()
            claimed = await session.scalar(
                update(UniqueTarget)
                .where(UniqueTarget.id == target.id, _due_attempt(now, cooldown))
                .values(
                    attempt_id=attempt, attempt_started_at=now, attempt_finished_at=None
                )
                .returning(UniqueTarget.id)
            )
            if claimed is not None:
                claimed_windows.append((target, attempt, dates, native_ids))
        await session.commit()
    return claimed_windows


def _facility_batches(windows: list[_Window]) -> Iterator[list[_Window]]:
    """Share dates within each batch and bound the amount of sequential provider I/O."""
    batch = []
    days: set[dt.date] = set()
    for window in windows:
        if len(days | window[1]) > _MAX_BATCH_DATES and batch:
            yield batch
            batch = []
            days = set()
        batch.append(window)
        days.update(window[1])
    if batch:
        yield batch


async def poll_offering_windows(
    database: DatabaseConfig,
    *,
    cooldown: int,
    invite_only: bool,
    direct: bool,
    app_url: str,
    on_alerts_queued: Callable[[], None] | None = None,
) -> bool:
    """Poll the union of due dates once per facility and publish complete windows."""
    now = dt.datetime.now(dt.UTC)
    groups = await _due_windows(database, now, cooldown, invite_only=invite_only)
    if not groups:
        return False
    queued = False
    provider = RecreationGovProvider()
    try:
        for (kind, facility_id, tz), due in groups.items():
            for batch in _facility_batches(due):
                attempt_start = dt.datetime.now(dt.UTC)
                windows = await _claim_facility(
                    database, batch, attempt_start, cooldown
                )
                if not windows:
                    continue
                dates: dict[dt.date, set[str]] = defaultdict(set)
                for _, _, days, native_ids in windows:
                    for day in days:
                        dates[day].update(native_ids)
                try:
                    async with asyncio.timeout(_FETCH_TIMEOUT):
                        openings_by_day = (
                            await provider.fetch_permit_dates(
                                dates, attempt_start, facility_id=facility_id
                            )
                            if kind == "wilderness_permit"
                            else await provider.fetch_tour_dates(
                                dates,
                                attempt_start,
                                facility_id=facility_id,
                                timezone=tz,
                            )
                        )
                except TimeoutError:
                    openings_by_day = {}
                for target, attempt, days, native_ids in windows:
                    availability: dict[str, list[RecreationOpening] | None] = {}
                    for native_id in native_ids:
                        results = [
                            openings_by_day.get((day, native_id))
                            for day in sorted(days)
                        ]
                        availability[native_id] = (
                            None
                            if any(result is None for result in results)
                            else [
                                opening
                                for result in results
                                for opening in result or []
                                if opening.offering_id == native_id
                            ]
                        )
                    queued = (
                        await _publish(
                            database,
                            target,
                            attempt,
                            availability,
                            invite_only=invite_only,
                            direct=direct,
                            app_url=app_url,
                            on_alerts_queued=on_alerts_queued,
                        )
                        or queued
                    )
    finally:
        await close_provider(provider)
    return queued
