"""Authenticated test sends use draft settings without saving them or loading workers."""

import asyncio
import uuid
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from camply.db.models import User
from camply.db.notification_config import ntfy_config
from camply.notifications.ntfy import NtfyProvider
from camply.notifications.pushover import PushoverProvider
from camply.notifications.token_crypto import encryption_config, generate_encryption_key
from camply.server.app import app
from camply.server.auth import CurrentUser, resolve_current_user
from camply.server.config import AuthMode, backend_config
from tests.server.conftest import maker

PATH = "/api/me/notifications/test"


@pytest.mark.parametrize("server", [None, "https://new.example.test"])
def test_server_draft_does_not_inherit_saved_token(
    test_client: TestClient, server: str | None
) -> None:
    """Drafts aimed at another server do not send the saved server's token."""
    before = test_client.get("/api/me").json()
    try:
        test_client.patch(
            "/api/me",
            json={
                "notification_providers": ["ntfy"],
                "ntfy_server_url": "https://old.example.test",
                "ntfy_access_token": "synthetic-old",
            },
        )
        with patch.object(
            NtfyProvider, "send_accepted", new_callable=AsyncMock, return_value=True
        ) as send:
            response = test_client.post(PATH, json={"ntfy_server_url": server})
        assert response.status_code == 200
        assert send.call_args.args[0]["access_token"] is None
        me_after = test_client.get("/api/me").json()
        assert me_after["ntfy_access_token"] is None
        assert me_after["ntfy_access_token_configured"] is True
    finally:
        test_client.patch(
            "/api/me",
            json={
                field: before[field]
                for field in (
                    "notification_providers",
                    "ntfy_server_url",
                    "ntfy_access_token",
                )
            },
        )


@pytest.mark.parametrize("custom_server", [None, "https://custom.example.test/prefix"])
def test_ntfy_draft_send_without_persisting(
    test_client: TestClient, monkeypatch: pytest.MonkeyPatch, custom_server: str | None
) -> None:
    monkeypatch.setattr(ntfy_config, "publish_url", "http://ntfy.internal/publish")
    monkeypatch.setattr(ntfy_config, "subscription_url", "https://public.example.test")
    before = test_client.get("/api/me").json()
    with patch.object(
        NtfyProvider, "send_accepted", new_callable=AsyncMock, return_value=True
    ) as send:
        response = test_client.post(
            PATH,
            json={
                "notification_provider": "ntfy",
                "ntfy_topic": "draft-test-topic",
                "ntfy_server_url": custom_server,
                "ntfy_access_token": "synthetic",
            },
        )
    assert response.status_code == 200
    assert response.json() == {"status": "sent", "provider": "ntfy"}
    send.assert_awaited_once()
    assert send.call_args.args[0] == {
        "topic": "draft-test-topic",
        "server_url": custom_server or "http://ntfy.internal/publish",
        "access_token": "synthetic",
    }
    assert send.call_args.args[1].title == "Camply test notification"
    assert send.call_args.args[1].booking_url == ""
    assert test_client.get("/api/me").json() == before
    assert "ntfy.internal" not in response.text


def test_pushover_draft_send(
    test_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(PushoverProvider.config, "app_token", "synthetic-app")
    before = test_client.get("/api/me").json()
    with patch.object(
        PushoverProvider, "send_accepted", new_callable=AsyncMock, return_value=True
    ) as send:
        response = test_client.post(
            PATH,
            json={"notification_provider": "pushover", "pushover_token": "draft-key"},
        )
    assert response.status_code == 200
    assert response.json()["provider"] == "pushover"
    send.assert_awaited_once()
    assert send.call_args.args[0] == "draft-key"
    assert test_client.get("/api/me").json() == before


@pytest.mark.parametrize(
    "user_key,app_token,expected", [(None, "app", 400), ("user", "", 503)]
)
def test_missing_pushover_credentials(
    test_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    user_key: str | None,
    app_token: str,
    expected: int,
) -> None:
    monkeypatch.setattr(PushoverProvider.config, "app_token", app_token)
    with patch.object(
        PushoverProvider, "send_accepted", new_callable=AsyncMock
    ) as send:
        response = test_client.post(
            PATH, json={"notification_provider": "pushover", "pushover_token": user_key}
        )
    assert response.status_code == expected
    send.assert_not_awaited()


@pytest.mark.parametrize(
    "failure", [False, RuntimeError("http://private.example.test/ synthetic-secret")]
)
def test_failure_does_not_expose_upstream_details(
    test_client: TestClient, failure: bool | Exception
) -> None:
    with patch.object(NtfyProvider, "send_accepted", new_callable=AsyncMock) as send:
        if isinstance(failure, Exception):
            send.side_effect = failure
        else:
            send.return_value = failure
        response = test_client.post(
            PATH, json={"notification_provider": "ntfy", "ntfy_topic": "test-error"}
        )
    assert response.status_code == 502
    assert "private.example.test" not in response.text
    assert "synthetic-secret" not in response.text


@pytest.mark.parametrize("gate", ["suspended", "password", "invite"])
def test_account_eligibility(
    test_client: TestClient, monkeypatch: pytest.MonkeyPatch, gate: str
) -> None:
    monkeypatch.setattr(backend_config, "invite_only", gate == "invite")
    user = CurrentUser(
        id=uuid.uuid4(),
        email="guard@example.test",
        is_invited=gate != "invite",
        scanning_enabled=gate != "suspended",
        must_change_password=gate == "password",
    )
    app.dependency_overrides[resolve_current_user] = lambda: user
    try:
        with patch.object(
            NtfyProvider, "send_accepted", new_callable=AsyncMock
        ) as send:
            response = test_client.post(PATH, json={"notification_provider": "ntfy"})
        assert response.status_code == 403
        send.assert_not_awaited()
    finally:
        app.dependency_overrides.pop(resolve_current_user)


def test_authentication_required(
    test_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(backend_config, "auth_mode", AuthMode.AUTH0)
    assert (
        test_client.post(PATH, json={"notification_provider": "ntfy"}).status_code
        == 401
    )


def test_cannot_test_a_topic_claimed_by_another_account(
    test_client: TestClient,
) -> None:
    async def seed() -> None:
        async with maker() as session:
            session.add(
                User(
                    email="test-topic-owner@example.test",
                    ntfy_topic="claimed-test-topic",
                )
            )
            await session.commit()

    asyncio.run(seed())
    with patch.object(NtfyProvider, "send_accepted", new_callable=AsyncMock) as send:
        response = test_client.post(
            PATH,
            json={"notification_provider": "ntfy", "ntfy_topic": "claimed-test-topic"},
        )
    assert response.status_code == 409
    send.assert_not_awaited()


@pytest.mark.parametrize(
    "settings", [{"ntfy_topic": "bad/topic"}, {"ntfy_server_url": "ftp://example.test"}]
)
def test_invalid_draft_settings(
    test_client: TestClient, settings: dict[str, str]
) -> None:
    with patch.object(NtfyProvider, "send_accepted", new_callable=AsyncMock) as send:
        response = test_client.post(
            PATH, json={"notification_provider": "ntfy", **settings}
        )
    assert response.status_code == 422
    send.assert_not_awaited()


def test_blocked_custom_ntfy_destination_returns_400(test_client: TestClient) -> None:
    """SSRF-blocked custom ntfy URLs return a clean 400 without leaking DNS details."""
    from camply.notifications.ntfy import NtfyDestinationError

    with patch.object(
        NtfyProvider,
        "send_accepted",
        new_callable=AsyncMock,
        side_effect=NtfyDestinationError("169.254.169.254 metadata blocked"),
    ):
        response = test_client.post(
            PATH,
            json={
                "notification_provider": "ntfy",
                "ntfy_topic": "ssrf-test",
                "ntfy_server_url": "http://169.254.169.254",
            },
        )
    assert response.status_code == 400
    assert "169.254.169.254" not in response.text
    assert "not allowed" in response.json()["detail"].lower()


def test_patch_me_rejects_disallowed_literal_ntfy_ip(
    test_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Saving a metadata or private literal IP as ntfy_server_url fails with 400."""
    from camply.db.notification_config import ntfy_config

    monkeypatch.setattr(ntfy_config, "publish_url", None)
    monkeypatch.setattr(ntfy_config, "allowed_private_networks", [])
    response = test_client.patch(
        "/api/me", json={"ntfy_server_url": "http://169.254.169.254"}
    )
    assert response.status_code == 400
    assert "outside the allowed networks" in response.json()["detail"].lower()


@pytest.mark.parametrize("server_token", ["synthetic-server-app", ""])
def test_pushover_application_token_selection(
    test_client: TestClient, monkeypatch: pytest.MonkeyPatch, server_token: str
) -> None:
    """Personal credentials work independently and test overrides stay unsaved."""
    monkeypatch.setattr(PushoverProvider.config, "app_token", server_token)
    monkeypatch.setattr(encryption_config, "encryption_key", generate_encryption_key())
    before = test_client.get("/api/me").json()
    try:
        response = test_client.patch(
            "/api/me",
            json={
                "notification_providers": ["pushover"],
                "pushover_token": "synthetic-user-key",
                "pushover_app_token_source": "personal",
                "pushover_app_token": "synthetic-personal-app",
            },
        )
        assert response.status_code == 200
        assert response.json()["notifications_configured"] is True
        assert response.json()["pushover_configured"] is bool(server_token)
        assert response.json()["pushover_app_token_configured"] is True
        assert response.json()["pushover_app_token_source"] == "personal"
        assert "synthetic-personal-app" not in response.text
        assert "synthetic-server-app" not in response.text

        async def stored_app_token() -> str | None:
            async with maker() as session:
                user = await session.get(User, uuid.UUID(before["id"]))
                assert user is not None
                return user.pushover_app_token

        stored = asyncio.run(stored_app_token())
        assert stored is not None and stored.startswith("enc:v1:")

        with patch.object(
            PushoverProvider, "send_accepted", new_callable=AsyncMock, return_value=True
        ) as send:
            assert test_client.post(PATH, json={}).status_code == 200
            assert send.call_args.kwargs["app_token"] == "synthetic-personal-app"
            draft = test_client.post(PATH, json={"pushover_app_token_source": "server"})
            assert draft.status_code == (200 if server_token else 503)
            if server_token:
                assert send.call_args.kwargs.get("app_token") is None
            send.reset_mock()
            missing = test_client.post(PATH, json={"pushover_app_token": None})
            assert missing.status_code == 400
            send.assert_not_awaited()

        assert test_client.get("/api/me").json() == response.json()
        switched = test_client.patch(
            "/api/me", json={"pushover_app_token_source": "server"}
        )
        assert switched.json()["pushover_app_token_configured"] is True
        assert switched.json()["notifications_configured"] is bool(server_token)
    finally:
        test_client.patch(
            "/api/me",
            json={
                "notification_providers": before["notification_providers"],
                "pushover_token": None,
                "pushover_app_token_source": "server",
                "pushover_app_token": None,
            },
        )


@pytest.mark.parametrize(
    "token", ["enc:v1:synthetic", "synthetic-application-token" * 8]
)
@pytest.mark.parametrize(("method", "path"), [("PATCH", "/api/me"), ("POST", PATH)])
def test_invalid_application_token_is_not_echoed(
    test_client: TestClient, token: str, method: str, path: str
) -> None:
    """Both settings endpoints reject invalid credentials without returning them."""
    response = test_client.request(method, path, json={"pushover_app_token": token})
    assert response.status_code == 422
    assert token not in response.text
    assert response.json()["detail"][0]["loc"] == ["body", "pushover_app_token"]
    assert "input" not in response.json()["detail"][0]
