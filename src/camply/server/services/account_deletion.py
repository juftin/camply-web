"""Shared transactional account and personal-data erasure service."""

from __future__ import annotations

import datetime
import secrets
import uuid
from dataclasses import dataclass

import structlog
from fastapi import HTTPException, status
from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from camply.db.models import (
    AccessRequest,
    AdminAuditEvent,
    AdminMessage,
    AdminMessageReply,
    DeletedIdentity,
    NotificationOutbox,
    ScanTarget,
    User,
    UserScan,
    UserSession,
    WebPushSubscription,
)
from camply.server.auth import (
    evict_userinfo_cache,
    hash_auth0_subject,
    verify_password_async,
)
from camply.server.config import AuthMode, backend_config
from camply.server.services.auth0_management import (
    Auth0ManagementError,
    delete_auth0_user,
)

logger = structlog.getLogger(__name__)

_TOMBSTONE_TTL_HOURS: int = 24


@dataclass(frozen=True)
class AccountDeletionResult:
    """Outcome summary returned after permanent account erasure."""

    user_id: uuid.UUID
    auth0_identity_deleted: bool


async def _verify_self_session_password(
    user: User, candidate_password: str | None
) -> None:
    """Verify the user's current password during self-service session deletion."""
    password_verified = False
    if candidate_password:
        if user.password_hash is not None:
            password_verified = await verify_password_async(
                candidate_password, user.password_hash
            )
        elif (
            user.email.strip().lower() == backend_config.admin_email.strip().lower()
            and backend_config.login_password is not None
        ):
            password_verified = secrets.compare_digest(
                candidate_password.encode(),
                backend_config.login_password.encode(),
            )
    if not password_verified:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect",
        )


async def _ensure_not_last_admin(session: AsyncSession, user: User) -> None:
    """Block deletion of the sole remaining administrator account."""
    if not user.is_admin:
        return
    other_admins = (
        await session.scalar(
            select(func.count(User.id)).where(
                User.is_admin.is_(True),
                User.id != user.id,
            )
        )
        or 0
    )
    if other_admins == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "error": "ERR_LAST_ADMIN_PROTECTED",
                "message": "You cannot delete the only administrator account. Promote another user to administrator first.",
            },
        )


async def _validate_deletion_preconditions(
    session: AsyncSession,
    *,
    user_id: uuid.UUID,
    actor_admin_id: uuid.UUID | None,
    verify_confirm_email: str | None,
    verify_password_value: str | None,
) -> tuple[str | None, str]:
    """Validate confirmation inputs and guardrails before external HTTP I/O."""
    if actor_admin_id is None and backend_config.auth_mode == AuthMode.NONE:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "error": "ERR_DELETION_UNAVAILABLE",
                "message": "Account deletion is unavailable when automatic login is enabled.",
            },
        )
    if actor_admin_id is not None and actor_admin_id == user_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "error": "ERR_SELF_DELETE_USE_PROFILE",
                "message": "Use your Profile page to delete your own account.",
            },
        )

    user = await session.scalar(select(User).where(User.id == user_id))
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )

    target_email_lower = user.email.strip().lower()
    if (
        verify_confirm_email is not None
        and verify_confirm_email.strip().lower() != target_email_lower
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "error": "ERR_EMAIL_CONFIRMATION_MISMATCH",
                "message": "That email does not match your account email.",
            },
        )

    if actor_admin_id is None and backend_config.auth_mode == AuthMode.SESSION:
        await _verify_self_session_password(user, verify_password_value)

    if (
        backend_config.auth_mode in {AuthMode.NONE, AuthMode.SESSION}
        and target_email_lower == backend_config.admin_email.strip().lower()
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "error": "ERR_BOOTSTRAP_ADMIN_PROTECTED",
                "message": "You cannot delete the bootstrap administrator account.",
            },
        )

    await _ensure_not_last_admin(session, user)
    return user.auth0_id, target_email_lower


async def _erase_user_records(
    session: AsyncSession,
    *,
    user_id: uuid.UUID,
    target_auth0_id: str | None,
    target_email_lower: str,
    actor_admin_id: uuid.UUID | None,
) -> None:
    """Erase all user-owned data atomically while preserving shared observations and audit history."""
    locked_user = await session.scalar(
        select(User).where(User.id == user_id).with_for_update()
    )
    if locked_user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )
    await _ensure_not_last_admin(session, locked_user)

    scan_ids = list(
        (
            await session.scalars(
                select(UserScan.id).where(UserScan.user_id == user_id)
            )
        ).all()
    )

    outbox_condition = (
        or_(
            NotificationOutbox.user_id == user_id,
            NotificationOutbox.scan_id.in_(scan_ids),
        )
        if scan_ids
        else (NotificationOutbox.user_id == user_id)
    )
    await session.execute(delete(NotificationOutbox).where(outbox_condition))

    if scan_ids:
        await session.execute(
            delete(ScanTarget).where(ScanTarget.scan_id.in_(scan_ids))
        )
    await session.execute(delete(UserScan).where(UserScan.user_id == user_id))
    owned_conversations = or_(
        AdminMessage.sender_id == user_id, AdminMessage.initiator_admin_id == user_id
    )
    owned_messages = select(AdminMessage.id).where(owned_conversations)
    await session.execute(
        delete(AdminMessageReply).where(
            or_(
                AdminMessageReply.author_id == user_id,
                AdminMessageReply.message_id.in_(owned_messages),
            )
        )
    )
    await session.execute(delete(AdminMessage).where(owned_conversations))
    await session.execute(delete(UserSession).where(UserSession.user_id == user_id))
    await session.execute(
        delete(WebPushSubscription).where(WebPushSubscription.user_id == user_id)
    )
    await session.execute(
        delete(AccessRequest).where(
            or_(
                AccessRequest.user_id == user_id,
                func.lower(AccessRequest.email) == target_email_lower,
            )
        )
    )
    await session.execute(
        update(AccessRequest)
        .where(AccessRequest.reviewed_by_id == user_id)
        .values(reviewed_by_id=None)
    )
    await session.execute(
        update(AdminAuditEvent)
        .where(AdminAuditEvent.actor_id == user_id)
        .values(actor_id=None)
    )

    if target_auth0_id:
        now = datetime.datetime.now(tz=datetime.timezone.utc)
        await session.execute(
            delete(DeletedIdentity).where(DeletedIdentity.expires_at < now)
        )
        subject_hash = hash_auth0_subject(target_auth0_id)
        await session.execute(
            delete(DeletedIdentity).where(DeletedIdentity.subject_hash == subject_hash)
        )
        session.add(
            DeletedIdentity(
                subject_hash=subject_hash,
                deleted_at=now,
                expires_at=now + datetime.timedelta(hours=_TOMBSTONE_TTL_HOURS),
            )
        )

    if actor_admin_id is not None:
        session.add(
            AdminAuditEvent(
                actor_id=actor_admin_id,
                action="user.delete",
                subject_type="user",
                subject_id=user_id,
                prev_value=None,
                new_value=None,
            )
        )

    await session.execute(delete(User).where(User.id == user_id))
    await session.commit()


async def delete_user_account(
    session: AsyncSession,
    *,
    user_id: uuid.UUID,
    actor_admin_id: uuid.UUID | None = None,
    verify_confirm_email: str | None = None,
    verify_password_value: str | None = None,
    bearer_token: str | None = None,
) -> AccountDeletionResult:
    """
    Validate guardrails, optionally delete Auth0 identity, and permanently erase user data.

    Parameters
    ----------
    session : AsyncSession
        Active database session.
    user_id : uuid.UUID
        Database identifier of the account being deleted.
    actor_admin_id : uuid.UUID or None
        Administrator initiating deletion, or ``None`` for self-service.
    verify_confirm_email : str or None
        Optional email confirmation required from self-service clients.
    verify_password_value : str or None
        Current password required from self-service clients in ``session`` mode.
    bearer_token : str or None
        Raw Auth0 bearer token presented on the request, evicted from ``/userinfo`` cache.

    Returns
    -------
    AccountDeletionResult
        Deletion summary indicating whether an external Auth0 identity was removed.
    """
    target_auth0_id, target_email_lower = await _validate_deletion_preconditions(
        session,
        user_id=user_id,
        actor_admin_id=actor_admin_id,
        verify_confirm_email=verify_confirm_email,
        verify_password_value=verify_password_value,
    )
    # Release read transaction before issuing external Auth0 HTTP calls.
    await session.rollback()

    auth0_identity_deleted = False
    if target_auth0_id and backend_config.auth0_management_enabled:
        try:
            auth0_identity_deleted = await delete_auth0_user(target_auth0_id)
        except Auth0ManagementError:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail={
                    "error": "ERR_AUTH0_DELETION_FAILED",
                    "message": "Camply could not delete the login right now. No account data changed. Try again in a moment.",
                },
            ) from None

    await _erase_user_records(
        session,
        user_id=user_id,
        target_auth0_id=target_auth0_id,
        target_email_lower=target_email_lower,
        actor_admin_id=actor_admin_id,
    )

    if bearer_token:
        evict_userinfo_cache(bearer_token)

    logger.info(
        "user_account_deleted",
        user_id=str(user_id),
        initiated_by="admin" if actor_admin_id is not None else "self",
        auth0_identity_deleted=auth0_identity_deleted,
    )
    return AccountDeletionResult(
        user_id=user_id,
        auth0_identity_deleted=auth0_identity_deleted,
    )
