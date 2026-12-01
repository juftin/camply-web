"""Verify ``/api/me/devices``, mobile provider settings, and mobile test delivery."""

from __future__ import annotations

import asyncio
import uuid
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from camply.db.models import MobileDevice, User
from camply.db.notification_config import mobile_push_config
from camply.notifications.mobile import MobilePushDeliveryResult, MobilePushProvider
from camply.server.app import app
from camply.server.auth import CurrentUser, resolve_current_user
from tests.server.conftest import maker


@pytest.fixture(autouse=True)
def _clean_mobile_devices() -> None:
    """Ensure mobile device rows are cleaned between tests."""

    async def _clear() -> None:
        async with maker() as session:
            await session.execute(delete(MobileDevice))
            await session.commit()

    asyncio.run(_clear())


def test_register_list_transfer_unregister_and_delete_devices(
    test_client: TestClient,
) -> None:
    """Device lifecycle redacts push tokens, transfers ownership, and enforces isolation."""
    created = test_client.post(
        "/api/me/devices",
        json={
            "platform": "ios",
            "push_token": "synthetic-apns-token-1",
            "device_name": "Justin's iPhone",
        },
    )
    assert created.status_code == 200, created.text
    body = created.json()
    assert body["platform"] == "ios"
    assert body["device_name"] == "Justin's iPhone"
    assert "push_token" not in body
    assert "synthetic-apns-token-1" not in created.text
    device_id = body["id"]

    # Upserting the same token updates last_seen_at/name without duplicating rows.
    updated = test_client.post(
        "/api/me/devices",
        json={
            "platform": "ios",
            "push_token": "synthetic-apns-token-1",
            "device_name": "Renamed iPhone",
        },
    )
    assert updated.status_code == 200
    assert updated.json()["id"] == device_id
    assert updated.json()["device_name"] == "Renamed iPhone"

    listed = test_client.get("/api/me/devices")
    assert listed.status_code == 200
    assert len(listed.json()["items"]) == 1
    assert listed.json()["items"][0]["id"] == device_id

    # Create a second user and verify device isolation + ownership transfer on shared hardware.
    other_id = uuid.uuid4()

    async def _seed_other_user() -> None:
        async with maker() as session:
            session.add(
                User(
                    id=other_id,
                    email=f"other-{other_id.hex[:6]}@example.test",
                    is_invited=True,
                    scanning_enabled=True,
                )
            )
            await session.commit()

    asyncio.run(_seed_other_user())
    other_user = CurrentUser(
        id=other_id,
        email=f"other-{other_id.hex[:6]}@example.test",
        is_invited=True,
        scanning_enabled=True,
    )
    app.dependency_overrides[resolve_current_user] = lambda: other_user
    try:
        # Other user cannot delete first user's device.
        assert test_client.delete(f"/api/me/devices/{device_id}").status_code == 404
        # Other user's unregister does not remove first user's token.
        assert (
            test_client.post(
                "/api/me/devices/unregister",
                json={"push_token": "synthetic-apns-token-1"},
            ).status_code
            == 204
        )
        # Re-registering the same hardware token transfers ownership to the active user.
        transferred = test_client.post(
            "/api/me/devices",
            json={
                "platform": "ios",
                "push_token": "synthetic-apns-token-1",
                "device_name": "Shared iPhone",
            },
        )
        assert transferred.status_code == 200
        assert transferred.json()["id"] == device_id

        # Unregister removes the active user's token cleanly.
        assert (
            test_client.post(
                "/api/me/devices/unregister",
                json={"push_token": "synthetic-apns-token-1"},
            ).status_code
            == 204
        )
        assert test_client.get("/api/me/devices").json()["items"] == []
    finally:
        app.dependency_overrides.pop(resolve_current_user, None)

    # Original user no longer has the transferred device either.
    assert test_client.get("/api/me/devices").json()["items"] == []


def test_register_device_rejects_malformed_token(test_client: TestClient) -> None:
    """Reject empty, whitespace, or path-traversal push tokens."""
    for bad_token in ("", "   ", "bad/token", "token with space", "bad?query"):
        response = test_client.post(
            "/api/me/devices",
            json={"platform": "android", "push_token": bad_token},
        )
        assert response.status_code == 422


def test_me_reports_mobile_push_platforms_and_allows_mobile_provider(
    test_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Profile exposes configured platform slugs and persists ``mobile`` provider."""
    before = test_client.get("/api/me").json()
    monkeypatch.setattr(
        mobile_push_config,
        "configured_platforms",
        lambda: ["android", "ios"],
    )
    try:
        profile = test_client.get("/api/me")
        assert profile.status_code == 200
        assert profile.json()["mobile_push_platforms"] == ["android", "ios"]

        patched = test_client.patch("/api/me", json={"notification_provider": "mobile"})
        assert patched.status_code == 200
        assert patched.json()["notification_provider"] == "mobile"
    finally:
        test_client.patch(
            "/api/me",
            json={"notification_provider": before["notification_provider"]},
        )


def test_mobile_test_notification_validation_and_token_pruning(
    test_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Mobile test endpoint validates config/devices, sends alerts, and prunes stale tokens."""
    monkeypatch.setattr(mobile_push_config, "configured_platforms", list)
    resp = test_client.post(
        "/api/me/notifications/test", json={"notification_provider": "mobile"}
    )
    assert resp.status_code == 503

    monkeypatch.setattr(mobile_push_config, "configured_platforms", lambda: ["ios"])
    resp = test_client.post(
        "/api/me/notifications/test", json={"notification_provider": "mobile"}
    )
    assert resp.status_code == 400

    # Register an Android device while only iOS is configured -> 503 platform mismatch.
    android_reg = test_client.post(
        "/api/me/devices",
        json={"platform": "android", "push_token": "android-token-mismatch"},
    )
    assert android_reg.status_code == 200
    resp = test_client.post(
        "/api/me/notifications/test", json={"notification_provider": "mobile"}
    )
    assert resp.status_code == 503

    # Register an iOS device and test delivery with one stale token pruned.
    ios_reg = test_client.post(
        "/api/me/devices",
        json={"platform": "ios", "push_token": "ios-token-good"},
    )
    assert ios_reg.status_code == 200

    with patch.object(
        MobilePushProvider,
        "send_to_devices",
        new_callable=AsyncMock,
        return_value=MobilePushDeliveryResult(
            delivered=1,
            invalid_tokens=["android-token-mismatch"],
        ),
    ) as send_mock:
        resp = test_client.post(
            "/api/me/notifications/test", json={"notification_provider": "mobile"}
        )

    assert resp.status_code == 200
    assert resp.json() == {"status": "sent", "provider": "mobile"}
    send_mock.assert_awaited_once()

    async def _remaining_tokens() -> list[str]:
        async with maker() as session:
            return list((await session.scalars(select(MobileDevice.push_token))).all())

    assert asyncio.run(_remaining_tokens()) == ["ios-token-good"]

    # Delete the remaining device by ID.
    assert (
        test_client.delete(f"/api/me/devices/{ios_reg.json()['id']}").status_code == 204
    )
    assert test_client.get("/api/me/devices").json()["items"] == []


def test_access_request_notifies_mobile_admin(
    test_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Admins selecting ``mobile`` receive access-request push alerts on registered devices."""
    before = test_client.get("/api/me").json()
    monkeypatch.setattr(mobile_push_config, "configured_platforms", lambda: ["ios"])
    try:
        assert (
            test_client.patch(
                "/api/me", json={"notification_provider": "mobile"}
            ).status_code
            == 200
        )
        assert (
            test_client.post(
                "/api/me/devices",
                json={"platform": "ios", "push_token": "admin-ios-token"},
            ).status_code
            == 200
        )
        with patch.object(
            MobilePushProvider,
            "send_accepted",
            new_callable=AsyncMock,
            return_value=True,
        ) as send_mock:
            email = f"mobile-admin-req-{uuid.uuid4().hex[:8]}@example.test"
            resp = test_client.post("/api/request-access", json={"email": email})
        assert resp.status_code == 201
        send_mock.assert_awaited_once()
        assert send_mock.call_args.args[0]["devices"] == [
            {"platform": "ios", "push_token": "admin-ios-token"}
        ]
    finally:
        test_client.patch(
            "/api/me",
            json={"notification_provider": before["notification_provider"]},
        )
