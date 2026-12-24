"""Bounded, idempotent campsite catalog ingestion shared by CLI and worker runtimes."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING, Any

import structlog
from sqlalchemy import func, or_, select, update

from camply.db.config import db
from camply.db.models import Campground, Campsite

if TYPE_CHECKING:
    from camply.providers.base import BaseProvider
    from camply.providers.dto import CampsiteDTO

logger = structlog.getLogger(__name__)

DEFAULT_BATCH_SIZE = 25
DEFAULT_REFRESH_DAYS = 28
DEFAULT_RETRY_HOURS = 24


@dataclass(frozen=True)
class CampgroundIngestionResult:
    """Outcome of ingesting one campground's campsite catalog."""

    provider_id: int
    campground_id: str
    status: str
    campsites_upserted: int = 0
    campsites_deactivated: int = 0
    error: str | None = None


@dataclass(frozen=True)
class CatalogIngestionSummary:
    """Aggregate summary across one bounded ingestion pass."""

    status: str
    providers_processed: int
    campgrounds_processed: int
    campgrounds_succeeded: int
    campgrounds_failed: int
    campsites_upserted: int
    campsites_deactivated: int
    has_more: bool

    def to_dict(self) -> dict[str, Any]:
        """Serialize summary to a JSON-safe dict."""
        return {
            "status": self.status,
            "providers_processed": self.providers_processed,
            "campgrounds_processed": self.campgrounds_processed,
            "campgrounds_succeeded": self.campgrounds_succeeded,
            "campgrounds_failed": self.campgrounds_failed,
            "campsites_upserted": self.campsites_upserted,
            "campsites_deactivated": self.campsites_deactivated,
            "has_more": self.has_more,
        }


def _utc_now(now: datetime | None = None) -> datetime:
    """Return a timezone-aware UTC timestamp."""
    if now is None:
        return datetime.now(timezone.utc)
    return now if now.tzinfo is not None else now.replace(tzinfo=timezone.utc)


def _normalize_capacity(value: int | None) -> int | None:
    """Keep non-negative integer capacities; normalize invalid values to None."""
    if value is None or isinstance(value, bool):
        return None
    return value if value >= 0 else None


def _normalize_vehicle_length(value: int | None) -> int | None:
    """Keep strictly positive vehicle lengths; normalize invalid values to None."""
    if value is None or isinstance(value, bool):
        return None
    return value if value > 0 else None


def _normalize_equipment(values: list[str] | None) -> list[str] | None:
    """Strip blanks and deduplicate equipment labels while preserving order."""
    if not values:
        return None
    cleaned = list(dict.fromkeys(item.strip() for item in values if item.strip()))
    return cleaned or None


def _site_type_value(dto: CampsiteDTO) -> str | None:
    """Extract standardized campsite type string value when present."""
    raw = dto.campsite_type
    if raw is None:
        return None
    return str(raw.value if hasattr(raw, "value") else raw)


async def catalog_is_empty() -> bool:
    """Return True when the ``campgrounds`` catalog table has zero rows."""
    async with db.get_session() as session:
        count = await session.scalar(select(func.count()).select_from(Campground))
        return (count or 0) == 0


async def due_campgrounds(
    provider_id: int | None,
    *,
    limit: int = DEFAULT_BATCH_SIZE,
    refresh_days: int = DEFAULT_REFRESH_DAYS,
    retry_hours: int = DEFAULT_RETRY_HOURS,
    force: bool = False,
    now: datetime | None = None,
) -> list[Campground]:
    """Select eligible campgrounds ordered never-attempted first, then oldest attempt."""
    if limit < 1:
        raise ValueError("Campsite catalog batch limit must be at least 1")
    current = _utc_now(now)
    refresh_cutoff = current - timedelta(days=refresh_days)
    retry_cutoff = current - timedelta(hours=retry_hours)

    query = select(Campground).where(
        Campground.enabled.is_(True),
        Campground.reservable.is_(True),
    )
    if provider_id is not None:
        query = query.where(Campground.provider_id == provider_id)
    if not force:
        query = query.where(
            or_(
                Campground.campsites_attempted_at.is_(None),
                Campground.campsites_synced_at.is_(None),
                Campground.campsites_synced_at < refresh_cutoff,
            ),
            or_(
                Campground.campsites_attempted_at.is_(None),
                Campground.campsites_attempted_at < retry_cutoff,
            ),
        )
    query = query.order_by(
        Campground.campsites_attempted_at.asc().nulls_first(),
        Campground.campsites_synced_at.asc().nulls_first(),
        Campground.provider_id.asc(),
        Campground.id.asc(),
    ).limit(limit)

    async with db.get_session() as session:
        return list((await session.scalars(query)).all())


def _apply_campground_rollup(campground: Campground, sites: list[Campsite]) -> None:
    """Roll up verified active-site facets onto ``campground`` without downgrading."""
    active_sites = [site for site in sites if site.enabled]
    if not active_sites:
        return

    observed_types = {site.campsite_type for site in active_sites if site.campsite_type}
    if observed_types:
        existing_types = set(campground.campsite_types or ())
        campground.campsite_types = sorted(existing_types | observed_types)

    if any(site.is_electric for site in active_sites):
        campground.has_electric = True

    if any(site.is_accessible for site in active_sites):
        campground.ada_accessible = True

    max_len = max(
        (
            site.max_vehicle_length
            for site in active_sites
            if site.max_vehicle_length is not None and site.max_vehicle_length > 0
        ),
        default=None,
    )
    if max_len is not None and (
        campground.max_rv_length is None or max_len > campground.max_rv_length
    ):
        campground.max_rv_length = max_len


def _upsert_campsite_row(
    session: Any,
    existing: Campsite | None,
    *,
    provider_id: int,
    campground_id: str,
    dto: CampsiteDTO,
    current: datetime,
) -> tuple[Campsite, bool]:
    """Insert or update one campsite row; return ``(row, changed)``."""
    name = (dto.campsite_name or "").strip()[:255]
    site_type = _site_type_value(dto)
    capacity = _normalize_capacity(dto.capacity)
    equipment = _normalize_equipment(dto.permitted_equipment)
    max_len = _normalize_vehicle_length(dto.max_vehicle_length)
    metadata = dto.metadata if dto.metadata else None
    is_electric = bool(dto.is_electric)
    is_accessible = bool(dto.is_accessible)

    if existing is None:
        row = Campsite(
            provider_id=provider_id,
            campground_id=campground_id,
            campsite_id=dto.campsite_id,
            name=name,
            campsite_type=site_type,
            capacity=capacity,
            is_electric=is_electric,
            is_accessible=is_accessible,
            permitted_equipment=equipment,
            max_vehicle_length=max_len,
            enabled=True,
            site_metadata=metadata,
            created_at=current,
            updated_at=current,
        )
        session.add(row)
        return row, True

    changed = (
        existing.name != name
        or existing.campsite_type != site_type
        or existing.capacity != capacity
        or existing.is_electric != is_electric
        or existing.is_accessible != is_accessible
        or existing.permitted_equipment != equipment
        or existing.max_vehicle_length != max_len
        or existing.site_metadata != metadata
        or not existing.enabled
    )
    if changed:
        existing.name = name
        existing.campsite_type = site_type
        existing.capacity = capacity
        existing.is_electric = is_electric
        existing.is_accessible = is_accessible
        existing.permitted_equipment = equipment
        existing.max_vehicle_length = max_len
        existing.site_metadata = metadata
        existing.enabled = True
        existing.updated_at = current
    return existing, changed


async def ingest_campground_campsites(
    provider: BaseProvider,
    campground_id: str,
    *,
    now: datetime | None = None,
) -> CampgroundIngestionResult:
    """Fetch and idempotently persist all campsites for a single campground."""
    current = _utc_now(now)
    provider_id = int(provider.provider.id)

    try:
        dtos = await provider.list_campsites(campground_id)
    except Exception as exc:
        logger.warning(
            "Failed to fetch campsite catalog for campground",
            provider_id=provider_id,
            campground_id=campground_id,
            error=str(exc),
        )
        async with db.get_session() as session:
            await session.execute(
                update(Campground)
                .where(
                    Campground.provider_id == provider_id,
                    Campground.id == campground_id,
                )
                .values(campsites_attempted_at=current)
            )
            await session.commit()
        return CampgroundIngestionResult(
            provider_id=provider_id,
            campground_id=campground_id,
            status="error",
            error=str(exc),
        )

    deduped: dict[str, CampsiteDTO] = {dto.campsite_id: dto for dto in dtos}
    upserted = 0
    deactivated = 0

    async with db.get_session() as session:
        campground = await session.get(Campground, (campground_id, provider_id))
        if campground is None:
            return CampgroundIngestionResult(
                provider_id=provider_id,
                campground_id=campground_id,
                status="skipped",
                error="campground_not_found",
            )

        existing_rows = list(
            (
                await session.scalars(
                    select(Campsite).where(
                        Campsite.provider_id == provider_id,
                        Campsite.campground_id == campground_id,
                    )
                )
            ).all()
        )
        existing_by_id = {row.campsite_id: row for row in existing_rows}

        persisted_sites: list[Campsite] = []
        for site_id, dto in deduped.items():
            row, changed = _upsert_campsite_row(
                session,
                existing_by_id.get(site_id),
                provider_id=provider_id,
                campground_id=campground_id,
                dto=dto,
                current=current,
            )
            if changed:
                upserted += 1
            persisted_sites.append(row)

        for site_id, row in existing_by_id.items():
            if site_id not in deduped and row.enabled:
                row.enabled = False
                row.updated_at = current
                deactivated += 1

        campground.campsites_attempted_at = current
        campground.campsites_synced_at = current
        _apply_campground_rollup(campground, persisted_sites)
        await session.commit()

    return CampgroundIngestionResult(
        provider_id=provider_id,
        campground_id=campground_id,
        status="success",
        campsites_upserted=upserted,
        campsites_deactivated=deactivated,
    )


async def ingest_provider_campsites(
    provider: BaseProvider,
    *,
    limit: int = DEFAULT_BATCH_SIZE,
    refresh_days: int = DEFAULT_REFRESH_DAYS,
    retry_hours: int = DEFAULT_RETRY_HOURS,
    force: bool = False,
    now: datetime | None = None,
) -> CatalogIngestionSummary:
    """Ingest up to ``limit`` due campgrounds for a single provider."""
    provider_id = int(provider.provider.id)
    current = _utc_now(now)
    targets = await due_campgrounds(
        provider_id,
        limit=limit,
        refresh_days=refresh_days,
        retry_hours=retry_hours,
        force=force,
        now=current,
    )

    succeeded = 0
    failed = 0
    upserted = 0
    deactivated = 0

    for cg in targets:
        outcome = await ingest_campground_campsites(provider, cg.id, now=current)
        if outcome.status == "success":
            succeeded += 1
            upserted += outcome.campsites_upserted
            deactivated += outcome.campsites_deactivated
        elif outcome.status == "error":
            failed += 1

    has_more = bool(
        await due_campgrounds(
            provider_id,
            limit=1,
            refresh_days=refresh_days,
            retry_hours=retry_hours,
            force=False,
            now=current,
        )
    )

    return CatalogIngestionSummary(
        status="success",
        providers_processed=1,
        campgrounds_processed=len(targets),
        campgrounds_succeeded=succeeded,
        campgrounds_failed=failed,
        campsites_upserted=upserted,
        campsites_deactivated=deactivated,
        has_more=has_more,
    )
