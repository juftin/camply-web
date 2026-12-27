"""Shared facility checks and durable alert detection for non-camping watches."""

import datetime as dt
import uuid
from collections import defaultdict
from zoneinfo import ZoneInfo

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from camply.db.config import DatabaseConfig
from camply.db.data.providers import RecreationDotGov
from camply.db.models import (
    NotificationOutbox,
    Offering,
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
        )
        .with_for_update(of=UserScan)
    )
    if invite_only:
        stmt = stmt.where(User.is_invited.is_(True))
    return [tuple(row) for row in (await session.execute(stmt)).all()]


def _record_matches(
    session: AsyncSession,
    scan: UserScan,
    user: User,
    offering: Offering,
    rows: list[OpeningSnapshot],
    *,
    now: dt.datetime,
    direct: bool,
    app_url: str,
) -> None:
    matched = [row for row in rows if opening_matches(row, offering, scan, now)]
    previous = (
        set(scan.last_matching_openings or [])
        if scan.observed_definition_revision == scan.definition_revision
        else set()
    )
    scan.last_matching_openings = sorted(row.native_key for row in matched)
    scan.observed_definition_revision = scan.definition_revision
    new = [row for row in matched if row.native_key not in previous]
    if not new:
        return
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


async def _publish(
    database: DatabaseConfig,
    target: UniqueTarget,
    attempt: uuid.UUID,
    openings: list[RecreationOpening] | None,
    *,
    invite_only: bool,
    direct: bool,
    app_url: str,
    checked_zones: set[str] | None = None,
) -> None:
    """Publish only the inventory evaluated by this attempt."""
    now = dt.datetime.now(dt.UTC)
    success_fields: dict[str, object] = {}
    if openings is not None:
        success_fields["last_checked_at"] = now
        if checked_zones is not None:
            success_fields["checked_permit_zones"] = sorted(checked_zones)
    async with database.get_session() as session:
        result = await session.execute(
            update(UniqueTarget)
            .where(UniqueTarget.id == target.id, UniqueTarget.attempt_id == attempt)
            .values(
                attempt_finished_at=now,
                attempt_error_category="provider_error" if openings is None else None,
                **success_fields,
            )
            .returning(UniqueTarget.id)
        )
        if result.scalar_one_or_none() is None:
            return
        if openings is not None:
            subscribers = await _subscribers(
                session, target.id, invite_only=invite_only
            )
            if checked_zones is not None:
                subscribers = [
                    row for row in subscribers if row[2].native_id in checked_zones
                ]
            native_ids = {opening.offering_id for opening in openings}
            if checked_zones is not None:
                native_ids &= checked_zones
            catalog = (
                dict(
                    (
                        await session.execute(
                            select(Offering.native_id, Offering.id).where(
                                Offering.provider_id == target.provider_id,
                                Offering.kind == target.kind,
                                Offering.facility_id == target.facility_id,
                                Offering.native_id.in_(native_ids),
                            )
                        )
                    ).all()
                )
                if native_ids
                else {}
            )
            rows = [
                OpeningSnapshot(
                    target_id=target.id,
                    offering_id=catalog[item.offering_id],
                    native_key=item.native_key,
                    local_date=item.local_date,
                    remaining=item.remaining,
                    unit=item.unit,
                    observed_at=now,
                    starts_at=item.starts_at.isoformat() if item.starts_at else None,
                    closes_at=item.closes_at.isoformat() if item.closes_at else None,
                )
                for item in openings
                if item.offering_id in catalog
            ]
            await session.execute(
                delete(OpeningSnapshot).where(OpeningSnapshot.target_id == target.id)
            )
            session.add_all(rows)
            for scan, user, offering in subscribers:
                _record_matches(
                    session,
                    scan,
                    user,
                    offering,
                    rows,
                    now=now,
                    direct=direct,
                    app_url=app_url,
                )
        await session.commit()


_ClaimedWindow = tuple[UniqueTarget, uuid.UUID, set[dt.date], set[str]]


async def _claim_windows(
    database: DatabaseConfig,
    now: dt.datetime,
    cooldown: int,
    *,
    invite_only: bool,
) -> dict[tuple[str, str], list[_ClaimedWindow]]:
    threshold = now - dt.timedelta(seconds=cooldown)
    groups: dict[tuple[str, str], list[_ClaimedWindow]] = defaultdict(list)
    async with database.get_session() as session:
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
                Provider.enabled.is_(True),
                UniqueTarget.provider_id == RecreationDotGov.id,
                UniqueTarget.provider_id == Offering.provider_id,
                UniqueTarget.kind == Offering.kind,
                UniqueTarget.facility_id == Offering.facility_id,
                UniqueTarget.end_date >= now.date() - dt.timedelta(days=1),
                (UniqueTarget.attempt_started_at.is_(None))
                | (UniqueTarget.attempt_started_at < threshold),
            )
            .distinct()
            .order_by(
                UniqueTarget.attempt_started_at.asc().nulls_first(), UniqueTarget.id
            )
        )
        if invite_only:
            stmt = stmt.where(User.is_invited.is_(True))
        due = (await session.execute(stmt)).all()
        targets: dict[uuid.UUID, tuple[UniqueTarget, set[dt.date], set[str]]] = {}
        for target, tz, native_id in due:
            today = now.astimezone(ZoneInfo(tz)).date()
            start = max(today, target.start_date)
            if target.end_date < start or target.facility_id is None:
                continue
            dates = {
                start + dt.timedelta(days=i)
                for i in range((target.end_date - start).days + 1)
            }
            targets.setdefault(target.id, (target, dates, set()))[2].add(native_id)
        for target, dates, native_ids in list(targets.values())[:_POLL_LIMIT]:
            if target.facility_id is None:
                continue
            attempt = uuid.uuid4()
            claimed = await session.execute(
                update(UniqueTarget)
                .where(
                    UniqueTarget.id == target.id,
                    (UniqueTarget.attempt_started_at.is_(None))
                    | (UniqueTarget.attempt_started_at < threshold),
                )
                .values(
                    attempt_id=attempt, attempt_started_at=now, attempt_finished_at=None
                )
                .returning(UniqueTarget.id)
                .execution_options(synchronize_session=False)
            )
            if claimed.scalar_one_or_none() is not None:
                groups[target.kind, target.facility_id].append(
                    (target, attempt, dates, native_ids)
                )
        await session.commit()
    return groups


async def poll_offering_windows(
    database: DatabaseConfig,
    *,
    cooldown: int,
    invite_only: bool,
    direct: bool,
    app_url: str,
) -> None:
    """Poll the union of due dates once per facility and publish complete windows."""
    now = dt.datetime.now(dt.UTC)
    groups = await _claim_windows(database, now, cooldown, invite_only=invite_only)
    if not groups:
        return
    provider = RecreationGovProvider()
    try:
        for (kind, _), windows in groups.items():
            dates: dict[dt.date, set[str]] = defaultdict(set)
            for _, _, days, native_ids in windows:
                for day in days:
                    dates[day].update(native_ids)
            if kind == "wilderness_permit":
                permits = await provider.fetch_permit_dates(dates, now)
                tours = {}
            else:
                permits = {}
                tours = await provider.fetch_tour_dates(set(dates), now)
            for target, attempt, days, native_ids in windows:
                results = (
                    [
                        permits.get((day, native_id))
                        for day in sorted(days)
                        for native_id in sorted(native_ids)
                    ]
                    if kind == "wilderness_permit"
                    else [tours.get(day) for day in sorted(days)]
                )
                openings = (
                    None
                    if any(result is None for result in results)
                    else [opening for result in results for opening in result or []]
                )
                await _publish(
                    database,
                    target,
                    attempt,
                    openings,
                    invite_only=invite_only,
                    direct=direct,
                    app_url=app_url,
                    checked_zones=native_ids if kind == "wilderness_permit" else None,
                )
    finally:
        await close_provider(provider)
