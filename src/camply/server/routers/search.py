"""
Search API — full-text and faceted search across recreation areas and campgrounds.
"""

from __future__ import annotations

import math
import time
from collections.abc import Awaitable, Callable
from dataclasses import asdict
from datetime import date
from typing import Annotated, Any, TypeVar

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import TypeAdapter

from camply.db.models import Search
from camply.db.search_maps import (
    Bounds,
    map_features,
    map_members,
    map_summary,
    parse_cell,
)
from camply.server.dependencies import SessionDep
from camply.server.metrics import SEARCH_DURATION_SECONDS, TOTAL_SEARCH_REQUESTS
from camply.server.schemas import (
    GeographicBounds,
    SearchExploreResponse,
    SearchFacets,
    SearchMapGroup,
    SearchMapLocation,
    SearchMapMembersResponse,
    SearchMapResponse,
    SearchMapSummaryResponse,
    SearchResultResponse,
)
from camply.server.services.search_cache import (
    PUBLIC_CATALOG_CACHE_CONTROL,
    cached_search,
)

search_router = APIRouter(tags=["search"])
MAX_EXPLORE_OFFSET = 50_000

_T = TypeVar("_T")

_SEARCH_LIST_ADAPTER = TypeAdapter(list[SearchResultResponse])
_SEARCH_EXPLORE_ADAPTER = TypeAdapter(SearchExploreResponse)
_SEARCH_MAP_SUMMARY_ADAPTER = TypeAdapter(SearchMapSummaryResponse)
_SEARCH_MAP_ADAPTER = TypeAdapter(SearchMapResponse)
_SEARCH_MAP_MEMBERS_ADAPTER = TypeAdapter(SearchMapMembersResponse)


def _row_to_result(row: Search) -> SearchResultResponse:
    """Map Search ORM row to SearchResultResponse schema."""
    return SearchResultResponse(
        id=row.id,
        entity_type=row.entity_type,
        provider_id=row.provider_id,
        provider_name=row.provider_name,
        recreation_area_id=row.recreation_area_id,
        recreation_area_name=row.recreation_area_name,
        campground_id=row.campground_id,
        campground_name=row.campground_name,
        city=row.city,
        state=row.state,
        country=row.country,
        latitude=row.latitude,
        longitude=row.longitude,
        reservable=row.reservable,
        campsite_types=row.campsite_types or [],
        has_electric=row.has_electric,
        has_water=row.has_water,
        has_sewer=row.has_sewer,
        pets_allowed=row.pets_allowed,
        ada_accessible=row.ada_accessible,
        max_rv_length=row.max_rv_length,
    )


def _search_filters(
    query: str = Query(default="", max_length=200),
    q: str | None = Query(default=None, max_length=200),
    provider_id: int | None = None,
    entity_type: str | None = None,
    state: str | None = None,
    reservable: bool = Query(
        default=True, description="Only include reservable places."
    ),
    has_electric: bool | None = None,
    pets_allowed: bool | None = None,
    ada_accessible: bool | None = None,
    min_rv_length: int | None = None,
    lat: float | None = None,
    lng: float | None = None,
    radius_miles: float | None = None,
) -> dict[str, Any]:
    """Normalize shared query and filter parameters across all search endpoints."""
    return {
        "term": q if q is not None else query,
        "provider_ids": [provider_id] if provider_id is not None else None,
        "entity_types": [entity_type] if entity_type else None,
        "state": state,
        "reservable": reservable,
        "season_day": date.today().isoformat() if reservable else None,
        "has_electric": has_electric,
        "pets_allowed": pets_allowed,
        "ada_accessible": ada_accessible,
        "min_rv_length": min_rv_length,
        "lat": lat,
        "lng": lng,
        "radius_miles": radius_miles,
    }


SearchFiltersDep = Annotated[dict[str, Any], Depends(_search_filters)]
"""Normalized query and filter inputs shared across list, explore, and map endpoints."""


async def _run_cached_search(
    endpoint: str,
    params: dict[str, Any],
    adapter: TypeAdapter[_T],
    loader: Callable[[], Awaitable[_T]],
) -> _T:
    """Record search metrics around a Valkey-cached search operation."""
    start = time.monotonic()
    TOTAL_SEARCH_REQUESTS.inc()
    try:
        return await cached_search(endpoint, params, adapter, loader)
    finally:
        SEARCH_DURATION_SECONDS.observe(time.monotonic() - start)


@search_router.get("/search")
async def search(
    response: Response,
    session: SessionDep,
    filters: SearchFiltersDep,
    limit: int = Query(default=20, ge=1, le=100),
) -> list[SearchResultResponse]:
    """
    Database Search for Recreation Areas and Campgrounds (flat list format).
    """
    response.headers["Cache-Control"] = PUBLIC_CATALOG_CACHE_CONTROL
    # If no query and no filters, return empty list for fast return
    if (
        not filters["term"].strip()
        and filters["provider_ids"] is None
        and filters["entity_types"] is None
        and not filters["state"]
        and filters["has_electric"] is None
        and filters["pets_allowed"] is None
        and filters["ada_accessible"] is None
        and filters["min_rv_length"] is None
        and filters["lat"] is None
    ):
        return []

    # The scan picker uses suggestions to plan stays in future seasons.
    filters = {**filters, "season_day": None}

    async def _load() -> list[SearchResultResponse]:
        search_rows = await Search.algorithm(
            session=session,
            limit=limit,
            **filters,
        )
        return [_row_to_result(row) for row in search_rows]

    return await _run_cached_search(
        "search",
        {**filters, "limit": limit},
        _SEARCH_LIST_ADAPTER,
        _load,
    )


def _explore_bounds(
    west: float | None = Query(default=None, ge=-180, le=180, allow_inf_nan=False),
    south: float | None = Query(default=None, ge=-90, le=90, allow_inf_nan=False),
    east: float | None = Query(default=None, ge=-180, le=180, allow_inf_nan=False),
    north: float | None = Query(default=None, ge=-90, le=90, allow_inf_nan=False),
) -> Bounds | None:
    """Allow unbounded discovery or a complete, validated map viewport."""
    if all(value is None for value in (west, south, east, north)):
        return None
    if west is None or south is None or east is None or north is None:
        raise HTTPException(
            status_code=422, detail="All four viewport bounds are required"
        )
    return _map_bounds(west=west, south=south, east=east, north=north)


@search_router.get("/search/explore")
async def search_explore(
    response: Response,
    session: SessionDep,
    filters: SearchFiltersDep,
    bounds: Annotated[Bounds | None, Depends(_explore_bounds)],
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    sort_by: str = Query(default="relevance"),
) -> SearchExploreResponse:
    """
    Faceted, paginated exploration endpoint for the dedicated discovery UI.
    """
    offset = (page - 1) * page_size
    if offset > MAX_EXPLORE_OFFSET:
        raise HTTPException(
            status_code=422,
            detail="Explore pagination exceeds the maximum offset. Refine your filters.",
        )
    response.headers["Cache-Control"] = PUBLIC_CATALOG_CACHE_CONTROL

    async def _load() -> SearchExploreResponse:
        search_rows, total, facets = await Search.search(
            session=session,
            **filters,
            limit=page_size,
            offset=offset,
            sort_by=sort_by,
            bounds=bounds,
        )
        max_browsable_pages = MAX_EXPLORE_OFFSET // page_size + 1
        total_pages = (
            max(1, min(math.ceil(total / page_size), max_browsable_pages))
            if total > 0
            else 1
        )
        return SearchExploreResponse(
            items=[_row_to_result(row) for row in search_rows],
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
            facets=SearchFacets(
                providers=facets.get("providers", {}),
                states=facets.get("states", {}),
                entity_types=facets.get("entity_types", {}),
            ),
        )

    return await _run_cached_search(
        "explore",
        {
            **filters,
            "page": page,
            "page_size": page_size,
            "sort_by": sort_by,
            "bounds": asdict(bounds) if bounds is not None else None,
        },
        _SEARCH_EXPLORE_ADAPTER,
        _load,
    )


def _map_bounds(
    west: float = Query(ge=-180, le=180, allow_inf_nan=False),
    south: float = Query(ge=-90, le=90, allow_inf_nan=False),
    east: float = Query(ge=-180, le=180, allow_inf_nan=False),
    north: float = Query(ge=-90, le=90, allow_inf_nan=False),
) -> Bounds:
    """Validate request extents separately from possibly degenerate summaries."""
    if south >= north or west == east or (west, east) == (180, -180):
        raise HTTPException(
            status_code=422, detail="Map viewport must have positive height and width"
        )
    return Bounds(west=west, south=south, east=east, north=north)


MapBoundsDep = Annotated[Bounds, Depends(_map_bounds)]
"""Validated map-only viewport input."""


@search_router.get("/search/map/summary")
async def search_map_summary(
    response: Response, session: SessionDep, filters: SearchFiltersDep
) -> SearchMapSummaryResponse:
    """Get global filtered counts and initial circular map bounds."""
    response.headers["Cache-Control"] = PUBLIC_CATALOG_CACHE_CONTROL

    async def _load() -> SearchMapSummaryResponse:
        result = await map_summary(session, filters=filters)
        return SearchMapSummaryResponse(**asdict(result))

    return await _run_cached_search(
        "map_summary",
        {"filters": filters},
        _SEARCH_MAP_SUMMARY_ADAPTER,
        _load,
    )


@search_router.get("/search/map")
async def search_map(
    response: Response,
    session: SessionDep,
    filters: SearchFiltersDep,
    bounds: MapBoundsDep,
    zoom: int = Query(ge=0, le=19),
) -> SearchMapResponse:
    """Represent all matching visible places in bounded geographic groups."""
    response.headers["Cache-Control"] = PUBLIC_CATALOG_CACHE_CONTROL

    async def _load() -> SearchMapResponse:
        result = await map_features(session, bounds=bounds, zoom=zoom, filters=filters)
        features: list[SearchMapLocation | SearchMapGroup] = []
        for cell in result.cells:
            if cell.item is not None:
                features.append(
                    SearchMapLocation(
                        cell_id=cell.cell_id, item=_row_to_result(cell.item)
                    )
                )
            else:
                features.append(
                    SearchMapGroup(
                        cell_id=cell.cell_id,
                        count=cell.count,
                        latitude=cell.latitude,
                        longitude=cell.longitude,
                        bounds=GeographicBounds(**asdict(cell.bounds)),
                    )
                )
        return SearchMapResponse(
            viewport=GeographicBounds(**asdict(bounds)),
            grid_level=result.grid_level,
            represented_total=sum(cell.count for cell in result.cells),
            features=features,
        )

    return await _run_cached_search(
        "map",
        {"filters": filters, "bounds": asdict(bounds), "zoom": zoom},
        _SEARCH_MAP_ADAPTER,
        _load,
    )


@search_router.get("/search/map/members")
async def search_map_members(
    response: Response,
    session: SessionDep,
    filters: SearchFiltersDep,
    bounds: MapBoundsDep,
    cell_id: str = Query(max_length=32),
    after_id: str | None = Query(default=None, max_length=128),
    page_size: int = Query(default=50, ge=1, le=100),
) -> SearchMapMembersResponse:
    """Page through a selected group's members, even at identical coordinates."""
    try:
        parse_cell(cell_id)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    response.headers["Cache-Control"] = PUBLIC_CATALOG_CACHE_CONTROL

    async def _load() -> SearchMapMembersResponse:
        result = await map_members(
            session,
            bounds=bounds,
            cell_id=cell_id,
            filters=filters,
            after_id=after_id,
            page_size=page_size,
        )
        return SearchMapMembersResponse(
            items=[_row_to_result(item) for item in result.items],
            total=result.total,
            next_cursor=result.next_cursor,
        )

    return await _run_cached_search(
        "map_members",
        {
            "filters": filters,
            "bounds": asdict(bounds),
            "cell_id": cell_id,
            "after_id": after_id,
            "page_size": page_size,
        },
        _SEARCH_MAP_MEMBERS_ADAPTER,
        _load,
    )
