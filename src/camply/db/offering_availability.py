"""Shared matching for published permit and tour openings."""

import datetime as dt
import uuid
from zoneinfo import ZoneInfo

from sqlalchemy import and_, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from camply.db.models import Offering, OfferingCheck, OpeningSnapshot, UserScan


def opening_matches(
    opening: OpeningSnapshot, offering: Offering, scan: UserScan, now: dt.datetime
) -> bool:
    """Compare only compatible offering, calendar, and party-size criteria."""
    if (
        not offering.active
        or scan.offering_id != offering.id
        or opening.offering_id != offering.id
        or scan.party_size is None
        or opening.remaining < scan.party_size
        or (offering.party_limit is not None and scan.party_size > offering.party_limit)
    ):
        return False
    today = now.astimezone(ZoneInfo(offering.timezone)).date()
    return (
        max(today, scan.start_date) <= opening.local_date <= scan.end_date
        and (
            not opening.starts_at or dt.datetime.fromisoformat(opening.starts_at) > now
        )
        and (
            not opening.closes_at or dt.datetime.fromisoformat(opening.closes_at) > now
        )
    )


OfferingSnapshot = tuple[OfferingCheck | None, list[OpeningSnapshot]]


async def read_offering_snapshots(
    session: AsyncSession, keys: set[tuple[uuid.UUID, uuid.UUID]]
) -> dict[tuple[uuid.UUID, uuid.UUID], OfferingSnapshot]:
    """Read each check and its openings together in one database statement."""
    if not keys:
        return {}
    rows = (
        await session.execute(
            select(OfferingCheck, OpeningSnapshot)
            .outerjoin(
                OpeningSnapshot,
                and_(
                    OpeningSnapshot.target_id == OfferingCheck.target_id,
                    OpeningSnapshot.offering_id == OfferingCheck.offering_id,
                ),
            )
            .where(tuple_(OfferingCheck.target_id, OfferingCheck.offering_id).in_(keys))
            .order_by(
                OpeningSnapshot.local_date,
                OpeningSnapshot.starts_at,
                OpeningSnapshot.native_key,
            )
            .execution_options(populate_existing=True)
        )
    ).all()
    snapshots: dict[tuple[uuid.UUID, uuid.UUID], OfferingSnapshot] = {}
    for check, opening in rows:
        snapshot = snapshots.setdefault(
            (check.target_id, check.offering_id), (check, [])
        )
        if opening is not None:
            snapshot[1].append(opening)
    return snapshots


async def read_offering_snapshot(
    session: AsyncSession, target_id: uuid.UUID, offering_id: uuid.UUID
) -> OfferingSnapshot:
    """Read one check and its openings."""
    key = (target_id, offering_id)
    return (await read_offering_snapshots(session, {key})).get(key, (None, []))
