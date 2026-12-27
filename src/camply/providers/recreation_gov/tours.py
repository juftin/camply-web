"""Mammoth Cave Broadway Tour public departure inventory."""

from datetime import date, datetime
from typing import Annotated
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field

from .offerings import RecreationOffering, RecreationOpening

MAMMOTH_ID = "234640"
BROADWAY_ID = "92"
MAMMOTH_TIMEZONE = "America/Chicago"


class _Facility(BaseModel):
    facility_id: str
    facility_name: str
    facility_timezone: str


class _Tour(BaseModel):
    tour_id: str
    tour_name: str
    facility_id: str
    booking_method: str
    is_active: bool
    is_reservable: bool
    max_guests_per_reservation: int = Field(strict=True)


class _BookingWindow(BaseModel):
    open_timestamp: datetime
    close_timestamp: datetime


class _Departure(BaseModel):
    facility_id: str
    tour_id: str
    schedule_id: str
    status: str
    tour_date: date
    tour_start_timestamp: datetime
    booking_windows: dict[str, _BookingWindow] | None = None
    inventory_count: dict[str, Annotated[int, Field(strict=True)]] | None = None
    reservation_count: dict[str, Annotated[int, Field(strict=True)]] | None = None


def parse_tour_catalog(facility_body: object, tour_body: object) -> RecreationOffering:
    """Verify Broadway against the facility and direct tour metadata."""
    facility = _Facility.model_validate(facility_body)
    tour = _Tour.model_validate(tour_body)
    if (
        facility.facility_id != MAMMOTH_ID
        or facility.facility_timezone != MAMMOTH_TIMEZONE
        or tour.facility_id != MAMMOTH_ID
        or tour.tour_id != BROADWAY_ID
        or tour.max_guests_per_reservation < 0
    ):
        raise ValueError("Unexpected Mammoth Cave tour identity or party limit")
    active = tour.is_active and tour.is_reservable
    if active and tour.booking_method != "STANDARD":
        raise ValueError("Unverified Broadway Tour booking method")
    return RecreationOffering(
        kind="scheduled_tour",
        facility_id=MAMMOTH_ID,
        native_id=BROADWAY_ID,
        name=tour.tour_name,
        facility_name=facility.facility_name,
        timezone=facility.facility_timezone,
        booking_url=f"https://www.recreation.gov/ticket/{MAMMOTH_ID}/ticket/{BROADWAY_ID}",
        party_limit=tour.max_guests_per_reservation or None,
        active=active,
    )


def parse_tour_day(body: object, day: date, now: datetime) -> list[RecreationOpening]:
    """Read one complete facility day and retain eligible Broadway departures."""
    if not isinstance(body, list):
        raise ValueError("Incomplete Mammoth Cave facility day")
    openings = []
    seen = set()
    for item in body:
        if not isinstance(item, dict) or not item.get("tour_id"):
            raise ValueError("Missing Mammoth Cave departure identity")
        if item["tour_id"] != BROADWAY_ID:
            continue
        departure = _Departure.model_validate(item)
        start = departure.tour_start_timestamp
        if (
            departure.facility_id != MAMMOTH_ID
            or departure.tour_date != day
            or start.utcoffset() is None
            or start.astimezone(ZoneInfo(MAMMOTH_TIMEZONE)).date() != day
            or not departure.schedule_id
            or departure.schedule_id in seen
        ):
            raise ValueError("Inconsistent Broadway Tour departure")
        seen.add(departure.schedule_id)
        opening = _public_opening(departure, now)
        if opening is not None:
            openings.append(opening)
    return openings


def _public_opening(departure: _Departure, now: datetime) -> RecreationOpening | None:
    start = departure.tour_start_timestamp
    if start <= now or departure.status == "CLOSED":
        return None
    if departure.status != "OPEN":
        raise ValueError("Unknown Broadway Tour departure status")
    window = (departure.booking_windows or {}).get("PRIMARY")
    if (
        window is None
        or window.open_timestamp.utcoffset() is None
        or window.close_timestamp.utcoffset() is None
        or window.close_timestamp < window.open_timestamp
    ):
        raise ValueError("Unverified Broadway Tour booking window")
    if not window.open_timestamp <= now < window.close_timestamp:
        return None
    inventory = (departure.inventory_count or {}).get("ANY")
    reserved = (departure.reservation_count or {}).get("ANY")
    if inventory is None or reserved is None or not 0 <= reserved <= inventory:
        raise ValueError("Unverified Broadway Tour public inventory")
    if inventory == reserved:
        return None
    return RecreationOpening(
        offering_id=BROADWAY_ID,
        native_key=departure.schedule_id,
        local_date=departure.tour_date,
        remaining=inventory - reserved,
        unit="tickets",
        starts_at=start,
        closes_at=window.close_timestamp,
    )
