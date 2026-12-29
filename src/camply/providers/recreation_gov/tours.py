"""Mammoth Cave tour public departure inventory."""

from datetime import date, datetime
from typing import Annotated
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field

from .offerings import RecreationOffering, RecreationOpening, offering_coordinates

MAMMOTH_ID = "234640"
BROADWAY_ID = "92"


class _Facility(BaseModel):
    facility_id: str
    facility_name: str
    facility_timezone: str


class _TourIdentity(BaseModel):
    tour_id: str
    facility_id: str


class _Tour(_TourIdentity):
    tour_name: str
    booking_method: str
    is_active: bool
    is_reservable: bool
    max_guests_per_reservation: int = Field(strict=True)
    tour_latitude: object = None
    tour_longitude: object = None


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


def tour_facility_id(body: object, tour_id: str) -> str:
    """Use direct tour metadata to identify its booking facility."""
    tour = _TourIdentity.model_validate(body)
    if tour.tour_id != tour_id or not (
        tour.facility_id.isascii() and tour.facility_id.isdecimal()
    ):
        raise ValueError("Unexpected tour or facility identity")
    return tour.facility_id


def parse_tour_catalog(
    facility_body: object,
    tour_body: object,
    *,
    facility_id: str = MAMMOTH_ID,
    tour_id: str = BROADWAY_ID,
) -> RecreationOffering:
    """Verify tour identity and classify the public ticket model."""
    facility = _Facility.model_validate(facility_body)
    tour = _Tour.model_validate(tour_body)
    if (
        facility.facility_id != facility_id
        or tour.facility_id != facility_id
        or tour.tour_id != tour_id
        or tour.max_guests_per_reservation < 0
    ):
        raise ValueError("Unexpected Mammoth Cave tour identity or party limit")
    active = tour.is_active
    candidate = active and tour.is_reservable and tour.booking_method == "STANDARD"
    ZoneInfo(facility.facility_timezone)
    return RecreationOffering(
        kind="scheduled_tour",
        facility_id=facility_id,
        native_id=tour_id,
        name=tour.tour_name,
        facility_name=facility.facility_name,
        timezone=facility.facility_timezone,
        booking_url=f"https://www.recreation.gov/ticket/{facility_id}/ticket/{tour_id}",
        party_limit=tour.max_guests_per_reservation or None,
        active=active,
        reservable=tour.is_reservable,
        monitorable=None if candidate else False,
        check_dates=candidate,
        coordinates=offering_coordinates(tour.tour_latitude, tour.tour_longitude),
    )


def parse_tour_day(
    body: object,
    day: date,
    now: datetime,
    *,
    facility_id: str = MAMMOTH_ID,
    tour_id: str = BROADWAY_ID,
    timezone: str = "America/Chicago",
    require_public: bool = False,
) -> list[RecreationOpening]:
    """Read public departures, optionally requiring provider capacity evidence."""
    openings, verified = read_tour_day(
        body, day, now, facility_id=facility_id, tour_id=tour_id, timezone=timezone
    )
    if require_public and not verified:
        raise ValueError("No verified public tour departures")
    return openings


def read_tour_day(
    body: object,
    day: date,
    now: datetime,
    *,
    facility_id: str = MAMMOTH_ID,
    tour_id: str = BROADWAY_ID,
    timezone: str = "America/Chicago",
) -> tuple[list[RecreationOpening], bool]:
    """Read public departures and whether the day confirms public capacity."""
    if not isinstance(body, list):
        raise ValueError("Incomplete tour facility day")
    openings = []
    seen = set()
    verified = False
    for item in body:
        if not isinstance(item, dict) or not item.get("tour_id"):
            raise ValueError("Missing tour departure identity")
        if item["tour_id"] != tour_id:
            continue
        departure = _Departure.model_validate(item)
        start = departure.tour_start_timestamp
        if (
            departure.facility_id != facility_id
            or departure.tour_date != day
            or start.utcoffset() is None
            or start.astimezone(ZoneInfo(timezone)).date() != day
            or not departure.schedule_id
            or departure.schedule_id in seen
        ):
            raise ValueError("Inconsistent tour departure")
        seen.add(departure.schedule_id)
        capacity = _public_capacity(departure, now)
        if capacity is None:
            continue
        remaining, closes_at = capacity
        verified = True
        if remaining:
            openings.append(
                RecreationOpening(
                    offering_id=departure.tour_id,
                    native_key=departure.schedule_id,
                    local_date=departure.tour_date,
                    remaining=remaining,
                    unit="tickets",
                    starts_at=start,
                    closes_at=closes_at,
                )
            )
    return openings, verified


def _public_capacity(
    departure: _Departure, now: datetime
) -> tuple[int, datetime] | None:
    """Return verified capacity in a current public booking window."""
    start = departure.tour_start_timestamp
    if start <= now or departure.status == "CLOSED":
        return None
    if departure.status != "OPEN":
        raise ValueError("Unknown tour departure status")
    window = (departure.booking_windows or {}).get("PRIMARY")
    if (
        window is None
        or window.open_timestamp.utcoffset() is None
        or window.close_timestamp.utcoffset() is None
        or window.close_timestamp < window.open_timestamp
    ):
        raise ValueError("Unverified tour booking window")
    if not window.open_timestamp <= now < window.close_timestamp:
        return None
    inventory = (departure.inventory_count or {}).get("ANY")
    reserved = (departure.reservation_count or {}).get("ANY")
    if inventory is None or reserved is None or not 0 <= reserved <= inventory:
        raise ValueError("Unverified tour public inventory")
    return inventory - reserved, window.close_timestamp
