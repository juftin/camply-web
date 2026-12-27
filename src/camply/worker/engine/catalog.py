"""Provider catalog and detail refreshes shared by both runners."""

from collections.abc import Callable
from typing import Any

import httpx2
import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from camply.db.config import db
from camply.db.models import Offering, Provider
from camply.providers.base import BaseProvider
from camply.providers.campsite_catalog import ingest_provider_campsites
from camply.providers.enrichment import enrich_provider, stale_destinations
from camply.providers.recreation_gov.offerings import RecreationOffering
from camply.providers.recreation_gov.permits import DESOLATION_ID
from camply.providers.recreation_gov.provider import RecreationGovProvider
from camply.providers.recreation_gov.tours import MAMMOTH_ID
from camply.worker.config import worker_config

logger = structlog.getLogger(__name__)


async def close_provider(provider: BaseProvider) -> None:
    """Release an owned provider client without masking the job outcome."""
    try:
        await provider.async_client.aclose()
    except Exception:
        pass


async def enrich_provider_details(
    provider_id: int,
    provider_cls: type[BaseProvider],
    *,
    provider: BaseProvider | None = None,
) -> dict[str, Any]:
    """Refresh one due batch and close the supplied or newly opened client."""
    result: dict[str, Any] = {
        "provider_id": provider_id,
        "provider_name": provider_cls.__name__,
        "search_name": f"Enrich {provider_cls.__name__} Details",
        "has_more": False,
    }
    try:
        if provider_cls.enrich_metadata is BaseProvider.enrich_metadata:
            return {**result, "status": "skipped", "reason": "unsupported_provider"}
        if not await stale_destinations(provider_id, limit=1):
            return {**result, "status": "skipped", "reason": "no_due_details"}
        if provider is None:
            provider = provider_cls()
        if await enrich_provider(provider):
            result.update(
                status="success",
                has_more=bool(await stale_destinations(provider_id, limit=1)),
            )
            logger.info("Provider enrichment batch completed", **result)
            return result
    except Exception:
        logger.exception("Provider enrichment failed", provider_id=provider_id)
    finally:
        if provider is not None:
            await close_provider(provider)
    return {**result, "status": "error", "reason": "enrichment_failed"}


async def ingest_provider_campsites_batch(
    provider_id: int,
    provider_cls: type[BaseProvider],
    *,
    limit: int | None = None,
    provider: BaseProvider | None = None,
) -> dict[str, Any]:
    """Ingest one bounded batch of due campground campsites for a provider."""
    batch_limit = (
        limit if limit is not None else worker_config.campsite_catalog_batch_size
    )
    owns_client = provider is None
    if provider is None:
        provider = provider_cls()
    try:
        summary = await ingest_provider_campsites(
            provider,
            limit=batch_limit,
            refresh_days=worker_config.campsite_catalog_refresh_days,
            retry_hours=worker_config.campsite_catalog_retry_hours,
        )
        return {
            "provider_id": provider_id,
            "provider_name": provider_cls.__name__,
            "search_name": f"Ingest {provider_cls.__name__} Campsites",
            **summary.to_dict(),
        }
    except Exception:
        logger.exception("Campsite catalog ingestion failed", provider_id=provider_id)
        return {
            "status": "error",
            "reason": "ingestion_failed",
            "provider_id": provider_id,
            "provider_name": provider_cls.__name__,
            "search_name": f"Ingest {provider_cls.__name__} Campsites",
            "has_more": False,
        }
    finally:
        if owns_client and provider is not None:
            await close_provider(provider)


async def replace_offering_catalog(
    session: AsyncSession,
    provider_id: int,
    kind: str,
    facility_id: str,
    offerings: list[RecreationOffering],
) -> None:
    """Publish a verified facility refresh while retaining stable local identities."""
    await session.scalar(
        select(Provider).where(Provider.id == provider_id).with_for_update()
    )
    existing = {
        row.native_id: row
        for row in await session.scalars(
            select(Offering).where(
                Offering.provider_id == provider_id,
                Offering.kind == kind,
                Offering.facility_id == facility_id,
            )
        )
    }
    for offering in offerings:
        row = existing.pop(offering.native_id, None)
        if row is None:
            row = Offering(
                provider_id=provider_id,
                kind=kind,
                facility_id=facility_id,
                native_id=offering.native_id,
            )
            session.add(row)
        row.name = offering.name
        row.facility_name = offering.facility_name
        row.timezone = offering.timezone
        row.booking_url = offering.booking_url
        row.party_limit = offering.party_limit
        row.active = offering.active
    if kind == "wilderness_permit":
        for missing in existing.values():
            missing.active = False


async def refresh_recreation_offerings(
    provider: RecreationGovProvider, provider_id: int
) -> None:
    """Refresh each verified facility separately, preserving data on failed reads."""
    for kind, facility_id in (
        ("wilderness_permit", DESOLATION_ID),
        ("scheduled_tour", MAMMOTH_ID),
    ):
        try:
            offers = (
                await provider.fetch_permit_catalog()
                if kind == "wilderness_permit"
                else [await provider.fetch_tour_catalog()]
            )
        except (httpx2.HTTPError, ValueError):
            logger.warning(
                "Offering catalog refresh failed", kind=kind, facility_id=facility_id
            )
            continue
        async with db.get_session() as session:
            await replace_offering_catalog(
                session, provider_id, kind, facility_id, offers
            )
            await session.commit()


async def populate_provider(
    provider_id: int,
    provider_cls: type[BaseProvider],
    *,
    defer_enrichment: Callable[[int, BaseProvider], bool] | None = None,
) -> dict[str, Any]:
    """Publish a catalog and reuse its client for the first optional detail batch.

    A standalone scheduler can take ownership of the client by returning true
    from `defer_enrichment`.
    """
    provider = provider_cls()
    handed_off = False
    has_more = False
    try:
        await provider.populate_database()
        if isinstance(provider, RecreationGovProvider):
            await refresh_recreation_offerings(provider, provider_id)
        if provider_cls.enrich_metadata is not BaseProvider.enrich_metadata:
            if defer_enrichment is None:
                handed_off = True
                result = await enrich_provider_details(
                    provider_id, provider_cls, provider=provider
                )
                has_more = result["has_more"]
            else:
                handed_off = defer_enrichment(provider_id, provider)
    finally:
        if not handed_off:
            await close_provider(provider)
    logger.info(
        "Provider ingestion completed",
        provider_id=provider_id,
        provider_name=provider_cls.__name__,
    )
    return {
        "status": "success",
        "enrichment_pending": has_more,
        "provider_id": provider_id,
        "provider_name": "Recreation.gov"
        if provider_id == 1
        else provider_cls.__name__,
        "search_name": f"Sync {provider_cls.__name__} Catalog",
    }
