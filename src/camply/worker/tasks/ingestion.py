"""
Ingestion: Celery tasks for database population.

Data ingestion tasks that populate the database with provider data
from offline downloads (RIDB zip, recreation areas, facilities).

- ``populate_database`` fans out one catalog import per registered provider
  on Sundays at midnight UTC, on demand, and during empty-catalog bootstrap.
- ``refresh_due_metadata`` queues eligible metadata batches daily.
- ``populate_provider_database`` is the per-provider worker with retries.
- Successful catalog syncs reuse their client for the first detail batch and
  queue additional batches when due work remains.
"""

import asyncio

import redis
import structlog

from camply.core.search import SEARCH_CACHE_EPOCH_KEY
from camply.providers import PROVIDERS
from camply.worker.celery_app import celery_app
from camply.worker.config import worker_config
from camply.worker.engine.catalog import (
    enrich_provider_details as _enrich_provider_details_async,
)
from camply.worker.engine.catalog import (
    has_due_campsite_catalog_work,
    has_due_provider_details,
)
from camply.worker.engine.catalog import (
    ingest_provider_campsites_batch as _ingest_provider_campsites_async,
)
from camply.worker.engine.catalog import (
    populate_provider as _populate_provider_async,
)

logger = structlog.getLogger(__name__)


def _bump_search_cache_epoch() -> None:
    """Advance the Valkey search cache epoch after a provider catalog sync."""
    cache_url = worker_config.cache_valkey_url or worker_config.valkey_url
    if not cache_url:
        return
    client: redis.Redis | None = None
    try:
        client = redis.Redis.from_url(
            cache_url,
            socket_timeout=1.0,
            socket_connect_timeout=1.0,
        )
        client.incr(SEARCH_CACHE_EPOCH_KEY)
    except Exception:
        logger.warning(
            "Failed to bump search cache epoch after provider sync", exc_info=True
        )
    finally:
        if client is not None:
            try:
                client.close()
            except Exception:
                logger.debug(
                    "Ignoring error while closing Valkey epoch client", exc_info=True
                )


@celery_app.task(name="catalog.ingest_campsites", ignore_result=True)
def ingest_provider_campsites(provider_id: int, limit: int | None = None) -> dict:
    """Ingest one bounded batch of campsite metadata and continue if due work remains."""
    provider_cls = PROVIDERS.get(provider_id)
    if provider_cls is None:
        return {
            "status": "error",
            "provider_id": provider_id,
            "reason": "unknown_provider",
        }
    result = asyncio.run(
        _ingest_provider_campsites_async(provider_id, provider_cls, limit=limit)
    )
    if result["status"] == "success" and result["has_more"]:
        celery_app.send_task(
            name="catalog.ingest_campsites",
            kwargs={"provider_id": provider_id, "limit": limit},
            countdown=1,
        )
    return result


@celery_app.task(name="catalog.enrich_provider", ignore_result=True)
def enrich_provider_details(provider_id: int) -> dict:
    """Yield between bounded batches and stop immediate continuations on failure."""
    provider_cls = PROVIDERS.get(provider_id)
    if provider_cls is None:
        return {
            "status": "error",
            "provider_id": provider_id,
            "reason": "unknown_provider",
        }
    result = asyncio.run(_enrich_provider_details_async(provider_id, provider_cls))
    if result["status"] == "success":
        if result["has_more"]:
            celery_app.send_task(
                name="catalog.enrich_provider",
                kwargs={"provider_id": provider_id},
                countdown=1,
            )
        else:
            _bump_search_cache_epoch()
    return result


@celery_app.task(
    name="catalog.sync_all",
    ignore_result=True,
)
def populate_database() -> dict:
    """
    Orchestrate database population for all registered providers.

    Iterates over the ``PROVIDERS`` registry and fans out a
    ``populate_provider_database`` task for each provider ID.

    Returns
    -------
    dict
        ``{"status": "ok", "providers_fanned_out": N, "provider_ids": [...]}``.
    """
    provider_ids = list(PROVIDERS.keys())
    logger.info("Fanning out ingestion tasks", provider_ids=provider_ids)

    for provider_id in provider_ids:
        celery_app.send_task(
            name="catalog.sync_provider",
            kwargs={"provider_id": provider_id},
        )

    logger.info("Ingestion fan-out complete", count=len(provider_ids))
    return {
        "status": "ok",
        "provider_name": "All Providers",
        "search_name": "Sync All Provider Catalogs",
        "providers_fanned_out": len(provider_ids),
        "provider_ids": provider_ids,
    }


@celery_app.task(name="catalog.refresh_due_metadata", ignore_result=True)
def refresh_due_metadata() -> None:
    """Queue only metadata batches that have eligible records."""
    asyncio.run(_refresh_due_metadata())


async def _refresh_due_metadata() -> None:
    """Check metadata eligibility without importing any provider catalogs."""
    for provider_id, provider_cls in PROVIDERS.items():
        if await has_due_provider_details(provider_id, provider_cls):
            celery_app.send_task(
                name="catalog.enrich_provider", kwargs={"provider_id": provider_id}
            )
        if await has_due_campsite_catalog_work(provider_id):
            celery_app.send_task(
                name="catalog.ingest_campsites", kwargs={"provider_id": provider_id}
            )


@celery_app.task(
    name="catalog.sync_provider",
    bind=True,
    max_retries=3,
    default_retry_delay=300,
    acks_late=True,
    ignore_result=True,
)
def populate_provider_database(self, provider_id: int) -> dict:
    """
    Populate the database for a single provider.

    Parameters
    ----------
    provider_id : int
        The provider ID key from the ``PROVIDERS`` registry.

    Returns
    -------
    dict
        ``{"status": "success", "provider_id": N}`` on success, or
        ``{"status": "error", "provider_id": N, "reason": ...}`` on failure.
    """
    provider_cls = PROVIDERS.get(provider_id)
    if provider_cls is None:
        logger.warning("Unknown provider id", provider_id=provider_id)
        return {
            "status": "error",
            "provider_id": provider_id,
            "reason": "unknown_provider",
        }

    provider_name = provider_cls.__name__
    logger.info(
        "Starting provider ingestion",
        provider_id=provider_id,
        provider_name=provider_name,
    )

    try:
        result = asyncio.run(_populate_provider_async(provider_id, provider_cls))
    except Exception as exc:
        logger.exception(
            "populate_provider_database task failed",
            provider_id=provider_id,
            provider_name=provider_name,
        )
        raise self.retry(exc=exc) from exc
    if result.get("status") == "success":
        _bump_search_cache_epoch()
    if result.pop("enrichment_pending", False):
        try:
            celery_app.send_task(
                name="catalog.enrich_provider",
                kwargs={"provider_id": provider_id},
                countdown=1,
            )
        except Exception:
            logger.exception(
                "Could not dispatch enrichment continuation after catalog sync",
                provider_id=provider_id,
            )
    if result["status"] == "success" and asyncio.run(
        has_due_campsite_catalog_work(provider_id)
    ):
        try:
            celery_app.send_task(
                name="catalog.ingest_campsites",
                kwargs={"provider_id": provider_id},
                countdown=1,
            )
        except Exception:
            logger.exception(
                "Could not dispatch campsite catalog ingestion after catalog sync",
                provider_id=provider_id,
            )
    return result
