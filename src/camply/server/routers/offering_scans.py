"""Saved scan state and responses for permit zones and scheduled tours."""

import datetime as dt
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from camply.db.coverage import definition_hash, get_or_create_offering_target
from camply.db.data.providers import RecreationDotGov
from camply.db.eligibility import ScanStatus
from camply.db.models import (
    NotificationOutbox,
    Offering,
    Provider,
    UserScan,
)
from camply.db.offering_availability import opening_matches, read_offering_snapshot
from camply.providers.recreation_gov.provider import RecreationGovProvider
from camply.server.schemas import (
    OfferingOpeningItem,
    OfferingScanCreateRequest,
    OfferingScanResponse,
    PermitOpeningItem,
    ScanUpdateRequest,
    TourOpeningItem,
)

_PILOT_WINDOW_DAYS = 7
_EDIT_FIELDS = {
    "destination_type",
    "offering_id",
    "party_size",
    "start_date",
    "end_date",
}
_ALLOWED_FIELDS = _EDIT_FIELDS | {"row_version", "is_active"}


async def assign_offering(
    session: AsyncSession, scan: UserScan, body: OfferingScanCreateRequest
) -> None:
    """Validate the requested offering and attach its shared facility window."""
    offering = await session.scalar(
        select(Offering)
        .join(Provider, Provider.id == Offering.provider_id)
        .where(
            Offering.id == body.offering_id,
            Offering.kind == body.destination_type,
            Offering.active.is_(True),
            (Offering.monitorable.is_(True) | Offering.check_dates.is_(True)),
            Provider.enabled.is_(True),
        )
        .with_for_update(of=Offering)
    )
    if offering is None:
        raise HTTPException(422, "Choose a permit or tour that supports monitoring")
    if not 1 <= (body.end_date - body.start_date).days + 1 <= _PILOT_WINDOW_DAYS:
        raise HTTPException(422, "Select one to seven inclusive dates")
    now = dt.datetime.now(dt.UTC)
    today = now.astimezone(ZoneInfo(offering.timezone)).date()
    if body.end_date < today:
        raise HTTPException(
            422, "Select a date window that includes today or a future date"
        )
    if offering.party_limit is not None and body.party_size > offering.party_limit:
        raise HTTPException(
            422, f"This offering supports up to {offering.party_limit} people"
        )
    if not offering.monitorable:
        await _qualify_offering_dates(
            session, offering, max(today, body.start_date), body.end_date, now
        )
    target = await get_or_create_offering_target(
        session, offering, body.start_date, body.end_date
    )
    value = definition_hash(
        provider_id=offering.provider_id,
        destination_type=body.destination_type,
        destination_id=f"{offering.id}:{body.party_size}",
        start_date=body.start_date,
        end_date=body.end_date,
    )
    if scan.definition_hash and scan.definition_hash != value:
        scan.definition_revision += 1
    scan.definition_hash = value
    scan.provider_id = offering.provider_id
    scan.destination_type = body.destination_type
    scan.destination_name = offering.name
    scan.offering_id = offering.id
    scan.party_size = body.party_size
    scan.target_id = target.id
    scan.start_date = body.start_date
    scan.end_date = body.end_date


async def _qualify_offering_dates(
    session: AsyncSession,
    offering: Offering,
    start: dt.date,
    end: dt.date,
    now: dt.datetime,
) -> None:
    """Enable a watch when a requested day confirms public quota or capacity."""
    message = "Monitoring could not be verified for these dates. Try other dates or check Recreation.gov."
    if offering.provider_id != RecreationDotGov.id:
        raise HTTPException(422, message)
    provider = RecreationGovProvider()
    days = {
        start + dt.timedelta(days=i): {offering.native_id}
        for i in range((end - start).days + 1)
    }
    async with provider.async_client:
        if offering.kind == "scheduled_tour":
            evidence = await provider.fetch_tour_dates(
                days,
                now,
                facility_id=offering.facility_id,
                timezone=offering.timezone,
                require_public=True,
            )
        else:
            evidence = await provider.fetch_permit_dates(
                days,
                now,
                facility_id=offering.facility_id,
                require_public=True,
            )
    if not any(rows is not None for rows in evidence.values()):
        raise HTTPException(422, message)
    promoted = await session.scalar(
        update(Offering)
        .where(
            Offering.id == offering.id,
            Offering.active.is_(True),
            Offering.check_dates.is_(True) | Offering.monitorable.is_(True),
        )
        .values(monitorable=True, check_dates=False)
        .returning(Offering.id)
    )
    if promoted is None:
        raise HTTPException(422, message)


async def edit_offering(
    session: AsyncSession, scan: UserScan, body: ScanUpdateRequest
) -> None:
    """Edit criteria or activation without reviving alerts invalidated by pause."""
    if body.model_fields_set - _ALLOWED_FIELDS:
        raise HTTPException(
            422, "Campground fields do not apply to permit or tour scans"
        )
    kind = scan.destination_type
    if kind not in ("wilderness_permit", "scheduled_tour") or (
        body.destination_type is not None and body.destination_type != kind
    ):
        raise HTTPException(422, "Choose an offering of the same inventory type")
    if any(
        getattr(body, field) is None for field in body.model_fields_set & _EDIT_FIELDS
    ):
        raise HTTPException(422, "Supply a value for each edited scan field")
    offering_id = body.offering_id or scan.offering_id
    party_size = body.party_size or scan.party_size
    if offering_id is None or party_size is None:
        raise HTTPException(422, "Choose an offering and a positive party size")
    old_revision = scan.definition_revision
    if body.model_fields_set & _EDIT_FIELDS or (
        body.is_active is True and not scan.is_active
    ):
        await assign_offering(
            session,
            scan,
            OfferingScanCreateRequest(
                destination_type=kind,
                offering_id=offering_id,
                party_size=party_size,
                start_date=body.start_date or scan.start_date,
                end_date=body.end_date or scan.end_date,
            ),
        )
    if body.is_active is False and scan.is_active:
        # Invalidate even leased deliveries that could be recovered after resume.
        if scan.observed_definition_revision == scan.definition_revision:
            scan.observed_definition_revision = scan.definition_revision + 1
        scan.definition_revision += 1
    if body.is_active is not None:
        scan.is_active = body.is_active
    scan.row_version += 1
    if not scan.is_active or scan.definition_revision != old_revision:
        await session.execute(
            update(NotificationOutbox)
            .where(
                NotificationOutbox.scan_id == scan.id,
                NotificationOutbox.status.in_(["pending", "retry"]),
            )
            .values(
                status="skipped",
                finished_at=dt.datetime.now(dt.UTC),
                error_category="scan_edited",
            )
        )


async def offering_response(
    session: AsyncSession, scan: UserScan
) -> tuple[OfferingScanResponse, list[OfferingOpeningItem]]:
    """Load the saved scan, including last known matches after a failed check."""
    offering = (
        await session.get(Offering, scan.offering_id) if scan.offering_id else None
    )
    provider = await session.get(Provider, scan.provider_id)
    active = bool(
        offering
        and offering.active
        and offering.monitorable
        and provider
        and provider.enabled
    )
    now = dt.datetime.now(dt.UTC)
    check, rows = (
        await read_offering_snapshot(session, scan.target_id, offering.id)
        if offering and scan.target_id and active
        else (None, [])
    )
    stale = bool(check and check.failed)
    matches = []
    if offering:
        for row in rows:
            if row.unit not in ("people", "tickets") or not opening_matches(
                row, offering, scan, now
            ):
                continue
            fields = {
                "opening_id": row.native_key,
                "offering_id": offering.id,
                "local_date": row.local_date,
                "remaining": row.remaining,
                "booking_url": offering.booking_url,
                "timezone": offering.timezone,
                "is_stale": stale,
            }
            if row.unit == "people":
                matches.append(
                    PermitOpeningItem.model_validate({**fields, "unit": "people"})
                )
            elif row.starts_at:
                matches.append(
                    TourOpeningItem.model_validate(
                        {**fields, "unit": "tickets", "starts_at": row.starts_at}
                    )
                )
    last_check = check.last_checked_at if check else None
    check_status = (
        "retired"
        if not active
        else "paused"
        if not scan.is_active
        else "failed"
        if stale
        else "success"
        if last_check
        else "pending"
    )
    timezone = ZoneInfo(offering.timezone) if offering else dt.UTC
    lifecycle: ScanStatus = (
        "expired"
        if scan.end_date < now.astimezone(timezone).date()
        else "active"
        if scan.is_active
        else "paused"
    )
    kind = scan.destination_type
    if (
        kind not in ("wilderness_permit", "scheduled_tour")
        or scan.offering_id is None
        or scan.party_size is None
    ):
        raise ValueError("Invalid saved offering scan")
    return OfferingScanResponse(
        id=scan.id,
        provider_id=scan.provider_id,
        destination_type=kind,
        destination_name=offering.name if offering else scan.destination_name,
        campground_id=None,
        campground_name=None,
        offering_id=scan.offering_id,
        party_size=scan.party_size,
        check_status=check_status,
        destination_available=active,
        eligible_campground_count=0,
        row_version=scan.row_version,
        start_date=scan.start_date,
        end_date=scan.end_date,
        status=lifecycle,
        is_active=scan.is_active,
        min_stay_length=1,
        require_electric=False,
        last_checked_at=last_check,
        found_count=len(matches),
        created_at=scan.created_at,
    ), matches
