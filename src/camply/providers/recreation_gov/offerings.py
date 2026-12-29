"""Normalized Recreation.gov non-camping inventory."""

from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal

from camply.db.search_bounds import MAX_LATITUDE, MAX_LONGITUDE

OfferingKind = Literal["wilderness_permit", "scheduled_tour"]


def offering_coordinates(
    latitude: object, longitude: object
) -> tuple[float, float] | None:
    """Normalize provider coordinate values into a validated pair.

    Parameters
    ----------
    latitude : object
        Raw latitude value from a provider payload.
    longitude : object
        Raw longitude value from a provider payload.

    Returns
    -------
    tuple[float, float] | None
        Validated ``(latitude, longitude)`` floats, or ``None`` when missing,
        malformed, out of range, or equal to the ``(0, 0)`` placeholder.
    """
    if (
        isinstance(latitude, bool)
        or isinstance(longitude, bool)
        or not isinstance(latitude, (str, int, float))
        or not isinstance(longitude, (str, int, float))
    ):
        return None
    try:
        lat, lon = float(latitude), float(longitude)
    except (ValueError, OverflowError):
        return None
    if abs(lat) <= MAX_LATITUDE and abs(lon) <= MAX_LONGITUDE and (lat, lon) != (0, 0):
        return lat, lon
    return None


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
    coordinates: tuple[float, float] | None = None
    recreation_area_id: str | None = None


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
