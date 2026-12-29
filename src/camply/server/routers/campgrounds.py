"""
Campgrounds
"""

from fastapi import APIRouter, HTTPException, Response
from pydantic import TypeAdapter
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from camply.db.models import Campground as CampgroundDB
from camply.db.models import RecreationArea
from camply.providers.details import DestinationDetails
from camply.server.dependencies import SessionDep
from camply.server.models.campgrounds import CampgroundDetail
from camply.server.services.search_cache import (
    PUBLIC_CATALOG_CACHE_CONTROL,
    cached_search,
)

campground_router = APIRouter(prefix="/campground", tags=["campgrounds"])
_CAMPGROUND_DETAIL_ADAPTER = TypeAdapter(CampgroundDetail)


@campground_router.get("/{provider}/{id}")
async def get_campground(
    provider: int, id: str, response: Response, session: SessionDep
) -> CampgroundDetail:
    """
    Get Campground by ID
    """
    response.headers["Cache-Control"] = PUBLIC_CATALOG_CACHE_CONTROL

    async def _load() -> CampgroundDetail:
        result = await session.execute(
            select(CampgroundDB).where(
                CampgroundDB.provider_id == provider,
                CampgroundDB.id == id,
                or_(
                    CampgroundDB.enabled.is_(True),
                    CampgroundDB.reservable.is_(True),
                ),
            )
        )
        fetched = result.scalar_one_or_none()
        if fetched is None:
            raise HTTPException(status_code=404, detail="Campground not found")
        details = await _display_details(session, fetched)
        return CampgroundDetail(
            id=fetched.id,
            provider_id=fetched.provider_id,
            recreation_area_id=fetched.recreation_area_id,
            name=fetched.name,
            description=fetched.description,
            details=details,
            country=fetched.country,
            state=fetched.state,
            longitude=fetched.longitude,
            latitude=fetched.latitude,
            reservable=fetched.reservable,
            enabled=fetched.enabled,
        )

    return await cached_search(
        endpoint="campground",
        params={"provider": provider, "id": id},
        adapter=_CAMPGROUND_DETAIL_ADAPTER,
        loader=_load,
    )


async def _display_details(
    session: AsyncSession, campground: CampgroundDB
) -> DestinationDetails | None:
    """Use labeled parent photos only when the campground has no gallery."""
    details = (
        DestinationDetails.model_validate(campground.details)
        if campground.details is not None
        else None
    )
    if (details and details.photos) or campground.recreation_area_id is None:
        return details
    park = await session.get(
        RecreationArea, (campground.recreation_area_id, campground.provider_id)
    )
    if park is None or not park.enabled or not park.details:
        return details
    parent = DestinationDetails.model_validate(park.details)
    if not parent.photos:
        return details
    photos = [
        photo.model_copy(
            update={
                "caption": f"Park photo — {park.name}"
                + (f" · {photo.caption}" if photo.caption else ""),
                "source_url": photo.source_url or parent.source_url,
            }
        )
        for photo in parent.photos
    ]
    if details is None:
        return DestinationDetails(
            source_url=parent.source_url, fetched_at=parent.fetched_at, photos=photos
        )
    return details.model_copy(update={"photos": photos})
