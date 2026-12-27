"""Prepare current matching alerts consistently for both execution runtimes."""

import datetime as dt

from camply.db.availability import matches_scan_filters, matching_available_dates
from camply.db.models import UniqueTarget, UserScan
from camply.worker.notifications.base import NotificationDTO


def matching_opening(
    payload: NotificationDTO, scan: UserScan, target: UniqueTarget, today: dt.date
) -> NotificationDTO | None:
    """Retain only unexpired nights in qualifying stays under current preferences."""
    if payload.metadata.get("target_id", str(target.id)) != str(target.id):
        return None
    dates = sorted(
        {
            value
            for value in payload.metadata["available_dates"]
            if max(today, target.start_date)
            <= dt.date.fromisoformat(value)
            < target.end_date
        }
    )
    if not matches_scan_filters(
        dates,
        campsite_type=payload.metadata.get("campsite_type"),
        is_electric=payload.metadata.get("is_electric"),
        is_accessible=payload.metadata.get("is_accessible"),
        max_vehicle_length=payload.metadata.get("max_vehicle_length"),
        scan=scan,
    ):
        return None
    dates = matching_available_dates(
        dates,
        min_stay_length=scan.min_stay_length or 1,
        allowed_weekdays=scan.allowed_weekdays,
    )
    return payload.model_copy(
        update={
            "start_date": dt.date.fromisoformat(dates[0]),
            "end_date": dt.date.fromisoformat(dates[-1]) + dt.timedelta(days=1),
            "metadata": {
                **payload.metadata,
                "available_dates": dates,
                "target_id": str(target.id),
            },
        }
    )


_EN_DASH = "\u2013"


def format_date_range(start_date: dt.date, end_date: dt.date) -> str:
    """Format a date range compactly for notification copy."""
    if start_date == end_date:
        return f"{start_date.strftime('%b')} {start_date.day}"
    if start_date.year != end_date.year:
        return (
            f"{start_date.strftime('%b')} {start_date.day}, {start_date.year}"
            f"{_EN_DASH}{end_date.strftime('%b')} {end_date.day}, {end_date.year}"
        )
    if start_date.month == end_date.month:
        return f"{start_date.strftime('%b')} {start_date.day}{_EN_DASH}{end_date.day}"
    return (
        f"{start_date.strftime('%b')} {start_date.day}"
        f"{_EN_DASH}{end_date.strftime('%b')} {end_date.day}"
    )


def summarize_openings(
    openings: list[NotificationDTO],
    scan: UserScan,
    target: UniqueTarget,
    *,
    app_url: str,
) -> NotificationDTO:
    """Summarize a scan's new matching sites and retain snapshots for revalidation."""
    count = len(openings)
    park_name = openings[0].park_name
    date_range = format_date_range(target.start_date, target.end_date)
    metadata: dict[str, object] = {
        "scan_id": str(scan.id),
        "target_id": str(target.id),
        "new_campsite_count": count,
        "openings": [opening.model_dump(mode="json") for opening in openings],
    }
    if count == 1:
        # A single opening can deep-link to its campsite; summaries never can.
        for key in ("campground_id", "campsite_id"):
            value = openings[0].metadata.get(key)
            if isinstance(value, str) and value.strip():
                metadata[key] = value.strip()
    return NotificationDTO(
        title=f"{count} new campsite{'s' if count != 1 else ''}: {park_name}",
        message=f"{count} campsite{'s' if count != 1 else ''} available · {date_range}",
        booking_url=f"{app_url.rstrip('/')}/dashboard/scans/{scan.id}#results",
        url_title="View campsites",
        park_name=park_name,
        campsite_name="",
        start_date=target.start_date,
        end_date=target.end_date,
        metadata=metadata,
    )
