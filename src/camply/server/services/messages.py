"""Storage and ownership checks for private user-to-admin conversations."""

import uuid

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from camply.db.models import AdminMessage, AdminMessageReply, User
from camply.server.schemas import (
    AdminMessageItem,
    AdminMessageListResponse,
    AdminMessageReplyItem,
    AdminMessageThreadResponse,
)


def _message_item(message: AdminMessage, email: str) -> AdminMessageItem:
    """Serialize a conversation's opening message."""
    return AdminMessageItem(
        id=message.id,
        sender_id=message.sender_id,
        sender_email=email,
        subject=message.subject,
        message=message.message,
        created_at=message.created_at,
    )


async def list_messages(
    session: AsyncSession,
    *,
    sender_id: uuid.UUID | None,
    limit: int,
    offset: int,
) -> AdminMessageListResponse:
    """List conversations by latest activity, restricted to a sender when supplied."""
    stmt = select(AdminMessage, User.email).join(
        User, User.id == AdminMessage.sender_id
    )
    count_stmt = select(func.count(AdminMessage.id))
    if sender_id is not None:
        stmt = stmt.where(AdminMessage.sender_id == sender_id)
        count_stmt = count_stmt.where(AdminMessage.sender_id == sender_id)

    latest_reply = (
        select(func.max(AdminMessageReply.created_at))
        .where(AdminMessageReply.message_id == AdminMessage.id)
        .scalar_subquery()
    )
    activity = func.coalesce(latest_reply, AdminMessage.created_at)
    total = await session.scalar(count_stmt) or 0
    rows = await session.execute(
        stmt.order_by(activity.desc(), AdminMessage.id.desc())
        .offset(offset)
        .limit(limit)
    )
    return AdminMessageListResponse(
        messages=[_message_item(message, email) for message, email in rows],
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
