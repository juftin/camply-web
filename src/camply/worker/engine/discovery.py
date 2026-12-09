"""Shared due-target discovery with optional invitation eligibility."""

import datetime
import uuid
from collections.abc import Callable

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from camply.db import eligibility
from camply.db.coverage import subscriber_condition
from camply.db.models import Campground, UniqueTarget, User, UserScan
from camply.worker.engine.coverage import prepare_rounds


async def due_targets(
    *,
    sessions: Callable[[], AsyncSession],
    cooldown: int,
    heartbeat: int = 300,
    limit: int | None = None,
    invite_only: bool = False,
    exclude: set[str] | None = None,
) -> list[UniqueTarget]:
    """Find current eligible shared targets without dispatching transport tasks."""
    await prepare_rounds(sessions=sessions, cooldown=cooldown, heartbeat=heartbeat)
    now = eligibility.utc_now()
    cooldown_threshold = now - datetime.timedelta(seconds=cooldown)

    async with sessions() as session:
        # Pre-filter with Anywhere-on-Earth (UTC-12) in SQL, then enforce each
        # campground's local checkout midnight in Python.
        stmt = (
            select(UniqueTarget, Campground.latitude, Campground.longitude)
            .outerjoin(
                Campground,
                (Campground.id == UniqueTarget.campground_id)
                & (Campground.provider_id == UniqueTarget.provider_id),
            )
            .join(UserScan, subscriber_condition())
            .join(User, User.id == UserScan.user_id)
            .where(
                eligibility.eligible_scan_condition(),
                UniqueTarget.end_date > eligibility.earliest_unexpired_date(now=now),
                (
                    (UniqueTarget.last_checked_at.is_(None))
                    | (UniqueTarget.last_checked_at < cooldown_threshold)
                ),
            )
            .distinct()
        )

        if invite_only:
            stmt = stmt.where(User.is_invited.is_(True))
        if exclude:
            stmt = stmt.where(
                UniqueTarget.id.not_in([uuid.UUID(value) for value in exclude])
            )
        if limit is not None:
            stmt = stmt.order_by(
                UniqueTarget.last_checked_at.asc().nulls_first(), UniqueTarget.id
            )
        result = await session.execute(stmt)
        due = [
            target
            for target, latitude, longitude in result.all()
            if not eligibility.scan_has_expired(
                target.end_date,
                latitude=latitude,
                longitude=longitude,
                now=now,
            )
        ]
        return due[:limit] if limit is not None else due
