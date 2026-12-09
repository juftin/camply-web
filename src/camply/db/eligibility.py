"""
Shared eligibility utilities for campsite scanning.

Effective scanning eligibility is User.scanning_enabled AND UserScan.is_active.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from functools import lru_cache
from typing import TYPE_CHECKING, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import tzfpy
from sqlalchemy import and_
from sqlalchemy.sql.elements import ColumnElement

if TYPE_CHECKING:
    from camply.db.models.user_scans import UserScan
    from camply.db.models.users import User


ScanStatus = Literal["active", "paused", "expired"]

# Fallback timezone (UTC-12) so scans without coordinates never expire early.
ANYWHERE_ON_EARTH = dt.timezone(dt.timedelta(hours=-12))
_MAX_LATITUDE = 90.0
_MAX_LONGITUDE = 180.0


def utc_now() -> dt.datetime:
    """Return the current UTC timestamp used for scan expiration checks."""
    return dt.datetime.now(dt.timezone.utc)


def utc_today() -> dt.date:
    """Return the current UTC date."""
    return utc_now().date()


def earliest_unexpired_date(*, now: dt.datetime | None = None) -> dt.date:
    """Return the Anywhere-on-Earth (UTC-12) date for coarse SQL pre-filtering.

    Any target with ``end_date <= earliest_unexpired_date()`` has already passed
    its checkout midnight in every timezone on Earth.
    """
    current = utc_now() if now is None else now
    return current.astimezone(ANYWHERE_ON_EARTH).date()


@lru_cache(maxsize=4096)
def resolve_timezone(
    latitude: float | None,
    longitude: float | None,
) -> dt.tzinfo:
    """Resolve an IANA timezone from campground coordinates, falling back to AoE."""
    if (
        not isinstance(latitude, (int, float))
        or isinstance(latitude, bool)
        or not isinstance(longitude, (int, float))
        or isinstance(longitude, bool)
        or not (
            -_MAX_LATITUDE <= latitude <= _MAX_LATITUDE
            and -_MAX_LONGITUDE <= longitude <= _MAX_LONGITUDE
        )
        or (latitude == 0.0 and longitude == 0.0)
    ):
        return ANYWHERE_ON_EARTH
    tz_name = tzfpy.get_tz(longitude, latitude)
    if not tz_name:
        return ANYWHERE_ON_EARTH
    try:
        return ZoneInfo(tz_name)
    except ZoneInfoNotFoundError:
        return ANYWHERE_ON_EARTH


def scan_timezone(
    coordinates: Sequence[tuple[float | None, float | None]],
    *,
    now: dt.datetime | None = None,
) -> dt.tzinfo:
    """Resolve the effective timezone across one or more destination coordinates.

    When multiple campgrounds span timezones, picks the timezone with the smallest
    UTC offset at ``now`` (latest local midnight) so no campground expires early.
    Falls back to Anywhere-on-Earth (UTC-12) when no valid coordinates exist.
    """
    current = utc_now() if now is None else now
    resolved = [
        tz
        for lat, lng in coordinates
        if (tz := resolve_timezone(lat, lng)) is not ANYWHERE_ON_EARTH
    ]
    if not resolved:
        return ANYWHERE_ON_EARTH
    return min(
        resolved,
        key=lambda tz: current.astimezone(tz).utcoffset() or dt.timedelta(0),
    )


def local_today(
    *,
    tz: dt.tzinfo | None = None,
    latitude: float | None = None,
    longitude: float | None = None,
    now: dt.datetime | None = None,
) -> dt.date:
    """Return the current calendar date in the destination timezone."""
    current = utc_now() if now is None else now
    effective_tz = tz if tz is not None else resolve_timezone(latitude, longitude)
    return current.astimezone(effective_tz).date()


def scan_has_expired(
    end_date: dt.date,
    *,
    tz: dt.tzinfo | None = None,
    latitude: float | None = None,
    longitude: float | None = None,
    now: dt.datetime | None = None,
) -> bool:
    """Check whether the exclusive checkout date has arrived in the destination timezone."""
    return end_date <= local_today(
        tz=tz, latitude=latitude, longitude=longitude, now=now
    )


def scan_lifecycle_status(
    end_date: dt.date,
    *,
    is_active: bool,
    tz: dt.tzinfo | None = None,
    latitude: float | None = None,
    longitude: float | None = None,
    now: dt.datetime | None = None,
) -> ScanStatus:
    """Resolve the scan lifecycle from local checkout and saved monitoring preference."""
    if scan_has_expired(
        end_date, tz=tz, latitude=latitude, longitude=longitude, now=now
    ):
        return "expired"
    return "active" if is_active else "paused"


def is_scan_eligible(scanning_enabled: bool, is_active: bool) -> bool:
    """Check whether a user scan is effectively eligible for scanning."""
    return bool(scanning_enabled and is_active)


def is_user_scan_eligible(user: User, scan: UserScan) -> bool:
    """Check whether a user and scan combination is effectively eligible."""
    return is_scan_eligible(user.scanning_enabled, scan.is_active)


def eligible_scan_condition() -> ColumnElement[bool]:
    """Return the SQLAlchemy expression for effective scanning eligibility."""
    from camply.db.models.user_scans import UserScan
    from camply.db.models.users import User

    return and_(
        User.scanning_enabled.is_(True),
        UserScan.is_active.is_(True),
    )
