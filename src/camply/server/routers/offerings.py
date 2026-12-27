"""Public discovery of verified permit zones and scheduled tours."""

from fastapi import APIRouter, Query
from sqlalchemy import or_, select

from camply.db.models import Offering, Provider
from camply.server.dependencies import SessionDep
from camply.server.schemas import OfferingItem, OfferingKind

offering_router = APIRouter(prefix="/offerings", tags=["offerings"])


@offering_router.get("")
async def list_offerings(
    session: SessionDep,
    kind: OfferingKind,
    q: str = Query(default="", max_length=200),
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[OfferingItem]:
    """Return verified offerings from enabled providers by name or facility."""
    stmt = (
        select(Offering)
        .join(Provider, Provider.id == Offering.provider_id)
        .where(
            Provider.enabled.is_(True), Offering.active.is_(True), Offering.kind == kind
        )
        .order_by(Offering.facility_name, Offering.name, Offering.id)
        .offset(offset)
        .limit(limit)
    )
    if search := q.strip():
        stmt = stmt.where(
            or_(
                Offering.name.icontains(search, autoescape=True),
                Offering.facility_name.icontains(search, autoescape=True),
            )
        )
    return [
        OfferingItem(
            offering_id=row.id,
            kind=kind,
            name=row.name,
            facility_name=row.facility_name,
            timezone=row.timezone,
            booking_url=row.booking_url,
            provider_id=row.provider_id,
            party_limit=row.party_limit,
        )
        for row in await session.scalars(stmt)
    ]
