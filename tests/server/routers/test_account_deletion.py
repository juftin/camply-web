"""End-to-end API tests for self-service and administrator account deletion."""

from __future__ import annotations

import asyncio
import datetime
import io
import json
import time
import urllib.request
import uuid
from collections.abc import AsyncGenerator, Iterator
from pathlib import Path
from typing import Any

import httpx2
import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from camply.db.config import db
from camply.db.models import (
    AccessRequest,
    AdminAuditEvent,
    Base,
    DeletedIdentity,
    NotificationOutbox,
    ScanResult,
    ScanTarget,
    UniqueTarget,
    User,
    UserScan,
    UserSession,
    WebPushSubscription,
)
from camply.db.models.access_request import AccessRequestStatus
from camply.server import auth
from camply.server.app import app as real_app
from camply.server.auth import hash_auth0_subject, hash_password
from camply.server.config import AuthMode, backend_config
from camply.server.services import auth0_management
from tests.server.conftest import maker

AUTH0_DOMAIN = "delete-tests.us.auth0.com"
AUTH0_AUDIENCE = "https://api.camply.test"
AUTH0_CLIENT_ID = "spa-delete-client"


def _make_rsa_key(kid: str = "delete-key-1") -> tuple[bytes, dict[str, Any]]:
    """Generate a synthetic RSA private key PEM and matching JWK."""
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(private.public_key()))
    jwk.update({"kid": kid, "use": "sig", "alg": "RS256"})
    private_pem = private.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    return private_pem, jwk


def _sign_auth0_jwt(
    private_pem: bytes,
    *,
    kid: str = "delete-key-1",
    **claims: Any,
) -> str:
    """Sign a synthetic Auth0 RS256 access token."""
    now = int(time.time())
    payload: dict[str, Any] = {
        "iss": f"https://{AUTH0_DOMAIN}/",
        "aud": AUTH0_AUDIENCE,
        "iat": now,
        "exp": now + 3600,
        **claims,
    }
    return jwt.encode(
        {k: v for k, v in payload.items() if v is not None},
        private_pem,
        algorithm="RS256",
        headers={"kid": kid},
    )


@pytest.fixture
def session_mode(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Enable in-app password-session authentication for tests."""
    monkeypatch.setattr(backend_config, "auth_mode", AuthMode.SESSION)
    monkeypatch.setattr(backend_config, "login_username", "bootstrap-admin")
    monkeypatch.setattr(backend_config, "login_password", "bootstrap-secret-pw")
    monkeypatch.setattr(
        backend_config, "session_secret", "synthetic-session-secret-with-32-characters"
    )
    monkeypatch.setattr(backend_config, "session_cookie_secure", False)
    monkeypatch.setattr(
        backend_config, "admin_email", f"bootstrap-{uuid.uuid4().hex}@example.test"
    )
    yield


@pytest.fixture
def auth0_env(monkeypatch: pytest.MonkeyPatch) -> Iterator[bytes]:
    """Configure Auth0 mode with an in-memory synthetic JWKS responder."""
    private_pem, jwk = _make_rsa_key()
    jwks_body = json.dumps({"keys": [jwk]}).encode("utf-8")
    jwks_url = f"https://{AUTH0_DOMAIN}/.well-known/jwks.json"
    real_open = urllib.request.OpenerDirector.open

    def fake_open(self: Any, fullurl: Any, *args: Any, **kwargs: Any) -> Any:
        url = fullurl.full_url if hasattr(fullurl, "full_url") else str(fullurl)
        if url == jwks_url:
            return urllib.request.addinfourl(
                io.BytesIO(jwks_body),
                {"content-type": "application/json"},
                url,
                code=200,
            )
        return real_open(self, fullurl, *args, **kwargs)

    monkeypatch.setattr(urllib.request.OpenerDirector, "open", fake_open)
    monkeypatch.setattr(backend_config, "auth_mode", AuthMode.AUTH0)
    monkeypatch.setattr(backend_config, "auth0_domain", AUTH0_DOMAIN)
    monkeypatch.setattr(backend_config, "auth0_audience", AUTH0_AUDIENCE)
    monkeypatch.setattr(backend_config, "auth0_client_id", AUTH0_CLIENT_ID)
    monkeypatch.setattr(backend_config, "auth0_management_client_id", None)
    monkeypatch.setattr(backend_config, "auth0_management_client_secret", None)
    monkeypatch.setattr(backend_config, "auth0_management_audience", None)
    auth._jwks_client_cache.clear()
    auth._userinfo_cache.clear()
    auth0_management.reset_management_token_cache()
    yield private_pem
    auth._jwks_client_cache.clear()
    auth._userinfo_cache.clear()
    auth._userinfo_transport = None
    auth0_management._management_transport = None
    auth0_management.reset_management_token_cache()


async def _seed_user_graph(
    *,
    email: str,
    password: str | None = "CamperPass123!",
    auth0_id: str | None = None,
    is_admin: bool = False,
    is_invited: bool = True,
    with_shared_scan_peer: bool = False,
    with_outbox: bool = True,
    with_push: bool = True,
    with_access_request: bool = True,
) -> dict[str, Any]:
    """Create a richly populated user and optionally a peer sharing the same target."""
    async with maker() as session:
        user_id = uuid.uuid4()
        user = User(
            id=user_id,
            email=email,
            auth0_id=auth0_id,
            password_hash=hash_password(password) if password else None,
            is_admin=is_admin,
            is_invited=is_invited,
            scanning_enabled=True,
            pushover_token="pushover-key",
        )
        session.add(user)
        await session.flush()

        start_date = datetime.date(2027, 7, 1)
        end_date = datetime.date(2027, 7, 4)
        target = UniqueTarget(
            id=uuid.uuid4(),
            provider_id=1,
            campground_id="cg_1",
            start_date=start_date,
            end_date=end_date,
            hash=f"target-{uuid.uuid4().hex}",
        )
        session.add(target)
        await session.flush()

        scan_result = ScanResult(
            id=uuid.uuid4(),
            target_id=target.id,
            campsite_id="site-shared-1",
            campsite_name="Site 1",
            available_dates=["2027-07-01", "2027-07-02"],
        )
        session.add(scan_result)

        user_scan = UserScan(
            id=uuid.uuid4(),
            user_id=user.id,
            target_id=target.id,
            destination_type="campground",
            provider_id=1,
            campground_id="cg_1",
            destination_name="Test Campground",
            selected_campgrounds=[],
            start_date=start_date,
            end_date=end_date,
            definition_hash=f"def-{uuid.uuid4().hex}",
            is_active=True,
        )
        session.add(user_scan)
        await session.flush()

        peer_user_id: uuid.UUID | None = None
        peer_scan_id: uuid.UUID | None = None
        if with_shared_scan_peer:
            peer_user_id = uuid.uuid4()
            peer = User(
                id=peer_user_id,
                email=f"peer-{uuid.uuid4().hex}@example.test",
                password_hash=hash_password("PeerPass123!"),
                is_invited=True,
            )
            session.add(peer)
            await session.flush()
            peer_scan_id = uuid.uuid4()
            session.add(
                UserScan(
                    id=peer_scan_id,
                    user_id=peer_user_id,
                    target_id=target.id,
                    destination_type="campground",
                    provider_id=1,
                    campground_id="cg_1",
                    destination_name="Test Campground",
                    selected_campgrounds=[],
                    start_date=start_date,
                    end_date=end_date,
                    definition_hash=f"def-{uuid.uuid4().hex}",
                    is_active=True,
                )
            )

        outbox_id: uuid.UUID | None = None
        if with_outbox:
            outbox_id = uuid.uuid4()
            now = datetime.datetime.now(tz=datetime.timezone.utc)
            session.add(
                NotificationOutbox(
                    id=outbox_id,
                    detection_id=uuid.uuid4(),
                    user_id=user.id,
                    scan_id=user_scan.id,
                    target_id=target.id,
                    delivery_key="summary",
                    channel="pushover",
                    payload={"title": "Test"},
                    status="pending",
                    attempt_count=0,
                    next_attempt_at=now,
                    created_at=now,
                )
            )

        push_id: uuid.UUID | None = None
        if with_push:
            push_id = uuid.uuid4()
            session.add(
                WebPushSubscription(
                    id=push_id,
                    user_id=user.id,
                    endpoint=f"https://push.example.test/{uuid.uuid4().hex}",
                    p256dh="p256dh-val",
                    auth="auth-val",
                )
            )

        access_req_id: uuid.UUID | None = None
        if with_access_request:
            access_req_id = uuid.uuid4()
            session.add(
                AccessRequest(
                    id=access_req_id,
                    email=email,
                    name="Camper Test",
                    status=AccessRequestStatus.APPROVED.value,
                    user_id=user.id,
                )
            )

        await session.commit()
        return {
            "user_id": user.id,
            "email": email,
            "target_id": target.id,
            "scan_result_id": scan_result.id,
            "scan_id": user_scan.id,
            "peer_user_id": peer_user_id,
            "peer_scan_id": peer_scan_id,
            "outbox_id": outbox_id,
            "push_id": push_id,
            "access_req_id": access_req_id,
        }


def _login_session(client: TestClient, username: str, password: str) -> None:
    """Authenticate ``client`` via cookie password session and configure CSRF header."""
    resp = client.post("/api/login", json={"username": username, "password": password})
    assert resp.status_code == 200
    client.headers["X-CSRF-Token"] = resp.cookies["camply_csrf"]


def test_auth_config_exposes_deletion_capabilities(
    monkeypatch: pytest.MonkeyPatch, test_client: TestClient
) -> None:
    """``/api/auth-config`` reports deletion flags accurately across auth modes."""
    none_cfg = test_client.get("/api/auth-config").json()
    assert none_cfg["account_deletion_enabled"] is False
    assert none_cfg["auth0_identity_deletion_enabled"] is False

    monkeypatch.setattr(backend_config, "auth_mode", AuthMode.SESSION)
    monkeypatch.setattr(backend_config, "login_username", "admin")
    monkeypatch.setattr(backend_config, "login_password", "pw")
    monkeypatch.setattr(backend_config, "session_secret", "s" * 32)
    sess_cfg = test_client.get("/api/auth-config").json()
    assert sess_cfg["account_deletion_enabled"] is True
    assert sess_cfg["auth0_identity_deletion_enabled"] is False

    monkeypatch.setattr(backend_config, "auth_mode", AuthMode.AUTH0)
    monkeypatch.setattr(backend_config, "auth0_domain", AUTH0_DOMAIN)
    monkeypatch.setattr(backend_config, "auth0_audience", AUTH0_AUDIENCE)
    monkeypatch.setattr(backend_config, "auth0_client_id", AUTH0_CLIENT_ID)
    auth0_no_mgmt = test_client.get("/api/auth-config").json()
    assert auth0_no_mgmt["account_deletion_enabled"] is True
    assert auth0_no_mgmt["auth0_identity_deletion_enabled"] is False

    monkeypatch.setattr(backend_config, "auth0_management_client_id", "m2m-id")
    monkeypatch.setattr(backend_config, "auth0_management_client_secret", "m2m-secret")
    auth0_with_mgmt = test_client.get("/api/auth-config").json()
    assert auth0_with_mgmt["account_deletion_enabled"] is True
    assert auth0_with_mgmt["auth0_identity_deletion_enabled"] is True


def test_self_delete_rejected_in_none_mode(test_client: TestClient) -> None:
    """Automatic login mode disables and rejects self-service account deletion."""
    resp = test_client.post(
        "/api/me/delete",
        json={"confirm_email": backend_config.admin_email},
    )
    assert resp.status_code == 400
    assert resp.json()["detail"]["error"] == "ERR_DELETION_UNAVAILABLE"


def test_self_delete_session_mode_full_erasure_and_shared_target_preservation(
    session_mode: None,
    test_client: TestClient,
) -> None:
    """Deleting a session-mode account erases owned data, revokes cookies/tokens, and preserves shared targets."""
    email = f"delete-me-{uuid.uuid4().hex}@example.test"
    password = "CamperSecretPassword!"
    graph = asyncio.run(
        _seed_user_graph(
            email=email,
            password=password,
            with_shared_scan_peer=True,
        )
    )

    # Issue a native bearer session BEFORE deletion as well as a web cookie session.
    native_resp = test_client.post(
        "/api/login",
        headers={
            "Origin": "https://localhost",
            "X-Camply-Session-Transport": "bearer",
        },
        json={"username": email, "password": password},
    )
    assert native_resp.status_code == 200
    native_bearer = native_resp.headers["X-Camply-Session-Token"]

    _login_session(test_client, email, password)

    # Wrong email confirmation is rejected without touching data.
    bad_email = test_client.post(
        "/api/me/delete",
        json={"confirm_email": "wrong@example.test", "current_password": password},
    )
    assert bad_email.status_code == 400
    assert bad_email.json()["detail"]["error"] == "ERR_EMAIL_CONFIRMATION_MISMATCH"

    # Wrong password is rejected without touching data.
    bad_pw = test_client.post(
        "/api/me/delete",
        json={"confirm_email": email, "current_password": "wrong-password"},
    )
    assert bad_pw.status_code == 400
    assert bad_pw.json()["detail"] == "Current password is incorrect"
    assert test_client.get("/api/me").status_code == 200

    # Valid confirmation (case-insensitive / trimmed email) permanently deletes account.
    delete_resp = test_client.post(
        "/api/me/delete",
        json={
            "confirm_email": f"  {email.upper()}  ",
            "current_password": password,
        },
    )
    assert delete_resp.status_code == 200
    assert delete_resp.json() == {"status": "deleted", "auth0_identity_deleted": False}
    assert delete_resp.headers["Cache-Control"] == "no-store"

    # Both web cookie and prior native bearer credential fail immediately.
    assert test_client.get("/api/me").status_code == 401
    assert (
        test_client.get(
            "/api/me", headers={"Authorization": f"Bearer {native_bearer}"}
        ).status_code
        == 401
    )

    async def _verify_db() -> None:
        async with maker() as session:
            assert await session.get(User, graph["user_id"]) is None
            assert await session.get(UserScan, graph["scan_id"]) is None
            assert (
                await session.scalar(
                    select(ScanTarget).where(ScanTarget.scan_id == graph["scan_id"])
                )
            ) is None
            assert (
                await session.scalar(
                    select(UserSession).where(UserSession.user_id == graph["user_id"])
                )
            ) is None
            assert await session.get(WebPushSubscription, graph["push_id"]) is None
            assert await session.get(NotificationOutbox, graph["outbox_id"]) is None
            assert await session.get(AccessRequest, graph["access_req_id"]) is None

            # Shared polling target, observations, and peer's scan remain intact.
            assert await session.get(UniqueTarget, graph["target_id"]) is not None
            assert await session.get(ScanResult, graph["scan_result_id"]) is not None
            assert await session.get(User, graph["peer_user_id"]) is not None
            assert await session.get(UserScan, graph["peer_scan_id"]) is not None

    asyncio.run(_verify_db())


def test_self_delete_protects_bootstrap_and_last_admin(
    session_mode: None,
    test_client: TestClient,
    tmp_path: Path,
) -> None:
    """Bootstrap admin and sole remaining admin cannot be deleted."""
    # 1. Bootstrap admin protection
    _login_session(test_client, "bootstrap-admin", "bootstrap-secret-pw")
    resp = test_client.post(
        "/api/me/delete",
        json={
            "confirm_email": backend_config.admin_email,
            "current_password": "bootstrap-secret-pw",
        },
    )
    assert resp.status_code == 400
    assert resp.json()["detail"]["error"] == "ERR_BOOTSTRAP_ADMIN_PROTECTED"

    # 2. Sole remaining non-bootstrap admin protection using isolated DB
    iso_db_path = tmp_path / "last_admin.db"
    iso_engine = create_async_engine(f"sqlite+aiosqlite:///{iso_db_path}")
    iso_maker = async_sessionmaker(
        iso_engine, class_=AsyncSession, expire_on_commit=False
    )

    async def _setup_iso() -> str:
        async with iso_engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        async with iso_maker() as s:
            admin_email = f"sole-admin-{uuid.uuid4().hex}@example.test"
            s.add(
                User(
                    id=uuid.uuid4(),
                    email=admin_email,
                    password_hash=hash_password("SoleAdminPw!"),
                    is_admin=True,
                    is_invited=True,
                )
            )
            await s.commit()
            return admin_email

    sole_email = asyncio.run(_setup_iso())

    async def _override_iso_session() -> AsyncGenerator[AsyncSession, None]:
        async with iso_maker() as s:
            yield s

    prev_override = real_app.dependency_overrides[db.yield_session]
    real_app.dependency_overrides[db.yield_session] = _override_iso_session
    try:
        iso_client = TestClient(real_app)
        _login_session(iso_client, sole_email, "SoleAdminPw!")
        last_resp = iso_client.post(
            "/api/me/delete",
            json={"confirm_email": sole_email, "current_password": "SoleAdminPw!"},
        )
        assert last_resp.status_code == 400
        assert last_resp.json()["detail"]["error"] == "ERR_LAST_ADMIN_PROTECTED"
    finally:
        real_app.dependency_overrides[db.yield_session] = prev_override
        asyncio.run(iso_engine.dispose())


def test_auth0_self_delete_tombstone_blocks_stale_token_and_allows_fresh_signup(
    auth0_env: bytes,
    monkeypatch: pytest.MonkeyPatch,
    test_client: TestClient,
) -> None:
    """Deleted Auth0 users cannot be ghost-recreated by pre-deletion tokens, even in invite-only mode."""
    monkeypatch.setattr(backend_config, "invite_only", True)
    subject = f"auth0|{uuid.uuid4().hex}"
    email = f"auth0-del-{uuid.uuid4().hex}@example.test"

    # Mint token BEFORE deletion (iat in the past relative to deletion).
    pre_iat = int(time.time()) - 30
    stale_token = _sign_auth0_jwt(
        auth0_env,
        sub=subject,
        email=email,
        email_verified=True,
        iat=pre_iat,
    )
    missing_iat_token = _sign_auth0_jwt(
        auth0_env,
        sub=subject,
        email=email,
        email_verified=True,
        iat=None,
    )

    # First sign-in provisions uninvited user; also submit a pending access request.
    me_resp = test_client.get(
        "/api/me", headers={"Authorization": f"Bearer {stale_token}"}
    )
    assert me_resp.status_code == 200
    assert me_resp.json()["is_invited"] is False

    access_resp = test_client.post(
        "/api/request-access",
        json={"email": email, "name": "Uninvited User"},
    )
    assert access_resp.status_code == 201

    # Seed a cached userinfo entry to verify cache eviction on deletion.
    auth._cache_userinfo(
        auth.hashlib.sha256(stale_token.encode("utf-8")).hexdigest(),
        {"email": email, "email_verified": True},
    )

    # Uninvited user can still self-delete in invite-only mode.
    del_resp = test_client.post(
        "/api/me/delete",
        headers={"Authorization": f"Bearer {stale_token}"},
        json={"confirm_email": email},
    )
    assert del_resp.status_code == 200
    assert del_resp.json() == {"status": "deleted", "auth0_identity_deleted": False}

    # Cached userinfo was evicted.
    assert (
        auth._get_cached_userinfo(
            auth.hashlib.sha256(stale_token.encode("utf-8")).hexdigest()
        )
        is None
    )

    # Stale pre-deletion token (and token without iat) fails with 401 ERR_ACCOUNT_DELETED and does NOT re-create user.
    for token in (stale_token, missing_iat_token):
        replay_resp = test_client.get(
            "/api/me", headers={"Authorization": f"Bearer {token}"}
        )
        assert replay_resp.status_code == 401
        assert replay_resp.json()["detail"]["error"] == "ERR_ACCOUNT_DELETED"

    async def _assert_erased_and_backdate_tombstone() -> None:
        async with maker() as s:
            assert (
                await s.scalar(select(User).where(User.auth0_id == subject))
            ) is None
            assert (
                await s.scalar(
                    select(AccessRequest).where(AccessRequest.email == email.lower())
                )
            ) is None
            tombstone = await s.get(DeletedIdentity, hash_auth0_subject(subject))
            assert tombstone is not None
            # Move deleted_at 5s earlier (still > pre_iat) so fresh_token can use current time without future-iat rejection.
            tombstone.deleted_at = tombstone.deleted_at - datetime.timedelta(seconds=5)
            await s.commit()

    asyncio.run(_assert_erased_and_backdate_tombstone())

    # Fresh token minted AFTER deletion succeeds and clears the tombstone.
    fresh_token = _sign_auth0_jwt(
        auth0_env,
        sub=subject,
        email=email,
        email_verified=True,
        iat=int(time.time()),
    )
    reprovision_resp = test_client.get(
        "/api/me", headers={"Authorization": f"Bearer {fresh_token}"}
    )
    assert reprovision_resp.status_code == 200
    assert reprovision_resp.json()["email"] == email

    async def _assert_tombstone_cleared() -> None:
        async with maker() as s:
            assert (await s.get(DeletedIdentity, hash_auth0_subject(subject))) is None

    asyncio.run(_assert_tombstone_cleared())


def test_auth0_management_api_deletion_success_404_retry_and_failure_rollback(
    auth0_env: bytes,
    monkeypatch: pytest.MonkeyPatch,
    test_client: TestClient,
) -> None:
    """Auth0 Management API deletes external identity, handles 404/401-retry, and rolls back on 503."""
    monkeypatch.setattr(backend_config, "auth0_management_client_id", "m2m-id")
    monkeypatch.setattr(backend_config, "auth0_management_client_secret", "m2m-secret")

    calls: list[tuple[str, str]] = []
    state = {"mode": "fail_500", "token_calls": 0, "delete_attempts": 0}

    def handler(request: httpx2.Request) -> httpx2.Response:
        calls.append((request.method, str(request.url)))
        if request.url.path == "/oauth/token":
            state["token_calls"] += 1
            return httpx2.Response(
                200,
                json={
                    "access_token": f"m2m-token-{state['token_calls']}",
                    "expires_in": 3600,
                },
            )
        if request.url.path.startswith("/api/v2/users/"):
            state["delete_attempts"] += 1
            if state["mode"] == "fail_500":
                return httpx2.Response(500, json={"message": "upstream failure"})
            if state["mode"] == "retry_401_then_204":
                if state["delete_attempts"] == 1:
                    return httpx2.Response(401, json={"message": "expired"})
                return httpx2.Response(204)
            if state["mode"] == "already_gone_404":
                return httpx2.Response(404, json={"message": "not found"})
        return httpx2.Response(500)

    auth0_management._management_transport = httpx2.MockTransport(handler)

    sub1 = f"auth0|{uuid.uuid4().hex}"
    email1 = f"mgmt1-{uuid.uuid4().hex}@example.test"
    tok1 = _sign_auth0_jwt(auth0_env, sub=sub1, email=email1, email_verified=True)
    assert (
        test_client.get(
            "/api/me", headers={"Authorization": f"Bearer {tok1}"}
        ).status_code
        == 200
    )

    # 1. Upstream Auth0 failure -> 503 and local account remains intact.
    fail_resp = test_client.post(
        "/api/me/delete",
        headers={"Authorization": f"Bearer {tok1}"},
        json={"confirm_email": email1},
    )
    assert fail_resp.status_code == 503
    assert fail_resp.json()["detail"]["error"] == "ERR_AUTH0_DELETION_FAILED"
    assert (
        test_client.get(
            "/api/me", headers={"Authorization": f"Bearer {tok1}"}
        ).status_code
        == 200
    )

    # 2. Retry on 401 -> refreshes M2M token and succeeds with auth0_identity_deleted=True.
    state["mode"] = "retry_401_then_204"
    state["delete_attempts"] = 0
    ok_resp = test_client.post(
        "/api/me/delete",
        headers={"Authorization": f"Bearer {tok1}"},
        json={"confirm_email": email1},
    )
    assert ok_resp.status_code == 200
    assert ok_resp.json() == {"status": "deleted", "auth0_identity_deleted": True}
    assert state["token_calls"] == 2
    assert any(f"/api/v2/users/auth0%7C{sub1.split('|')[1]}" in url for _, url in calls)

    # 3. 404 from Auth0 Management API is treated as idempotent deletion success.
    state["mode"] = "already_gone_404"
    sub2 = f"auth0|{uuid.uuid4().hex}"
    email2 = f"mgmt2-{uuid.uuid4().hex}@example.test"
    tok2 = _sign_auth0_jwt(auth0_env, sub=sub2, email=email2, email_verified=True)
    assert (
        test_client.get(
            "/api/me", headers={"Authorization": f"Bearer {tok2}"}
        ).status_code
        == 200
    )
    gone_resp = test_client.post(
        "/api/me/delete",
        headers={"Authorization": f"Bearer {tok2}"},
        json={"confirm_email": email2},
    )
    assert gone_resp.status_code == 200
    assert gone_resp.json() == {"status": "deleted", "auth0_identity_deleted": True}


def test_admin_delete_user_guardrails_and_audit_trail(
    session_mode: None,
    test_client: TestClient,
) -> None:
    """Admins can delete other users with self/bootstrap guardrails and preserved audit history."""
    acting_admin_email = f"acting-admin-{uuid.uuid4().hex}@example.test"
    deleted_admin_email = f"former-admin-{uuid.uuid4().hex}@example.test"
    standard_email = f"standard-{uuid.uuid4().hex}@example.test"

    async def _setup() -> tuple[uuid.UUID, uuid.UUID, uuid.UUID, uuid.UUID]:
        async with maker() as s:
            acting_admin = User(
                id=uuid.uuid4(),
                email=acting_admin_email,
                password_hash=hash_password("ActingAdminPw!"),
                is_admin=True,
                is_invited=True,
            )
            deleted_admin = User(
                id=uuid.uuid4(),
                email=deleted_admin_email,
                password_hash=hash_password("FormerAdminPw!"),
                is_admin=True,
                is_invited=True,
            )
            standard_user = User(
                id=uuid.uuid4(),
                email=standard_email,
                password_hash=hash_password("StandardPw!"),
                is_admin=False,
                is_invited=True,
            )
            bootstrap_user = User(
                id=uuid.uuid4(),
                email=backend_config.admin_email,
                password_hash=hash_password("BootstrapPw!"),
                is_admin=True,
                is_invited=True,
            )
            s.add_all([acting_admin, deleted_admin, standard_user, bootstrap_user])
            await s.flush()

            # Historical audit event & reviewed access request authored by deleted_admin.
            prior_audit = AdminAuditEvent(
                id=uuid.uuid4(),
                actor_id=deleted_admin.id,
                action="user.is_invited",
                subject_type="user",
                subject_id=standard_user.id,
                prev_value=False,
                new_value=True,
            )
            reviewed_req = AccessRequest(
                id=uuid.uuid4(),
                email=f"other-requester-{uuid.uuid4().hex}@example.test",
                status=AccessRequestStatus.APPROVED.value,
                reviewed_by_id=deleted_admin.id,
            )
            s.add_all([prior_audit, reviewed_req])
            await s.commit()
            return (
                acting_admin.id,
                deleted_admin.id,
                standard_user.id,
                bootstrap_user.id,
            )

    acting_id, former_admin_id, standard_id, bootstrap_id = asyncio.run(_setup())

    # Non-admin cannot access admin deletion endpoint.
    _login_session(test_client, standard_email, "StandardPw!")
    assert test_client.delete(f"/api/admin/users/{former_admin_id}").status_code == 403

    # Sign in as acting admin.
    _login_session(test_client, acting_admin_email, "ActingAdminPw!")

    # Missing user -> 404.
    assert test_client.delete(f"/api/admin/users/{uuid.uuid4()}").status_code == 404

    # Self-deletion blocked on admin endpoint.
    self_del = test_client.delete(f"/api/admin/users/{acting_id}")
    assert self_del.status_code == 400
    assert self_del.json()["detail"]["error"] == "ERR_SELF_DELETE_USE_PROFILE"

    # Bootstrap admin protected.
    boot_del = test_client.delete(f"/api/admin/users/{bootstrap_id}")
    assert boot_del.status_code == 400
    assert boot_del.json()["detail"]["error"] == "ERR_BOOTSTRAP_ADMIN_PROTECTED"

    # Delete the former admin -> succeeds, nullifies their actor_id / reviewed_by_id, records user.delete.
    del_resp = test_client.delete(f"/api/admin/users/{former_admin_id}")
    assert del_resp.status_code == 200
    assert del_resp.json() == {
        "status": "deleted",
        "user_id": str(former_admin_id),
        "auth0_identity_deleted": False,
    }

    # Verify audit log renders both the user.delete event and the preserved Deleted administrator event.
    audit_resp = test_client.get("/api/admin/audit", params={"limit": 50})
    assert audit_resp.status_code == 200
    events = audit_resp.json()["events"]
    delete_events = [
        e
        for e in events
        if e["action"] == "user.delete" and e["subject_id"] == str(former_admin_id)
    ]
    assert len(delete_events) == 1
    assert delete_events[0]["actor_id"] == str(acting_id)
    assert delete_events[0]["actor_email"] == acting_admin_email

    orphaned_events = [
        e
        for e in events
        if e["action"] == "user.is_invited"
        and e["subject_id"] == str(standard_id)
        and e["actor_id"] is None
    ]
    assert len(orphaned_events) == 1
    assert orphaned_events[0]["actor_email"] == "Deleted administrator"
