"""User-to-admin messaging API tests."""

import uuid

import pytest
from fastapi.testclient import TestClient

from camply.db.models import User
from camply.server.app import app
from camply.server.auth import CurrentUser, resolve_current_user
from camply.server.config import AuthMode, backend_config
from tests.server.conftest import seed_data


def _act_as(monkeypatch: pytest.MonkeyPatch, *, is_admin: bool = False) -> User:
    """Store a synthetic user and authenticate requests as that user."""
    user = User(email=f"{uuid.uuid4()}@example.test", is_admin=is_admin)
    seed_data([user])
    current_user = CurrentUser(
        id=user.id, email=user.email, is_admin=is_admin, is_invited=False
    )
    monkeypatch.setitem(
        app.dependency_overrides, resolve_current_user, lambda: current_user
    )
    return user


def test_message_delivery(test_client: TestClient, monkeypatch: pytest.MonkeyPatch):
    """Only admins can read stored messages, with server-owned sender identity."""
    sender = _act_as(monkeypatch)
    for subject in ("First message", "Second message"):
        response = test_client.post(
            "/api/me/messages",
            json={
                "subject": f" {subject} ",
                "sender_id": str(uuid.uuid4()),
                "message": " A question about my scan. ",
            },
        )
        assert response.status_code == 201

    assert test_client.get("/api/admin/messages").status_code == 403

    _act_as(monkeypatch, is_admin=True)
    response = test_client.get("/api/admin/messages", params={"limit": 1})
    assert response.status_code == 200
    inbox = response.json()
    assert inbox["total"] >= 2
    message = inbox["messages"][0]
    assert message["sender_id"] == str(sender.id)
    assert message["sender_email"] == sender.email
    assert message["subject"] == "Second message"
    assert message["message"] == "A question about my scan."

    response = test_client.get("/api/admin/messages", params={"limit": 1, "offset": 1})
    assert response.json()["messages"][0]["subject"] == "First message"

    assert test_client.delete(f"/api/admin/users/{sender.id}").status_code == 200
    response = test_client.get("/api/admin/messages")
    assert response.json()["total"] == inbox["total"] - 2


@pytest.mark.parametrize(
    ("subject", "message"),
    [("  ", "text"), ("subject", "\n"), ("s" * 121, "text"), ("subject", "m" * 5001)],
)
def test_message_validation(test_client: TestClient, subject: str, message: str):
    """Reject blank and oversized fields."""
    response = test_client.post(
        "/api/me/messages", json={"subject": subject, "message": message}
    )
    assert response.status_code == 422


def test_message_access(test_client: TestClient, monkeypatch: pytest.MonkeyPatch):
    """Enforce authentication and invite-only eligibility on submission."""
    payload = {"subject": "A question", "message": "May I get some help?"}
    monkeypatch.setattr(backend_config, "auth_mode", AuthMode.SESSION)
    assert test_client.post("/api/me/messages", json=payload).status_code == 401
    assert test_client.get("/api/admin/messages").status_code == 401

    _act_as(monkeypatch)
    monkeypatch.setattr(backend_config, "invite_only", True)
    assert test_client.post("/api/me/messages", json=payload).status_code == 403


def test_cookie_session_message_requires_csrf(
    test_client: TestClient, monkeypatch: pytest.MonkeyPatch
):
    """Keep authenticated cookie sessions protected against forged submissions."""
    monkeypatch.setattr(backend_config, "auth_mode", AuthMode.SESSION)
    monkeypatch.setattr(backend_config, "login_username", "admin")
    monkeypatch.setattr(backend_config, "login_password", "test-password")
    monkeypatch.setattr(backend_config, "session_secret", "s" * 32)
    monkeypatch.setattr(backend_config, "session_cookie_secure", False)
    login = test_client.post(
        "/api/login", json={"username": "admin", "password": "test-password"}
    )
    assert login.status_code == 200
    payload = {"subject": "Account help", "message": "I have a question."}
    response = test_client.post("/api/me/messages", json=payload)
    assert response.status_code == 403
    assert response.json()["detail"] == "Invalid CSRF token"

    response = test_client.post(
        "/api/me/messages",
        json=payload,
        headers={"X-CSRF-Token": login.cookies["camply_csrf"]},
    )
    assert response.status_code == 201
