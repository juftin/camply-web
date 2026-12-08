"""
Shared eligibility utilities for campsite scanning.

Effective scanning eligibility is User.scanning_enabled AND UserScan.is_active.
"""

from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING, Literal

from sqlalchemy import and_
from sqlalchemy.sql.elements import ColumnElement

if TYPE_CHECKING:
    from camply.db.models.user_scans import UserScan
    from camply.db.models.users import User


ScanStatus = Literal["active", "paused", "expired"]


def utc_today() -> dt.date:
    """Return the current UTC date used for scan checkout."""
    return dt.datetime.now(dt.timezone.utc).date()


def scan_has_expired(end_date: dt.date) -> bool:
    """Check whether the exclusive checkout date has arrived."""
    return end_date <= utc_today()


def scan_lifecycle_status(end_date: dt.date, *, is_active: bool) -> ScanStatus:
    """Resolve the scan lifecycle from checkout and the saved monitoring preference."""
    if scan_has_expired(end_date):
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
