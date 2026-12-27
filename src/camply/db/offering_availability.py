"""Shared matching for published permit and tour openings."""

import datetime as dt
import uuid
from zoneinfo import ZoneInfo

from sqlalchemy import and_, select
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


async def read_offering_snapshot(
    session: AsyncSession, target_id: uuid.UUID, offering_id: uuid.UUID
) -> tuple[OfferingCheck | None, list[OpeningSnapshot]]:
    """Read check status and openings with one database statement."""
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
            .where(
                OfferingCheck.target_id == target_id,
                OfferingCheck.offering_id == offering_id,
            )
            .order_by(
                OpeningSnapshot.local_date,
                OpeningSnapshot.starts_at,
                OpeningSnapshot.native_key,
            )
            .execution_options(populate_existing=True)
        )
    ).all()
    return (
        (rows[0][0], [opening for _, opening in rows if opening is not None])
        if rows
        else (None, [])
    )
