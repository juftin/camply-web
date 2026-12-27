"""Storage and ownership checks for private user-to-admin conversations."""

import uuid

from fastapi import HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from camply.db.models import AdminAuditEvent, AdminMessage, AdminMessageReply, User
from camply.server.config import backend_config
from camply.server.schemas import (
    AdminMessageCreateRequest,
    AdminMessageCreateResponse,
    AdminMessageItem,
    AdminMessageListItem,
    AdminMessageListResponse,
    AdminMessageReplyItem,
    AdminMessageThreadResponse,
    MessageInboxSort,
    MessageInitiator,
)


def _message_item(message: AdminMessage, email: str) -> AdminMessageItem:
    """Serialize a conversation's opening message."""
    return AdminMessageItem(
        id=message.id,
        sender_id=message.sender_id,
        sender_email=email,
        subject=message.subject,
        initiated_by_admin=message.initiator_admin_id is not None,
        message=message.message,
        created_at=message.created_at,
    )


async def start_message(
    session: AsyncSession,
    *,
    participant_id: uuid.UUID,
    body: AdminMessageCreateRequest,
    initiator_admin_id: uuid.UUID | None = None,
) -> AdminMessageCreateResponse:
    """Start a thread and audit administrator outreach in the same transaction."""
    if initiator_admin_id is not None:
        user = await session.get(User, participant_id)
        if user is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Recipient not found")
        if backend_config.invite_only and not user.is_invited:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "The recipient needs an invitation before they can receive messages.",
            )

    message = AdminMessage(
        id=uuid.uuid4(),
        sender_id=participant_id,
        initiator_admin_id=initiator_admin_id,
        subject=body.subject,
        message=body.message,
    )
    session.add(message)
    if initiator_admin_id is not None:
        session.add(
            AdminAuditEvent(
                actor_id=initiator_admin_id,
                action="message.start",
                subject_type="user",
                subject_id=participant_id,
                new_value=True,
            )
        )
    await session.commit()
    return AdminMessageCreateResponse(id=message.id)


async def list_messages(
    session: AsyncSession,
    *,
    sender_id: uuid.UUID | None,
    limit: int,
    offset: int,
    search: str | None = None,
    initiator: MessageInitiator | None = None,
    sort: MessageInboxSort = "activity",
) -> AdminMessageListResponse:
    """Apply inbox controls only to conversations visible to the caller."""
    conditions = []
    if sender_id is not None:
        conditions.append(AdminMessage.sender_id == sender_id)
    if initiator is not None:
        conditions.append(
            AdminMessage.initiator_admin_id.is_not(None)
            if initiator == "admin"
            else AdminMessage.initiator_admin_id.is_(None)
        )

    term = (search or "").strip().lower()
    if term:
        matches = [
            func.lower(AdminMessage.subject).contains(term, autoescape=True),
            func.lower(AdminMessage.message).contains(term, autoescape=True),
            select(AdminMessageReply.id)
            .where(
                AdminMessageReply.message_id == AdminMessage.id,
                func.lower(AdminMessageReply.message).contains(term, autoescape=True),
            )
            .exists(),
        ]
        if sender_id is None:
            matches.append(func.lower(User.email).contains(term, autoescape=True))
        conditions.append(or_(*matches))

    latest_reply = (
        select(func.max(AdminMessageReply.created_at))
        .where(AdminMessageReply.message_id == AdminMessage.id)
        .scalar_subquery()
    )
    activity = func.coalesce(latest_reply, AdminMessage.created_at)
    join_condition = User.id == AdminMessage.sender_id
    total = (
        await session.scalar(
            select(func.count(AdminMessage.id))
            .select_from(AdminMessage)
            .join(User, join_condition)
            .where(*conditions)
        )
        or 0
    )
    order_column = activity if sort == "activity" else AdminMessage.created_at
    order = (
        (order_column.asc(), AdminMessage.id.asc())
        if sort == "oldest"
        else (order_column.desc(), AdminMessage.id.desc())
    )
    rows = await session.execute(
        select(AdminMessage, User.email, activity)
        .join(User, join_condition)
        .where(*conditions)
        .order_by(*order)
        .offset(offset)
        .limit(limit)
    )
    return AdminMessageListResponse(
        messages=[
            AdminMessageListItem(
                **_message_item(message, email).model_dump(),
                last_activity_at=last_activity,
            )
            for message, email, last_activity in rows
        ],
        total=total,
    )


async def _get_message(
    session: AsyncSession, message_id: uuid.UUID, sender_id: uuid.UUID | None
) -> AdminMessageItem:
    """Resolve a conversation, returning the same 404 for missing and private threads."""
    stmt = (
        select(AdminMessage, User.email)
        .join(User, User.id == AdminMessage.sender_id)
        .where(AdminMessage.id == message_id)
    )
    if sender_id is not None:
        stmt = stmt.where(AdminMessage.sender_id == sender_id)
    row = (await session.execute(stmt)).one_or_none()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Conversation not found")
    return _message_item(row[0], row[1])


async def get_thread(
    session: AsyncSession,
    message_id: uuid.UUID,
    *,
    sender_id: uuid.UUID | None,
    limit: int,
    offset: int,
) -> AdminMessageThreadResponse:
    """Read the opening message and one newest-first page of replies."""
    original = await _get_message(session, message_id, sender_id)
    in_thread = AdminMessageReply.message_id == message_id
    total = (
        await session.scalar(select(func.count(AdminMessageReply.id)).where(in_thread))
        or 0
    )
    replies = await session.scalars(
        select(AdminMessageReply)
        .where(in_thread)
        .order_by(AdminMessageReply.created_at.desc(), AdminMessageReply.id.desc())
        .offset(offset)
        .limit(limit)
    )
    return AdminMessageThreadResponse(
        message=original,
        replies=[
            AdminMessageReplyItem.model_validate(reply, from_attributes=True)
            for reply in replies
        ],
        total=total,
    )


async def reply_to_thread(
    session: AsyncSession,
    message_id: uuid.UUID,
    *,
    author_id: uuid.UUID,
    author_is_admin: bool,
    message: str,
) -> AdminMessageReplyItem:
    """Append a reply as an administrator or as the conversation's owner."""
    await _get_message(session, message_id, None if author_is_admin else author_id)
    reply = AdminMessageReply(
        message_id=message_id,
        author_id=author_id,
        author_is_admin=author_is_admin,
        message=message,
    )
    session.add(reply)
    await session.flush()
    result = AdminMessageReplyItem.model_validate(reply, from_attributes=True)
    await session.commit()
    return result
