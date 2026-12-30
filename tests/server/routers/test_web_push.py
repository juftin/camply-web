"""API tests for Web Push VAPID config, subscription CRUD, test alerts, and admin alerts."""

from __future__ import annotations

import asyncio
import os
import uuid
from unittest.mock import AsyncMock, patch

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from camply.db.models import User, WebPushSubscription, WebPushVapidKey
from camply.db.notification_config import web_push_config
from camply.notifications.web_push import (
    WebPushDeliveryResult,
    WebPushProvider,
    b64url_encode,
    load_user_web_push_targets,
    prune_and_touch_subscriptions,
)
from camply.server.app import app
from camply.server.auth import CurrentUser, resolve_current_user
from tests.server.conftest import maker


def _synthetic_keys() -> tuple[str, str]:
    """Generate synthetic browser P-256 public key and 16-byte auth secret."""
    private_key = ec.generate_private_key(ec.SECP256R1())
    pub = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.X962,
        format=serialization.PublicFormat.UncompressedPoint,
    )
    return b64url_encode(pub), b64url_encode(os.urandom(16))


def _clear_web_push_tables() -> None:
    """Clear Web Push rows between isolated API tests."""

    async def _clear() -> None:
        async with maker() as session:
            await session.execute(delete(WebPushSubscription))
            await session.execute(delete(WebPushVapidKey))
            await session.commit()

    asyncio.run(_clear())


def test_vapid_config_auto_generates_and_never_exposes_private_key(
    test_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """GET /api/me/web-push/config auto-generates once and exposes only public_key."""
    _clear_web_push_tables()
    monkeypatch.setattr(web_push_config, "public_key", None)
    monkeypatch.setattr(web_push_config, "private_key", None)

    first = test_client.get("/api/me/web-push/config")
    second = test_client.get("/api/me/web-push/config")
    assert first.status_code == 200
    assert second.status_code == 200
    data = first.json()
    assert list(data.keys()) == ["vapid_public_key"]
    assert data["vapid_public_key"] == second.json()["vapid_public_key"]
    assert "private" not in first.text.lower()

    async def _fetch_private() -> str:
        async with maker() as session:
            row = await session.scalar(select(WebPushVapidKey))
            assert row is not None
            return row.private_key

    private_key = asyncio.run(_fetch_private())
    assert private_key not in first.text


def test_subscription_writes_reject_an_account_change(test_client: TestClient) -> None:
    """An in-flight enrollment can only write to the account that initiated it."""
    _clear_web_push_tables()
    account = test_client.get("/api/me").json()["id"]
    stale = str(uuid.uuid4())
    p256dh, auth = _synthetic_keys()
    path = "/api/me/web-push/subscriptions"
    body = {
        "endpoint": f"https://push.example.test/sub/{uuid.uuid4().hex}",
        "p256dh": p256dh,
        "auth": auth,
    }
    assert (
        test_client.post(
            path, params={"expected_account_id": stale}, json=body
        ).status_code
        == 409
    )
    assert test_client.get(path).json()["items"] == []
    created = test_client.post(path, params={"expected_account_id": account}, json=body)
    assert created.status_code == 201
    subscription = f"{path}/{created.json()['id']}"
    assert (
        test_client.delete(
            subscription, params={"expected_account_id": stale}
        ).status_code
        == 409
    )
    assert (
        test_client.delete(
            subscription, params={"expected_account_id": account}
        ).status_code
        == 204
    )


def test_subscription_crud_ownership_and_secret_redaction(
    test_client: TestClient,
) -> None:
    """Register, list and delete subscriptions without leaking or transferring ownership."""
    _clear_web_push_tables()
    p256dh_1, auth_1 = _synthetic_keys()
    p256dh_2, auth_2 = _synthetic_keys()
    endpoint = f"https://push.example.test/sub/{uuid.uuid4().hex}"

    # Create subscription for default user (auto-derives label from User-Agent).
    created = test_client.post(
        "/api/me/web-push/subscriptions",
        json={
            "endpoint": endpoint,
            "p256dh": p256dh_1,
            "auth": auth_1,
        },
        headers={
            "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) Safari/604.1"
        },
    )
    assert created.status_code == 201, created.text
    item = created.json()
    assert item["endpoint"] == endpoint
    assert item["device_label"] == "Safari on iPhone"
    assert "p256dh" not in item
    assert "auth" not in item
    assert p256dh_1 not in created.text
    assert auth_1 not in created.text

    listed = test_client.get("/api/me/web-push/subscriptions")
    assert listed.status_code == 200
    assert len(listed.json()["items"]) == 1
    assert p256dh_1 not in listed.text
    assert auth_1 not in listed.text

    # Seed a second user and verify ownership isolation.
    other_id = uuid.uuid4()

    async def _seed_other() -> None:
        async with maker() as session:
            session.add(
                User(
                    id=other_id,
                    email=f"other-{other_id.hex[:6]}@example.test",
                    is_invited=True,
                )
            )
            await session.commit()

    asyncio.run(_seed_other())
    other_user = CurrentUser(
        id=other_id,
        email=f"other-{other_id.hex[:6]}@example.test",
        is_invited=True,
    )
    app.dependency_overrides[resolve_current_user] = lambda: other_user
    try:
        # Other user cannot see or delete first user's subscription.
        assert test_client.get("/api/me/web-push/subscriptions").json()["items"] == []
        assert (
            test_client.delete(
                f"/api/me/web-push/subscriptions/{item['id']}"
            ).status_code
            == 404
        )

        # Re-registering the same endpoint cannot transfer ownership.
        rejected = test_client.post(
            "/api/me/web-push/subscriptions",
            json={
                "endpoint": endpoint,
                "p256dh": p256dh_2,
                "auth": auth_2,
                "device_label": "Work Laptop",
            },
        )
        assert rejected.status_code == 409
        assert test_client.get("/api/me/web-push/subscriptions").json()["items"] == []
    finally:
        app.dependency_overrides.pop(resolve_current_user, None)

    assert test_client.get("/api/me/web-push/subscriptions").json()["items"] == [item]
    deleted = test_client.delete(f"/api/me/web-push/subscriptions/{item['id']}")
    assert deleted.status_code == 204
    assert test_client.get("/api/me/web-push/subscriptions").json()["items"] == []
    test_client.patch("/api/me", json={"notification_providers": []})


def test_expired_native_subscription_renews_only_while_enrolled(
    test_client: TestClient,
) -> None:
    """Keep expired enrollment for renewal and honor user removal on the server."""
    _clear_web_push_tables()
    p256dh, auth = _synthetic_keys()
    path = "/api/me/web-push/subscriptions"
    relay = "https://relay.example.test/api/push/v1/push"
    keys = {"p256dh": p256dh, "auth": auth}
    first = test_client.post(
        path, json={**keys, "endpoint": f"{relay}/{uuid.uuid4().hex}"}
    )
    assert first.status_code == 201, first.text
    first_id = uuid.UUID(first.json()["id"])

    async def expire() -> None:
        async with maker() as session:
            row = await session.get(WebPushSubscription, first_id)
            assert row is not None
            await prune_and_touch_subscriptions(
                session, WebPushDeliveryResult(expired_ids=[first_id])
            )
            assert await load_user_web_push_targets(session, user_id=row.user_id) == []

    asyncio.run(expire())
    assert test_client.get(path).json()["items"][0]["expired_at"] is not None
    second = test_client.post(
        path,
        json={
            **keys,
            "endpoint": f"{relay}/{uuid.uuid4().hex}",
            "replace_subscription_id": str(first_id),
        },
    )
    assert second.status_code == 201, second.text
    item = second.json()
    assert item["id"] != str(first_id)
    assert item["expired_at"] is None
    assert test_client.delete(f"{path}/{first_id}").status_code == 404
    assert test_client.get(path).json()["items"] == [item]
    assert test_client.delete(f"{path}/{item['id']}").status_code == 204
    refused = test_client.post(
        path,
        json={
            **keys,
            "endpoint": f"{relay}/{uuid.uuid4().hex}",
            "replace_subscription_id": item["id"],
        },
    )
    assert refused.status_code == 404
    assert test_client.get(path).json()["items"] == []


@pytest.mark.parametrize("outcome", ["confirm", "abort", "removed"])
def test_staged_native_replacement_preserves_prior_delivery(
    test_client: TestClient, outcome: str
) -> None:
    """Stage without replacing delivery, and honor removal before confirmation."""
    _clear_web_push_tables()
    account = test_client.get("/api/me").json()["id"]
    p256dh, auth = _synthetic_keys()
    path = "/api/me/web-push/subscriptions"
    payload = {"p256dh": p256dh, "auth": auth, "client_type": "mobile_app"}
    relay = "https://relay.example.test/api/push/v1/push"
    previous = test_client.post(
        path, json={**payload, "endpoint": f"{relay}/{uuid.uuid4().hex}"}
    )
    assert previous.status_code == 201
    old = previous.json()
    request = {
        **payload,
        "endpoint": f"{relay}/{uuid.uuid4().hex}",
        "subscription_id": str(uuid.uuid4()),
        "replace_subscription_id": old["id"],
    }
    params = {"expected_account_id": account}
    stage = f"{path}/stage-replacement"
    result = test_client.post(stage, params=params, json=request)
    assert result.status_code == 201
    pending = result.json()
    assert pending["id"] == request["subscription_id"]
    assert pending["expired_at"] is not None
    assert pending["pending_replacement"] is True
    assert (
        test_client.post(stage, params=params, json=request).json()["id"]
        == pending["id"]
    )
    assert test_client.get(path).json()["items"] == [old]
    ownership = f"{path}/{pending['id']}"
    assert test_client.get(ownership, params=params).json() == pending
    assert (
        test_client.get(
            ownership, params={"expected_account_id": str(uuid.uuid4())}
        ).status_code
        == 409
    )

    async def verify_delivery() -> None:
        async with maker() as session:
            targets = await load_user_web_push_targets(
                session, user_id=uuid.UUID(account)
            )
            assert [target.endpoint for target in targets] == [old["endpoint"]]

    asyncio.run(verify_delivery())

    confirmation = f"{path}/{pending['id']}/confirm-replacement"
    if outcome == "confirm":
        paused = test_client.patch("/api/me", json={"notification_providers": []})
        assert paused.status_code == 200
        for _ in range(2):
            promoted = test_client.post(
                confirmation, params={"expected_account_id": account}
            )
            assert promoted.status_code == 200
            assert promoted.json()["expired_at"] is None
            assert promoted.json()["pending_replacement"] is False
        assert test_client.get(path).json()["items"] == [promoted.json()]
        assert test_client.get("/api/me").json()["notification_providers"] == []
        assert test_client.get(f"{path}/{old['id']}", params=params).status_code == 404
        assert (
            test_client.delete(f"{path}/{old['id']}", params=params).status_code == 204
        )
        assert test_client.get(path).json()["items"] == []
    elif outcome == "abort":
        assert test_client.delete(f"{path}/{pending['id']}").status_code == 204
        assert test_client.get(path).json()["items"] == [old]
    else:
        assert test_client.delete(f"{path}/{old['id']}").status_code == 204
        assert (
            test_client.post(
                confirmation, params={"expected_account_id": account}
            ).status_code
            == 404
        )
        assert test_client.get(path).json()["items"] == []


def test_hosted_native_registration_uses_the_prepared_subscription_id(
    test_client: TestClient,
) -> None:
    _clear_web_push_tables()
    account = test_client.get("/api/me").json()["id"]
    p256dh, auth = _synthetic_keys()
    path = "/api/me/web-push/subscriptions"
    payload = {
        "p256dh": p256dh,
        "auth": auth,
        "client_type": "mobile_app",
        "endpoint": f"https://relay.example.test/api/push/v1/push/{uuid.uuid4().hex}",
        "subscription_id": str(uuid.uuid4()),
    }
    params = {"expected_account_id": account}
    created = test_client.post(path, params=params, json=payload)
    assert created.status_code == 201
    assert created.json()["id"] == payload["subscription_id"]
    assert (
        test_client.post(path, params=params, json=payload).json()["id"]
        == payload["subscription_id"]
    )
    assert (
        test_client.post(
            path,
            params=params,
            json={
                **payload,
                "endpoint": f"https://relay.example.test/api/push/v1/push/{uuid.uuid4().hex}",
            },
        ).status_code
        == 409
    )


@pytest.mark.parametrize(
    "bad_payload",
    [
        {"endpoint": "http://insecure.example.test/push", "p256dh": "x", "auth": "y"},
        {
            "endpoint": "https://user:pass@push.example.test/p",
            "p256dh": "x",
            "auth": "y",
        },
        {
            "endpoint": "https://push.example.test/p",
            "p256dh": "not-a-p256-key",
            "auth": "AAAAAAAAAAAAAAAAAAAAAA",
        },
    ],
)
def test_subscription_rejects_invalid_payloads(
    test_client: TestClient, bad_payload: dict[str, str]
) -> None:
    """Reject insecure endpoints and invalid cryptographic subscription keys."""
    response = test_client.post("/api/me/web-push/subscriptions", json=bad_payload)
    assert response.status_code == 422


def test_me_update_and_web_push_test_notification(test_client: TestClient) -> None:
    """Support web_push in PATCH /api/me and POST /api/me/notifications/test."""
    _clear_web_push_tables()
    before = test_client.get("/api/me").json()
    try:
        # Testing without any registered device returns 400.
        empty_test = test_client.post(
            "/api/me/notifications/test",
            json={"notification_provider": "web_push"},
        )
        assert empty_test.status_code == 400

        p256dh, auth = _synthetic_keys()
        sub_ok = test_client.post(
            "/api/me/web-push/subscriptions",
            json={
                "endpoint": f"https://push.example.test/ok/{uuid.uuid4().hex}",
                "p256dh": p256dh,
                "auth": auth,
                "device_label": "Primary Browser",
            },
        ).json()
        sub_gone = test_client.post(
            "/api/me/web-push/subscriptions",
            json={
                "endpoint": f"https://push.example.test/gone/{uuid.uuid4().hex}",
                "p256dh": p256dh,
                "auth": auth,
                "device_label": "Stale Browser",
            },
        ).json()

        delivery = WebPushDeliveryResult(
            sent_ids=[uuid.UUID(sub_ok["id"])],
            expired_ids=[uuid.UUID(sub_gone["id"])],
        )
        with patch.object(
            WebPushProvider,
            "send_to_subscriptions",
            new_callable=AsyncMock,
            return_value=delivery,
        ) as send:
            res = test_client.post(
                "/api/me/notifications/test",
                json={"notification_provider": "web_push"},
            )
        assert res.status_code == 200
        assert res.json() == {"status": "sent", "provider": "web_push"}
        send.assert_awaited_once()
        assert send.call_args.kwargs["payload"].metadata["route"] == "/notifications"

        # Enrolling fresh devices auto-enabled web_push; stale subscription was pruned.
        assert "web_push" in test_client.get("/api/me").json()["notification_providers"]
        remaining = test_client.get("/api/me/web-push/subscriptions").json()["items"]
        assert [item["id"] for item in remaining] == [sub_ok["id"]]
        assert remaining[0]["last_used_at"] is not None

        # Persisting web_push alongside ntfy succeeds and keeps canonical order.
        saved = test_client.patch(
            "/api/me", json={"notification_providers": ["ntfy", "web_push"]}
        )
        assert saved.status_code == 200
        assert saved.json()["notification_providers"] == ["web_push", "ntfy"]
    finally:
        test_client.patch(
            "/api/me",
            json={"notification_providers": before["notification_providers"]},
        )


def test_access_request_notifies_web_push_admins(test_client: TestClient) -> None:
    """New access requests notify admins configured for web_push with /admin/invitations."""
    _clear_web_push_tables()
    p256dh, auth = _synthetic_keys()
    admin_id = uuid.uuid4()
    sub_id = uuid.uuid4()

    async def _seed_admin() -> None:
        async with maker() as session:
            admin = User(
                id=admin_id,
                email=f"wp-admin-{admin_id.hex[:6]}@example.test",
                is_admin=True,
                is_invited=True,
                scanning_enabled=True,
                notification_provider="web_push",
            )
            session.add(admin)
            session.add(
                WebPushSubscription(
                    id=sub_id,
                    user_id=admin_id,
                    endpoint=f"https://push.example.test/admin/{admin_id.hex}",
                    p256dh=p256dh,
                    auth=auth,
                )
            )
            await session.commit()

    asyncio.run(_seed_admin())

    delivery = WebPushDeliveryResult(sent_ids=[sub_id])
    with patch.object(
        WebPushProvider,
        "send_to_subscriptions",
        new_callable=AsyncMock,
        return_value=delivery,
    ) as send:
        res = test_client.post(
            "/api/request-access",
            json={
                "email": f"camper-{uuid.uuid4().hex[:8]}@example.test",
                "name": "Ada",
            },
        )
    assert res.status_code == 201
    send.assert_awaited()
    matching_calls = [
        call
        for call in send.await_args_list
        if any(t.id == sub_id for t in call.kwargs["subscriptions"])
    ]
    assert len(matching_calls) == 1
    assert matching_calls[0].kwargs["payload"].metadata["route"] == "/admin/invitations"


def test_web_push_device_label_fallbacks_and_concurrent_integrity_recovery(
    test_client: TestClient,
) -> None:
    """Fallback device labels handle empty/unknown UAs and concurrent endpoint inserts recover cleanly."""
    from sqlalchemy.exc import IntegrityError
    from sqlalchemy.ext.asyncio import AsyncSession

    from camply.server.routers.me import _derive_device_label

    assert _derive_device_label(None) == "Browser"
    assert _derive_device_label("") == "Browser"
    assert _derive_device_label("CustomAgent/1.0") == "Browser"

    _clear_web_push_tables()
    p256dh_1, auth_1 = _synthetic_keys()
    p256dh_2, auth_2 = _synthetic_keys()
    endpoint = f"https://push.example.test/race/{uuid.uuid4().hex}"

    # Seed the subscription first so the row already exists when the race fallback queries it
    created = test_client.post(
        "/api/me/web-push/subscriptions",
        json={"endpoint": endpoint, "p256dh": p256dh_1, "auth": auth_1},
    )
    assert created.status_code == 201
    existing_id = created.json()["id"]

    # Simulate a concurrent insert race: first scalar lookup returns None, first commit raises IntegrityError
    original_scalar = AsyncSession.scalar
    original_commit = AsyncSession.commit
    scalar_calls = 0
    commit_calls = 0

    async def _racing_scalar(
        self: AsyncSession, *args: object, **kwargs: object
    ) -> object:
        nonlocal scalar_calls
        scalar_calls += 1
        if scalar_calls == 1:
            return None
        return await original_scalar(self, *args, **kwargs)  # type: ignore[arg-type]

    async def _racing_commit(self: AsyncSession) -> None:
        nonlocal commit_calls
        commit_calls += 1
        if commit_calls == 1:
            raise IntegrityError("INSERT", {}, Exception("unique endpoint"))
        await original_commit(self)

    with (
        patch.object(AsyncSession, "scalar", _racing_scalar),
        patch.object(AsyncSession, "commit", _racing_commit),
    ):
        raced = test_client.post(
            "/api/me/web-push/subscriptions",
            json={
                "endpoint": endpoint,
                "p256dh": p256dh_2,
                "auth": auth_2,
                "device_label": "Recovered Device",
            },
        )
    assert raced.status_code == 201
    assert raced.json()["id"] == existing_id
    assert raced.json()["device_label"] == "Recovered Device"


def test_web_push_client_type_classification_is_server_authoritative(
    test_client: TestClient,
) -> None:
    """Native relay endpoints always resolve to mobile_app; non-native cannot spoof mobile_app."""
    _clear_web_push_tables()
    p256dh, auth = _synthetic_keys()
    relay = "https://relay.example.test/api/push/v1/push"

    # Native relay without client_type -> mobile_app.
    native_omitted = test_client.post(
        "/api/me/web-push/subscriptions",
        json={
            "endpoint": f"{relay}/{uuid.uuid4().hex}",
            "p256dh": p256dh,
            "auth": auth,
            "device_label": "Camply on iOS",
        },
    )
    assert native_omitted.status_code == 201
    assert native_omitted.json()["client_type"] == "mobile_app"

    # Native relay claiming browser -> still mobile_app.
    native_spoofed = test_client.post(
        "/api/me/web-push/subscriptions",
        json={
            "endpoint": f"{relay}/{uuid.uuid4().hex}",
            "p256dh": p256dh,
            "auth": auth,
            "client_type": "browser",
        },
    )
    assert native_spoofed.status_code == 201
    assert native_spoofed.json()["client_type"] == "mobile_app"

    # Non-native endpoint claiming mobile_app -> cannot spoof, falls back to browser.
    browser_spoofed = test_client.post(
        "/api/me/web-push/subscriptions",
        json={
            "endpoint": f"https://push.example.test/spoof/{uuid.uuid4().hex}",
            "p256dh": p256dh,
            "auth": auth,
            "device_label": "Chrome on macOS",
            "client_type": "mobile_app",
        },
    )
    assert browser_spoofed.status_code == 201
    assert browser_spoofed.json()["client_type"] == "browser"

    # Explicit pwa on non-native endpoint -> pwa.
    pwa_sub = test_client.post(
        "/api/me/web-push/subscriptions",
        json={
            "endpoint": f"https://push.example.test/pwa/{uuid.uuid4().hex}",
            "p256dh": p256dh,
            "auth": auth,
            "device_label": "Chrome on Android",
            "client_type": "pwa",
        },
    )
    assert pwa_sub.status_code == 201
    assert pwa_sub.json()["client_type"] == "pwa"

    # Legacy row with omitted client_type and iPhone UA -> pwa.
    legacy_ios = test_client.post(
        "/api/me/web-push/subscriptions",
        json={
            "endpoint": f"https://push.example.test/ios/{uuid.uuid4().hex}",
            "p256dh": p256dh,
            "auth": auth,
        },
        headers={
            "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) Safari/604.1"
        },
    )
    assert legacy_ios.status_code == 201
    assert legacy_ios.json()["client_type"] == "pwa"


def _seed_web_push_user(email: str, *, is_admin: bool = False) -> CurrentUser:
    """Create and return a synthetic user for Web Push cap tests."""

    async def _seed() -> CurrentUser:
        async with maker() as session:
            user = User(email=email, is_invited=True, is_admin=is_admin)
            session.add(user)
            await session.commit()
            return CurrentUser(
                id=user.id, email=user.email, is_invited=True, is_admin=is_admin
            )

    return asyncio.run(_seed())


def test_web_push_subscription_limit_returns_409(
    test_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Registering past max_web_push_subscriptions_per_user returns 409."""
    from camply.server.app import app
    from camply.server.auth import resolve_current_user
    from camply.server.config import backend_config

    monkeypatch.setattr(backend_config, "max_web_push_subscriptions_per_user", 1)
    p256dh, auth = _synthetic_keys()
    current = _seed_web_push_user(f"wp-cap-{uuid.uuid4().hex[:8]}@example.test")
    app.dependency_overrides[resolve_current_user] = lambda: current
    try:
        first = test_client.post(
            "/api/me/web-push/subscriptions",
            json={
                "endpoint": f"https://push.example.test/cap-1/{uuid.uuid4().hex}",
                "p256dh": p256dh,
                "auth": auth,
            },
        )
        assert first.status_code == 201
        second = test_client.post(
            "/api/me/web-push/subscriptions",
            json={
                "endpoint": f"https://push.example.test/cap-2/{uuid.uuid4().hex}",
                "p256dh": p256dh,
                "auth": auth,
            },
        )
        assert second.status_code == 409
        assert second.json()["detail"]["error"] == "ERR_WEB_PUSH_SUBSCRIPTION_LIMIT"

        # Admins are exempt from the non-admin subscription cap.
        admin_user = _seed_web_push_user(
            f"wp-admin-{uuid.uuid4().hex[:8]}@example.test", is_admin=True
        )
        app.dependency_overrides[resolve_current_user] = lambda: admin_user
        for idx in range(2):
            res = test_client.post(
                "/api/me/web-push/subscriptions",
                json={
                    "endpoint": f"https://push.example.test/admin-{idx}/{uuid.uuid4().hex}",
                    "p256dh": p256dh,
                    "auth": auth,
                },
            )
            assert res.status_code == 201
    finally:
        app.dependency_overrides.pop(resolve_current_user, None)


def test_stage_native_push_replacement_enforces_pending_cap(
    test_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Non-admins cannot stage unbounded pending native push replacements."""
    from camply.server.app import app
    from camply.server.auth import resolve_current_user
    from camply.server.config import backend_config

    monkeypatch.setattr(backend_config, "max_web_push_subscriptions_per_user", 1)
    p256dh, auth = _synthetic_keys()
    current = _seed_web_push_user(f"wp-stage-{uuid.uuid4().hex[:8]}@example.test")
    app.dependency_overrides[resolve_current_user] = lambda: current
    try:
        active = test_client.post(
            "/api/me/web-push/subscriptions",
            params={"expected_account_id": str(current.id)},
            json={
                "endpoint": f"https://relay.example.test/api/push/v1/push/{'a' * 32}",
                "p256dh": p256dh,
                "auth": auth,
                "client_type": "mobile_app",
            },
        )
        assert active.status_code == 201
        prior_id = active.json()["id"]

        first_stage = test_client.post(
            "/api/me/web-push/subscriptions/stage-replacement",
            params={"expected_account_id": str(current.id)},
            json={
                "endpoint": f"https://relay.example.test/api/push/v1/push/{'b' * 32}",
                "p256dh": p256dh,
                "auth": auth,
                "client_type": "mobile_app",
                "replace_subscription_id": prior_id,
            },
        )
        assert first_stage.status_code == 201
        staged_id = first_stage.json()["id"]

        # Passing a staged pending row's ID as replace_subscription_id must not
        # delete the pending row and bypass the active subscription cap.
        bypass = test_client.post(
            "/api/me/web-push/subscriptions",
            params={"expected_account_id": str(current.id)},
            json={
                "endpoint": f"https://relay.example.test/api/push/v1/push/{'d' * 32}",
                "p256dh": p256dh,
                "auth": auth,
                "client_type": "mobile_app",
                "replace_subscription_id": staged_id,
            },
        )
        assert bypass.status_code == 404

        second_stage = test_client.post(
            "/api/me/web-push/subscriptions/stage-replacement",
            params={"expected_account_id": str(current.id)},
            json={
                "endpoint": f"https://relay.example.test/api/push/v1/push/{'c' * 32}",
                "p256dh": p256dh,
                "auth": auth,
                "client_type": "mobile_app",
                "replace_subscription_id": prior_id,
            },
        )
        assert second_stage.status_code == 409
        assert (
            second_stage.json()["detail"]["error"] == "ERR_WEB_PUSH_SUBSCRIPTION_LIMIT"
        )
    finally:
        app.dependency_overrides.pop(resolve_current_user, None)
