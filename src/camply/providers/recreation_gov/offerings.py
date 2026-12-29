"""Normalized Recreation.gov non-camping inventory."""

from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal

OfferingKind = Literal["wilderness_permit", "scheduled_tour"]


@dataclass(frozen=True, slots=True)
class RecreationOffering:
    """Verified provider catalog entry."""

    kind: OfferingKind
    facility_id: str
    native_id: str
    name: str
    facility_name: str
    timezone: str
    booking_url: str
    party_limit: int | None
    active: bool = True
    reservable: bool | None = None
    monitorable: bool | None = True
    check_dates: bool = False


@dataclass(frozen=True, slots=True)
class RecreationOpening:
    """Confirmed public availability for one date or departure."""

    offering_id: str
    native_key: str
    local_date: date
    remaining: int
    unit: Literal["people", "tickets"]
    starts_at: datetime | None = None
    closes_at: datetime | None = None
