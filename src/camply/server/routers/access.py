"""Access request router."""

import structlog
from fastapi import APIRouter, BackgroundTasks, Request, status
from sqlalchemy import insert, select
from sqlalchemy.exc import IntegrityError

from camply.db.models import AccessRequest, User
from camply.server.dependencies import SessionDep
from camply.server.metrics import ACCESS_REQUESTS_TOTAL
from camply.server.schemas import AccessRequestCreate, AccessRequestResponse
from camply.server.services.access_requests import queue_access_request_alert

logger = structlog.get_logger(__name__)

access_router = APIRouter(tags=["access"])


@access_router.post("/request-access", status_code=status.HTTP_201_CREATED)
async def request_access(
    body: AccessRequestCreate,
    request: Request,
    session: SessionDep,
    background_tasks: BackgroundTasks,
) -> AccessRequestResponse:
    """Submit an invitation request.

    Link the request immediately if a verified Auth0 account already exists.
    Duplicate emails are silently accepted (idempotent).
    """
    normalized_email = body.email.strip().lower()
    matching_user_id = (
        select(User.id)
        .where(User.email == normalized_email, User.auth0_id.is_not(None))
        .with_for_update(read=True, key_share=True)
        .scalar_subquery()
    )
    try:
        # Resolve and lock the account as part of the insert so deletion cannot
        # leave a stale foreign key between a lookup and the write.
        await session.execute(
            insert(AccessRequest).values(
                email=normalized_email, name=body.name, user_id=matching_user_id
            )
        )
        await session.commit()
    except IntegrityError:
        await session.rollback()
        existing = await session.scalar(
            select(AccessRequest.id).where(AccessRequest.email == normalized_email)
        )
        if existing is None:
            raise
        logger.info("Duplicate access request ignored", email=normalized_email)
    else:
        ACCESS_REQUESTS_TOTAL.inc()
        await queue_access_request_alert(
            session=session,
            request=request,
            background_tasks=background_tasks,
            email=normalized_email,
            name=body.name,
        )

    logger.info("Invitation requested", email=body.email, name=body.name)
    return AccessRequestResponse(
        message="Thank you! Your invitation request has been received."
    )
