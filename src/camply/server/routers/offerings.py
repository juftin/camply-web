"""Public discovery of permit and tour listings."""

from datetime import datetime
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Query, Response
from pydantic import TypeAdapter
from sqlalchemy import func, or_, select

from camply.db.data.providers import RecreationDotGov
from camply.db.models import Offering, Provider
from camply.providers.recreation_gov.permits import (
    DESOLATION_ID,
    DESOLATION_TIMEZONE,
    desolation_permit_in_season,
)
from camply.server.dependencies import SessionDep
from camply.server.schemas import OfferingItem, OfferingKind
from camply.server.services.search_cache import (
    PUBLIC_CATALOG_CACHE_CONTROL,
    cached_search,
)

offering_router = APIRouter(prefix="/offerings", tags=["offerings"])
MAX_OFFERINGS_OFFSET = 50_000

_OFFERING_LIST_ADAPTER: TypeAdapter[list[OfferingItem]] = TypeAdapter(
    list[OfferingItem]
)


@offering_router.get("")
async def list_offerings(
    response: Response,
    session: SessionDep,
    kind: OfferingKind,
    q: str = Query(default="", max_length=200),
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=MAX_OFFERINGS_OFFSET),
    monitorable: bool = False,
    reservable: bool = Query(
        default=True, description="Only include reservable offerings."
    ),
) -> list[OfferingItem]:
    """Search public listings, optionally limiting results to watchable inventory."""
    response.headers["Cache-Control"] = PUBLIC_CATALOG_CACHE_CONTROL
    normalized_q = " ".join(q.split())
    desolation_closed = (
        reservable
        and kind == "wilderness_permit"
        and not desolation_permit_in_season(
            datetime.now(ZoneInfo(DESOLATION_TIMEZONE)).date()
        )
    )

    async def _load() -> list[OfferingItem]:
        stmt = (
            select(Offering)
            .join(Provider, Provider.id == Offering.provider_id)
            .where(
                Provider.enabled.is_(True),
                Offering.active.is_(True),
                Offering.kind == kind,
            )
            .order_by(Offering.facility_name, Offering.name, Offering.id)
            .offset(offset)
            .limit(limit)
        )
        if monitorable:
            stmt = stmt.where(Offering.monitorable.is_(True))
        if reservable:
            stmt = stmt.where(
                func.coalesce(
                    Offering.reservable,
                    or_(Offering.monitorable.is_(True), Offering.check_dates.is_(True)),
                )
            )
        if desolation_closed:
            stmt = stmt.where(
                or_(
                    Offering.provider_id != RecreationDotGov.id,
                    Offering.facility_id != DESOLATION_ID,
                )
            )
        if normalized_q:
            stmt = stmt.where(
                or_(
                    Offering.name.icontains(normalized_q, autoescape=True),
                    Offering.facility_name.icontains(normalized_q, autoescape=True),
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
                monitorable=row.monitorable,
                check_dates=row.check_dates,
            )
            for row in await session.scalars(stmt)
        ]

    return await cached_search(
        endpoint="offerings",
        params={
            "kind": kind,
            "q": normalized_q.casefold(),
            "limit": limit,
            "offset": offset,
            "monitorable": monitorable,
            "reservable": reservable,
            "desolation_closed": desolation_closed,
        },
        adapter=_OFFERING_LIST_ADAPTER,
        loader=_load,
    )
