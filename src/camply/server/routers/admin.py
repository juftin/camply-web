"""
Admin Router — ``/api/admin`` endpoints.

Endpoints for managing users, scans, shared targets, overview metrics,
and viewing administration audit events.
All endpoints require the ``require_admin`` dependency.
"""

from __future__ import annotations

import asyncio
import datetime
import uuid
from collections.abc import Set
from typing import Literal, Optional

import structlog
from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import (
    String,
    and_,
    case,
    cast,
    exists,
    func,
    or_,
    select,
    update,
)
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload
from sqlalchemy.sql.elements import ColumnElement

from camply.db import eligibility
from camply.db.availability import matching_scan_results
from camply.db.coverage import (
    live_target_condition,
    scan_load_options,
    subscriber_condition,
)
from camply.db.eligibility import (
    eligible_scan_condition,
    is_scan_eligible,
    resolve_timezone,
    scan_has_expired,
    scan_lifecycle_status,
)
from camply.db.models import (
    AccessRequest,
    AdminAuditEvent,
    Campground,
    Provider,
    RecreationArea,
    ScanTarget,
    UniqueTarget,
    User,
    UserScan,
    UserSession,
)
from camply.db.models.access_request import AccessRequestStatus
from camply.server.__about__ import __version__
from camply.server.auth import AdminUserDep, CurrentUser, hash_password_async
from camply.server.config import AuthMode, backend_config
from camply.server.dependencies import SessionDep
from camply.server.metrics import USERS_CREATED_TOTAL
from camply.server.routers.offering_scans import (
    OfferingResponseData,
    edit_offering,
    load_offering_responses,
    offering_response,
)
from camply.server.routers.scans import _scan_to_response, get_scan
from camply.server.schemas import (
    AdminAccessRequestItem,
    AdminAccessRequestListResponse,
    AdminAccessRequestUpdateRequest,
    AdminActivityHighlights,
    AdminAuditEventItem,
    AdminAuditListResponse,
    AdminMessageCreateResponse,
    AdminMessageListResponse,
    AdminMessageReplyItem,
    AdminMessageReplyRequest,
    AdminMessageStartRequest,
    AdminMessageThreadResponse,
    AdminOfferingScanDetailResponse,
    AdminOfferingScanItem,
    AdminOperationsResponse,
    AdminOperationsTaskDetail,
    AdminOperationsTasksResponse,
    AdminOverviewHealthSummary,
    AdminOverviewResponse,
    AdminProviderOption,
    AdminSavedScanDetailResponse,
    AdminSavedScanItem,
    AdminScanDetailResponse,
    AdminScanItem,
    AdminScanListResponse,
    AdminScanUpdateRequest,
    AdminSyncProvidersResponse,
    AdminTargetDetailResponse,
    AdminTargetSubscriberItem,
    AdminTrendsResponse,
    AdminUserCreateRequest,
    AdminUserDeleteResponse,
    AdminUserDetailResponse,
    AdminUserItem,
    AdminUserListResponse,
    AdminUserUpdateRequest,
    MessageInboxSort,
    MessageInitiator,
    ScanResultItem,
    ScanUpdateRequest,
)
from camply.server.services import messages
from camply.server.services.account_deletion import delete_user_account
from camply.server.services.operations import (
    DistributedUnavailableError,
    get_operations_overview,
    get_recent_tasks,
    get_task_detail,
    trigger_provider_sync,
)
from camply.server.services.trends import (
    get_admin_trends,
    get_overview_activity_highlights,
)
from camply.server.services.users import flush_new_user

logger = structlog.getLogger(__name__)

admin_router = APIRouter(
    prefix="/admin",
    tags=["admin"],
)


def _get_target_grace_period_seconds() -> int:
    """Return cooldown plus 2 discovery intervals (staleness threshold)."""
    return backend_config.target_cooldown + (2 * backend_config.heartbeat_interval)


def _linked_target_condition() -> ColumnElement[bool]:
    """Match any target currently linked directly or by active coverage revision."""
    return or_(
        UserScan.target_id == UniqueTarget.id,
        exists(
            select(ScanTarget.scan_id)
            .where(
                ScanTarget.scan_id == UserScan.id,
                ScanTarget.target_id == UniqueTarget.id,
                ScanTarget.coverage_revision == UserScan.coverage_revision,
            )
            .correlate(UserScan, UniqueTarget)
        ),
    )


def _current_user_from_row(user: User) -> CurrentUser:
    """Build a request user DTO from an ORM User row for shared scan helpers."""
    return CurrentUser(
        id=user.id,
        email=user.email,
        is_invited=user.is_invited,
        is_admin=user.is_admin,
        scanning_enabled=user.scanning_enabled,
    )


async def _expired_today_target_ids(
    session: AsyncSession,
    *,
    now: datetime.datetime,
) -> set[uuid.UUID]:
    """Return target IDs that have expired locally but not yet in UTC-12 (AoE)."""
    aoe_today = eligibility.earliest_unexpired_date(now=now)
    # Any target with end_date > UTC+14 today is unexpired in every timezone on Earth.
    furthest_today = now.astimezone(
        datetime.timezone(datetime.timedelta(hours=14))
    ).date()
    stmt = (
        select(
            UniqueTarget.id,
            UniqueTarget.end_date,
            Campground.latitude,
            Campground.longitude,
        )
        .outerjoin(
            Campground,
            and_(
                Campground.id == UniqueTarget.campground_id,
                Campground.provider_id == UniqueTarget.provider_id,
            ),
        )
        .where(
            UniqueTarget.end_date > aoe_today,
            UniqueTarget.end_date <= furthest_today,
        )
    )
    rows = (await session.execute(stmt)).all()
    return {
        target_id
        for target_id, end_date, lat, lng in rows
        if scan_has_expired(end_date, latitude=lat, longitude=lng, now=now)
    }


def _unexpired_target_condition(
    *,
    now: datetime.datetime,
    expired_today_ids: set[uuid.UUID],
) -> ColumnElement[bool]:
    """Exclude targets whose checkout date has passed in their local timezone."""
    aoe_today = eligibility.earliest_unexpired_date(now=now)
    if not expired_today_ids:
        return UniqueTarget.end_date > aoe_today
    return and_(
        UniqueTarget.end_date > aoe_today,
        UniqueTarget.id.not_in(expired_today_ids),
    )


def _target_status_condition(
    target_status: Literal["active", "overdue", "dormant"],
    *,
    now: datetime.datetime,
    expired_today_ids: set[uuid.UUID],
) -> ColumnElement[bool]:
    """Filter scans by linked target eligibility and the overdue grace period."""
    cutoff = now - datetime.timedelta(seconds=_get_target_grace_period_seconds())
    overdue = or_(
        and_(UniqueTarget.last_checked_at.is_(None), UniqueTarget.created_at < cutoff),
        and_(
            UniqueTarget.last_checked_at.is_not(None),
            UniqueTarget.last_checked_at < cutoff,
        ),
    )
    eligible_targets = (
        select(UniqueTarget.id)
        .select_from(UniqueTarget)
        .join(Provider, Provider.id == UniqueTarget.provider_id)
        .join(
            Campground,
            and_(
                Campground.id == UniqueTarget.campground_id,
                Campground.provider_id == UniqueTarget.provider_id,
            ),
        )
        .outerjoin(
            RecreationArea,
            and_(
                RecreationArea.id == Campground.recreation_area_id,
                RecreationArea.provider_id == Campground.provider_id,
            ),
        )
        .where(
            _linked_target_condition(),
            UserScan.provider_id == UniqueTarget.provider_id,
            Provider.enabled.is_(True),
            Campground.enabled.is_(True),
            Campground.reservable.is_(True),
            or_(
                UserScan.destination_type == "campground",
                and_(
                    Campground.recreation_area_id == UserScan.recreation_area_id,
                    RecreationArea.enabled.is_(True),
                ),
            ),
            eligible_scan_condition(),
            _unexpired_target_condition(now=now, expired_today_ids=expired_today_ids),
        )
        .correlate(UserScan, User)
    )
    has_eligible = exists(eligible_targets)
    has_overdue = exists(eligible_targets.where(overdue))
    if target_status == "dormant":
        return ~has_eligible
    if target_status == "overdue":
        return has_overdue
    return and_(has_eligible, ~has_overdue)


async def _lookup_providers_map(
    session: AsyncSession,
) -> dict[int, Provider]:
    """Load all booking providers keyed by provider ID for dynamic display names."""
    result = await session.execute(select(Provider).order_by(Provider.name.asc()))
    return {provider.id: provider for provider in result.scalars().all()}


def _provider_display_name(provider_id: int, providers_map: dict[int, Provider]) -> str:
    """Resolve a human-readable provider name with a safe numeric fallback."""
    provider = providers_map.get(provider_id)
    if provider is not None and provider.name:
        return provider.name
    return f"Provider {provider_id}"


def _provider_options_from_map(
    providers_map: dict[int, Provider],
) -> list[AdminProviderOption]:
    """Convert catalog provider rows into canonical admin filter options."""
    return [
        AdminProviderOption(
            id=provider.id,
            key=str(provider.id),
            name=provider.name,
            enabled=provider.enabled,
        )
        for provider in sorted(providers_map.values(), key=lambda p: p.name.lower())
    ]


async def _lookup_campgrounds_map(
    session: AsyncSession,
    keys: Set[tuple[int, str | None]],
) -> dict[tuple[int, str], Campground]:
    """Batch-lookup campgrounds by (provider_id, campground_id)."""
    if not keys:
        return {}
    campground_ids = {cid for _, cid in keys}
    stmt = (
        select(Campground)
        .options(joinedload(Campground.recreation_area))
        .where(Campground.id.in_(campground_ids))
    )
    result = await session.execute(stmt)
    cgs = result.unique().scalars().all()
    return {(cg.provider_id, cg.id): cg for cg in cgs}


async def _build_overview_health_and_highlights(
    overdue_targets: int,
) -> tuple[AdminOverviewHealthSummary, Optional[AdminActivityHighlights]]:
    """Build non-blocking runtime health summary and 24h Prometheus highlights."""
    runtime_mode: Literal["standalone", "distributed"] = (
        "standalone" if backend_config.runtime_mode == "standalone" else "distributed"
    )
    queue_status: Literal["connected", "disconnected", "standalone", "unknown"] = (
        "standalone" if runtime_mode == "standalone" else "unknown"
    )
    scheduler_status: Literal["running", "stopping", "failed"] | None = None
    responding_workers: int | None = None
    operations_stale = False
    historical_trends_enabled = runtime_mode != "standalone"
    ops_error_message: Optional[str] = None

    async def _fetch_operations_overview() -> Optional[AdminOperationsResponse]:
        try:
            return await get_operations_overview()
        except Exception as exc:
            logger.debug(
                "Operations overview unavailable for admin pulse", error=str(exc)
            )
            return None

    (
        ops,
        (activity_highlights, monitoring_available, degraded_providers),
    ) = await asyncio.gather(
        _fetch_operations_overview(),
        get_overview_activity_highlights(),
    )

    if ops is not None:
        runtime_mode = ops.runtime_mode
        historical_trends_enabled = ops.capabilities.historical_trends
        operations_stale = ops.stale
        ops_error_message = ops.error_message
        scheduler_status = ops.scheduler_status
        responding_workers = (
            sum(1 for w in ops.workers if w.status == "online")
            if ops.inspection_available
            else None
        )
        if runtime_mode == "standalone":
            queue_status = "standalone"
        elif ops.broker_connected is True:
            queue_status = "connected"
        elif ops.broker_connected is False:
            queue_status = "disconnected"
        else:
            queue_status = "unknown"
    else:
        operations_stale = True
        ops_error_message = "Runtime health inspection unavailable"

    overall_status: Literal["healthy", "degraded", "offline"]
    if queue_status == "disconnected" or scheduler_status == "failed":
        overall_status = "offline"
    elif (
        operations_stale
        or (runtime_mode == "distributed" and responding_workers == 0)
        or overdue_targets > 0
        or degraded_providers > 0
    ):
        overall_status = "degraded"
    else:
        overall_status = "healthy"

    health = AdminOverviewHealthSummary(
        runtime_mode=runtime_mode,
        queue_status=queue_status,
        scheduler_status=scheduler_status,
        responding_workers=responding_workers,
        operations_stale=operations_stale,
        historical_trends_enabled=historical_trends_enabled,
        monitoring_available=monitoring_available,
        degraded_providers=degraded_providers,
        overall_status=overall_status,
        error_message=ops_error_message,
    )
    return health, activity_highlights


# ===========================================================================
# 1. GET /api/admin/overview
# ===========================================================================


@admin_router.get("/overview")
async def get_overview(
    admin: AdminUserDep,
    session: SessionDep,
) -> AdminOverviewResponse:
    """
    Return global aggregates and overdue target counts.
    """
    now = datetime.datetime.now(tz=datetime.timezone.utc)
    cutoff = now - datetime.timedelta(seconds=_get_target_grace_period_seconds())
    expired_today_ids = await _expired_today_target_ids(session, now=now)
    unexpired_cond = _unexpired_target_condition(
        now=now, expired_today_ids=expired_today_ids
    )

    # Total users & scanning enabled users
    u_stmt = select(
        func.count(User.id),
        func.count(case((User.scanning_enabled.is_(True), 1))),
    )
    u_res = await session.execute(u_stmt)
    total_users, scanning_enabled_users = u_res.one()

    # Total scans, saved active scans, and eligible scans
    s_stmt = select(
        func.count(UserScan.id),
        func.count(case((UserScan.is_active.is_(True), 1))),
        func.count(
            case(
                (
                    and_(User.scanning_enabled.is_(True), UserScan.is_active.is_(True)),
                    1,
                )
            )
        ),
    ).join(User, User.id == UserScan.user_id)
    s_res = await session.execute(s_stmt)
    total_scans, saved_active_scans, eligible_scans = s_res.one()

    # Total targets
    t_tot_stmt = select(func.count(UniqueTarget.id))
    total_targets = (await session.execute(t_tot_stmt)).scalar() or 0

    # Eligible targets (distinct unexpired targets with >= 1 eligible subscriber)
    elig_targets_subquery = (
        select(UniqueTarget.id)
        .join(UserScan, subscriber_condition())
        .join(User, User.id == UserScan.user_id)
        .where(eligible_scan_condition(), unexpired_cond)
        .distinct()
        .subquery()
    )
    elig_targets_stmt = select(func.count()).select_from(elig_targets_subquery)
    eligible_targets = (await session.execute(elig_targets_stmt)).scalar() or 0

    # Overdue targets: eligible unexpired targets whose last_checked_at is older than cutoff (or never checked and created before cutoff)
    overdue_stmt = (
        select(func.count(func.distinct(UniqueTarget.id)))
        .join(UserScan, subscriber_condition())
        .join(User, User.id == UserScan.user_id)
        .where(
            eligible_scan_condition(),
            unexpired_cond,
            or_(
                and_(
                    UniqueTarget.last_checked_at.is_(None),
                    UniqueTarget.created_at < cutoff,
                ),
                and_(
                    UniqueTarget.last_checked_at.is_not(None),
                    UniqueTarget.last_checked_at < cutoff,
                ),
            ),
        )
    )
    overdue_targets = (await session.execute(overdue_stmt)).scalar() or 0

    pending_stmt = select(func.count(AccessRequest.id)).where(
        AccessRequest.status == AccessRequestStatus.PENDING
    )
    pending_access_requests = (await session.execute(pending_stmt)).scalar() or 0

    deduplication_ratio = (
        round((eligible_scans or 0) / eligible_targets, 2)
        if eligible_targets > 0
        else None
    )

    health, activity_highlights = await _build_overview_health_and_highlights(
        overdue_targets
    )

    return AdminOverviewResponse(
        total_users=total_users or 0,
        scanning_enabled_users=scanning_enabled_users or 0,
        total_scans=total_scans or 0,
        saved_active_scans=saved_active_scans or 0,
        eligible_scans=eligible_scans or 0,
        total_targets=total_targets,
        eligible_targets=eligible_targets,
        overdue_targets=overdue_targets,
        suspended_users=(total_users or 0) - (scanning_enabled_users or 0),
        dormant_targets=total_targets - eligible_targets,
        pending_access_requests=pending_access_requests,
        deduplication_ratio=deduplication_ratio,
        heartbeat_interval_seconds=backend_config.heartbeat_interval,
        target_cooldown_seconds=backend_config.target_cooldown,
        overdue_threshold_seconds=_get_target_grace_period_seconds(),
        version=__version__,
        health=health,
        activity_highlights=activity_highlights,
    )


# ===========================================================================
# 2. GET /api/admin/users
# ===========================================================================


@admin_router.get("/users")
async def list_users(
    admin: AdminUserDep,
    session: SessionDep,
    search: Optional[str] = Query(default=None),
    scanning_enabled: Optional[bool] = Query(default=None),
    is_invited: Optional[bool] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> AdminUserListResponse:
    """
    List, search, and filter users for administration.
    """
    conditions = []
    if search:
        search_term = f"%{search.strip()}%"
        conditions.append(
            or_(
                User.email.ilike(search_term),
                cast(User.id, String).ilike(search_term),
            )
        )
    if scanning_enabled is not None:
        conditions.append(User.scanning_enabled == scanning_enabled)
    if is_invited is not None:
        conditions.append(User.is_invited == is_invited)

    stmt = select(User)
    count_stmt = select(func.count(User.id))
    if conditions:
        stmt = stmt.where(and_(*conditions))
        count_stmt = count_stmt.where(and_(*conditions))

    total = (await session.execute(count_stmt)).scalar() or 0

    users_stmt = (
        stmt.order_by(User.created_at.desc(), User.id.desc())
        .offset(offset)
        .limit(limit)
    )
    users = (await session.execute(users_stmt)).scalars().all()

    # Batch scan counts per user
    user_ids = [u.id for u in users]
    scan_counts: dict[uuid.UUID, tuple[int, int]] = {}
    if user_ids:
        sc_stmt = (
            select(
                UserScan.user_id,
                func.count(UserScan.id),
                func.count(case((UserScan.is_active.is_(True), 1))),
            )
            .where(UserScan.user_id.in_(user_ids))
            .group_by(UserScan.user_id)
        )
        for uid, total_s, active_s in (await session.execute(sc_stmt)).all():
            scan_counts[uid] = (total_s or 0, active_s or 0)

    items = [
        AdminUserItem(
            id=u.id,
            email=u.email,
            is_admin=u.is_admin,
            is_invited=u.is_invited,
            scanning_enabled=u.scanning_enabled,
            has_pushover_token=bool(u.pushover_token),
            must_change_password=u.must_change_password,
            total_scans=scan_counts.get(u.id, (0, 0))[0],
            active_scans=scan_counts.get(u.id, (0, 0))[1],
            created_at=u.created_at,
        )
        for u in users
    ]

    return AdminUserListResponse(users=items, total=total)


# ===========================================================================
# 3. POST /api/admin/users
# ===========================================================================


@admin_router.post("/users", status_code=status.HTTP_201_CREATED)
async def create_user(
    body: AdminUserCreateRequest,
    admin: AdminUserDep,
    session: SessionDep,
) -> AdminUserDetailResponse:
    """
    Create a new user and assign them an initial password in session auth mode.
    """
    if backend_config.auth_mode != AuthMode.SESSION:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User creation with password is only supported in session auth mode",
        )

    email = body.email.strip().lower()
    existing = (
        await session.execute(select(User).where(func.lower(User.email) == email))
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A user with this email already exists",
        )

    new_user = User(
        email=email,
        password_hash=await hash_password_async(body.password),
        is_admin=body.is_admin,
        must_change_password=body.must_change_password,
        is_invited=body.is_invited,
        scanning_enabled=body.scanning_enabled,
    )
    await flush_new_user(session, new_user)

    audit = AdminAuditEvent(
        actor_id=admin.id,
        action="user.create",
        subject_type="user",
        subject_id=new_user.id,
        prev_value=None,
        new_value=None,
    )
    session.add(audit)
    await session.commit()
    await session.refresh(new_user)

    try:
        USERS_CREATED_TOTAL.inc()
    except Exception:
        pass

    return AdminUserDetailResponse(
        id=new_user.id,
        email=new_user.email,
        auth0_id=new_user.auth0_id,
        is_admin=new_user.is_admin,
        is_invited=new_user.is_invited,
        scanning_enabled=new_user.scanning_enabled,
        has_pushover_token=bool(new_user.pushover_token),
        must_change_password=new_user.must_change_password,
        total_scans=0,
        active_scans=0,
        created_at=new_user.created_at,
        updated_at=new_user.updated_at,
    )


# ===========================================================================
# 4. GET /api/admin/users/{id}
# ===========================================================================


@admin_router.get("/users/{user_id}")
async def get_user_detail(
    user_id: uuid.UUID,
    admin: AdminUserDep,
    session: SessionDep,
) -> AdminUserDetailResponse:
    """
    Get detailed user information and scan stats.
    """
    result = await session.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )

    sc_stmt = select(
        func.count(UserScan.id),
        func.count(case((UserScan.is_active.is_(True), 1))),
    ).where(UserScan.user_id == user.id)
    total_s, active_s = (await session.execute(sc_stmt)).one()

    return AdminUserDetailResponse(
        id=user.id,
        email=user.email,
        auth0_id=user.auth0_id,
        is_admin=user.is_admin,
        is_invited=user.is_invited,
        scanning_enabled=user.scanning_enabled,
        has_pushover_token=bool(user.pushover_token),
        must_change_password=user.must_change_password,
        total_scans=total_s or 0,
        active_scans=active_s or 0,
        created_at=user.created_at,
        updated_at=user.updated_at,
    )


# ===========================================================================
# 5. PATCH /api/admin/users/{id}
# ===========================================================================


async def _apply_user_access_updates(
    session: AsyncSession,
    *,
    admin: CurrentUser,
    user: User,
    body: AdminUserUpdateRequest,
) -> None:
    """
    Apply role, invitation, and scanning-status updates with audit events.

    Parameters
    ----------
    session : AsyncSession
        Database session tracking pending mutations.
    admin : CurrentUser
        Acting administrator performing the update.
    user : User
        Target user record being modified.
    body : AdminUserUpdateRequest
        Requested updates.
    """
    if body.is_admin is not None and body.is_admin != user.is_admin:
        if user.id == admin.id and not body.is_admin:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="You cannot remove your own administrator privileges.",
            )
        prev_admin = user.is_admin
        user.is_admin = body.is_admin
        session.add(
            AdminAuditEvent(
                actor_id=admin.id,
                action="user.is_admin",
                subject_type="user",
                subject_id=user.id,
                prev_value=prev_admin,
                new_value=body.is_admin,
            )
        )

    if body.is_invited is not None:
        if not body.is_invited:
            _ensure_invitation_revocable(admin, user)
        await _set_user_invited(
            session, admin=admin, user=user, is_invited=body.is_invited
        )

    if body.scanning_enabled is not None:
        prev_val = user.scanning_enabled
        user.scanning_enabled = body.scanning_enabled
        session.add(
            AdminAuditEvent(
                actor_id=admin.id,
                action="user.scanning_enabled",
                subject_type="user",
                subject_id=user.id,
                prev_value=prev_val,
                new_value=body.scanning_enabled,
            )
        )


async def _apply_user_credential_updates(
    session: AsyncSession,
    *,
    admin: CurrentUser,
    user: User,
    body: AdminUserUpdateRequest,
) -> None:
    """
    Apply session-mode password and rotation updates with audit events.

    Parameters
    ----------
    session : AsyncSession
        Database session tracking pending mutations.
    admin : CurrentUser
        Acting administrator performing the update.
    user : User
        Target user record being modified.
    body : AdminUserUpdateRequest
        Requested updates.
    """
    if body.must_change_password is not None:
        prev_mcp = user.must_change_password
        user.must_change_password = body.must_change_password
        session.add(
            AdminAuditEvent(
                actor_id=admin.id,
                action="user.must_change_password",
                subject_type="user",
                subject_id=user.id,
                prev_value=prev_mcp,
                new_value=body.must_change_password,
            )
        )

    if body.password is not None:
        user.password_hash = await hash_password_async(body.password)
        user.must_change_password = (
            body.must_change_password if body.must_change_password is not None else True
        )
        await session.execute(
            update(UserSession)
            .where(
                UserSession.user_id == user.id,
                UserSession.revoked_at.is_(None),
            )
            .values(revoked_at=datetime.datetime.now(tz=datetime.timezone.utc))
        )
        session.add(
            AdminAuditEvent(
                actor_id=admin.id,
                action="user.password_reset",
                subject_type="user",
                subject_id=user.id,
                prev_value=None,
                new_value=None,
            )
        )


@admin_router.patch("/users/{user_id}")
async def update_user(
    user_id: uuid.UUID,
    body: AdminUserUpdateRequest,
    admin: AdminUserDep,
    session: SessionDep,
) -> AdminUserDetailResponse:
    """
    Update a user's scanning access, invitation, role, or credentials and audit changes.
    """
    if (
        body.password is not None or body.must_change_password is not None
    ) and backend_config.auth_mode != AuthMode.SESSION:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password management is only supported in session auth mode.",
        )

    user_stmt = select(User).where(User.id == user_id).with_for_update()
    user = (await session.execute(user_stmt)).scalar_one_or_none()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )

    await _apply_user_access_updates(session, admin=admin, user=user, body=body)
    await _apply_user_credential_updates(session, admin=admin, user=user, body=body)

    await session.commit()
    await session.refresh(user)

    sc_stmt = select(
        func.count(UserScan.id),
        func.count(case((UserScan.is_active.is_(True), 1))),
    ).where(UserScan.user_id == user.id)
    total_s, active_s = (await session.execute(sc_stmt)).one()

    return AdminUserDetailResponse(
        id=user.id,
        email=user.email,
        auth0_id=user.auth0_id,
        is_admin=user.is_admin,
        is_invited=user.is_invited,
        scanning_enabled=user.scanning_enabled,
        has_pushover_token=bool(user.pushover_token),
        must_change_password=user.must_change_password,
        total_scans=total_s or 0,
        active_scans=active_s or 0,
        created_at=user.created_at,
        updated_at=user.updated_at,
    )


# ===========================================================================
# 5a-del. DELETE /api/admin/users/{id}
# ===========================================================================


@admin_router.delete("/users/{user_id}")
async def delete_admin_user(
    user_id: uuid.UUID,
    admin: AdminUserDep,
    session: SessionDep,
) -> AdminUserDeleteResponse:
    """Permanently delete a non-bootstrap, non-last-admin user account with audit logging."""
    result = await delete_user_account(
        session,
        user_id=user_id,
        actor_admin_id=admin.id,
    )
    return AdminUserDeleteResponse(
        status="deleted",
        user_id=result.user_id,
        auth0_identity_deleted=result.auth0_identity_deleted,
    )


def _ensure_invitation_revocable(admin: CurrentUser, user: User) -> None:
    """
    Refuse to revoke the invitation of the acting or bootstrap administrator.

    Parameters
    ----------
    admin : CurrentUser
        The administrator performing the change.
    user : User
        The account whose ``is_invited`` flag would be cleared.

    Raises
    ------
    HTTPException
        400 when ``user`` is the acting administrator or the configured
        bootstrap administrator, so an administrator cannot lock themselves
        or the deployment owner out.
    """
    if user.id == admin.id or user.email.lower() == backend_config.admin_email.lower():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You cannot revoke the invitation of your own or the bootstrap administrator account.",
        )


async def _sync_user_access_requests(
    session: AsyncSession,
    *,
    admin: CurrentUser,
    user: User,
    is_invited: bool,
    exclude_request_id: uuid.UUID | None = None,
) -> None:
    """
    Synchronize matching access requests when a user's invitation state changes.

    Parameters
    ----------
    session : AsyncSession
        Database session tracking pending mutations.
    admin : CurrentUser
        The administrator making the change.
    user : User
        The account whose invitation status changed.
    is_invited : bool
        The newly applied invitation state.
    exclude_request_id : uuid.UUID or None
        Optional access request already updated and audited by the caller.
    """
    target_statuses = (
        (AccessRequestStatus.PENDING.value, AccessRequestStatus.REJECTED.value)
        if is_invited
        else (AccessRequestStatus.APPROVED.value,)
    )
    conditions = [
        or_(
            AccessRequest.user_id == user.id,
            func.lower(AccessRequest.email) == user.email.strip().lower(),
        ),
        AccessRequest.status.in_(target_statuses),
    ]
    if exclude_request_id is not None:
        conditions.append(AccessRequest.id != exclude_request_id)

    matching_requests = (
        (
            await session.execute(
                select(AccessRequest).where(*conditions).with_for_update()
            )
        )
        .scalars()
        .all()
    )
    if not matching_requests:
        return

    now = datetime.datetime.now(tz=datetime.timezone.utc)
    new_status = (
        AccessRequestStatus.APPROVED.value
        if is_invited
        else AccessRequestStatus.REJECTED.value
    )
    action = "access_request.approve" if is_invited else "access_request.reject"
    for req in matching_requests:
        prev_status = req.status
        req.status = new_status
        req.reviewed_at = now
        req.reviewed_by_id = admin.id
        req.user_id = user.id
        session.add(
            AdminAuditEvent(
                actor_id=admin.id,
                action=action,
                subject_type="access_request",
                subject_id=req.id,
                prev_value=prev_status == AccessRequestStatus.APPROVED.value,
                new_value=is_invited,
            )
        )


async def _set_user_invited(
    session: AsyncSession,
    *,
    admin: CurrentUser,
    user: User,
    is_invited: bool,
    exclude_request_id: uuid.UUID | None = None,
) -> None:
    """
    Set ``User.is_invited``, sync matching access requests, and emit audit events.

    Parameters
    ----------
    session : AsyncSession
        Session that will persist the change; the caller commits.
    admin : CurrentUser
        The administrator making the change.
    user : User
        The account to update; unchanged values record no audit event.
    is_invited : bool
        The desired invitation state.
    exclude_request_id : uuid.UUID or None
        Optional access request already updated and audited by the caller.
    """
    if user.is_invited == is_invited:
        return
    prev_value = user.is_invited
    user.is_invited = is_invited
    session.add(
        AdminAuditEvent(
            actor_id=admin.id,
            action="user.is_invited",
            subject_type="user",
            subject_id=user.id,
            prev_value=prev_value,
            new_value=is_invited,
        )
    )
    await _sync_user_access_requests(
        session,
        admin=admin,
        user=user,
        is_invited=is_invited,
        exclude_request_id=exclude_request_id,
    )


def _access_request_item(access_request: AccessRequest) -> AdminAccessRequestItem:
    """Build the admin response row for an access request."""
    return AdminAccessRequestItem.model_validate(access_request, from_attributes=True)


# ===========================================================================
# Administrator messages
# ===========================================================================


@admin_router.post("/messages", status_code=status.HTTP_201_CREATED)
async def start_admin_message_thread(
    body: AdminMessageStartRequest,
    admin: AdminUserDep,
    session: SessionDep,
) -> AdminMessageCreateResponse:
    """Start a conversation with a selected user."""
    return await messages.start_message(
        session,
        participant_id=body.participant_id,
        body=body,
        initiator_admin_id=admin.id,
    )


@admin_router.get("/messages")
async def list_admin_messages(
    admin: AdminUserDep,
    session: SessionDep,
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    search: str | None = Query(default=None, max_length=200),
    initiator: MessageInitiator | None = Query(default=None),
    sort: MessageInboxSort = Query(default="activity"),
) -> AdminMessageListResponse:
    """List conversations by latest activity."""
    return await messages.list_messages(
        session,
        sender_id=None,
        limit=limit,
        offset=offset,
        search=search,
        initiator=initiator,
        sort=sort,
    )


@admin_router.get("/messages/{message_id}")
async def get_admin_message_thread(
    message_id: uuid.UUID,
    admin: AdminUserDep,
    session: SessionDep,
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> AdminMessageThreadResponse:
    """Read a conversation from the administrator inbox."""
    return await messages.get_thread(
        session, message_id, sender_id=None, limit=limit, offset=offset
    )


@admin_router.post(
    "/messages/{message_id}/replies", status_code=status.HTTP_201_CREATED
)
async def reply_to_admin_message_thread(
    message_id: uuid.UUID,
    body: AdminMessageReplyRequest,
    admin: AdminUserDep,
    session: SessionDep,
) -> AdminMessageReplyItem:
    """Send an administrator reply to a user's conversation."""
    return await messages.reply_to_thread(
        session,
        message_id,
        author_id=admin.id,
        author_is_admin=True,
        message=body.message,
    )


# ===========================================================================
# 5a. GET /api/admin/access-requests
# ===========================================================================


@admin_router.get("/access-requests")
async def list_access_requests(
    admin: AdminUserDep,
    session: SessionDep,
    request_status: Optional[Literal["pending", "approved", "rejected"]] = Query(
        default=None, alias="status"
    ),
    search: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> AdminAccessRequestListResponse:
    """
    List invitation requests, newest first, filtered by status or email/name search.
    """
    conditions = []
    if request_status is not None:
        conditions.append(AccessRequest.status == request_status)
    if search and search.strip():
        search_term = f"%{search.strip()}%"
        conditions.append(
            or_(
                AccessRequest.email.ilike(search_term),
                AccessRequest.name.ilike(search_term),
            )
        )

    stmt = select(AccessRequest)
    count_stmt = select(func.count(AccessRequest.id))
    if conditions:
        stmt = stmt.where(and_(*conditions))
        count_stmt = count_stmt.where(and_(*conditions))

    total = (await session.execute(count_stmt)).scalar() or 0
    rows = (
        (
            await session.execute(
                stmt.order_by(AccessRequest.created_at.desc(), AccessRequest.id.desc())
                .offset(offset)
                .limit(limit)
            )
        )
        .scalars()
        .all()
    )
    return AdminAccessRequestListResponse(
        access_requests=[_access_request_item(row) for row in rows], total=total
    )


# ===========================================================================
# 5b. PATCH /api/admin/access-requests/{id}
# ===========================================================================


@admin_router.patch("/access-requests/{request_id}")
async def update_access_request(
    request_id: uuid.UUID,
    body: AdminAccessRequestUpdateRequest,
    admin: AdminUserDep,
    session: SessionDep,
) -> AdminAccessRequestItem:
    """
    Approve or reject an invitation request, revoking access when it was approved.

    Approving links the request to the existing user with the same email (if
    any) and sets ``is_invited``. Rejecting a previously approved request
    clears ``is_invited`` for that user, except for the acting and bootstrap
    administrators. Status changes and ``is_invited`` changes are audited;
    repeating the current status records no new review.
    """
    access_request = (
        await session.execute(
            select(AccessRequest)
            .where(AccessRequest.id == request_id)
            .with_for_update()
        )
    ).scalar_one_or_none()
    if access_request is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Access request not found",
        )

    user: User | None = None
    if access_request.user_id is not None:
        user = (
            await session.execute(
                select(User).where(User.id == access_request.user_id).with_for_update()
            )
        ).scalar_one_or_none()
    if user is None:
        normalized_email = access_request.email.strip().lower()
        user = (
            await session.execute(
                select(User)
                .where(func.lower(User.email) == normalized_email)
                .with_for_update()
            )
        ).scalar_one_or_none()

    prev_status = access_request.status
    approving = body.status == AccessRequestStatus.APPROVED.value
    revoking = not approving and prev_status == AccessRequestStatus.APPROVED.value
    if revoking and user is not None:
        _ensure_invitation_revocable(admin, user)

    if body.status != prev_status:
        access_request.status = body.status
        access_request.reviewed_at = datetime.datetime.now(tz=datetime.timezone.utc)
        access_request.reviewed_by_id = admin.id
        session.add(
            AdminAuditEvent(
                actor_id=admin.id,
                action="access_request.approve"
                if approving
                else "access_request.reject",
                subject_type="access_request",
                subject_id=access_request.id,
                prev_value=prev_status == AccessRequestStatus.APPROVED.value,
                new_value=approving,
            )
        )

    if user is not None and approving:
        access_request.user_id = user.id
        await _set_user_invited(
            session,
            admin=admin,
            user=user,
            is_invited=True,
            exclude_request_id=access_request.id,
        )
    elif user is not None and revoking:
        access_request.user_id = user.id
        await _set_user_invited(
            session,
            admin=admin,
            user=user,
            is_invited=False,
            exclude_request_id=access_request.id,
        )

    await session.commit()
    await session.refresh(access_request)
    return _access_request_item(access_request)


def _build_scan_search_condition(raw_search: str) -> ColumnElement[bool]:
    """Build a cross-dialect case-insensitive scan search filter."""
    pattern = f"%{raw_search}%"
    compact_id_pattern = f"%{raw_search.replace('-', '')}%"
    search_clauses: list[ColumnElement[bool]] = [
        User.email.ilike(pattern),
        UserScan.destination_name.ilike(pattern),
        cast(UserScan.id, String).ilike(pattern),
        cast(UserScan.id, String).ilike(compact_id_pattern),
        exists(
            select(1).where(
                and_(
                    Campground.provider_id == UserScan.provider_id,
                    Campground.id == UserScan.campground_id,
                    Campground.name.ilike(pattern),
                )
            )
        ),
        exists(
            select(1).where(
                and_(
                    RecreationArea.provider_id == UserScan.provider_id,
                    RecreationArea.id == UserScan.recreation_area_id,
                    RecreationArea.name.ilike(pattern),
                )
            )
        ),
    ]
    try:
        parsed_uuid = uuid.UUID(raw_search)
    except ValueError:
        parsed_uuid = None
    if parsed_uuid is not None:
        search_clauses.append(UserScan.id == parsed_uuid)
    return or_(*search_clauses)


# ===========================================================================
# 5. GET /api/admin/scans
# ===========================================================================


async def _serialize_admin_scan_item(
    session: AsyncSession,
    s: UserScan,
    cg_map: dict[tuple[int, str], Campground],
    providers_map: dict[int, Provider],
    offering_data: OfferingResponseData,
) -> AdminSavedScanItem:
    """Serialize one UserScan row for the cross-user admin scan list."""
    if s.destination_type == "recreation_area" or s.offering_id:
        response = (
            (await offering_response(session, s, data=offering_data))[0]
            if s.offering_id
            else await _scan_to_response(s)
        )
        response_type = AdminOfferingScanItem if s.offering_id else AdminScanItem
        return response_type(
            **response.model_dump(),
            user_id=s.user_id,
            user_email=s.user.email,
            target_id=s.target_id,
            provider_name=_provider_display_name(s.provider_id, providers_map),
            is_eligible=is_scan_eligible(s.user.scanning_enabled, s.is_active),
            user_scanning_enabled=s.user.scanning_enabled,
        )
    cg_obj = cg_map.get((s.target.provider_id, s.target.campground_id))
    cg_tz = resolve_timezone(
        cg_obj.latitude if cg_obj else None,
        cg_obj.longitude if cg_obj else None,
    )
    now = eligibility.utc_now()
    campground_name = cg_obj.name if cg_obj is not None else (s.destination_name or "")
    return AdminScanItem(
        id=s.id,
        user_id=s.user_id,
        user_email=s.user.email,
        target_id=s.target_id,
        provider_id=s.target.provider_id,
        provider_name=_provider_display_name(s.target.provider_id, providers_map),
        destination_type="campground",
        destination_name=campground_name,
        recreation_area_id=cg_obj.recreation_area_id if cg_obj else None,
        recreation_area_name=(
            cg_obj.recreation_area.name if cg_obj and cg_obj.recreation_area else ""
        ),
        campground_id=s.target.campground_id,
        campground_name=campground_name,
        start_date=s.target.start_date,
        end_date=s.target.end_date,
        status=scan_lifecycle_status(
            s.target.end_date, is_active=s.is_active, tz=cg_tz, now=now
        ),
        is_active=s.is_active,
        is_eligible=is_scan_eligible(s.user.scanning_enabled, s.is_active),
        user_scanning_enabled=s.user.scanning_enabled,
        last_checked_at=s.target.last_checked_at,
        found_count=len(matching_scan_results(s, tz=cg_tz, now=now)),
        min_stay_length=s.min_stay_length,
        preferred_types=s.preferred_types or [],
        require_electric=s.require_electric,
        allowed_weekdays=s.allowed_weekdays or list(range(7)),
        row_version=s.row_version,
        created_at=s.created_at,
    )


@admin_router.get("/scans")
async def list_admin_scans(
    admin: AdminUserDep,
    session: SessionDep,
    owner_id: Optional[uuid.UUID] = Query(default=None),
    provider_id: Optional[int] = Query(default=None),
    search: Optional[str] = Query(default=None),
    is_active: Optional[bool] = Query(default=None),
    is_eligible: Optional[bool] = Query(default=None),
    target_status: Optional[Literal["active", "overdue", "dormant"]] = Query(
        default=None
    ),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> AdminScanListResponse:
    """
    List and filter scans across all users.
    """
    conditions = []
    if owner_id is not None:
        conditions.append(UserScan.user_id == owner_id)
    if provider_id is not None:
        conditions.append(UserScan.provider_id == provider_id)
    if is_active is not None:
        conditions.append(UserScan.is_active == is_active)
    if is_eligible is True:
        conditions.append(eligible_scan_condition())
    elif is_eligible is False:
        conditions.append(
            or_(
                User.scanning_enabled.is_(False),
                UserScan.is_active.is_(False),
            )
        )

    if target_status is not None:
        now = datetime.datetime.now(tz=datetime.timezone.utc)
        expired_today_ids = await _expired_today_target_ids(session, now=now)
        conditions.append(
            _target_status_condition(
                target_status, now=now, expired_today_ids=expired_today_ids
            )
        )

    if search and search.strip():
        conditions.append(_build_scan_search_condition(search.strip()))

    base_query = (
        select(UserScan)
        .join(User, User.id == UserScan.user_id)
        .outerjoin(UniqueTarget, UniqueTarget.id == UserScan.target_id)
        .options(
            joinedload(UserScan.user),
            *scan_load_options(),
        )
    )
    count_query = (
        select(func.count(UserScan.id))
        .join(User, User.id == UserScan.user_id)
        .outerjoin(UniqueTarget, UniqueTarget.id == UserScan.target_id)
    )

    if conditions:
        base_query = base_query.where(and_(*conditions))
        count_query = count_query.where(and_(*conditions))

    total = (await session.execute(count_query)).scalar() or 0

    scans_stmt = (
        base_query.order_by(UserScan.created_at.desc(), UserScan.id.desc())
        .offset(offset)
        .limit(limit)
    )
    scans = (await session.execute(scans_stmt)).unique().scalars().all()

    # Batch campgrounds and providers
    cg_keys = {(s.provider_id, s.campground_id) for s in scans if s.campground_id}
    cg_map = await _lookup_campgrounds_map(session, cg_keys)
    providers_map = await _lookup_providers_map(session)

    offering_data = await load_offering_responses(session, scans)
    items = [
        await _serialize_admin_scan_item(
            session, s, cg_map, providers_map, offering_data
        )
        for s in scans
    ]

    return AdminScanListResponse(scans=items, total=total)


def _filtered_campground_result_items(
    scan: UserScan,
    *,
    tz: datetime.tzinfo | None = None,
    now: datetime.datetime | None = None,
) -> list[ScanResultItem]:
    """Build criteria-filtered admin result items for a single-campground scan."""
    return [
        ScanResultItem(
            campsite_id=sr.campsite_id,
            campsite_name=sr.campsite_name,
            campsite_type=sr.campsite_type,
            is_electric=sr.is_electric,
            is_accessible=sr.is_accessible,
            available_dates=dates,
        )
        for sr, dates in matching_scan_results(scan, tz=tz, now=now)
    ]


async def _build_admin_scan_detail(
    session: AsyncSession, scan: UserScan
) -> AdminSavedScanDetailResponse:
    """Serialize one admin scan detail consistently after reads or updates."""
    providers_map = await _lookup_providers_map(session)
    if scan.destination_type == "recreation_area" or scan.offering_id:
        owner = _current_user_from_row(scan.user)
        owner_email = owner.email
        owner_scanning_enabled = owner.scanning_enabled
        detail = await get_scan(
            scan_id=scan.id,
            current_user=owner,
            session=session,
        )
        response_type = (
            AdminOfferingScanDetailResponse
            if scan.offering_id
            else AdminScanDetailResponse
        )
        return response_type(
            **detail.model_dump(),
            user_id=scan.user_id,
            user_email=owner_email,
            target_id=scan.target_id,
            provider_name=_provider_display_name(scan.provider_id, providers_map),
            is_eligible=is_scan_eligible(owner_scanning_enabled, detail.is_active),
            user_scanning_enabled=owner_scanning_enabled,
        )

    cg_map = await _lookup_campgrounds_map(
        session, {(scan.target.provider_id, scan.target.campground_id)}
    )
    cg = cg_map.get((scan.target.provider_id, scan.target.campground_id))
    cg_tz = resolve_timezone(
        cg.latitude if cg else None,
        cg.longitude if cg else None,
    )
    now = eligibility.utc_now()

    return AdminScanDetailResponse(
        id=scan.id,
        user_id=scan.user_id,
        user_email=scan.user.email,
        target_id=scan.target_id,
        provider_id=scan.target.provider_id,
        provider_name=_provider_display_name(scan.target.provider_id, providers_map),
        campground_id=scan.target.campground_id,
        campground_name=cg.name if cg else "",
        recreation_area_name=(
            cg.recreation_area.name if cg and cg.recreation_area else ""
        ),
        start_date=scan.target.start_date,
        end_date=scan.target.end_date,
        status=scan_lifecycle_status(
            scan.target.end_date, is_active=scan.is_active, tz=cg_tz, now=now
        ),
        is_active=scan.is_active,
        is_eligible=is_scan_eligible(scan.user.scanning_enabled, scan.is_active),
        user_scanning_enabled=scan.user.scanning_enabled,
        min_stay_length=scan.min_stay_length,
        preferred_types=scan.preferred_types or [],
        require_electric=scan.require_electric,
        allowed_weekdays=scan.allowed_weekdays or list(range(7)),
        row_version=scan.row_version,
        last_checked_at=scan.target.last_checked_at,
        created_at=scan.created_at,
        results=_filtered_campground_result_items(scan, tz=cg_tz, now=now),
    )


# ===========================================================================
# 6. GET /api/admin/scans/{id}
# ===========================================================================


@admin_router.get("/scans/{scan_id}")
async def get_admin_scan(
    scan_id: uuid.UUID,
    admin: AdminUserDep,
    session: SessionDep,
) -> AdminSavedScanDetailResponse:
    """
    Get detailed information for a single scan.
    """
    stmt = (
        select(UserScan)
        .options(
            joinedload(UserScan.user),
            *scan_load_options(),
        )
        .where(UserScan.id == scan_id)
    )
    scan = (await session.execute(stmt)).unique().scalar_one_or_none()
    if scan is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Scan not found",
        )

    return await _build_admin_scan_detail(session, scan)


# ===========================================================================
# 7. PATCH /api/admin/scans/{id}
# ===========================================================================


@admin_router.patch("/scans/{scan_id}")
async def update_admin_scan(
    scan_id: uuid.UUID,
    body: AdminScanUpdateRequest,
    admin: AdminUserDep,
    session: SessionDep,
) -> AdminSavedScanDetailResponse:
    """
    Toggle is_active for a scan and record an audit event.
    """
    stmt = (
        select(UserScan)
        .options(
            joinedload(UserScan.user),
            *scan_load_options(),
        )
        .where(UserScan.id == scan_id)
        .with_for_update(of=UserScan)
    )
    scan = (await session.execute(stmt)).unique().scalar_one_or_none()
    if scan is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Scan not found",
        )

    # If resuming, check whether user has scanning enabled
    if body.is_active is True and not scan.user.scanning_enabled:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "error": "ERR_SCANNING_DISABLED",
                "message": "Scanning is disabled for this user. Cannot resume scan.",
            },
        )

    prev_val = scan.is_active
    if scan.offering_id:
        await edit_offering(session, scan, ScanUpdateRequest(is_active=body.is_active))
    else:
        scan.is_active = body.is_active
        scan.definition_revision += 1
        scan.row_version += 1

    audit = AdminAuditEvent(
        actor_id=admin.id,
        action="scan.is_active",
        subject_type="scan",
        subject_id=scan.id,
        prev_value=prev_val,
        new_value=body.is_active,
    )
    session.add(audit)
    await session.commit()
    await session.refresh(scan)

    return await _build_admin_scan_detail(session, scan)


# ===========================================================================
# 8. GET /api/admin/targets/{id}
# ===========================================================================


@admin_router.get("/targets/{target_id}")
async def get_admin_target(
    target_id: uuid.UUID,
    admin: AdminUserDep,
    session: SessionDep,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> AdminTargetDetailResponse:
    """
    Get detailed information for a shared unique target and its subscribers.
    """
    stmt = select(UniqueTarget).where(UniqueTarget.id == target_id)
    target = (await session.execute(stmt)).scalar_one_or_none()
    if target is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Target not found",
        )

    cg_map = await _lookup_campgrounds_map(
        session, {(target.provider_id, target.campground_id)}
    )
    cg = cg_map.get((target.provider_id, target.campground_id))
    providers_map = await _lookup_providers_map(session)

    # Count subscribers (retaining linked scans even when catalog membership is disabled)
    sub_count_stmt = (
        select(
            func.count(func.distinct(UserScan.id)),
            func.count(
                func.distinct(
                    case(
                        (
                            and_(
                                eligible_scan_condition(),
                                live_target_condition(),
                            ),
                            UserScan.id,
                        )
                    )
                )
            ),
        )
        .join(User, User.id == UserScan.user_id)
        .join(UniqueTarget, _linked_target_condition())
        .where(UniqueTarget.id == target.id)
    )
    total_subs, elig_subs = (await session.execute(sub_count_stmt)).one()
    total_subscribers = total_subs or 0
    eligible_subscribers = elig_subs or 0

    # Determine status: dormant, overdue, or active
    now = datetime.datetime.now(tz=datetime.timezone.utc)
    is_expired = scan_has_expired(
        target.end_date,
        latitude=cg.latitude if cg else None,
        longitude=cg.longitude if cg else None,
        now=now,
    )
    if is_expired:
        eligible_subscribers = 0
    cutoff = now - datetime.timedelta(seconds=_get_target_grace_period_seconds())
    target_status: Literal["active", "overdue", "dormant"]
    last_check = target.last_checked_at or target.created_at
    if last_check.tzinfo is None:
        last_check = last_check.replace(tzinfo=datetime.timezone.utc)
    if eligible_subscribers == 0:
        target_status = "dormant"
    elif last_check < cutoff:
        target_status = "overdue"
    else:
        target_status = "active"

    # Paginated subscribers
    subs_stmt = (
        select(UserScan)
        .options(joinedload(UserScan.user))
        .join(UniqueTarget, _linked_target_condition())
        .where(UniqueTarget.id == target.id)
        .order_by(UserScan.created_at.desc(), UserScan.id.desc())
        .offset(offset)
        .limit(limit)
    )
    sub_scans = (await session.execute(subs_stmt)).unique().scalars().all()

    subscriber_items = [
        AdminTargetSubscriberItem(
            scan_id=s.id,
            user_id=s.user_id,
            user_email=s.user.email,
            is_active=s.is_active,
            is_eligible=is_scan_eligible(s.user.scanning_enabled, s.is_active),
            user_scanning_enabled=s.user.scanning_enabled,
            created_at=s.created_at,
        )
        for s in sub_scans
    ]

    return AdminTargetDetailResponse(
        id=target.id,
        provider_id=target.provider_id,
        provider_name=_provider_display_name(target.provider_id, providers_map),
        campground_id=target.campground_id or "",
        campground_name=cg.name if cg else "",
        start_date=target.start_date,
        end_date=target.end_date,
        hash=target.hash,
        last_checked_at=target.last_checked_at,
        created_at=target.created_at,
        total_subscribers=total_subscribers,
        eligible_subscribers=eligible_subscribers,
        status=target_status,
        overdue_threshold_seconds=_get_target_grace_period_seconds(),
        subscribers=subscriber_items,
        subscribers_total=total_subscribers,
    )


# ===========================================================================
# 9. GET /api/admin/audit
# ===========================================================================


@admin_router.get("/audit")
async def list_admin_audit(
    admin: AdminUserDep,
    session: SessionDep,
    action: Optional[str] = Query(default=None),
    actor: Optional[str] = Query(default=None),
    subject_type: Optional[Literal["user", "scan", "access_request"]] = Query(
        default=None
    ),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> AdminAuditListResponse:
    """
    Paginated audit log of administrator actions.
    """
    conditions: list[ColumnElement[bool]] = []
    if action and action.strip():
        conditions.append(AdminAuditEvent.action == action.strip())
    if subject_type is not None:
        conditions.append(AdminAuditEvent.subject_type == subject_type)
    if actor and actor.strip():
        actor_pattern = f"%{actor.strip()}%"
        conditions.append(User.email.ilike(actor_pattern))

    count_stmt = select(func.count(AdminAuditEvent.id)).outerjoin(
        User, User.id == AdminAuditEvent.actor_id
    )
    stmt = (
        select(AdminAuditEvent)
        .outerjoin(User, User.id == AdminAuditEvent.actor_id)
        .options(joinedload(AdminAuditEvent.actor))
    )
    if conditions:
        where_clause = and_(*conditions)
        count_stmt = count_stmt.where(where_clause)
        stmt = stmt.where(where_clause)

    total = (await session.execute(count_stmt)).scalar() or 0

    stmt = (
        stmt.order_by(AdminAuditEvent.created_at.desc(), AdminAuditEvent.id.desc())
        .offset(offset)
        .limit(limit)
    )
    events = (await session.execute(stmt)).unique().scalars().all()

    items = [
        AdminAuditEventItem(
            id=e.id,
            actor_id=e.actor_id,
            actor_email=(
                e.actor.email
                if e.actor
                else (
                    "Deleted administrator"
                    if e.actor_id is None
                    else "system@camply.local"
                )
            ),
            action=e.action,
            subject_type=e.subject_type,
            subject_id=e.subject_id,
            prev_value=e.prev_value,
            new_value=e.new_value,
            created_at=e.created_at,
        )
        for e in events
    ]

    return AdminAuditListResponse(events=items, total=total)


# ===========================================================================
# Operations Inspection
# ===========================================================================


@admin_router.get("/operations")
async def get_admin_operations(
    admin: AdminUserDep,
) -> AdminOperationsResponse:
    """
    Overview of Celery worker execution nodes, queue depth, and discovery status.
    """
    return await get_operations_overview()


@admin_router.get("/operations/tasks")
async def list_admin_operations_tasks(
    admin: AdminUserDep,
    session: SessionDep,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    task_name: Optional[str] = Query(default=None),
    outcome: Optional[str] = Query(default=None),
    provider: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
) -> AdminOperationsTasksResponse:
    """
    Paginated recent task executions from the Valkey telemetry stream.
    """
    providers_map = await _lookup_providers_map(session)
    db_providers = _provider_options_from_map(providers_map)
    return await get_recent_tasks(
        limit=limit,
        offset=offset,
        task_name=task_name,
        outcome=outcome,
        provider=provider,
        search=search,
        db_providers=db_providers,
    )


@admin_router.get("/operations/tasks/{task_id}")
async def get_admin_operations_task_detail(
    task_id: str,
    admin: AdminUserDep,
) -> AdminOperationsTaskDetail:
    """
    Detailed metadata for a single task execution.
    """
    try:
        item = await get_task_detail(task_id)
    except DistributedUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)
        ) from exc
    if item is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Task not found in telemetry history",
        )
    return item


@admin_router.post(
    "/operations/sync-providers",
    response_model=AdminSyncProvidersResponse,
)
async def sync_providers(
    admin: AdminUserDep,
) -> AdminSyncProvidersResponse:
    """
    Trigger a background task to synchronize metadata from all providers.

    Parameters
    ----------
    admin : CurrentUser
        The authenticated administrator initiating synchronization.

    Returns
    -------
    AdminSyncProvidersResponse
        Information about the dispatched background task.
    """
    try:
        already_running = False
        if backend_config.runtime_mode == "standalone":
            from camply.server.services.local_operations import get_runner

            already_running = get_runner().catalog_job is not None
        task_id = await trigger_provider_sync()
        logger.info(
            "Admin triggered provider metadata sync",
            admin_id=str(admin.id),
            task_id=task_id,
        )
        return AdminSyncProvidersResponse(
            task_id=task_id,
            status="running" if already_running else "queued",
            message="Metadata sync is already running."
            if already_running
            else "Metadata sync initiated for all providers.",
        )
    except HTTPException:
        raise
    except DistributedUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)
        ) from exc
    except Exception as exc:
        logger.exception("Failed to dispatch provider catalog sync", exc_info=exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Local provider sync is unavailable."
            if backend_config.runtime_mode == "standalone"
            else "Failed to dispatch provider sync task. Worker broker may be unreachable.",
        ) from exc


# ===========================================================================
# Trends & Metrics Proxy
# ===========================================================================


@admin_router.get("/trends")
async def get_trends(
    admin: AdminUserDep,
    session: SessionDep,
    group: str = Query(default="usage", pattern="^(usage|api|worker|provider)$"),
    range: str = Query(default="24h", pattern="^(24h|7d|30d)$"),
    endpoint: Optional[str] = Query(default=None),
    task_name: Optional[str] = Query(default=None),
    provider: Optional[str] = Query(default=None),
) -> AdminTrendsResponse:
    """
    Historical metrics and operational trends proxied from Prometheus.
    """
    providers_map = await _lookup_providers_map(session)
    provider_names = {str(pid): p.name for pid, p in providers_map.items()}
    provider_options = _provider_options_from_map(providers_map)

    provider_target_counts: dict[int, tuple[int, int]] = {}
    if group == "provider":
        now = datetime.datetime.now(tz=datetime.timezone.utc)
        cutoff = now - datetime.timedelta(seconds=_get_target_grace_period_seconds())
        expired_today_ids = await _expired_today_target_ids(session, now=now)
        unexpired_cond = _unexpired_target_condition(
            now=now, expired_today_ids=expired_today_ids
        )
        overdue_expr = or_(
            and_(
                UniqueTarget.last_checked_at.is_(None),
                UniqueTarget.created_at < cutoff,
            ),
            and_(
                UniqueTarget.last_checked_at.is_not(None),
                UniqueTarget.last_checked_at < cutoff,
            ),
        )
        counts_stmt = (
            select(
                UniqueTarget.provider_id,
                func.count(func.distinct(UniqueTarget.id)),
                func.count(func.distinct(case((overdue_expr, UniqueTarget.id)))),
            )
            .join(UserScan, subscriber_condition())
            .join(User, User.id == UserScan.user_id)
            .where(eligible_scan_condition(), unexpired_cond)
            .group_by(UniqueTarget.provider_id)
        )
        for pid, active_cnt, overdue_cnt in (await session.execute(counts_stmt)).all():
            provider_target_counts[int(pid)] = (
                int(active_cnt or 0),
                int(overdue_cnt or 0),
            )

    return await get_admin_trends(
        group=group,
        range_param=range,
        endpoint_filter=endpoint,
        task_name_filter=task_name,
        provider_filter=provider,
        provider_names=provider_names,
        provider_options=provider_options,
        provider_target_counts=provider_target_counts,
    )
