"""Desolation Wilderness public overnight zone inventory."""

from calendar import monthrange
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field, ValidationError

from .offerings import RecreationOffering, RecreationOpening, offering_coordinates

DESOLATION_ID = "233261"
DESOLATION_TIMEZONE = "America/Los_Angeles"
_NON_QUOTA_SENTINEL = 900_000


class _Division(BaseModel):
    id: str
    permit_id: str
    name: str
    type: str | None = None
    is_active: bool
    is_hidden: bool
    is_lottery_option: bool
    is_accessible_as_child_only: bool
    latitude: object = None
    longitude: object = None


class _Catalog(BaseModel):
    id: str
    name: str
    time_zone: str
    divisions: dict[str, object]


class _CatalogResponse(BaseModel):
    payload: _Catalog


class _Quota(BaseModel):
    total: int = Field(strict=True)
    remaining: int = Field(strict=True)
    show_walkup: bool
    is_secret_quota: bool


class _DivisionAvailability(BaseModel):
    division_id: str
    quota_type_maps: dict[str, object]


class _Availability(BaseModel):
    permit_id: str
    availability: dict[str, object]


class _AvailabilityResponse(BaseModel):
    payload: _Availability


def parse_permit_catalog(
    body: object, facility_id: str = DESOLATION_ID
) -> list[RecreationOffering]:
    """Normalize public divisions while preserving the Desolation profile."""
    catalog = _CatalogResponse.model_validate(body).payload
    if catalog.id != facility_id:
        raise ValueError("Unexpected permit catalog identity")
    ZoneInfo(catalog.time_zone)
    if not catalog.divisions:
        raise ValueError("Incomplete permit division catalog")
    offerings = []
    for native_id, raw in catalog.divisions.items():
        try:
            division = _Division.model_validate(raw)
        except ValidationError:
            continue
        if division.id != native_id or division.permit_id != facility_id:
            continue
        public = (
            division.is_active
            and not division.is_hidden
            and not division.is_accessible_as_child_only
        )
        offerings.append(
            RecreationOffering(
                kind="wilderness_permit",
                facility_id=facility_id,
                native_id=native_id,
                name=division.name,
                facility_name=catalog.name,
                timezone=catalog.time_zone,
                booking_url=f"https://www.recreation.gov/permits/{facility_id}/registration/detailed-availability",
                party_limit=12 if facility_id == DESOLATION_ID else None,
                active=public,
                coordinates=offering_coordinates(division.latitude, division.longitude),
                monitorable=(
                    None
                    if public
                    and not division.is_lottery_option
                    and facility_id == DESOLATION_ID
                    and division.type is None
                    else public
                    and not division.is_lottery_option
                    and (
                        facility_id != DESOLATION_ID
                        or division.type == "Destination Zone"
                    )
                ),
            )
        )
    return offerings


def desolation_permit_in_season(day: date) -> bool:
    """Check whether a date falls within the Desolation Wilderness quota season.

    Parameters
    ----------
    day : date
        Local calendar date to evaluate.

    Returns
    -------
    bool
        ``True`` from the Friday before Memorial Day through September 30.
    """
    last_of_may = date(day.year, 5, 31)
    memorial_day = last_of_may - timedelta(days=last_of_may.weekday())
    first_quota_day = memorial_day - timedelta(days=3)
    return first_quota_day <= day <= date(day.year, 9, 30)


def permit_day_eligible(day: date, now: datetime) -> bool:
    """Check the published seasonal and six-month advance booking boundaries."""
    today = now.astimezone(ZoneInfo(DESOLATION_TIMEZONE)).date()
    year_delta, month = divmod(today.month + 5, 12)
    year = today.year + year_delta
    last_bookable = date(
        year, month + 1, min(today.day, monthrange(year, month + 1)[1])
    )
    return desolation_permit_in_season(day) and today <= day <= last_bookable


def parse_permit_day(
    body: object,
    division_ids: set[str],
    day: date,
    now: datetime,
    facility_id: str = DESOLATION_ID,
    *,
    require_public: bool = False,
) -> list[RecreationOpening]:
    """Read finite member quota without interpreting missing data as sold out."""
    if facility_id == DESOLATION_ID and not permit_day_eligible(day, now):
        return []
    availability = _AvailabilityResponse.model_validate(body).payload
    if availability.permit_id != facility_id:
        raise ValueError("Unexpected permit availability identity")
    openings = []
    for division_id in sorted(division_ids):
        division = _DivisionAvailability.model_validate(
            availability.availability.get(division_id)
        )
        if division.division_id != division_id:
            raise ValueError("Missing permit division availability")
        quota = _member_quota(division, day)
        if quota.show_walkup or quota.is_secret_quota:
            if require_public:
                raise ValueError("Permit division has no public quota")
            continue
        if not 0 <= quota.remaining <= quota.total < _NON_QUOTA_SENTINEL:
            raise ValueError("Unverified permit member quota")
        if quota.remaining:
            openings.append(
                RecreationOpening(
                    offering_id=division_id,
                    native_key=day.isoformat(),
                    local_date=day,
                    remaining=quota.remaining,
                    unit="people",
                )
            )
    return openings


def _member_quota(division: _DivisionAvailability, day: date) -> _Quota:
    """Validate only the member quota for the requested date."""
    member_quotas = division.quota_type_maps.get("QuotaUsageByMember")
    if not isinstance(member_quotas, dict):
        raise ValueError("Missing permit member quota")
    quotas = [
        quota
        for stamp, quota in member_quotas.items()
        if isinstance(stamp, str)
        and stamp[:10] == day.isoformat()
        and datetime.fromisoformat(stamp).date() == day
    ]
    if len(quotas) != 1:
        raise ValueError("Missing or ambiguous permit member quota")
    return _Quota.model_validate(quotas[0])
