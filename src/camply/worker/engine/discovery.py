"""Shared due-target discovery with optional invitation eligibility."""

import datetime
import uuid
from collections.abc import Callable

from sqlalchemy import or_, select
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
        due: list[UniqueTarget] = []
        page = stmt
        if limit is not None:
            checked, target_id = UniqueTarget.last_checked_at, UniqueTarget.id
            page = stmt.order_by(checked.asc().nulls_first(), target_id).limit(limit)
        while limit is None or len(due) < limit:
            rows = (await session.execute(page)).all()
            due.extend(
                target
                for target, latitude, longitude in rows
                if not eligibility.scan_has_expired(
                    target.end_date,
                    latitude=latitude,
                    longitude=longitude,
                    now=now,
                )
            )
            if limit is None or len(due) >= limit or len(rows) < limit:
                break
            last = rows[-1][0]
            if last.last_checked_at is None:
                cursor = or_(
                    checked.is_not(None),
                    checked.is_(None) & (target_id > last.id),
                )
            else:
                cursor = or_(
                    checked > last.last_checked_at,
                    (checked == last.last_checked_at) & (target_id > last.id),
                )
            page = (
                stmt.where(cursor)
                .order_by(checked.asc().nulls_first(), target_id)
                .limit(limit)
            )
        return due[:limit]
