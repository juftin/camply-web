"""RFC 8291/8292 Web Push crypto, VAPID management, outbox, and Celery delivery tests."""

from __future__ import annotations

import asyncio
import datetime as dt
import hashlib
import hmac
import json
import os
import struct
import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import httpx2
import pytest
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from camply.db.config import DatabaseConfig
from camply.db.models import (
    NotificationOutbox,
    UniqueTarget,
    User,
    UserScan,
    WebPushSubscription,
    WebPushVapidKey,
)
from camply.db.notification_config import WebPushConfig, web_push_config
from camply.notifications.base import NotificationDTO
from camply.notifications.web_push import (
    WebPushDestinationError,
    WebPushProvider,
    WebPushTarget,
    WebPushTransientError,
    b64url_decode,
    b64url_encode,
    build_vapid_headers,
    build_web_push_payload,
    encrypt_web_push_payload,
    generate_vapid_keypair,
    get_or_create_vapid_keys,
    resolve_env_vapid_keys,
    resolve_notification_route,
    resolve_web_push_addresses,
)
from camply.worker.engine.notifications import send_notification
from camply.worker.engine.scanner import check_target
from camply.worker.outbox import deliver_next, prune_finished
from camply.worker.tasks import notifications as notification_tasks

from .test_outbox import fake_provider


def _make_client_subscription_keys() -> tuple[ec.EllipticCurvePrivateKey, str, str]:
    """Generate synthetic browser P-256 ECDH keypair and 16-byte auth secret."""
    private_key = ec.generate_private_key(ec.SECP256R1())
    public_bytes = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.X962,
        format=serialization.PublicFormat.UncompressedPoint,
    )
    auth_bytes = os.urandom(16)
    return private_key, b64url_encode(public_bytes), b64url_encode(auth_bytes)


def _decrypt_aes128gcm(
    body: bytes,
    *,
    ua_private_key: ec.EllipticCurvePrivateKey,
    auth_secret: bytes,
) -> bytes:
    """Reference RFC 8291 (aes128gcm) decryptor verifying real wire interoperability."""
    salt = body[:16]
    record_size = struct.unpack("!I", body[16:20])[0]
    assert record_size == 4096
    key_id_len = body[20]
    assert key_id_len == 65
    as_public_bytes = body[21 : 21 + key_id_len]
    ciphertext = body[21 + key_id_len :]

    ua_public_bytes = ua_private_key.public_key().public_bytes(
        encoding=serialization.Encoding.X962,
        format=serialization.PublicFormat.UncompressedPoint,
    )
    as_public_key = ec.EllipticCurvePublicKey.from_encoded_point(
        ec.SECP256R1(), as_public_bytes
    )
    ecdh_secret = ua_private_key.exchange(ec.ECDH(), as_public_key)

    prk_key = hmac.new(auth_secret, ecdh_secret, hashlib.sha256).digest()
    key_info = b"WebPush: info\x00" + ua_public_bytes + as_public_bytes
    ikm = hmac.new(prk_key, key_info + b"\x01", hashlib.sha256).digest()[:32]

    prk = hmac.new(salt, ikm, hashlib.sha256).digest()
    cek = hmac.new(
        prk, b"Content-Encoding: aes128gcm\x00\x01", hashlib.sha256
    ).digest()[:16]
    nonce = hmac.new(prk, b"Content-Encoding: nonce\x00\x01", hashlib.sha256).digest()[
        :12
    ]

    padded = AESGCM(cek).decrypt(nonce, ciphertext, associated_data=None)
    # Strip trailing 0x00 padding then 0x02 final-record delimiter (RFC 8188).
    stripped = padded.rstrip(b"\x00")
    assert stripped.endswith(b"\x02")
    return stripped[:-1]


def test_rfc8291_appendix_a_test_vector() -> None:
    """Check the independent decryptor against RFC 8291 Appendix A."""
    receiver = ec.derive_private_key(
        int.from_bytes(
            b64url_decode("q1dXpw3UpT5VOmu_cf_v6ih07Aems3njxI-JWgLcM94"), "big"
        ),
        ec.SECP256R1(),
    )
    expected = b64url_decode(
        "DGv6ra1nlYgDCS1FRnbzlwAAEABBBP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vCYLocInmYWAmS6TlzAC8wEqKK6PBru3jl7A_yl95bQpu6cVPTpK4Mqgkf1CXztLVBSt2Ks3oZwbuwXPXLWyouBWLVWGNWQexSgSxsj_Qulcy4a-fN"
    )
    assert (
        _decrypt_aes128gcm(
            expected,
            ua_private_key=receiver,
            auth_secret=b64url_decode("BTBZMqHH6r4Tts7J_aSIgg"),
        )
        == b"When I grow up, I want to be a watermelon"
    )


def test_encrypt_decrypt_round_trip_and_vapid_jwt_signature() -> None:
    """Encrypt a Camply notification, decrypt it as a browser, and verify ES256 VAPID."""
    ua_private, p256dh, auth_b64 = _make_client_subscription_keys()
    vapid = generate_vapid_keypair(subject="mailto:alerts@example.test")

    dto = NotificationDTO(
        title="2 new campsites: Upper Pines",
        message="Sites 101 and 102 opened up!",
        booking_url="https://camply.rocks/dashboard/scans/scan-123#results",
        park_name="Upper Pines",
        campsite_name="",
        start_date=dt.date(2027, 7, 1),
        end_date=dt.date(2027, 7, 3),
        metadata={"scan_id": "scan-123"},
    )
    raw_payload = build_web_push_payload(dto)
    encrypted = encrypt_web_push_payload(
        raw_payload, endpoint="https://example.test/push", p256dh=p256dh, auth=auth_b64
    )
    decrypted = _decrypt_aes128gcm(
        encrypted,
        ua_private_key=ua_private,
        auth_secret=b64url_decode(auth_b64),
    )
    parsed = json.loads(decrypted.decode("utf-8"))
    assert parsed["title"] == "2 new campsites: Upper Pines"
    assert parsed["body"] == "Sites 101 and 102 opened up!"
    assert parsed["icon"] == "/icons/notification-icon-192.png"
    assert parsed["badge"] == "/icons/badge-96.png"
    assert parsed["tag"] == "camply-scan-scan-123"
    assert parsed["renotify"] is True
    assert parsed["data"]["url"] == "/dashboard/scans/scan-123#results"
    assert parsed["data"]["scan_id"] == "scan-123"
    assert "subscription_id" not in parsed

    large = dto.model_copy(update={"message": "\x00" * 1200, "park_name": "🏕" * 1500})
    subscription_id = uuid.uuid4()
    registration_id = "a" * 32
    compact = build_web_push_payload(
        large, subscription_id=subscription_id, registration_id=registration_id
    )
    record = encrypt_web_push_payload(
        compact, endpoint="https://example.test/push", p256dh=p256dh, auth=auth_b64
    )
    assert len(record) <= 2900
    assert json.loads(compact)["url"] == parsed["data"]["url"]
    assert json.loads(compact)["tag"] == parsed["tag"]
    assert json.loads(compact)["subscription_id"] == str(subscription_id)
    assert json.loads(compact)["registration_id"] == registration_id
    mutated_record = record[:-1] + bytes([record[-1] ^ 1])
    with pytest.raises(InvalidTag):
        _decrypt_aes128gcm(
            mutated_record,
            ua_private_key=ua_private,
            auth_secret=b64url_decode(auth_b64),
        )

    # Verify RFC 8292 VAPID ES256 JWT header, claims, and ECDSA signature.
    headers = build_vapid_headers(
        "https://fcm.googleapis.com/fcm/send/synthetic-token",
        vapid,
        expiration=1900000000,
    )
    auth_header = headers["Authorization"]
    assert auth_header.startswith("vapid t=")
    token_part, key_part = auth_header.removeprefix("vapid ").split(", ")
    jwt_token = token_part.removeprefix("t=")
    public_key_b64 = key_part.removeprefix("k=")
    assert public_key_b64 == vapid.public_key

    header_b64, claims_b64, sig_b64 = jwt_token.split(".")
    assert json.loads(b64url_decode(header_b64)) == {"typ": "JWT", "alg": "ES256"}
    assert json.loads(b64url_decode(claims_b64)) == {
        "aud": "https://fcm.googleapis.com",
        "exp": 1900000000,
        "sub": "mailto:alerts@example.test",
    }

    raw_sig = b64url_decode(sig_b64)
    assert len(raw_sig) == 64
    der_sig = encode_dss_signature(
        int.from_bytes(raw_sig[:32], "big"),
        int.from_bytes(raw_sig[32:], "big"),
    )
    vapid_pub = ec.EllipticCurvePublicKey.from_encoded_point(
        ec.SECP256R1(), b64url_decode(vapid.public_key)
    )
    vapid_pub.verify(
        der_sig,
        f"{header_b64}.{claims_b64}".encode("ascii"),
        ec.ECDSA(hashes.SHA256()),
    )


def test_env_vapid_pem_and_validation() -> None:
    """Accept PEM private keys and reject mismatched or partial env configuration."""
    generated = generate_vapid_keypair(subject="https://camply.example.test")
    raw_scalar = int.from_bytes(b64url_decode(generated.private_key), "big")
    pem = (
        ec.derive_private_key(raw_scalar, ec.SECP256R1())
        .private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        )
        .decode("utf-8")
    )
    resolved = resolve_env_vapid_keys(
        WebPushConfig(
            public_key=generated.public_key,
            private_key=pem,
            subject="https://camply.example.test",
        )
    )
    assert resolved is not None
    assert resolved.public_key == generated.public_key
    assert resolved.subject == "https://camply.example.test"

    other = generate_vapid_keypair()
    with pytest.raises(ValueError, match="does not match"):
        resolve_env_vapid_keys(
            WebPushConfig(
                public_key=other.public_key,
                private_key=generated.private_key,
            )
        )

    with pytest.raises(ValueError, match="Set both"):
        WebPushConfig(public_key=generated.public_key, private_key=None)


def test_resolve_notification_route_rejects_unsafe_urls() -> None:
    """Only allow safe root-relative paths for service worker navigation."""
    base = NotificationDTO(
        title="Alert",
        message="Body",
        booking_url="https://evil.example.test/phish",
        park_name="Park",
        campsite_name="Site",
        start_date=dt.date(2027, 7, 1),
        end_date=dt.date(2027, 7, 2),
    )
    assert resolve_notification_route(base) == "/"
    assert (
        resolve_notification_route(
            base.model_copy(update={"metadata": {"route": "//evil.test/x"}})
        )
        == "/"
    )
    assert (
        resolve_notification_route(
            base.model_copy(update={"metadata": {"route": "/admin/invitations"}})
        )
        == "/admin/invitations"
    )
    assert (
        resolve_notification_route(base, scan_id="abc-123")
        == "/dashboard/scans/abc-123#results"
    )
    assert (
        resolve_notification_route(
            base.model_copy(update={"metadata": {"campsite_id": "site 42"}}),
            scan_id="abc-123",
        )
        == "/dashboard/scans/abc-123?campsite_id=site%2042#results"
    )
    assert (
        resolve_notification_route(
            base.model_copy(
                update={
                    "metadata": {
                        "campground_id": "cg 7",
                        "campsite_id": "site 42",
                    }
                }
            ),
            scan_id="abc-123",
        )
        == "/dashboard/scans/abc-123?campground_id=cg%207&campsite_id=site%2042#results"
    )


@pytest.mark.anyio
async def test_vapid_auto_generation_persistence_and_race_recovery(
    local_data: tuple[DatabaseConfig, UniqueTarget, UserScan],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Auto-generate once, persist across sessions, and recover from insert races."""
    database, _, _ = local_data
    monkeypatch.setattr(web_push_config, "public_key", None)
    monkeypatch.setattr(web_push_config, "private_key", None)
    monkeypatch.setattr(web_push_config, "subject", None)

    async with database.get_session() as session:
        first = await get_or_create_vapid_keys(session)
    async with database.get_session() as session:
        second = await get_or_create_vapid_keys(session)
        rows = (await session.scalars(select(WebPushVapidKey))).all()
    assert len(rows) == 1
    assert first.public_key == second.public_key
    assert first.private_key == second.private_key

    # Verify concurrent race fallback when flush raises IntegrityError.
    async with database.get_session() as session:
        original_scalar = session.scalar
        calls = 0

        async def racing_scalar(stmt: object) -> object:
            nonlocal calls
            calls += 1
            if calls == 1:
                return None
            return await original_scalar(stmt)  # type: ignore[arg-type]

        monkeypatch.setattr(session, "scalar", racing_scalar)
        monkeypatch.setattr(
            session,
            "flush",
            AsyncMock(side_effect=IntegrityError("insert", {}, Exception("unique"))),
        )
        recovered = await get_or_create_vapid_keys(session)
    assert recovered.public_key == first.public_key


@pytest.mark.anyio
async def test_fanout_classification_and_expired_pruning() -> None:
    """Classify 2xx, 404/410, 429/5xx, transport, and permanent 4xx accurately."""
    ua_private, p256dh, auth = _make_client_subscription_keys()
    vapid = generate_vapid_keypair()
    payload = NotificationDTO(
        title="Alert",
        message="Opening",
        booking_url="https://camply.rocks/dashboard/scans/s1#results",
        park_name="Park",
        campsite_name="Site",
        start_date=dt.date(2027, 7, 1),
        end_date=dt.date(2027, 7, 2),
        metadata={"scan_id": "s1"},
    )
    sub_ok = WebPushTarget(
        id=uuid.uuid4(),
        endpoint=f"https://push.example.test/api/push/v1/push/{'a' * 32}",
        p256dh=p256dh,
        auth=auth,
    )
    sub_gone = WebPushTarget(
        id=uuid.uuid4(),
        endpoint="https://push.example.test/gone",
        p256dh=p256dh,
        auth=auth,
    )
    sub_retry = WebPushTarget(
        id=uuid.uuid4(),
        endpoint="https://push.example.test/retry",
        p256dh=p256dh,
        auth=auth,
    )

    transport = AsyncMock()
    transport.handle_async_request.side_effect = [
        httpx2.Response(
            201, request=httpx2.Request("POST", "https://push.example.test/ok")
        ),
        httpx2.Response(
            410, request=httpx2.Request("POST", "https://push.example.test/gone")
        ),
        httpx2.Response(
            503, request=httpx2.Request("POST", "https://push.example.test/retry")
        ),
    ]
    result = await WebPushProvider(transport).send_to_subscriptions(
        [sub_ok, sub_gone, sub_retry], vapid, payload
    )
    assert result.accepted is True
    assert result.should_retry is False
    assert result.sent_ids == [sub_ok.id]
    assert result.expired_ids == [sub_gone.id]
    assert result.transient_failures == 1

    # Verify required headers on the request passed directly to the transport.
    request = transport.handle_async_request.call_args_list[0].args[0]
    assert request.headers["Content-Encoding"] == "aes128gcm"
    assert request.headers["TTL"] == "86400"
    assert request.headers["Urgency"] == "high"
    assert request.headers["Authorization"].startswith("vapid t=")
    delivered = json.loads(
        _decrypt_aes128gcm(
            request.content, ua_private_key=ua_private, auth_secret=b64url_decode(auth)
        )
    )
    assert delivered["subscription_id"] == str(sub_ok.id)
    assert delivered["registration_id"] == "a" * 32
    browser = transport.handle_async_request.call_args_list[1].args[0]
    delivered = json.loads(
        _decrypt_aes128gcm(
            browser.content, ua_private_key=ua_private, auth_secret=b64url_decode(auth)
        )
    )
    assert "subscription_id" not in delivered

    # When only 404 + transport error occur, retry is signaled and 404 is marked expired.
    transport.handle_async_request.reset_mock()
    transport.handle_async_request.side_effect = [
        httpx2.Response(
            404, request=httpx2.Request("POST", "https://push.example.test/gone")
        ),
        httpx2.ConnectError("network down"),
    ]
    retry_result = await WebPushProvider(transport).send_to_subscriptions(
        [sub_gone, sub_retry], vapid, payload
    )
    assert retry_result.accepted is False
    assert retry_result.should_retry is True
    assert retry_result.expired_ids == [sub_gone.id]
    assert retry_result.transient_failures == 1


@pytest.mark.anyio
@pytest.mark.parametrize("distributed", [False, True])
async def test_native_retention_preserves_recent_enrollments_and_browsers(
    local_data: tuple[DatabaseConfig, UniqueTarget, UserScan],
    monkeypatch: pytest.MonkeyPatch,
    distributed: bool,
) -> None:
    """Prune known expiry and aged registrations while preserving the renewal window."""
    database, _, scan = local_data
    now = dt.datetime.now(dt.timezone.utc)
    _, p256dh, auth = _make_client_subscription_keys()
    native = "https://relay.example.test/api/push/v1/push/"
    async with database.get_session() as session:
        for label, endpoint, age, expiry_age in (
            ("expired", native + "a" * 32, 60, 31),
            ("abandoned", native + "b" * 32, 211, None),
            ("grace", native + "c" * 32, 220, 29),
            ("active", native + "d" * 32, 209, None),
            ("browser", "https://push.example.test/subscription", 365, None),
        ):
            session.add(
                WebPushSubscription(
                    user_id=scan.user_id,
                    endpoint=endpoint,
                    p256dh=p256dh,
                    auth=auth,
                    device_label=label,
                    created_at=now - dt.timedelta(days=age),
                    expired_at=(
                        now - dt.timedelta(days=expiry_age)
                        if expiry_age is not None
                        else None
                    ),
                )
            )
        await session.commit()

    if distributed:
        monkeypatch.setattr(notification_tasks, "db", database)
        await asyncio.to_thread(notification_tasks.prune_native_push.run)
    else:
        await prune_finished(database)

    async with database.get_session() as session:
        labels = await session.scalars(select(WebPushSubscription.device_label))
        assert set(labels) == {"grace", "active", "browser"}


@pytest.mark.anyio
async def test_standalone_outbox_web_push_delivery_and_pruning(
    monkeypatch: pytest.MonkeyPatch,
    local_data: tuple[DatabaseConfig, UniqueTarget, UserScan],
) -> None:
    """Standalone outbox delivers Web Push, touches last_used_at, and prunes 410s."""
    monkeypatch.setattr(
        "camply.notifications.web_push.resolve_web_push_addresses",
        AsyncMock(return_value=("1.1.1.1", "8.8.8.8")),
    )
    database, target, scan = local_data
    _, p256dh, auth = _make_client_subscription_keys()

    async with database.get_session() as session:
        user = await session.get(User, scan.user_id)
        assert user is not None
        user.notification_provider = "web_push"
        good_sub = WebPushSubscription(
            user_id=user.id,
            endpoint="https://push.example.test/good",
            p256dh=p256dh,
            auth=auth,
            device_label="Chrome on macOS",
        )
        gone_sub = WebPushSubscription(
            user_id=user.id,
            endpoint="https://push.example.test/expired",
            p256dh=p256dh,
            auth=auth,
            device_label="Old Safari",
        )
        session.add_all([good_sub, gone_sub])
        await session.commit()
        good_id, gone_id = good_sub.id, gone_sub.id

    await check_target(
        str(target.id),
        sessions=database.get_session,
        registry={1: fake_provider(target)},
        persistent=True,
    )
    async with database.get_session() as session:
        rows = (await session.scalars(select(NotificationOutbox))).all()
        assert len(rows) == 1
        assert rows[0].channel == "web_push"
        assert p256dh not in str(rows[0].payload)
        assert auth not in str(rows[0].payload)

    async def fake_post(request: httpx2.Request) -> httpx2.Response:
        assert request.headers["Host"] == "push.example.test"
        assert request.extensions["sni_hostname"] == "push.example.test"
        if request.url.host == "1.1.1.1":
            raise httpx2.ConnectError("First address is unreachable")
        assert request.url.host == "8.8.8.8"
        status = 201 if request.url.path.endswith("/good") else 410
        return httpx2.Response(status, request=request)

    with (
        patch("httpx2.AsyncHTTPTransport.handle_async_request", side_effect=fake_post),
        patch(
            "httpx2.AsyncClient.send",
            side_effect=AssertionError(
                "Web Push URLs must bypass client instrumentation"
            ),
        ),
    ):
        outcome = await deliver_next(database)

    assert outcome is not None
    assert outcome["outcome"] == "success"
    async with database.get_session() as session:
        remaining = (await session.scalars(select(WebPushSubscription))).all()
        assert [row.id for row in remaining] == [good_id]
        assert remaining[0].last_used_at is not None
        assert await session.get(WebPushSubscription, gone_id) is None


@pytest.mark.anyio
async def test_distributed_web_push_delivery_skip_and_retry(
    monkeypatch: pytest.MonkeyPatch,
    local_data: tuple[DatabaseConfig, UniqueTarget, UserScan],
) -> None:
    """Worker engine skips empty subscriptions, prunes 410s, and retries transients."""
    monkeypatch.setattr(
        "camply.notifications.web_push.resolve_web_push_addresses",
        AsyncMock(return_value=("8.8.8.8",)),
    )
    database, _, scan = local_data
    _, p256dh, auth = _make_client_subscription_keys()
    today = dt.datetime.now(dt.timezone.utc).date()

    async with database.get_session() as session:
        user = await session.get(User, scan.user_id)
        assert user is not None
        user.notification_provider = "web_push"
        await session.commit()

    payload = NotificationDTO(
        park_name="Park",
        campsite_name="Site",
        start_date=today,
        end_date=today + dt.timedelta(days=2),
        title="Alert",
        message="Opening",
        booking_url="https://example.test",
        metadata={
            "campsite_id": "synthetic-site",
            "campsite_type": "TENT",
            "is_electric": False,
            "available_dates": [
                today.isoformat(),
                (today + dt.timedelta(days=1)).isoformat(),
            ],
        },
    ).model_dump(mode="json")

    skipped = await send_notification(
        str(scan.user_id),
        payload,
        str(scan.id),
        sessions=database.get_session,
        channel="web_push",
    )
    assert skipped == {"status": "skipped", "reason": "no_web_push_subscriptions"}

    async with database.get_session() as session:
        session.add(
            WebPushSubscription(
                user_id=scan.user_id,
                endpoint="https://push.example.test/device-1",
                p256dh=p256dh,
                auth=auth,
            )
        )
        await session.commit()

    with patch(
        "httpx2.AsyncHTTPTransport.handle_async_request",
        return_value=httpx2.Response(
            503,
            request=httpx2.Request("POST", "https://push.example.test/device-1"),
        ),
    ):
        with pytest.raises(WebPushTransientError):
            await send_notification(
                str(scan.user_id),
                payload,
                str(scan.id),
                sessions=database.get_session,
                channel="web_push",
            )

    with patch(
        "httpx2.AsyncHTTPTransport.handle_async_request",
        return_value=httpx2.Response(
            410,
            request=httpx2.Request("POST", "https://push.example.test/device-1"),
        ),
    ):
        permanent = await send_notification(
            str(scan.user_id),
            payload,
            str(scan.id),
            sessions=database.get_session,
            channel="web_push",
        )
    assert permanent == {"status": "error", "reason": "web_push_rejected"}
    async with database.get_session() as session:
        assert (await session.scalars(select(WebPushSubscription))).all() == []


def test_celery_web_push_task_retries_transient_only(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Celery task retries transient errors and returns permanent errors directly."""
    mock_self = MagicMock()
    mock_self.retry.side_effect = RuntimeError("retried")

    with (
        patch.object(
            notification_tasks,
            "send_notification",
            new_callable=AsyncMock,
            side_effect=WebPushTransientError("503"),
        ),
        pytest.raises(RuntimeError, match="retried"),
    ):
        notification_tasks.send_web_push_notification.run.__func__(
            mock_self, "user-1", {}, None
        )
    mock_self.retry.assert_called_once()

    mock_self.retry.reset_mock()
    with patch.object(
        notification_tasks,
        "send_notification",
        new_callable=AsyncMock,
        return_value={"status": "error", "reason": "web_push_rejected"},
    ):
        result = notification_tasks.send_web_push_notification.run.__func__(
            mock_self, "user-1", {}, None
        )
    assert result == {"status": "error", "reason": "web_push_rejected"}
    mock_self.retry.assert_not_called()


@pytest.mark.anyio
async def test_web_push_provider_send_alert_and_empty_subscriptions() -> None:
    """WebPushProvider.send_alert distinguishes accepted, transient, and permanent outcomes."""
    from camply.notifications.web_push import (
        WebPushDeliveryResult,
        WebPushPermanentError,
    )

    provider = WebPushProvider()
    assert provider.provider_id == "web_push"

    vapid = generate_vapid_keypair(subject="mailto:ops@camply.rocks")
    payload = NotificationDTO(
        title="Alert",
        message="Site open",
        booking_url="https://example.test/book",
        park_name="Park",
        campsite_name="Site 1",
        start_date=dt.date(2027, 7, 1),
        end_date=dt.date(2027, 7, 2),
    )

    # Empty subscriptions list returns immediately without HTTP calls
    empty_res = await provider.send_to_subscriptions([], vapid, payload)
    assert not empty_res.accepted
    assert not empty_res.should_retry

    user_cfg = {"subscriptions": [], "vapid_keys": vapid, "scan_id": "scan-1"}
    with patch.object(
        provider,
        "send_to_subscriptions",
        new=AsyncMock(return_value=WebPushDeliveryResult(sent_ids=[uuid.uuid4()])),
    ):
        await provider.send_alert(user_cfg, payload)

    with (
        patch.object(
            provider,
            "send_to_subscriptions",
            new=AsyncMock(return_value=WebPushDeliveryResult(transient_failures=1)),
        ),
        pytest.raises(WebPushTransientError),
    ):
        await provider.send_alert(user_cfg, payload)

    with (
        patch.object(
            provider,
            "send_to_subscriptions",
            new=AsyncMock(return_value=WebPushDeliveryResult(permanent_failures=1)),
        ),
        pytest.raises(WebPushPermanentError),
    ):
        await provider.send_alert(user_cfg, payload)


@pytest.mark.anyio
async def test_web_push_crypto_validation_and_delivery_edge_cases(
    local_data: tuple[DatabaseConfig, UniqueTarget, UserScan],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Cover VAPID/key validation, route normalization, and permanent-failure classification."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    from camply.notifications import web_push as wp

    WebPushConfig = wp.WebPushConfig

    # Missing optional cryptography raises RuntimeError
    monkeypatch.setattr(wp, "_HAS_CRYPTOGRAPHY", False)
    with pytest.raises(RuntimeError, match="camply-web"):
        wp._require_cryptography()
    monkeypatch.setattr(wp, "_HAS_CRYPTOGRAPHY", True)

    # Base64url & key validation errors
    with pytest.raises(ValueError, match="must not be empty"):
        wp.b64url_decode("   ")
    off_curve = wp.b64url_encode(b"\x04" + b"\x00" * 64)
    with pytest.raises(ValueError, match="valid P-256 curve point"):
        wp.validate_p256_public_key(off_curve)
    with pytest.raises(ValueError, match="exactly 16 bytes"):
        wp.validate_auth_secret(wp.b64url_encode(b"short"))

    # Non-P256 PEM, wrong scalar length, and zero scalar are rejected
    p384_pem = (
        ec.generate_private_key(ec.SECP384R1())
        .private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        )
        .decode("utf-8")
    )
    with pytest.raises(ValueError, match="SECP256R1"):
        wp.load_vapid_private_key(p384_pem)
    with pytest.raises(ValueError, match="32-byte"):
        wp.load_vapid_private_key(wp.b64url_encode(b"\x01" * 16))
    with pytest.raises(ValueError, match="Invalid P-256 private scalar"):
        wp.load_vapid_private_key(wp.b64url_encode(b"\x00" * 32))

    # Half-configured env VAPID keys fail; complete env keys bypass DB lookup
    vapid = generate_vapid_keypair(subject="mailto:ops@camply.rocks")
    with pytest.raises(ValueError, match="Set both"):
        wp.resolve_env_vapid_keys(
            WebPushConfig(public_key=vapid.public_key, private_key=None)
        )
    database, _, _ = local_data
    async with database.get_session() as session:
        env_resolved = await get_or_create_vapid_keys(
            session,
            config=WebPushConfig(
                public_key=vapid.public_key,
                private_key=vapid.private_key,
                subject="mailto:ops@camply.rocks",
            ),
        )
    assert env_resolved.public_key == vapid.public_key

    # IPv6/port audience, truncation, and route resolution
    assert wp._vapid_audience("https://[2001:db8::1]:8443/send") == (
        "https://[2001:db8::1]:8443"
    )
    assert wp._truncate("abcdefghij", 6) == "abcde…"

    base = NotificationDTO(
        title="Alert",
        message="Opening",
        booking_url="/dashboard/scans/rel-1",
        park_name="Park",
        campsite_name="Site",
        start_date=dt.date(2027, 7, 1),
        end_date=dt.date(2027, 7, 2),
    )
    assert resolve_notification_route(base) == "/dashboard/scans/rel-1"
    abs_dash = base.model_copy(
        update={
            "booking_url": "https://camply.rocks/dashboard/scans/abs-2?tab=grid#results"
        }
    )
    assert (
        resolve_notification_route(abs_dash)
        == "/dashboard/scans/abs-2?tab=grid#results"
    )

    # Invalid subscription key material and 400 upstream rejection count as permanent failures
    _, p256dh, auth = _make_client_subscription_keys()
    bad_sub = WebPushTarget(
        id=uuid.uuid4(),
        endpoint="https://push.example.test/bad-key",
        p256dh="not-valid-key",
        auth=auth,
    )
    rejected_sub = WebPushTarget(
        id=uuid.uuid4(),
        endpoint="https://push.example.test/bad-req",
        p256dh=p256dh,
        auth=auth,
    )
    transport = AsyncMock()
    transport.handle_async_request.return_value = httpx2.Response(
        400, request=httpx2.Request("POST", "https://push.example.test/bad-req")
    )
    delivery = await WebPushProvider(transport).send_to_subscriptions(
        [bad_sub, rejected_sub], vapid, base
    )
    assert delivery.permanent_failures == 2
    assert not delivery.accepted
    assert not delivery.should_retry


@pytest.mark.anyio
async def test_web_push_destination_policy(monkeypatch: pytest.MonkeyPatch) -> None:
    """Block non-public DNS results unless the operator approved the network."""
    import socket
    from ipaddress import ip_network

    loop = asyncio.get_running_loop()
    lookup = AsyncMock(
        return_value=[
            (
                socket.AF_INET,
                socket.SOCK_STREAM,
                socket.IPPROTO_TCP,
                "",
                ("127.0.0.1", 443),
            ),
            (
                socket.AF_INET6,
                socket.SOCK_STREAM,
                socket.IPPROTO_TCP,
                "",
                ("::ffff:10.0.0.1", 443, 0, 0),
            ),
            (
                socket.AF_INET6,
                socket.SOCK_STREAM,
                socket.IPPROTO_TCP,
                "",
                ("fec0::1", 443, 0, 0),
            ),
        ]
    )
    monkeypatch.setattr(loop, "getaddrinfo", lookup)
    url = httpx2.URL("https://push.example.test/secret")
    with pytest.raises(WebPushDestinationError):
        await resolve_web_push_addresses(url)
    monkeypatch.setattr(
        web_push_config, "allowed_private_networks", [ip_network("10.0.0.0/24")]
    )
    assert await resolve_web_push_addresses(url) == ("10.0.0.1",)
