"""Normalized Recreation.gov non-camping inventory."""

import math
from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal

from camply.db.search_bounds import MAX_LATITUDE, MAX_LONGITUDE

OfferingKind = Literal["wilderness_permit", "scheduled_tour"]

_EARTH_RADIUS_KM = 6371.0
MAX_OFFERING_PARENT_DISTANCE_KM = 500.0
"""Maximum plausible distance between a permit division/tour and its parent."""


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
        malformed, out of range, or using a zero coordinate placeholder.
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
    if abs(lat) <= MAX_LATITUDE and abs(lon) <= MAX_LONGITUDE and lat != 0 and lon != 0:
        return lat, lon
    return None


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute great-circle distance in kilometers between two coordinate pairs."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * _EARTH_RADIUS_KM * math.asin(min(1.0, math.sqrt(a)))


def valid_child_coordinates(
    coordinates: tuple[float, float] | None,
    parent: tuple[float, float] | None,
    *,
    max_distance_km: float = MAX_OFFERING_PARENT_DISTANCE_KM,
) -> tuple[float, float] | None:
    """Discard child offering coordinates that are implausibly far from their parent.

    Parameters
    ----------
    coordinates : tuple[float, float] | None
        Validated ``(latitude, longitude)`` pair from a division or tour detail payload.
    parent : tuple[float, float] | None
        Validated ``(latitude, longitude)`` pair from the parent permit or ticket venue.
    max_distance_km : float, optional
        Maximum allowed great-circle distance in kilometers.

    Returns
    -------
    tuple[float, float] | None
        ``coordinates`` when plausible or when no parent location is available,
        otherwise ``None`` so discovery falls back to the parent location.
    """
    if coordinates is None or parent is None:
        return coordinates
    if (
        _haversine_km(coordinates[0], coordinates[1], parent[0], parent[1])
        > max_distance_km
    ):
        return None
    return coordinates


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
