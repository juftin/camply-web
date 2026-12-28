"""
Access request router — ``/api/request-access`` endpoint.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

import structlog
from fastapi import APIRouter, BackgroundTasks, Request, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from camply.db.config import db
from camply.db.models import AccessRequest, User
from camply.db.notification_config import (
    normalize_notification_providers,
    ntfy_config,
)
from camply.notifications.base import NotificationDTO
from camply.notifications.ntfy import NtfyProvider
from camply.notifications.pushover import PushoverProvider
from camply.notifications.token_crypto import decrypt_notification_token
from camply.notifications.web_push import (
    VapidKeyPair,
    WebPushProvider,
    get_or_create_vapid_keys,
    load_user_web_push_targets,
    prune_and_touch_subscriptions,
)
from camply.server.config import backend_config
from camply.server.dependencies import SessionDep
from camply.server.metrics import ACCESS_REQUESTS_TOTAL
from camply.server.rate_limits import RateLimits
from camply.server.schemas import AccessRequestCreate, AccessRequestResponse

logger = structlog.getLogger(__name__)

access_router = APIRouter(tags=["access"])


async def _load_admin_notification_targets(
    session: AsyncSession,
) -> list[dict[str, Any]]:
    """
    Collect plain notification target configs for eligible administrators.

    Parameters
    ----------
    session : AsyncSession
        Active database session.

    Returns
    -------
    list[dict[str, Any]]
        Serializable per-admin target dictionaries ready for background delivery.
    """
    result = await session.execute(
        select(User).where(
            User.is_admin.is_(True),
            User.scanning_enabled.is_(True),
        )
    )
    admins = result.scalars().all()
    targets: list[dict[str, Any]] = []
    has_pushover_app_token = bool(PushoverProvider.config.app_token)
    vapid_keys: VapidKeyPair | None = None
    for admin in admins:
        enabled = normalize_notification_providers(admin.notification_providers)
        if "ntfy" in enabled and admin.ntfy_topic and admin.ntfy_topic.strip():
            ntfy_token = decrypt_notification_token(admin.ntfy_access_token)
            targets.append(
                {
                    "provider": "ntfy",
                    "user_id": str(admin.id),
                    "config": {
                        "topic": admin.ntfy_topic,
                        "server_url": ntfy_config.publish_server(admin.ntfy_server_url),
                        "access_token": ntfy_token,
                    },
                }
            )
        for push_provider in ("mobile_app", "web_push"):
            if push_provider in enabled:
                subscriptions = await load_user_web_push_targets(
                    session, admin.id, client_scope=push_provider
                )
                if subscriptions:
                    if vapid_keys is None:
                        vapid_keys = await get_or_create_vapid_keys(session)
                    targets.append(
                        {
                            "provider": push_provider,
                            "user_id": str(admin.id),
                            "subscriptions": subscriptions,
                            "vapid_keys": vapid_keys,
                        }
                    )
        if "pushover" in enabled and admin.pushover_token and has_pushover_app_token:
            pushover_token = decrypt_notification_token(admin.pushover_token)
            if pushover_token:
                targets.append(
                    {
                        "provider": "pushover",
                        "user_id": str(admin.id),
                        "pushover_token": pushover_token,
                    }
                )
    return targets


def _build_access_request_notification(email: str, name: str | None) -> NotificationDTO:
    """
    Build the admin notification payload for a newly persisted access request.

    Parameters
    ----------
    email : str
        Normalized requester email address.
    name : str or None
        Optional requester name.

    Returns
    -------
    NotificationDTO
        Notification payload describing the new request.
    """
    today = dt.datetime.now(dt.timezone.utc).date()
    clean_name = name.strip() if name else ""
    requester = f"{clean_name} ({email})" if clean_name else email
    return NotificationDTO(
        title="New Camply access request",
        message=f"{requester} requested invitation access to Camply.",
        booking_url="",
        url_title="Open Camply",
        park_name="Access request",
        campsite_name=email,
        start_date=today,
        end_date=today + dt.timedelta(days=1),
        metadata={"route": "/admin/invitations"},
    )


async def _notify_admins_of_access_request(
    targets: list[dict[str, Any]],
    payload: NotificationDTO,
) -> None:
    """
    Deliver best-effort admin alerts without failing requests or logging secrets.

    Parameters
    ----------
    targets : list[dict[str, Any]]
        Plain target dictionaries extracted from eligible admin records.
    payload : NotificationDTO
        Notification payload to send to each configured admin.
    """
    ntfy_provider = NtfyProvider()
    pushover_provider = PushoverProvider()
    web_push_provider = WebPushProvider()
    for target in targets:
        provider_name = str(target["provider"])
        user_id = str(target["user_id"])
        try:
            if provider_name == "ntfy":
                accepted = await ntfy_provider.send_accepted(target["config"], payload)
            elif provider_name in {"mobile_app", "web_push"}:
                delivery = await web_push_provider.send_to_subscriptions(
                    subscriptions=target["subscriptions"],
                    vapid_keys=target["vapid_keys"],
                    payload=payload,
                )
                if delivery.expired_ids or delivery.sent_ids:
                    try:
                        async with db.get_session() as cleanup_session:
                            await prune_and_touch_subscriptions(
                                cleanup_session, delivery
                            )
                    except Exception as cleanup_exc:
                        logger.warning(
                            "Failed to update Web Push subscription state after admin alert",
                            admin_user_id=user_id,
                            error_type=type(cleanup_exc).__name__,
                        )
                accepted = delivery.accepted
            else:
                accepted = await pushover_provider.send_accepted(
                    target["pushover_token"], payload
                )
            if accepted is not True:
                logger.warning(
                    "Admin access request notification was not accepted",
                    admin_user_id=user_id,
                    provider=provider_name,
                )
        except Exception as exc:
            logger.warning(
                "Admin access request notification failed",
                admin_user_id=user_id,
                provider=provider_name,
                error_type=type(exc).__name__,
            )


@access_router.post("/request-access", status_code=status.HTTP_201_CREATED)
async def request_access(
    body: AccessRequestCreate,
    request: Request,
    session: SessionDep,
    background_tasks: BackgroundTasks,
) -> AccessRequestResponse:
    """Submit an invitation request.

    Duplicate emails are silently accepted (idempotent).
    """
    access_req = AccessRequest(email=body.email, name=body.name)
    normalized_email = access_req.email
    session.add(access_req)
    created = False
    try:
        await session.commit()
        ACCESS_REQUESTS_TOTAL.inc()
        created = True
    except IntegrityError:
        await session.rollback()
        logger.info("Duplicate access request ignored", email=body.email)

    if created:
        should_notify = True
        cooldown = backend_config.access_request_alert_cooldown_seconds
        store: RateLimits | None = getattr(request.app.state, "api_rate_limits", None)
        if cooldown > 0 and store is not None:
            should_notify = await store.try_acquire_cooldown(
                "access-request-admin-alert", cooldown
            )
            if not should_notify:
                logger.info(
                    "Admin access-request alert suppressed during cooldown",
                    cooldown_seconds=cooldown,
                )
        if should_notify:
            try:
                targets = await _load_admin_notification_targets(session=session)
            except Exception as exc:
                logger.warning(
                    "Failed to load admin notification targets",
                    error_type=type(exc).__name__,
                )
            else:
                if targets:
                    payload = _build_access_request_notification(
                        email=normalized_email,
                        name=body.name,
                    )
                    background_tasks.add_task(
                        _notify_admins_of_access_request,
                        targets=targets,
                        payload=payload,
                    )

    logger.info("Invitation requested", email=body.email, name=body.name)
    return AccessRequestResponse(
        message="Thank you! Your invitation request has been received."
    )
