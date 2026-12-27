"""Shared matching for published permit and tour openings."""

import datetime as dt
from zoneinfo import ZoneInfo

from camply.db.models import Offering, OpeningSnapshot, UserScan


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
