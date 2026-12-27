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
    reply_url = f"/api/me/messages/{response.json()['id']}/replies"
    response = test_client.post(reply_url, json={"message": "Follow-up"})
    assert response.status_code == 403
    assert response.json()["detail"] == "Invalid CSRF token"


def test_thread_replies_and_visibility(
    test_client: TestClient, monkeypatch: pytest.MonkeyPatch
):
    """Keep threads private, attribute replies by route, and sort by activity."""
    sender = _act_as(monkeypatch)
    payload = {"subject": "Scan help", "message": "Why did my scan stop?"}
    first_id = test_client.post("/api/me/messages", json=payload).json()["id"]
    second_id = test_client.post("/api/me/messages", json=payload).json()["id"]
    thread = f"/messages/{first_id}"

    assert test_client.get("/api/me" + thread).json()["replies"] == []
    _act_as(monkeypatch)
    assert test_client.get("/api/me/messages").json()["total"] == 0
    assert test_client.get("/api/me" + thread).status_code == 404
    assert (
        test_client.post(
            "/api/me" + thread + "/replies", json={"message": "Attempt"}
        ).status_code
        == 404
    )
    assert test_client.get("/api/admin" + thread).status_code == 403
    assert (
        test_client.post(
            "/api/admin" + thread + "/replies", json={"message": "Attempt"}
        ).status_code
        == 403
    )

    admin = _act_as(monkeypatch, is_admin=True)
    response = test_client.post(
        "/api/admin" + thread + "/replies",
        json={"message": " Please check the dates. "},
    )
    assert response.status_code == 201
    assert response.json()["author_is_admin"] is True
    response = test_client.get("/api/admin/messages", params={"limit": 1})
    assert response.json()["messages"][0]["id"] == first_id

    monkeypatch.setitem(
        app.dependency_overrides,
        resolve_current_user,
        lambda: CurrentUser(id=sender.id, email=sender.email, is_invited=False),
    )
    page = test_client.get("/api/me/messages").json()
    assert [item["id"] for item in page["messages"]] == [first_id, second_id]
    detail = test_client.get("/api/me" + thread).json()
    assert detail["message"]["id"] == first_id
    assert detail["replies"][0]["message"] == "Please check the dates."
    assert detail["replies"][0]["author_is_admin"] is True

    reply_url = "/api/me" + thread + "/replies"
    assert test_client.post(reply_url, json={"message": " "}).status_code == 422
    response = test_client.post(
        reply_url, json={"message": "The dates look right.", "author_is_admin": True}
    )
    assert response.status_code == 201
    assert response.json()["author_is_admin"] is False

    monkeypatch.setitem(
        app.dependency_overrides,
        resolve_current_user,
        lambda: CurrentUser(
            id=admin.id, email=admin.email, is_admin=True, is_invited=False
        ),
    )
    detail = test_client.get("/api/admin" + thread, params={"limit": 1}).json()
    assert detail["total"] == 2
    assert detail["replies"][0]["message"] == "The dates look right."
    detail = test_client.get(
        "/api/admin" + thread, params={"limit": 1, "offset": 1}
    ).json()
    assert detail["replies"][0]["message"] == "Please check the dates."
    assert test_client.delete(f"/api/admin/users/{sender.id}").status_code == 200
    assert test_client.get("/api/admin" + thread).status_code == 404


def test_admin_starts_conversation_and_inbox_filters(
    test_client: TestClient, monkeypatch: pytest.MonkeyPatch
):
    """Allow both initiators and apply inbox controls after checking ownership."""
    participant = _act_as(monkeypatch)
    user_message = test_client.post(
        "/api/me/messages", json={"subject": "Scan settings", "message": "Question"}
    )
    user_id = user_message.json()["id"]
    admin_payload = {
        "participant_id": str(participant.id),
        "subject": "Scan follow-up",
        "message": "Your scan is ready.",
    }
    assert (
        test_client.post("/api/admin/messages", json=admin_payload).status_code == 403
    )

    outsider = _act_as(monkeypatch)
    admin = _act_as(monkeypatch, is_admin=True)
    monkeypatch.setattr(backend_config, "invite_only", True)
    assert (
        test_client.post("/api/admin/messages", json=admin_payload).status_code == 409
    )
    monkeypatch.setattr(backend_config, "invite_only", False)
    response = test_client.post("/api/admin/messages", json=admin_payload)
    assert response.status_code == 201
    admin_id = response.json()["id"]
    audit = test_client.get("/api/admin/audit").json()
    assert any(event["action"] == "message.start" for event in audit["events"])
    assert (
        test_client.post(
            f"/api/admin/messages/{user_id}/replies",
            json={"message": "About your dates"},
        ).status_code
        == 201
    )

    def inbox(path: str = "/api/me/messages", **params: str) -> list[str]:
        response = test_client.get(path, params=params)
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == len(data["messages"])
        return [item["id"] for item in data["messages"]]

    assert inbox(
        "/api/admin/messages", search=participant.email, initiator="admin"
    ) == [admin_id]
    monkeypatch.setitem(
        app.dependency_overrides,
        resolve_current_user,
        lambda: CurrentUser(
            id=participant.id, email=participant.email, is_invited=False
        ),
    )
    assert inbox() == [user_id, admin_id]
    assert inbox(sort="newest") == [admin_id, user_id]
    assert inbox(sort="oldest") == [user_id, admin_id]
    assert inbox(search="ABOUT YOUR DATES") == [user_id]
    assert inbox(search="ready", initiator="admin") == [admin_id]
    assert inbox(search="%", initiator="admin") == []
    thread_url = f"/api/me/messages/{admin_id}"
    assert test_client.get(thread_url).json()["message"]["initiated_by_admin"] is True
    assert (
        test_client.post(
            thread_url + "/replies", json={"message": "Thanks"}
        ).status_code
        == 201
    )

    monkeypatch.setitem(
        app.dependency_overrides,
        resolve_current_user,
        lambda: CurrentUser(id=outsider.id, email=outsider.email, is_invited=False),
    )
    assert inbox(search="scan", initiator="admin") == []
    assert test_client.get(thread_url).status_code == 404

    _act_as(monkeypatch, is_admin=True)
    assert test_client.delete(f"/api/admin/users/{admin.id}").status_code == 200
    assert test_client.get(f"/api/admin/messages/{admin_id}").status_code == 404
    assert test_client.get(f"/api/admin/messages/{user_id}").status_code == 200
