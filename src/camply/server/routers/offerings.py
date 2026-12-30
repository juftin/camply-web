"""Public discovery of permit and tour listings."""

from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import TypeAdapter
from sqlalchemy import Select, and_, case, func, or_, select
from sqlalchemy.sql.selectable import Subquery

from camply.db.data.providers import RecreationDotGov
from camply.db.models import Offering, Provider, RecreationArea
from camply.db.search_bounds import (
    MAX_LATITUDE,
    MAX_LONGITUDE,
    normalized_longitude,
    valid_coordinates,
)
from camply.providers.recreation_gov.permits import (
    DESOLATION_ID,
    DESOLATION_TIMEZONE,
    desolation_permit_in_season,
)
from camply.server.dependencies import SessionDep
from camply.server.schemas import OfferingItem, OfferingKind, OfferingMapPin
from camply.server.services.search_cache import (
    PUBLIC_CATALOG_CACHE_CONTROL,
    cached_search,
)

offering_router = APIRouter(prefix="/offerings", tags=["offerings"])
MAX_OFFERINGS_OFFSET = 50_000
MAX_OFFERING_LAT_DEG = 5.0
MAX_OFFERING_LON_DEG = 8.0

_OFFERING_LIST_ADAPTER: TypeAdapter[list[OfferingItem]] = TypeAdapter(
    list[OfferingItem]
)
_OFFERING_MAP_ADAPTER: TypeAdapter[list[OfferingMapPin]] = TypeAdapter(
    list[OfferingMapPin]
)


@dataclass(frozen=True)
class _OfferingFilters:
    """The shared public catalog filters for list and map discovery."""

    kind: OfferingKind
    q: str
    reservable: bool
    desolation_closed: bool


def _offering_filters(
    kind: OfferingKind,
    q: str = Query(default="", max_length=200),
    reservable: bool = Query(
        default=True, description="Only include reservable offerings."
    ),
) -> _OfferingFilters:
    """Normalize search and account for seasonal changes in cache keys."""
    return _OfferingFilters(
        kind=kind,
        q=" ".join(q.split()),
        reservable=reservable,
        desolation_closed=(
            reservable
            and kind == "wilderness_permit"
            and not desolation_permit_in_season(
                datetime.now(ZoneInfo(DESOLATION_TIMEZONE)).date()
            )
        ),
    )


def _filtered_offerings(filters: _OfferingFilters) -> Select[Offering]:
    """Find active public offerings before applying pagination or location."""
    stmt = (
        select(Offering)
        .join(Provider, Provider.id == Offering.provider_id)
        .where(
            Provider.enabled.is_(True),
            Offering.active.is_(True),
            Offering.kind == filters.kind,
        )
    )
    if filters.reservable:
        stmt = stmt.where(
            func.coalesce(
                Offering.reservable,
                or_(Offering.monitorable.is_(True), Offering.check_dates.is_(True)),
            )
        )
    if filters.desolation_closed:
        stmt = stmt.where(
            or_(
                Offering.provider_id != RecreationDotGov.id,
                Offering.facility_id != DESOLATION_ID,
            )
        )
    if filters.q:
        stmt = stmt.where(
            or_(
                Offering.name.icontains(filters.q, autoescape=True),
                Offering.facility_name.icontains(filters.q, autoescape=True),
            )
        )
    return stmt


def _mapped_offerings(filters: _OfferingFilters) -> Subquery:
    """Resolve whole coordinate pairs using the same provider's recreation area."""
    lon_diff = func.abs(
        normalized_longitude(Offering) - normalized_longitude(RecreationArea)
    )
    has_asset_location = and_(
        valid_coordinates(Offering),
        Offering.latitude != 0,
        Offering.longitude != 0,
        or_(
            RecreationArea.id.is_(None),
            and_(
                func.abs(Offering.latitude - RecreationArea.latitude)
                <= MAX_OFFERING_LAT_DEG,
                or_(
                    lon_diff <= MAX_OFFERING_LON_DEG,
                    lon_diff >= 2 * MAX_LONGITUDE - MAX_OFFERING_LON_DEG,
                ),
            ),
        ),
    )
    return (
        _filtered_offerings(filters)
        .outerjoin(
            RecreationArea,
            and_(
                RecreationArea.provider_id == Offering.provider_id,
                RecreationArea.id == Offering.recreation_area_id,
                RecreationArea.enabled.is_(True),
                valid_coordinates(RecreationArea),
            ),
        )
        .where(or_(has_asset_location, RecreationArea.id.is_not(None)))
        .with_only_columns(
            Offering.id,
            Offering.name,
            case(
                (has_asset_location, Offering.latitude),
                else_=RecreationArea.latitude,
            ).label("latitude"),
            case(
                (has_asset_location, normalized_longitude(Offering)),
                else_=normalized_longitude(RecreationArea),
            ).label("longitude"),
            case((has_asset_location, 0), else_=1).label("area_location"),
        )
        .subquery()
    )


@offering_router.get("/map")
async def map_offerings(
    response: Response,
    session: SessionDep,
    filters: Annotated[_OfferingFilters, Depends(_offering_filters)],
) -> list[OfferingMapPin]:
    """Get grouped pins for every matching offering with a usable location."""
    response.headers["Cache-Control"] = PUBLIC_CATALOG_CACHE_CONTROL

    async def _load() -> list[OfferingMapPin]:
        locations = _mapped_offerings(filters).c
        stmt = (
            select(
                locations.latitude,
                locations.longitude,
                func.count().label("count"),
                func.sum(locations.area_location).label("area_count"),
                func.min(locations.name).label("name"),
            )
            .group_by(locations.latitude, locations.longitude)
            .order_by(locations.latitude, locations.longitude)
        )
        return [
            OfferingMapPin.model_validate(row)
            for row in (await session.execute(stmt)).mappings()
        ]

    return await cached_search(
        endpoint="offerings_map",
        params=asdict(filters) | {"q": filters.q.casefold()},
        adapter=_OFFERING_MAP_ADAPTER,
        loader=_load,
    )


@offering_router.get("")
async def list_offerings(
    response: Response,
    session: SessionDep,
    filters: Annotated[_OfferingFilters, Depends(_offering_filters)],
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=MAX_OFFERINGS_OFFSET),
    monitorable: bool = False,
    latitude: float | None = Query(
        default=None, ge=-MAX_LATITUDE, le=MAX_LATITUDE, allow_inf_nan=False
    ),
    longitude: float | None = Query(
        default=None, ge=-MAX_LONGITUDE, le=MAX_LONGITUDE, allow_inf_nan=False
    ),
) -> list[OfferingItem]:
    """Search public listings and optionally restrict them to one resolved map pin."""
    response.headers["Cache-Control"] = PUBLIC_CATALOG_CACHE_CONTROL
    if (latitude is None) != (longitude is None) or (latitude, longitude) == (0, 0):
        raise HTTPException(
            status_code=422, detail="Provide a valid map pin coordinate pair"
        )
    pin = (latitude, -float(MAX_LONGITUDE) if longitude == MAX_LONGITUDE else longitude)

    async def _load() -> list[OfferingItem]:
        if pin[0] is None:
            stmt = _filtered_offerings(filters)
        else:
            locations = _mapped_offerings(filters)
            stmt = (
                select(Offering)
                .join(locations, locations.c.id == Offering.id)
                .where(locations.c.latitude == pin[0], locations.c.longitude == pin[1])
            )
        if monitorable:
            stmt = stmt.where(Offering.monitorable.is_(True))
        stmt = stmt.order_by(Offering.facility_name, Offering.name, Offering.id)
        return [
            OfferingItem(
                offering_id=row.id,
                kind=filters.kind,
                name=row.name,
                facility_name=row.facility_name,
                timezone=row.timezone,
                booking_url=row.booking_url,
                provider_id=row.provider_id,
                party_limit=row.party_limit,
                monitorable=row.monitorable,
                check_dates=row.check_dates,
            )
            for row in await session.scalars(stmt.offset(offset).limit(limit))
        ]

    return await cached_search(
        endpoint="offerings",
        params=asdict(filters)
        | {
            "q": filters.q.casefold(),
            "limit": limit,
            "offset": offset,
            "monitorable": monitorable,
            "pin": pin,
        },
        adapter=_OFFERING_LIST_ADAPTER,
        loader=_load,
    )
