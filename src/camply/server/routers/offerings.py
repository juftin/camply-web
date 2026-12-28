"""Public discovery of permit and tour listings."""

from fastapi import APIRouter, Query, Response
from pydantic import TypeAdapter
from sqlalchemy import or_, select

from camply.db.models import Offering, Provider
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
) -> list[OfferingItem]:
    """Search public listings, optionally limiting results to watchable inventory."""
    response.headers["Cache-Control"] = PUBLIC_CATALOG_CACHE_CONTROL
    normalized_q = " ".join(q.split())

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
        },
        adapter=_OFFERING_LIST_ADAPTER,
        loader=_load,
    )
