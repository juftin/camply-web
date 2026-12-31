"""Router tests for notification onboarding persistence and derived readiness metadata."""

from __future__ import annotations

import asyncio
import datetime as dt
import os
import uuid
from unittest.mock import AsyncMock, patch

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from camply.db.models import User, WebPushSubscription
from camply.notifications.pushover import PushoverProvider
from camply.notifications.web_push import WebPushProvider, b64url_encode
from camply.server.app import app
from camply.server.auth import CurrentUser, resolve_current_user
from tests.server.conftest import maker


def _synthetic_keys() -> tuple[str, str]:
    private_key = ec.generate_private_key(ec.SECP256R1())
    pub = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.X962,
        format=serialization.PublicFormat.UncompressedPoint,
    )
    return b64url_encode(pub), b64url_encode(os.urandom(16))


def _seed_user(
    *,
    notification_providers: list[str] | None = None,
    pushover_token: str | None = None,
    ntfy_topic: str | None = None,
    completed_at: dt.datetime | None = None,
    password_hash: str | None = None,
) -> tuple[uuid.UUID, str]:
    user_id = uuid.uuid4()
    email = f"onboard-{user_id.hex[:8]}@example.test"

    async def _insert() -> None:
        async with maker() as session:
            user = User(
                id=user_id,
                email=email,
                is_invited=True,
                is_admin=False,
                scanning_enabled=True,
                notification_providers=notification_providers
                if notification_providers is not None
                else [],
                pushover_token=pushover_token,
                ntfy_topic=ntfy_topic or f"camply-{user_id.hex[:7]}",
                notification_onboarding_completed_at=completed_at,
                password_hash=password_hash,
            )
            session.add(user)
            await session.commit()

    asyncio.run(_insert())
    return user_id, email


def _override_user(user_id: uuid.UUID) -> None:
    async def _get_current() -> CurrentUser:
        async with maker() as session:
            user = await session.get(User, user_id)
            assert user is not None
            return CurrentUser(
                id=user.id,
                email=user.email,
                is_invited=user.is_invited,
                is_admin=user.is_admin,
                scanning_enabled=user.scanning_enabled,
                pushover_token=user.pushover_token,
                notification_providers=list(user.notification_providers),  # type: ignore[arg-type]
                ntfy_topic=user.ntfy_topic,
                ntfy_server_url=user.ntfy_server_url,
                ntfy_access_token=user.ntfy_access_token,
                notification_onboarding_completed_at=user.notification_onboarding_completed_at,
            )

    app.dependency_overrides[resolve_current_user] = _get_current


def _cleanup_user(user_id: uuid.UUID) -> None:
    app.dependency_overrides.pop(resolve_current_user, None)

    async def _delete() -> None:
        async with maker() as session:
            await session.execute(
                delete(WebPushSubscription).where(
                    WebPushSubscription.user_id == user_id
                )
            )
            await session.execute(delete(User).where(User.id == user_id))
            await session.commit()

    asyncio.run(_delete())


def test_new_user_starts_unconfigured_and_unonboarded(
    test_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """New users report incomplete onboarding, readiness false, and server pushover availability."""
    monkeypatch.setattr(PushoverProvider.config, "app_token", "")
    user_id, _ = _seed_user(notification_providers=[], pushover_token=None)
    _override_user(user_id)
    try:
        resp = test_client.get("/api/me")
        assert resp.status_code == 200
        data = resp.json()
        assert data["notifications_configured"] is False
        assert data["active_web_push_count"] == 0
        assert data["notification_onboarding_completed"] is False
        assert data["pushover_configured"] is False

        monkeypatch.setattr(PushoverProvider.config, "app_token", "synthetic-app")
        assert test_client.get("/api/me").json()["pushover_configured"] is True
    finally:
        _cleanup_user(user_id)


def test_skip_onboarding_persists_without_configuring_notifications(
    test_client: TestClient,
) -> None:
    """Skipping marks onboarding complete while leaving notifications_configured false."""
    user_id, _ = _seed_user(notification_providers=[], pushover_token=None)
    _override_user(user_id)
    try:
        before = test_client.get("/api/me").json()
        assert before["notification_onboarding_completed"] is False
        assert before["notifications_configured"] is False

        patched = test_client.patch(
            "/api/me", json={"notification_onboarding_completed": True}
        )
        assert patched.status_code == 200
        data = patched.json()
        assert data["notification_onboarding_completed"] is True
        assert data["notifications_configured"] is False
        assert data["notification_providers"] == []

        async def _check_timestamp() -> dt.datetime | None:
            async with maker() as session:
                row = await session.scalar(select(User).where(User.id == user_id))
                return row.notification_onboarding_completed_at if row else None

        first_stamp = asyncio.run(_check_timestamp())
        assert first_stamp is not None

        # Repeating PATCH preserves the original completion timestamp.
        second = test_client.patch(
            "/api/me", json={"notification_onboarding_completed": True}
        )
        assert second.status_code == 200
        assert asyncio.run(_check_timestamp()) == first_stamp
    finally:
        _cleanup_user(user_id)


def test_saving_ntfy_or_pushover_marks_onboarding_complete(
    test_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Saving a valid ntfy or Pushover channel marks onboarding complete and configured."""
    monkeypatch.setattr(PushoverProvider.config, "app_token", "synthetic-server-app")
    ntfy_user_id, _ = _seed_user(notification_providers=[], pushover_token=None)
    _override_user(ntfy_user_id)
    try:
        saved = test_client.patch(
            "/api/me",
            json={
                "notification_providers": ["ntfy"],
                "ntfy_topic": f"onboard-{ntfy_user_id.hex[:8]}",
            },
        )
        assert saved.status_code == 200
        assert saved.json()["notifications_configured"] is True
        assert saved.json()["notification_onboarding_completed"] is True
    finally:
        _cleanup_user(ntfy_user_id)

    po_user_id, _ = _seed_user(notification_providers=[], pushover_token=None)
    _override_user(po_user_id)
    try:
        saved = test_client.patch(
            "/api/me",
            json={"notification_providers": ["pushover"], "pushover_token": "po-key"},
        )
        assert saved.status_code == 200
        assert saved.json()["notifications_configured"] is True
        assert saved.json()["notification_onboarding_completed"] is True
    finally:
        _cleanup_user(po_user_id)


def test_web_push_registration_expiration_and_removal_readiness(
    test_client: TestClient,
) -> None:
    """Web Push readiness counts only active devices while preserving completed onboarding."""
    user_id, _ = _seed_user(notification_providers=["web_push"])
    _override_user(user_id)
    try:
        initial = test_client.get("/api/me").json()
        assert initial["notifications_configured"] is False
        assert initial["active_web_push_count"] == 0
        assert initial["notification_onboarding_completed"] is False

        p256dh, auth = _synthetic_keys()
        created = test_client.post(
            "/api/me/web-push/subscriptions",
            json={
                "endpoint": f"https://push.example.test/onboard/{uuid.uuid4().hex}",
                "p256dh": p256dh,
                "auth": auth,
            },
        )
        assert created.status_code == 201
        sub_id = created.json()["id"]

        after_reg = test_client.get("/api/me").json()
        assert after_reg["notifications_configured"] is True
        assert after_reg["active_web_push_count"] == 1
        assert after_reg["notification_onboarding_completed"] is True

        # Expired subscriptions do not count as active.
        async def _expire() -> None:
            async with maker() as session:
                sub = await session.get(WebPushSubscription, uuid.UUID(sub_id))
                assert sub is not None
                sub.expired_at = dt.datetime.now(dt.timezone.utc)
                await session.commit()

        asyncio.run(_expire())
        after_expire = test_client.get("/api/me").json()
        assert after_expire["notifications_configured"] is False
        assert after_expire["active_web_push_count"] == 0
        assert after_expire["notification_onboarding_completed"] is True

        # Deleting the last subscription keeps onboarding complete and readiness false.
        deleted = test_client.delete(f"/api/me/web-push/subscriptions/{sub_id}")
        assert deleted.status_code == 204
        after_delete = test_client.get("/api/me").json()
        assert after_delete["notifications_configured"] is False
        assert after_delete["active_web_push_count"] == 0
        assert after_delete["notification_onboarding_completed"] is True
    finally:
        _cleanup_user(user_id)


def test_test_notification_does_not_complete_onboarding_and_uses_notifications_route(
    test_client: TestClient,
) -> None:
    """POST /api/me/notifications/test ignores onboarding flag and routes Web Push to /notifications."""
    user_id, _ = _seed_user(notification_providers=[], pushover_token=None)
    _override_user(user_id)
    try:
        p256dh, auth = _synthetic_keys()
        sub = test_client.post(
            "/api/me/web-push/subscriptions",
            json={
                "endpoint": f"https://push.example.test/test/{uuid.uuid4().hex}",
                "p256dh": p256dh,
                "auth": auth,
            },
        ).json()

        # Fresh enrollment enabled web_push; clear onboarding and pause web_push to confirm test stays side-effect-free.
        async def _reset_for_test() -> None:
            async with maker() as session:
                user_row = await session.get(User, user_id)
                assert user_row is not None
                user_row.notification_providers = []
                user_row.notification_onboarding_completed_at = None
                await session.commit()

        asyncio.run(_reset_for_test())
        before = test_client.get("/api/me").json()
        assert before["notification_onboarding_completed"] is False

        with patch.object(
            WebPushProvider,
            "send_to_subscriptions",
            new_callable=AsyncMock,
            return_value=type(
                "Delivery",
                (),
                {
                    "sent_ids": [uuid.UUID(sub["id"])],
                    "expired_ids": [],
                    "accepted": True,
                },
            )(),
        ) as send:
            res = test_client.post(
                "/api/me/notifications/test",
                json={
                    "notification_provider": "web_push",
                    "notification_onboarding_completed": True,
                },
            )
        assert res.status_code == 200
        assert send.call_args.kwargs["payload"].metadata["route"] == "/notifications"
        assert test_client.get("/api/me").json() == before
    finally:
        _cleanup_user(user_id)


def test_existing_backfilled_user_bypasses_onboarding_but_is_unconfigured(
    test_client: TestClient,
) -> None:
    """An existing user with a completion timestamp and no credentials reports configured=False, completed=True."""
    user_id, _ = _seed_user(
        notification_providers=[],
        pushover_token=None,
        completed_at=dt.datetime.now(dt.timezone.utc),
    )
    _override_user(user_id)
    try:
        data = test_client.get("/api/me").json()
        assert data["notifications_configured"] is False
        assert data["notification_onboarding_completed"] is True
    finally:
        _cleanup_user(user_id)


def test_me_reports_per_client_type_active_web_push_counts(
    test_client: TestClient,
) -> None:
    """GET /api/me breaks down active Web Push counts by mobile_app, pwa, and browser."""
    user_id, _ = _seed_user(notification_providers=["web_push"])
    _override_user(user_id)
    try:
        p1, a1 = _synthetic_keys()
        p2, a2 = _synthetic_keys()
        p3, a3 = _synthetic_keys()
        p4, a4 = _synthetic_keys()
        relay = "https://relay.example.test/api/push/v1/push"

        native = test_client.post(
            "/api/me/web-push/subscriptions",
            json={
                "endpoint": f"{relay}/{uuid.uuid4().hex}",
                "p256dh": p1,
                "auth": a1,
                "device_label": "Camply on iOS",
                "client_type": "mobile_app",
            },
        )
        assert native.status_code == 201
        assert native.json()["client_type"] == "mobile_app"

        pwa = test_client.post(
            "/api/me/web-push/subscriptions",
            json={
                "endpoint": f"https://push.example.test/pwa/{uuid.uuid4().hex}",
                "p256dh": p2,
                "auth": a2,
                "device_label": "Safari on iPhone",
                "client_type": "pwa",
            },
        )
        assert pwa.status_code == 201
        assert pwa.json()["client_type"] == "pwa"

        browser = test_client.post(
            "/api/me/web-push/subscriptions",
            json={
                "endpoint": f"https://push.example.test/browser/{uuid.uuid4().hex}",
                "p256dh": p3,
                "auth": a3,
                "device_label": "Chrome on macOS",
                "client_type": "browser",
            },
        )
        assert browser.status_code == 201
        assert browser.json()["client_type"] == "browser"

        expired = test_client.post(
            "/api/me/web-push/subscriptions",
            json={
                "endpoint": f"{relay}/{uuid.uuid4().hex}",
                "p256dh": p4,
                "auth": a4,
                "device_label": "Camply on Android",
            },
        )
        assert expired.status_code == 201
        expired_id = uuid.UUID(expired.json()["id"])

        async def _expire() -> None:
            async with maker() as session:
                sub = await session.get(WebPushSubscription, expired_id)
                assert sub is not None
                sub.expired_at = dt.datetime.now(dt.timezone.utc)
                await session.commit()

        asyncio.run(_expire())

        me = test_client.get("/api/me").json()
        assert me["notifications_configured"] is True
        assert me["active_web_push_count"] == 3
        assert me["active_mobile_app_push_count"] == 1
        assert me["active_pwa_push_count"] == 1
        assert me["active_browser_push_count"] == 1
    finally:
        _cleanup_user(user_id)


def test_enrolling_web_push_preserves_other_methods_and_renewal_respects_pause(
    test_client: TestClient,
) -> None:
    """Fresh enrollment adds web_push without clearing ntfy/pushover; renewal respects pause."""
    user_id, _ = _seed_user(
        notification_providers=["ntfy", "pushover"],
        pushover_token="po-saved",
    )
    _override_user(user_id)
    try:
        p1, a1 = _synthetic_keys()
        p2, a2 = _synthetic_keys()
        relay = "https://relay.example.test/api/push/v1/push"

        created = test_client.post(
            "/api/me/web-push/subscriptions",
            json={
                "endpoint": f"{relay}/{uuid.uuid4().hex}",
                "p256dh": p1,
                "auth": a1,
                "client_type": "mobile_app",
            },
        )
        assert created.status_code == 201
        sub_id = created.json()["id"]

        after_enroll = test_client.get("/api/me").json()
        assert after_enroll["notification_providers"] == [
            "mobile_app",
            "ntfy",
            "pushover",
        ]
        assert after_enroll["notifications_configured"] is True

        # User pauses web_push while keeping ntfy and pushover active.
        paused = test_client.patch(
            "/api/me", json={"notification_providers": ["ntfy", "pushover"]}
        )
        assert paused.status_code == 200
        assert paused.json()["notification_providers"] == ["ntfy", "pushover"]
        assert paused.json()["notifications_configured"] is True

        # Background token renewal (replace_subscription_id) does NOT re-enable web_push.
        renewed = test_client.post(
            "/api/me/web-push/subscriptions",
            json={
                "endpoint": f"{relay}/{uuid.uuid4().hex}",
                "p256dh": p2,
                "auth": a2,
                "client_type": "mobile_app",
                "replace_subscription_id": sub_id,
            },
        )
        assert renewed.status_code == 201
        assert test_client.get("/api/me").json()["notification_providers"] == [
            "ntfy",
            "pushover",
        ]
    finally:
        _cleanup_user(user_id)
