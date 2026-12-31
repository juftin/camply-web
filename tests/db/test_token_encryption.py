"""Unit, migration, and integration tests for optional notification token encryption."""

from __future__ import annotations

import logging
import sqlite3
from collections.abc import Iterator
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import sqlalchemy as sa
from alembic import command
from httpx2 import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from camply.db.config import DatabaseConfig, DatabaseDrivers, db
from camply.db.migration import get_alembic_config
from camply.db.models import Base, User
from camply.notifications.ntfy import NtfyProvider
from camply.notifications.pushover import PushoverProvider
from camply.notifications.token_crypto import (
    ENCRYPTED_PREFIX,
    EncryptionConfig,
    decrypt_notification_token,
    decrypt_token,
    encrypt_notification_token,
    encrypt_token,
    encryption_config,
    generate_encryption_key,
    has_token,
    is_encrypted_token,
)
from camply.server.app import app
from camply.server.rate_limits import MemoryRateLimits


@pytest.fixture(autouse=True)
def _isolate_rate_limits() -> Iterator[None]:
    """Keep tests in this module isolated from Valkey and shared rate windows."""
    previous = app.state.api_rate_limits
    app.state.api_rate_limits = MemoryRateLimits()
    try:
        yield
    finally:
        app.state.api_rate_limits = previous


def test_encrypt_decrypt_round_trip() -> None:
    """Encrypting and decrypting recovers the original token and adds enc:v1: prefix."""
    key = generate_encryption_key()
    secret = "uQiRzpo4DXghDmr9QzzfQu27cmVRsG"

    encrypted = encrypt_token(secret, key)
    assert encrypted is not None
    assert encrypted.startswith(ENCRYPTED_PREFIX)
    assert secret not in encrypted
    assert is_encrypted_token(encrypted) is True
    assert decrypt_token(encrypted, key) == secret


def test_encrypt_empty_and_none_normalize_to_none() -> None:
    """Blank or None tokens normalize to None without creating ciphertext."""
    key = generate_encryption_key()
    assert encrypt_token(None, key) is None
    assert encrypt_token("", key) is None
    assert encrypt_token("   ", key) is None
    assert decrypt_token(None, key) is None
    assert decrypt_token("", key) is None
    assert has_token(None) is False
    assert has_token("   ") is False
    assert has_token("abc") is True


def test_unset_env_key_stores_and_reads_plaintext_without_warnings(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Without CAMPLY_ENCRYPTION_KEY, plaintext passes through with no warnings."""
    unset_cfg = EncryptionConfig(encryption_key=None)
    with caplog.at_level(logging.WARNING):
        stored = encrypt_notification_token("plain-secret", config=unset_cfg)
        loaded = decrypt_notification_token(stored, config=unset_cfg)
        assert encrypt_notification_token("   ", config=unset_cfg) is None
        assert decrypt_notification_token(None, config=unset_cfg) is None

    assert stored == "plain-secret"
    assert loaded == "plain-secret"
    assert not caplog.records


def test_encrypted_token_without_env_key_raises_value_error() -> None:
    """Decrypting an enc:v1: token without CAMPLY_ENCRYPTION_KEY raises ValueError."""
    key = generate_encryption_key()
    secret = "very-secret-token"
    encrypted = encrypt_token(secret, key)
    unset_cfg = EncryptionConfig(encryption_key=None)

    with pytest.raises(ValueError, match="CAMPLY_ENCRYPTION_KEY") as exc_info:
        decrypt_notification_token(encrypted, config=unset_cfg)
    assert secret not in str(exc_info.value)
    assert encrypted not in str(exc_info.value)


def test_encrypt_idempotent_prevents_double_encryption() -> None:
    """Already-encrypted values are returned unchanged."""
    key = generate_encryption_key()
    once = encrypt_token("my-secret", key)
    twice = encrypt_token(once, key)
    assert once == twice


def test_decrypt_legacy_plaintext_passthrough_with_key_set() -> None:
    """Values without the enc:v1: prefix pass through untouched when key is set."""
    cfg = EncryptionConfig(encryption_key=generate_encryption_key())
    legacy = "legacy-plaintext-token"
    assert is_encrypted_token(legacy) is False
    assert decrypt_notification_token(legacy, config=cfg) == legacy


def test_decrypt_wrong_key_raises_without_leaking_secret() -> None:
    """Decrypting with a different key raises ValueError without embedding secrets."""
    key1 = generate_encryption_key()
    key2 = generate_encryption_key()
    secret = "super-sensitive-ntfy-token-123"
    encrypted = encrypt_token(secret, key1)

    with pytest.raises(ValueError, match="Failed to decrypt") as exc_info:
        decrypt_token(encrypted, key2)
    assert secret not in str(exc_info.value)
    assert encrypted not in str(exc_info.value)


def test_invalid_env_key_rejected() -> None:
    """An invalid CAMPLY_ENCRYPTION_KEY raises a clear ValueError."""
    cfg = EncryptionConfig(encryption_key="not-a-valid-fernet-key")
    with pytest.raises(ValueError, match="CAMPLY_ENCRYPTION_KEY"):
        encrypt_notification_token("secret", config=cfg)


def test_encryption_key_file_round_trip(tmp_path: Path) -> None:
    """CAMPLY_ENCRYPTION_KEY_FILE loads a Fernet key and tolerates trailing newlines."""
    key_file = tmp_path / "encryption.key"
    key_file.write_text(f"{generate_encryption_key()}\n", encoding="utf-8")
    cfg = EncryptionConfig(encryption_key_file=str(key_file))

    encrypted = encrypt_notification_token("k8s-secret-token", config=cfg)
    assert encrypted is not None
    assert encrypted.startswith(ENCRYPTED_PREFIX)
    assert decrypt_notification_token(encrypted, config=cfg) == "k8s-secret-token"


def test_encryption_key_file_errors(tmp_path: Path) -> None:
    """Invalid, empty, missing, or conflicting key file configs raise ValueError."""
    missing_cfg = EncryptionConfig(encryption_key_file=str(tmp_path / "missing.key"))
    with pytest.raises(ValueError, match="CAMPLY_ENCRYPTION_KEY_FILE"):
        encrypt_notification_token("secret", config=missing_cfg)

    empty_file = tmp_path / "empty.key"
    empty_file.write_text("  \n", encoding="utf-8")
    with pytest.raises(ValueError, match="empty"):
        encrypt_notification_token(
            "secret", config=EncryptionConfig(encryption_key_file=str(empty_file))
        )

    bad_file = tmp_path / "bad.key"
    bad_file.write_text("not-a-fernet-key\n", encoding="utf-8")
    with pytest.raises(ValueError, match="CAMPLY_ENCRYPTION_KEY_FILE"):
        encrypt_notification_token(
            "secret", config=EncryptionConfig(encryption_key_file=str(bad_file))
        )

    key = generate_encryption_key()
    good_file = tmp_path / "good.key"
    good_file.write_text(key, encoding="utf-8")
    both_cfg = EncryptionConfig(encryption_key=key, encryption_key_file=str(good_file))
    with pytest.raises(ValueError, match="only one"):
        encrypt_notification_token("secret", config=both_cfg)


def test_encrypt_long_ntfy_token_fits_column() -> None:
    """Maximum 1024-char ntfy token ciphertext fits comfortably in String(2048)."""
    key = generate_encryption_key()
    long_token = "t" * 1024
    encrypted = encrypt_token(long_token, key)
    assert encrypted is not None
    assert len(encrypted) <= 2048
    assert decrypt_token(encrypted, key) == long_token


def test_encrypt_notification_tokens_migration_round_trips(tmp_path: Path) -> None:
    """Migration e5a1c2d3f4b5 widens token columns cleanly without extra key tables."""
    database_file = tmp_path / "token_encryption.db"
    config = get_alembic_config(
        DatabaseConfig(
            DRIVERNAME=DatabaseDrivers.SQLITE,
            HOST=f"/{database_file}",
        )
    )
    command.upgrade(config, revision="d4f8b2a1c903")
    command.upgrade(config, revision="e5a1c2d3f4b5")

    engine = sa.create_engine(f"sqlite:///{database_file}")
    try:
        with engine.connect() as connection:
            inspector = sa.inspect(connection)
            assert "encryption_keys" not in inspector.get_table_names()
            cols = {col["name"]: col for col in inspector.get_columns("users")}
            assert cols["pushover_token"]["type"].length == 512
            assert cols["ntfy_access_token"]["type"].length == 2048
    finally:
        engine.dispose()

    command.downgrade(config, revision="d4f8b2a1c903")
    engine = sa.create_engine(f"sqlite:///{database_file}")
    try:
        with engine.connect() as connection:
            inspector = sa.inspect(connection)
            cols = {col["name"]: col for col in inspector.get_columns("users")}
            assert cols["pushover_token"]["type"].length == 255
            assert cols["ntfy_access_token"]["type"].length == 1024
    finally:
        engine.dispose()

    command.upgrade(config, revision="e5a1c2d3f4b5")
    with sqlite3.connect(database_file) as connection:
        assert connection.execute(
            "SELECT version_num FROM alembic_version"
        ).fetchall() == [("e5a1c2d3f4b5",)]


@pytest.mark.asyncio
async def test_api_encrypts_at_rest_when_key_set_and_masks_me(  # noqa: PLR0915
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With CAMPLY_ENCRYPTION_KEY set, PATCH /me encrypts, GET /me masks, partial preserves."""
    monkeypatch.setattr(encryption_config, "encryption_key", generate_encryption_key())
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(
        engine, class_=AsyncSession, expire_on_commit=False
    )

    async def override_session():
        async with session_factory() as session:
            yield session

    previous = app.dependency_overrides.get(db.yield_session)
    app.dependency_overrides[db.yield_session] = override_session
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            po_secret = "pushover-secret-value-xyz"
            ntfy_secret = "ntfy-secret-value-abc"

            res = await client.patch(
                "/api/me",
                json={
                    "pushover_token": po_secret,
                    "ntfy_access_token": ntfy_secret,
                    "notification_providers": ["ntfy", "pushover"],
                },
            )
            assert res.status_code == 200
            data = res.json()
            assert data["pushover_token"] is None
            assert data["ntfy_access_token"] is None
            assert data["pushover_token_configured"] is True
            assert data["ntfy_access_token_configured"] is True
            assert po_secret not in res.text
            assert ntfy_secret not in res.text

            me_res = await client.get("/api/me")
            assert me_res.status_code == 200
            me_data = me_res.json()
            assert me_data["pushover_token"] is None
            assert me_data["ntfy_access_token"] is None
            assert me_data["pushover_token_configured"] is True
            assert me_data["ntfy_access_token_configured"] is True
            assert po_secret not in me_res.text
            assert ntfy_secret not in me_res.text

            async with session_factory() as session:
                user = (await session.scalars(select(User))).one()
                assert user.pushover_token is not None
                assert user.pushover_token.startswith(ENCRYPTED_PREFIX)
                assert po_secret not in user.pushover_token
                assert user.ntfy_access_token is not None
                assert user.ntfy_access_token.startswith(ENCRYPTED_PREFIX)
                assert ntfy_secret not in user.ntfy_access_token
                saved_po_cipher = user.pushover_token
                saved_ntfy_cipher = user.ntfy_access_token

            patch_res = await client.patch(
                "/api/me",
                json={"ntfy_topic": "updated-topic-123"},
            )
            assert patch_res.status_code == 200
            async with session_factory() as session:
                user = (await session.scalars(select(User))).one()
                assert user.pushover_token == saved_po_cipher
                assert user.ntfy_access_token == saved_ntfy_cipher
    finally:
        if previous is None:
            app.dependency_overrides.pop(db.yield_session, None)
        else:
            app.dependency_overrides[db.yield_session] = previous
        await engine.dispose()


@pytest.mark.asyncio
async def test_api_stores_plaintext_when_key_unset_and_still_masks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Without CAMPLY_ENCRYPTION_KEY, tokens stay plaintext in DB but are masked in /me."""
    monkeypatch.setattr(encryption_config, "encryption_key", None)
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(
        engine, class_=AsyncSession, expire_on_commit=False
    )

    async def override_session():
        async with session_factory() as session:
            yield session

    previous = app.dependency_overrides.get(db.yield_session)
    app.dependency_overrides[db.yield_session] = override_session
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            res = await client.patch(
                "/api/me",
                json={
                    "pushover_token": "plain-po-key",
                    "ntfy_access_token": "plain-ntfy",
                },
            )
            assert res.status_code == 200
            assert res.json()["pushover_token"] is None
            assert res.json()["ntfy_access_token"] is None
            assert res.json()["pushover_token_configured"] is True
            assert res.json()["ntfy_access_token_configured"] is True
            assert "plain-po-key" not in res.text
            assert "plain-ntfy" not in res.text

            async with session_factory() as session:
                user = (await session.scalars(select(User))).one()
                assert user.pushover_token == "plain-po-key"
                assert user.ntfy_access_token == "plain-ntfy"
    finally:
        if previous is None:
            app.dependency_overrides.pop(db.yield_session, None)
        else:
            app.dependency_overrides[db.yield_session] = previous
        await engine.dispose()


@pytest.mark.asyncio
async def test_api_explicit_clear_removes_encrypted_tokens(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Explicit null or empty string clears stored encrypted notification tokens."""
    monkeypatch.setattr(encryption_config, "encryption_key", generate_encryption_key())
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(
        engine, class_=AsyncSession, expire_on_commit=False
    )

    async def override_session():
        async with session_factory() as session:
            yield session

    previous = app.dependency_overrides.get(db.yield_session)
    app.dependency_overrides[db.yield_session] = override_session
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            await client.patch(
                "/api/me",
                json={
                    "pushover_token": "to-clear-po",
                    "ntfy_access_token": "to-clear-ntfy",
                },
            )
            clear_res = await client.patch(
                "/api/me",
                json={"pushover_token": None, "ntfy_access_token": ""},
            )
            assert clear_res.status_code == 200
            cleared_data = clear_res.json()
            assert cleared_data["pushover_token_configured"] is False
            assert cleared_data["ntfy_access_token_configured"] is False
            async with session_factory() as session:
                user = (await session.scalars(select(User))).one()
                assert user.pushover_token is None
                assert user.ntfy_access_token is None
    finally:
        if previous is None:
            app.dependency_overrides.pop(db.yield_session, None)
        else:
            app.dependency_overrides[db.yield_session] = previous
        await engine.dispose()


@pytest.mark.asyncio
async def test_test_notification_decrypts_saved_tokens_when_omitted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """POST /api/me/notifications/test decrypts saved tokens when omitted from draft."""
    monkeypatch.setattr(encryption_config, "encryption_key", generate_encryption_key())
    monkeypatch.setattr(PushoverProvider.config, "app_token", "synthetic-app")
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(
        engine, class_=AsyncSession, expire_on_commit=False
    )

    async def override_session():
        async with session_factory() as session:
            yield session

    previous = app.dependency_overrides.get(db.yield_session)
    app.dependency_overrides[db.yield_session] = override_session
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            await client.patch(
                "/api/me",
                json={
                    "pushover_token": "saved-po-secret",
                    "ntfy_access_token": "saved-ntfy-secret",
                    "ntfy_topic": "my-enc-topic",
                    "notification_providers": ["ntfy", "pushover"],
                },
            )
            with patch.object(
                PushoverProvider,
                "send_accepted",
                new_callable=AsyncMock,
                return_value=True,
            ) as send_po:
                po_resp = await client.post(
                    "/api/me/notifications/test",
                    json={"notification_provider": "pushover"},
                )
            assert po_resp.status_code == 200
            send_po.assert_awaited_once()
            assert send_po.call_args.args[0] == "saved-po-secret"

            with patch.object(
                NtfyProvider,
                "send_accepted",
                new_callable=AsyncMock,
                return_value=True,
            ) as send_ntfy:
                ntfy_resp = await client.post(
                    "/api/me/notifications/test",
                    json={"notification_provider": "ntfy"},
                )
            assert ntfy_resp.status_code == 200
            send_ntfy.assert_awaited_once()
            assert send_ntfy.call_args.args[0]["access_token"] == "saved-ntfy-secret"
    finally:
        if previous is None:
            app.dependency_overrides.pop(db.yield_session, None)
        else:
            app.dependency_overrides[db.yield_session] = previous
        await engine.dispose()


@pytest.mark.asyncio
async def test_worker_send_notification_decrypts_tokens(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Worker notification engine decrypts Pushover and ntfy tokens before delivery."""
    from camply.worker.engine.notifications import send_notification

    monkeypatch.setattr(encryption_config, "encryption_key", generate_encryption_key())
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(
        engine, class_=AsyncSession, expire_on_commit=False
    )
    payload = {
        "title": "Camply Alert",
        "message": "Site available!",
        "booking_url": "https://example.test",
        "park_name": "Test Park",
        "campsite_name": "Site 1",
        "start_date": "2027-07-01",
        "end_date": "2027-07-03",
        "metadata": {},
    }

    try:
        async with session_factory() as session:
            user = User(
                email="worker-enc@example.test",
                pushover_token=encrypt_notification_token("worker-po-secret"),
                pushover_app_token_source="personal",
                pushover_app_token=encrypt_notification_token("worker-po-app"),
                ntfy_access_token=encrypt_notification_token("worker-ntfy-secret"),
                notification_providers=["ntfy", "pushover"],
            )
            session.add(user)
            await session.commit()
            user_id = str(user.id)

        mock_po = MagicMock()
        mock_po.send_alert = AsyncMock()
        result_po = await send_notification(
            user_id,
            payload,
            sessions=session_factory,
            channel="pushover",
            provider_factory=lambda: mock_po,
        )
        assert result_po["status"] == "success"
        mock_po.send_alert.assert_awaited_once()
        assert mock_po.send_alert.call_args.kwargs["user_config"] == {
            "user_key": "worker-po-secret",
            "app_token": "worker-po-app",
        }

        with patch(
            "camply.worker.engine.notifications.NtfyProvider.send_alert",
            new_callable=AsyncMock,
        ) as mock_ntfy_send:
            result_ntfy = await send_notification(
                user_id,
                payload,
                sessions=session_factory,
                channel="ntfy",
            )
        assert result_ntfy["status"] == "success"
        mock_ntfy_send.assert_awaited_once()
        assert (
            mock_ntfy_send.call_args.kwargs["user_config"]["access_token"]
            == "worker-ntfy-secret"
        )
    finally:
        await engine.dispose()
