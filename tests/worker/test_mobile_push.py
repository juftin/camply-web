"""Verify APNs HTTP/2, FCM HTTP v1, worker delivery, and standalone outbox for mobile push."""

from __future__ import annotations

import datetime as dt
import json
import uuid
from unittest.mock import AsyncMock, patch

import httpx2
import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from sqlalchemy import select

from camply.db.config import DatabaseConfig
from camply.db.models import (
    MobileDevice,
    NotificationOutbox,
    UniqueTarget,
    User,
    UserScan,
)
from camply.db.notification_config import (
    ApnsConfig,
    FcmConfig,
    GorushConfig,
    MobilePushConfig,
)
from camply.notifications.base import NotificationDTO
from camply.notifications.mobile import (
    ANDROID_ALERT_CHANNEL_ID,
    MobilePushDeliveryResult,
    MobilePushProvider,
    MobilePushTransientError,
    clear_token_caches,
)
from camply.worker.engine.notifications import send_notification
from camply.worker.outbox import deliver_next


@pytest.fixture(autouse=True)
def _reset_caches() -> None:
    """Keep JWT and OAuth2 token caches isolated between tests."""
    clear_token_caches()


def _generate_apns_key_pair() -> tuple[str, ec.EllipticCurvePublicKey]:
    """Generate a synthetic ECDSA P-256 keypair for APNs ES256 signing tests."""
    private = ec.generate_private_key(ec.SECP256R1())
    pem = private.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("utf-8")
    return pem, private.public_key()


def _generate_fcm_service_account() -> tuple[str, rsa.RSAPublicKey]:
    """Generate a synthetic RSA-2048 Google service account JSON for FCM tests."""
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = private.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("utf-8")
    account = {
        "type": "service_account",
        "project_id": "synthetic-camply-project",
        "client_email": "push@synthetic-camply-project.iam.gserviceaccount.com",
        "private_key": pem,
        "token_uri": "https://oauth2.example.test/token",
    }
    return json.dumps(account), private.public_key()


def _sample_dto(scan_id: str | None = None) -> NotificationDTO:
    """Create a synthetic NotificationDTO for mobile push tests."""
    today = dt.date(2027, 7, 1)
    metadata: dict[str, object] = {}
    if scan_id:
        metadata["scan_id"] = scan_id
    return NotificationDTO(
        title="2 new campsites: Upper Pines",
        message="Sites 10 and 11 opened up.",
        booking_url="https://camply.rocks/dashboard/scans/test#results",
        url_title="View campsites",
        park_name="Upper Pines",
        campsite_name="",
        start_date=today,
        end_date=today + dt.timedelta(days=2),
        metadata=metadata,
    )


@pytest.mark.anyio
async def test_apns_delivery_signs_es256_jwt_and_classifies_responses() -> None:
    """APNs sends ES256 JWT + tap metadata, caches token, and reports stale tokens."""
    private_pem, public_key = _generate_apns_key_pair()
    config = MobilePushConfig(
        apns=ApnsConfig(
            key_id="KEY1234567",
            team_id="TEAM123456",
            bundle_id="com.camply.mobile",
            private_key=private_pem,
            api_url="https://apns.example.test",
        ),
        fcm=FcmConfig(),
    )
    requests_seen: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        requests_seen.append(request)
        if request.url.path.endswith("/good-ios-token"):
            return httpx2.Response(200)
        if request.url.path.endswith("/gone-ios-token"):
            return httpx2.Response(410, json={"reason": "Unregistered"})
        if request.url.path.endswith("/bad-ios-token"):
            return httpx2.Response(400, json={"reason": "BadDeviceToken"})
        return httpx2.Response(503, json={"reason": "ServiceUnavailable"})

    scan_id = str(uuid.uuid4())
    async with httpx2.AsyncClient(
        transport=httpx2.MockTransport(handler)
    ) as apns_client:
        provider = MobilePushProvider(config=config, apns_client=apns_client)
        result = await provider.send_to_devices(
            [
                {"platform": "ios", "push_token": "good-ios-token"},
                {"platform": "ios", "push_token": "gone-ios-token"},
                {"platform": "ios", "push_token": "bad-ios-token"},
                {"platform": "ios", "push_token": "retry-ios-token"},
            ],
            _sample_dto(scan_id=scan_id),
        )

    assert result.accepted is True
    assert result.delivered == 1
    assert set(result.invalid_tokens) == {"gone-ios-token", "bad-ios-token"}
    assert result.transient_errors == 1
    assert result.permanent_errors == 0
    assert len(requests_seen) == 4

    first = requests_seen[0]
    assert str(first.url) == "https://apns.example.test/3/device/good-ios-token"
    assert first.headers["apns-topic"] == "com.camply.mobile"
    assert first.headers["apns-push-type"] == "alert"
    assert first.headers["apns-priority"] == "10"
    auth = first.headers["authorization"]
    assert auth.startswith("bearer ")
    token = auth.removeprefix("bearer ")
    decoded = jwt.decode(token, public_key, algorithms=["ES256"])
    assert decoded["iss"] == "TEAM123456"
    header = jwt.get_unverified_header(token)
    assert header["kid"] == "KEY1234567"
    # Subsequent requests reused the cached APNs JWT.
    assert requests_seen[1].headers["authorization"] == auth
    body = json.loads(first.content)
    assert body["aps"]["alert"]["title"] == "2 new campsites: Upper Pines"
    assert body["scan_id"] == scan_id
    assert body["route"] == f"/dashboard/scans/{scan_id}#results"


@pytest.mark.anyio
async def test_fcm_delivery_exchanges_rs256_oauth_and_handles_unregistered() -> None:
    """FCM exchanges RS256 assertion once, sends HTTP v1 payload, and detects UNREGISTERED."""
    sa_json, public_key = _generate_fcm_service_account()
    config = MobilePushConfig(
        apns=ApnsConfig(),
        fcm=FcmConfig(
            service_account_json=sa_json,
            api_url="https://fcm.example.test",
        ),
    )
    token_requests = 0
    push_requests: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        nonlocal token_requests
        if str(request.url) == "https://oauth2.example.test/token":
            token_requests += 1
            form = dict(
                pair.split("=", 1) for pair in request.content.decode().split("&")
            )
            claims = jwt.decode(
                form["assertion"],
                public_key,
                algorithms=["RS256"],
                audience="https://oauth2.example.test/token",
            )
            assert (
                claims["iss"] == "push@synthetic-camply-project.iam.gserviceaccount.com"
            )
            assert (
                claims["scope"] == "https://www.googleapis.com/auth/firebase.messaging"
            )
            return httpx2.Response(
                200, json={"access_token": "synthetic-oauth-access", "expires_in": 3600}
            )
        push_requests.append(request)
        body = json.loads(request.content)
        if body["message"]["token"] == "good-android-token":
            return httpx2.Response(
                200, json={"name": "projects/synthetic-camply-project/messages/123"}
            )
        if body["message"]["token"] == "stale-android-token":
            return httpx2.Response(
                404,
                json={
                    "error": {
                        "code": 404,
                        "status": "NOT_FOUND",
                        "details": [{"errorCode": "UNREGISTERED"}],
                    }
                },
            )
        return httpx2.Response(503, json={"error": {"status": "UNAVAILABLE"}})

    scan_id = str(uuid.uuid4())
    async with httpx2.AsyncClient(
        transport=httpx2.MockTransport(handler)
    ) as fcm_client:
        provider = MobilePushProvider(config=config, fcm_client=fcm_client)
        result = await provider.send_to_devices(
            [
                {"platform": "android", "push_token": "good-android-token"},
                {"platform": "android", "push_token": "stale-android-token"},
                {"platform": "android", "push_token": "retry-android-token"},
            ],
            _sample_dto(scan_id=scan_id),
        )

    assert token_requests == 1
    assert result.accepted is True
    assert result.delivered == 1
    assert result.invalid_tokens == ["stale-android-token"]
    assert result.transient_errors == 1
    assert len(push_requests) == 3

    first = push_requests[0]
    assert (
        str(first.url)
        == "https://fcm.example.test/v1/projects/synthetic-camply-project/messages:send"
    )
    assert first.headers["authorization"] == "Bearer synthetic-oauth-access"
    payload = json.loads(first.content)["message"]
    assert payload["android"]["priority"] == "HIGH"
    assert payload["android"]["notification"]["channel_id"] == ANDROID_ALERT_CHANNEL_ID
    assert payload["data"]["scan_id"] == scan_id
    assert payload["data"]["route"] == f"/dashboard/scans/{scan_id}#results"


@pytest.mark.anyio
async def test_worker_send_notification_mobile_delivers_and_prunes_invalid(
    local_data: tuple[DatabaseConfig, UniqueTarget, UserScan],
) -> None:
    """Worker mobile delivery passes scan_id metadata and deletes invalid device tokens."""
    database, target, scan = local_data
    async with database.get_session() as session:
        user = await session.get(User, scan.user_id)
        assert user is not None
        user.notification_provider = "mobile"
        session.add_all(
            [
                MobileDevice(
                    user_id=user.id,
                    platform="ios",
                    push_token="valid-ios",
                    device_name="iPhone",
                ),
                MobileDevice(
                    user_id=user.id,
                    platform="android",
                    push_token="stale-android",
                    device_name="Old Pixel",
                ),
            ]
        )
        await session.commit()

    today = dt.datetime.now(dt.timezone.utc).date()
    dto = NotificationDTO(
        title="Opening",
        message="Site 1 open",
        booking_url="https://example.test/book",
        park_name="Upper Pines",
        campsite_name="Site 1",
        start_date=today,
        end_date=today + dt.timedelta(days=2),
        metadata={
            "target_id": str(target.id),
            "campsite_id": "1",
            "available_dates": [
                today.isoformat(),
                (today + dt.timedelta(days=1)).isoformat(),
            ],
        },
    )

    with patch.object(
        MobilePushProvider,
        "send_to_devices",
        new_callable=AsyncMock,
        return_value=MobilePushDeliveryResult(
            delivered=1,
            invalid_tokens=["stale-android"],
        ),
    ) as send_mock:
        result = await send_notification(
            str(scan.user_id),
            dto.model_dump(mode="json"),
            str(scan.id),
            sessions=database.get_session,
            channel="mobile",
        )

    assert result["status"] == "success"
    send_mock.assert_awaited_once()
    sent_payload = send_mock.call_args.args[1]
    assert sent_payload.metadata["scan_id"] == str(scan.id)

    async with database.get_session() as session:
        remaining = (
            await session.scalars(
                select(MobileDevice.push_token).where(
                    MobileDevice.user_id == scan.user_id
                )
            )
        ).all()
    assert remaining == ["valid-ios"]


@pytest.mark.anyio
async def test_worker_send_notification_mobile_skips_and_retries(
    local_data: tuple[DatabaseConfig, UniqueTarget, UserScan],
) -> None:
    """Worker skips when no mobile devices exist and raises on transient failures."""
    database, target, scan = local_data
    async with database.get_session() as session:
        user = await session.get(User, scan.user_id)
        assert user is not None
        user.notification_provider = "mobile"
        await session.commit()

    dto = _sample_dto(scan_id=str(scan.id)).model_dump(mode="json")
    skipped = await send_notification(
        str(scan.user_id),
        dto,
        sessions=database.get_session,
        channel="mobile",
    )
    assert skipped == {"status": "skipped", "reason": "no_mobile_devices"}

    async with database.get_session() as session:
        session.add(
            MobileDevice(
                user_id=scan.user_id,
                platform="ios",
                push_token="transient-ios",
            )
        )
        await session.commit()

    with (
        patch.object(
            MobilePushProvider,
            "send_to_devices",
            new_callable=AsyncMock,
            return_value=MobilePushDeliveryResult(transient_errors=1),
        ),
        pytest.raises(MobilePushTransientError),
    ):
        await send_notification(
            str(scan.user_id),
            dto,
            sessions=database.get_session,
            channel="mobile",
        )


@pytest.mark.anyio
async def test_standalone_outbox_delivers_mobile_and_prunes_stale_tokens(
    local_data: tuple[DatabaseConfig, UniqueTarget, UserScan],
) -> None:
    """Standalone outbox delivers mobile rows, prunes stale tokens, and retries transient errors."""
    database, target, scan = local_data
    now = dt.datetime.now(dt.timezone.utc)
    async with database.get_session() as session:
        user = await session.get(User, scan.user_id)
        assert user is not None
        user.notification_provider = "mobile"
        session.add_all(
            [
                MobileDevice(
                    user_id=user.id,
                    platform="ios",
                    push_token="outbox-good-ios",
                ),
                MobileDevice(
                    user_id=user.id,
                    platform="android",
                    push_token="outbox-stale-android",
                ),
            ]
        )
        today = now.date()
        outbox_row = NotificationOutbox(
            detection_id=uuid.uuid4(),
            user_id=user.id,
            scan_id=scan.id,
            target_id=target.id,
            delivery_key="site-1",
            channel="mobile",
            payload=NotificationDTO(
                title="Opening",
                message="Site 1 open",
                booking_url="https://example.test/book",
                park_name="Upper Pines",
                campsite_name="Site 1",
                start_date=today,
                end_date=today + dt.timedelta(days=2),
                metadata={
                    "target_id": str(target.id),
                    "campsite_id": "site-1",
                    "available_dates": [
                        today.isoformat(),
                        (today + dt.timedelta(days=1)).isoformat(),
                    ],
                },
            ).model_dump(mode="json"),
            created_at=now,
            next_attempt_at=now - dt.timedelta(seconds=5),
        )
        session.add(outbox_row)
        await session.commit()
        row_id = outbox_row.id

    with patch.object(
        MobilePushProvider,
        "send_to_devices",
        new_callable=AsyncMock,
        return_value=MobilePushDeliveryResult(
            delivered=1,
            invalid_tokens=["outbox-stale-android"],
        ),
    ):
        outcome = await deliver_next(database)

    assert outcome is not None
    assert outcome["outcome"] == "success"
    async with database.get_session() as session:
        stored = await session.get(NotificationOutbox, row_id)
        assert stored is not None
        assert stored.status == "sent"
        remaining = (
            await session.scalars(
                select(MobileDevice.push_token).where(
                    MobileDevice.user_id == scan.user_id
                )
            )
        ).all()
    assert remaining == ["outbox-good-ios"]


@pytest.mark.anyio
async def test_gorush_delivery_batches_platforms_and_classifies_sync_logs() -> None:
    """Gorush routes iOS/Android in one POST /api/push and classifies failed-push logs."""
    config = MobilePushConfig(
        apns=ApnsConfig(),
        fcm=FcmConfig(),
        gorush=GorushConfig(
            url="https://push.camply.rocks",
            api_key="synthetic-gorush-key",
            platforms=["android", "ios"],
            ios_topic="com.camply.mobile",
        ),
    )
    requests_seen: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        requests_seen.append(request)
        return httpx2.Response(
            200,
            json={
                "counts": 4,
                "success": "ok",
                "logs": [
                    {
                        "type": "failed-push",
                        "platform": "ios",
                        "token": "stale-ios-token",
                        "error": "BadDeviceToken",
                    },
                    {
                        "type": "failed-push",
                        "platform": "android",
                        "token": "stale-android-token",
                        "error": "NotRegistered",
                    },
                    {
                        "type": "failed-push",
                        "platform": "android",
                        "token": "retry-android-token",
                        "error": "503 Service Unavailable",
                    },
                ],
            },
        )

    scan_id = str(uuid.uuid4())
    async with httpx2.AsyncClient(
        transport=httpx2.MockTransport(handler)
    ) as gorush_client:
        provider = MobilePushProvider(config=config, gorush_client=gorush_client)
        result = await provider.send_to_devices(
            [
                {"platform": "ios", "push_token": "good-ios-token"},
                {"platform": "ios", "push_token": "stale-ios-token"},
                {"platform": "android", "push_token": "stale-android-token"},
                {"platform": "android", "push_token": "retry-android-token"},
            ],
            _sample_dto(scan_id=scan_id),
        )

    assert len(requests_seen) == 1
    req = requests_seen[0]
    assert str(req.url) == "https://push.camply.rocks/api/push"
    assert req.headers["authorization"] == "Bearer synthetic-gorush-key"
    body = json.loads(req.content)
    assert len(body["notifications"]) == 2
    ios_entry = next(n for n in body["notifications"] if n["platform"] == 1)
    android_entry = next(n for n in body["notifications"] if n["platform"] == 2)
    assert ios_entry["topic"] == "com.camply.mobile"
    assert ios_entry["data"]["scan_id"] == scan_id
    assert ios_entry["data"]["route"] == f"/dashboard/scans/{scan_id}#results"
    assert (
        android_entry["notification"]["android_channel_id"] == ANDROID_ALERT_CHANNEL_ID
    )
    assert android_entry["data"]["scan_id"] == scan_id

    assert result.accepted is True
    assert result.delivered == 1
    assert set(result.invalid_tokens) == {"stale-ios-token", "stale-android-token"}
    assert result.transient_errors == 1
    assert result.permanent_errors == 0


@pytest.mark.anyio
async def test_gorush_http_503_triggers_transient_retry() -> None:
    """Gorush 503 responses are classified as transient errors for retry."""
    config = MobilePushConfig(
        apns=ApnsConfig(),
        fcm=FcmConfig(),
        gorush=GorushConfig(url="https://push.camply.rocks"),
    )

    def handler(_request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(503, text="upstream unavailable")

    async with httpx2.AsyncClient(
        transport=httpx2.MockTransport(handler)
    ) as gorush_client:
        provider = MobilePushProvider(config=config, gorush_client=gorush_client)
        with pytest.raises(MobilePushTransientError):
            await provider.send_accepted(
                {"devices": [{"platform": "ios", "push_token": "ios-token-1"}]},
                _sample_dto(),
            )
