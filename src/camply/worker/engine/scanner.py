"""Shared async scanner without task queues, distributed locks, or metric clients."""

import asyncio
import datetime
import uuid as uuid_mod
from collections.abc import Callable
from typing import Any, Literal

import structlog
from sqlalchemy import and_, delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from camply.db.availability import extract_booking_rules, matches_scan_filters
from camply.db.coverage import subscriber_condition
from camply.db.eligibility import (
    eligible_scan_condition,
    local_today,
    resolve_timezone,
    scan_has_expired,
)
from camply.db.models import (
    Campground,
    NotificationOutbox,
    ScanResult,
    UniqueTarget,
    User,
    UserScan,
)
from camply.db.notification_config import (
    NotificationProviderName,
    normalize_notification_providers,
)
from camply.providers.base import BaseProvider
from camply.providers.dto import CampsiteDTO
from camply.providers.usedirect.provider import UseDirectProvider
from camply.providers.utils import normalize_name
from camply.worker.engine.alerts import matching_opening, summarize_openings
from camply.worker.engine.area_alerts import enqueue_area
from camply.worker.engine.coverage import (
    EXPIRED_TARGET_ERROR,
    record_attempt,
    register_attempt,
)
from camply.worker.notifications.base import NotificationDTO

logger = structlog.getLogger(__name__)


def _matches_scan_filters(campsite: CampsiteDTO, scan: UserScan) -> bool:
    """Use the same site preferences and qualifying stays as the results API."""
    return matches_scan_filters(
        [night.isoformat() for night in campsite.available_dates],
        campsite_type=campsite.campsite_type.value,
        is_electric=campsite.is_electric,
        is_accessible=campsite.is_accessible,
        max_vehicle_length=campsite.max_vehicle_length,
        booking_rules=extract_booking_rules(campsite.metadata),
        scan=scan,
    )


async def _find_current_availabilities(
    provider: BaseProvider,
    target: UniqueTarget,
    *,
    tz: datetime.tzinfo,
) -> list[CampsiteDTO] | None:
    """Check checkout when the timed provider coroutine begins executing."""
    if target.campground_id is None or scan_has_expired(target.end_date, tz=tz):
        return None
    return await provider.find_availabilities(
        park_id=target.campground_id,
        start_date=target.start_date,
        end_date=target.end_date,
    )


async def check_target(  # noqa: PLR0911 - skip before or after attempt registration
    target_id: str,
    *,
    sessions: Callable[[], AsyncSession],
    registry: dict[int, type[BaseProvider]],
    dispatch: Callable[[UserScan, NotificationDTO], None] | None = None,
    dispatch_ntfy: Callable[[UserScan, NotificationDTO], None] | None = None,
    dispatch_web_push: Callable[
        [UserScan, NotificationDTO, Literal["mobile_app", "web_push"]], None
    ]
    | None = None,
    dispatch_area: Callable[[datetime.datetime], None] | None = None,
    persistent: bool = False,
    terminal_attempt: bool = False,
    notification_mode: Literal["summary", "direct"] = "summary",
    app_url: str = "https://camply.rocks",
    invite_only: bool = False,
    on_provider_result: Callable[[int, bool], None] | None = None,
) -> dict[str, Any]:
    """Check one shared target and atomically retain local delivery intents."""
    target_uuid = uuid_mod.UUID(target_id)
    scan_condition = eligible_scan_condition()
    if invite_only:
        scan_condition = and_(scan_condition, User.is_invited.is_(True))
    async with sessions() as session:
        # Load target
        stmt = select(UniqueTarget).where(UniqueTarget.id == target_uuid)
        result = await session.execute(stmt)
        target = result.scalar_one_or_none()

        if target is None:
            logger.warning("Target not found", target_id=target_id)
            return {"status": "error", "reason": "target_not_found"}

        # Load campground for name/booking URL and local timezone
        cg_stmt = select(Campground).where(
            Campground.id == target.campground_id,
            Campground.provider_id == target.provider_id,
        )
        cg_result = await session.execute(cg_stmt)
        campground = cg_result.scalar_one_or_none()

        if campground is None or target.campground_id is None:
            logger.warning(
                "Campground not found",
                campground_id=target.campground_id,
            )
            return {"status": "error", "reason": "campground_not_found"}

        target_tz = resolve_timezone(campground.latitude, campground.longitude)
        if scan_has_expired(target.end_date, tz=target_tz):
            return {"status": "skipped", "reason": EXPIRED_TARGET_ERROR}

        # Check for eligible subscribers before provider call
        sub_stmt = (
            select(func.count(UserScan.id))
            .join(User, User.id == UserScan.user_id)
            .where(
                subscriber_condition(),
                UniqueTarget.id == target_uuid,
                scan_condition,
            )
        )
        sub_res = await session.execute(sub_stmt)
        eligible_count = sub_res.scalar() or 0
        if eligible_count == 0:
            logger.info(
                "No eligible subscribers for target, skipping",
                target_id=target_id,
            )
            return {
                "status": "skipped",
                "reason": "no_eligible_subscribers",
                "provider_id": target.provider_id,
                "provider_name": "Recreation.gov"
                if target.provider_id == 1
                else f"Provider {target.provider_id}",
                "search_name": normalize_name(campground.name),
                "search_dates": f"{target.start_date.isoformat()} → {target.end_date.isoformat()}",
            }

        # Resolve provider class
        provider_cls = registry.get(target.provider_id)
        if provider_cls is None:
            logger.error(
                "Unknown provider",
                provider_id=target.provider_id,
            )
            return {"status": "error", "reason": "unknown_provider"}

        # Instantiate provider and call find_availabilities
        attempt = await register_attempt(
            session, target, now=datetime.datetime.now(datetime.timezone.utc)
        )
        await session.commit()
        provider = None
        availabilities = None
        try:
            if not scan_has_expired(target.end_date, tz=target_tz):
                provider = provider_cls()
                availabilities = await asyncio.wait_for(
                    _find_current_availabilities(provider, target, tz=target_tz),
                    timeout=90,
                )
        except Exception:
            await record_attempt(
                session,
                target,
                attempt,
                error="provider_check_failed",
                terminal=terminal_attempt,
            )
            await session.commit()
            if on_provider_result is not None:
                on_provider_result(target.provider_id, False)
            raise
        finally:
            if provider is not None:
                try:
                    await provider.async_client.aclose()
                except Exception:
                    pass

        if availabilities is None:
            await record_attempt(session, target, attempt, error=EXPIRED_TARGET_ERROR)
            await session.commit()
            return {"status": "skipped", "reason": EXPIRED_TARGET_ERROR}
        if on_provider_result is not None:
            on_provider_result(target.provider_id, True)

        # Keep snapshots and alerts aligned with the current results API.
        first_night = max(target.start_date, local_today(tz=target_tz))
        availabilities = [
            campsite.model_copy(update={"available_dates": dates})
            for campsite in availabilities
            if (
                dates := [
                    night
                    for night in campsite.available_dates
                    if first_night <= night < target.end_date
                ]
            )
        ]

        # Load previous scan results for diffing
        prev_stmt = select(ScanResult).where(ScanResult.target_id == target_uuid)
        prev_result = await session.execute(prev_stmt)
        previous_results = prev_result.scalars().all()

        # Build a set of previously seen (campsite_id, date) pairs
        previously_seen: set[tuple[str, str]] = set()
        for sr in previous_results:
            for date_str in sr.available_dates:
                previously_seen.add((sr.campsite_id, date_str))

        # Identify new openings and build scan results
        new_openings: list[NotificationDTO] = []
        new_results_to_store: list[ScanResult] = []

        booking_url = provider_cls.get_campground_url(
            campground_id=target.campground_id,
            rec_area_id=campground.recreation_area_id,
        )

        for campsite in availabilities:
            is_new = False
            for available_date in campsite.available_dates:
                key = (campsite.campsite_id, available_date.isoformat())
                if key not in previously_seen:
                    is_new = True
                    break

            if is_new:
                new_openings.append(
                    NotificationDTO(
                        title=f"Campsite Available: {normalize_name(campground.name)}",
                        message=(
                            f"{campsite.campsite_name} "
                            f"({campsite.campsite_type.value}) "
                            f"is available at {normalize_name(campground.name)}"
                        ),
                        booking_url=booking_url,
                        park_name=normalize_name(campground.name) or campground.name,
                        campsite_name=campsite.campsite_name,
                        start_date=target.start_date,
                        end_date=target.end_date,
                        metadata={
                            "campground_id": campground.id,
                            "campsite_id": campsite.campsite_id,
                            "campsite_type": campsite.campsite_type.value,
                            "is_electric": campsite.is_electric,
                            "is_accessible": campsite.is_accessible,
                            "permitted_equipment": campsite.permitted_equipment,
                            "max_vehicle_length": campsite.max_vehicle_length,
                            "available_dates": [
                                d.isoformat() for d in campsite.available_dates
                            ],
                        },
                    )
                )

            new_results_to_store.append(
                ScanResult(
                    target_id=target_uuid,
                    campsite_id=campsite.campsite_id,
                    campsite_name=campsite.campsite_name,
                    campsite_type=campsite.campsite_type.value,
                    is_electric=campsite.is_electric,
                    is_accessible=campsite.is_accessible,
                    permitted_equipment=campsite.permitted_equipment or None,
                    max_vehicle_length=campsite.max_vehicle_length,
                    booking_rules=extract_booking_rules(campsite.metadata),
                    available_dates=[d.isoformat() for d in campsite.available_dates],
                )
            )

        # Replace previous scan results for this target
        await session.execute(
            delete(ScanResult).where(ScanResult.target_id == target_uuid)
        )
        session.add_all(new_results_to_store)

        if isinstance(provider, UseDirectProvider) and provider.facility_map_url:
            campground.facility_map_url = provider.facility_map_url

        # Update last_checked_at
        checked_at = datetime.datetime.now(tz=datetime.timezone.utc)
        target.last_checked_at = checked_at
        session.add(target)

        await record_attempt(session, target, attempt)

        detection_id = uuid_mod.uuid4()
        # Fan-out: find matching UserScans and enqueue notifications
        notifications_sent = 0
        dispatches: list[
            tuple[UserScan, NotificationDTO, NotificationProviderName]
        ] = []
        area_due_times: set[datetime.datetime] = set()
        if new_openings:
            us_stmt = (
                select(UserScan)
                .join(User, User.id == UserScan.user_id)
                .where(
                    subscriber_condition(),
                    UniqueTarget.id == target_uuid,
                    scan_condition,
                )
            )
            us_result = await session.execute(us_stmt)
            active_scans = us_result.scalars().all()

            for scan in active_scans:
                matching = []
                for opening in new_openings:
                    current = matching_opening(
                        opening,
                        scan,
                        target,
                        local_today(tz=target_tz),
                    )
                    if current is not None and any(
                        (current.metadata["campsite_id"], night) not in previously_seen
                        for night in current.metadata["available_dates"]
                    ):
                        matching.append(current)
                if not matching:
                    continue
                recipient = await session.get(User, scan.user_id)
                channels = (
                    normalize_notification_providers(recipient.notification_providers)
                    if recipient
                    else []
                )
                if not channels:
                    continue
                for channel in channels:
                    if scan.destination_type == "recreation_area":
                        area_due_times.update(
                            await enqueue_area(
                                session,
                                scan,
                                target,
                                matching,
                                channel=channel,
                                now=checked_at,
                                direct=notification_mode == "direct",
                            )
                        )
                        notifications_sent += 1
                        continue
                    notifications = (
                        [summarize_openings(matching, scan, target, app_url=app_url)]
                        if notification_mode == "summary"
                        else matching
                    )
                    for notification in notifications:
                        if persistent:
                            session.add(
                                NotificationOutbox(
                                    detection_id=detection_id,
                                    user_id=scan.user_id,
                                    scan_id=scan.id,
                                    target_id=target_uuid,
                                    channel=channel,
                                    delivery_key="summary"
                                    if notification_mode == "summary"
                                    else notification.metadata["campsite_id"],
                                    payload=notification.model_dump(mode="json"),
                                    created_at=target.last_checked_at,
                                    next_attempt_at=target.last_checked_at,
                                )
                            )
                        else:
                            dispatches.append((scan, notification, channel))
                        notifications_sent += 1

            logger.info(
                "New openings detected and fanned out",
                target_id=target_id,
                new_openings=len(new_openings),
                notifications_sent=notifications_sent,
            )

        await session.commit()
        for scan, notification, channel in dispatches:
            if channel == "ntfy" and dispatch_ntfy is not None:
                dispatch_ntfy(scan, notification)
            elif (
                channel in {"mobile_app", "web_push"} and dispatch_web_push is not None
            ):
                dispatch_web_push(scan, notification, channel)
            elif channel == "pushover" and dispatch is not None:
                dispatch(scan, notification)
        if dispatch_area is not None:
            for due in sorted(area_due_times):
                dispatch_area(due)

        return {
            "status": "success",
            "provider_id": target.provider_id,
            "provider_name": "Recreation.gov"
            if target.provider_id == 1
            else f"Provider {target.provider_id}",
            "search_name": normalize_name(campground.name),
            "search_dates": f"{target.start_date.isoformat()} → {target.end_date.isoformat()}",
            "availabilities_found": len(availabilities),
            "new_openings": len(new_openings),
            "notifications_sent": notifications_sent,
        }
