"""Read local runner state without importing a broker or monitoring client."""

import datetime as dt

from fastapi import HTTPException
from sqlalchemy import func, select

from camply.db.models import NotificationOutbox
from camply.server.schemas import (
    AdminDiscoveryMetadata,
    AdminOperationsResponse,
    AdminOperationsTaskDetail,
    AdminOperationsTasksResponse,
    AdminProviderOption,
    AdminTaskTelemetryItem,
    AdminWorkerItem,
    RuntimeCapabilities,
)
from camply.worker.runtime import LocalRunner

runner: LocalRunner | None = None
("""Lifespan-owned runtime, absent during schema export and unit-level API imports.""")


def get_runner() -> LocalRunner:
    """Require a running application lifespan for local operations."""
    if runner is None:
        raise HTTPException(status_code=503, detail="Local runner is not initialized")
    return runner


async def get_operations_overview() -> AdminOperationsResponse:
    """Report local health and measured workload, without pretending a broker exists."""
    local = get_runner()
    now = dt.datetime.now(dt.timezone.utc)
    async with local.database.get_session() as session:
        pending = (
            await session.scalar(
                select(func.count())
                .select_from(NotificationOutbox)
                .where(
                    NotificationOutbox.status.in_(["pending", "retry"]),
                    NotificationOutbox.next_attempt_at <= now,
                )
            )
            or 0
        )
        sending = (
            await session.scalar(
                select(func.count())
                .select_from(NotificationOutbox)
                .where(NotificationOutbox.status == "sending")
            )
            or 0
        )
    healthy = local.healthy
    active = local.active + sending if healthy else None
    return AdminOperationsResponse(
        runtime_mode="standalone",
        capabilities=RuntimeCapabilities(
            broker=False, historical_trends=False, persistent_job_history=False
        ),
        scheduler_status="stopping"
        if local.stopping
        else "running"
        if healthy
        else "failed",
        workers=[
            AdminWorkerItem(
                name="local",
                status="online" if healthy else "unresponsive",
                active_tasks=active,
                reserved_tasks=None,
                scheduled_tasks=None,
            )
        ],
        queue_depth=local.scan_queue.qsize() + local.catalog_queue.qsize() + pending,
        active_tasks_total=active,
        reserved_tasks_total=None,
        scheduled_tasks_total=None,
        last_discovery=AdminDiscoveryMetadata.model_validate(local.last_discovery)
        if local.last_discovery
        else None,
        broker_connected=None,
        snapshot_at=now,
        inspection_available=healthy,
        telemetry_available=True,
        stale=not healthy,
        last_successful_at=local.last_discovery["timestamp"]
        if local.last_discovery
        else None,
        error_message=None if healthy else "Local scheduler is not running",
    )


def _merge_local_provider_options(
    items: list[AdminTaskTelemetryItem],
    db_providers: list[AdminProviderOption] | None = None,
) -> list[AdminProviderOption]:
    """Combine catalog providers with providers observed in recent local attempts."""
    by_id: dict[int, AdminProviderOption] = {}
    by_key: dict[str, AdminProviderOption] = {}

    for opt in db_providers or []:
        if opt.id is not None:
            by_id[opt.id] = opt
        by_key[opt.key.lower()] = opt

    for item in items:
        if item.provider_id is not None:
            if item.provider_id in by_id:
                continue
            key = str(item.provider_id)
            name = item.provider_name or f"Provider {item.provider_id}"
            opt = AdminProviderOption(
                id=item.provider_id, key=key, name=name, enabled=True
            )
            by_id[item.provider_id] = opt
            by_key[key.lower()] = opt
        elif item.provider_name:
            norm_key = item.provider_name.strip().lower()
            if norm_key not in by_key and not any(
                existing.name.strip().lower() == norm_key
                for existing in by_key.values()
            ):
                opt = AdminProviderOption(
                    id=None,
                    key=item.provider_name.strip(),
                    name=item.provider_name.strip(),
                    enabled=True,
                )
                by_key[norm_key] = opt

    return sorted(by_key.values(), key=lambda p: p.name.lower())


async def get_recent_tasks(
    limit: int = 50,
    offset: int = 0,
    task_name: str | None = None,
    outcome: str | None = None,
    provider: str | None = None,
    search: str | None = None,
    db_providers: list[AdminProviderOption] | None = None,
) -> AdminOperationsTasksResponse:
    """Apply the existing task-history filters to bounded local attempt records."""
    all_items = [
        AdminTaskTelemetryItem.model_validate(row) for row in get_runner().recent()
    ]
    available_providers = _merge_local_provider_options(all_items, db_providers)
    items = all_items
    if task_name:
        items = [item for item in items if task_name in item.task_name]
    if outcome:
        items = [item for item in items if item.outcome == outcome]
    if provider:
        items = [
            item
            for item in items
            if provider == str(item.provider_id)
            or provider.lower() in (item.provider_name or "").lower()
        ]
    if search:
        items = [
            item
            for item in items
            if search.lower()
            in f"{item.search_name} {item.search_dates} {item.entity_id} {item.task_name}".lower()
        ]
    return AdminOperationsTasksResponse(
        tasks=items[offset : offset + limit],
        total=len(items),
        available_providers=available_providers,
    )


async def get_task_detail(task_id: str) -> AdminOperationsTaskDetail | None:
    """Return the newest retained attempt for a local job identity."""
    for row in get_runner().recent():
        if row["task_id"] == task_id:
            return AdminOperationsTaskDetail.model_validate(row)
    return None


async def trigger_provider_sync() -> str:
    """Share an active local catalog refresh rather than enqueue duplicates."""
    local = get_runner()
    if not local.healthy:
        raise HTTPException(status_code=503, detail="Local scheduler is not running")
    return local.request_sync()
