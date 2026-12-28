"""Hosted opaque Web Push relay contract with synthetic provider credentials."""

import base64
import time
from unittest.mock import AsyncMock, MagicMock, Mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from camply.notifications.web_push import (
    VapidKeyPair,
    build_vapid_headers,
    generate_vapid_keypair,
)
from camply.server.config import BackendConfig
from camply.server.routers import push_bridge as relay

ORIGIN = "https://push.example.test"
TOKEN = "synthetic:fcm-token"
CIPHERTEXT = bytes(range(120))
HEADERS = {"Content-Encoding": "aes128gcm", "TTL": "120"}


@pytest.fixture
def relay_app(
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[TestClient, FastAPI, Mock, Mock]:
    """Run the optional router against in-memory Valkey and Firebase doubles."""
    app = FastAPI()
    app.include_router(relay.push_bridge_router)
    records: dict[str, str] = {}
    pipe = MagicMock()
    pipe.__aenter__.return_value = pipe
    pipe.incr.return_value = pipe
    pipe.expire.return_value = pipe
    pipe.set.return_value = pipe
    pipe.delete.return_value = pipe
    pipe.execute = AsyncMock(return_value=[1, True])
    cache = Mock(
        pipeline=Mock(return_value=pipe),
        get=AsyncMock(side_effect=records.get),
        set=AsyncMock(
            side_effect=lambda key, value, **_: not records.update({key: value})
        ),
        delete=AsyncMock(side_effect=lambda key: records.pop(key, None)),
        exists=AsyncMock(return_value=0),
        eval=AsyncMock(return_value=0),
    )
    verify = Mock(return_value={"app_id": "test-ios", "already_consumed": False})
    send = Mock()
    monkeypatch.setattr(relay.app_check, "verify_token", verify)
    monkeypatch.setattr(relay.messaging, "send", send)
    app.state.firebase = object()
    app.state.origin = ORIGIN
    app.state.app_ids = {"ios": "test-ios", "android": "test-android"}
    app.state.redis = cache
    return TestClient(app), app, verify, send


def register(
    client: TestClient, vapid: VapidKeyPair, platform: relay.Platform
) -> dict[str, str]:
    """Request an opaque endpoint bound to the test sender."""
    response = client.post(
        "/api/push/v1/register",
        json={
            "fcm_token": TOKEN,
            "attest_token": "synthetic-assertion",
            "platform": platform,
            "vapid_key": vapid.public_key,
        },
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_relay_supports_one_platform() -> None:
    """The relay can start with Android alone but requires at least one app."""
    from pydantic import ValidationError

    config = BackendConfig(
        push_bridge_origin=ORIGIN, push_bridge_android_app_id="test-android"
    )
    assert config.push_bridge_android_app_id == "test-android"
    with pytest.raises(ValidationError):
        BackendConfig(push_bridge_origin=ORIGIN)


def test_disabled_platform_rejects_attestation_without_app_id(
    relay_app: tuple[TestClient, FastAPI, Mock, Mock],
) -> None:
    """An omitted App Check claim cannot authorize an unconfigured platform."""
    client, app, verify, _ = relay_app
    app.state.app_ids["ios"] = None
    verify.return_value = {"already_consumed": False}
    response = client.post(
        "/api/push/v1/register",
        json={
            "fcm_token": TOKEN,
            "attest_token": "synthetic-assertion",
            "platform": "ios",
            "vapid_key": generate_vapid_keypair().public_key,
        },
    )
    assert response.status_code == 403


@pytest.mark.parametrize("platform", ["ios", "android"])
def test_delivery_is_opaque_and_requires_bound_vapid(
    relay_app: tuple[TestClient, FastAPI, Mock, Mock],
    platform: relay.Platform,
) -> None:
    """A valid sender can relay ciphertext while a different sender cannot."""
    client, app, verify, send = relay_app
    verify.return_value["app_id"] = f"test-{platform}"
    vapid = generate_vapid_keypair()
    registered = register(client, vapid, platform)
    endpoint = registered["endpoint"]
    assert TOKEN not in endpoint
    assert registered["revoke_token"] not in endpoint
    verify.assert_called_once_with(
        "synthetic-assertion", app=app.state.firebase, consume=True
    )
    other = generate_vapid_keypair()
    for headers in (
        HEADERS,
        {**HEADERS, **build_vapid_headers(endpoint, other)},
        {**HEADERS, **build_vapid_headers("https://other.example.test/push", vapid)},
        {
            **HEADERS,
            **build_vapid_headers(endpoint, vapid, expiration=int(time.time()) + 90000),
        },
    ):
        assert (
            client.post(endpoint, headers=headers, content=CIPHERTEXT).status_code
            == 403
        )
    send.assert_not_called()

    headers = {**HEADERS, **build_vapid_headers(endpoint, vapid)}
    assert client.post(endpoint, headers=headers, content=CIPHERTEXT).status_code == 201
    message = send.call_args.args[0]
    assert message.token == TOKEN
    if platform == "ios":
        assert message.apns.payload.aps.mutable_content
        encoded = message.apns.payload.custom_data["p"]
    else:
        assert message.android.priority == "high"
        assert message.android.ttl.total_seconds() == 120
        encoded = message.data["p"]
    assert base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4)) == CIPHERTEXT


def test_revoke_affects_only_the_selected_subscription(
    relay_app: tuple[TestClient, FastAPI, Mock, Mock],
) -> None:
    """Only the device's matching revocation credential can remove the endpoint."""
    client, _, _, _ = relay_app
    vapid = generate_vapid_keypair()
    first = register(client, vapid, "ios")
    second = register(client, vapid, "ios")
    assert first["endpoint"] != second["endpoint"]
    endpoint = first["endpoint"]
    assert client.delete(endpoint).status_code == 403
    assert (
        client.delete(
            endpoint, headers={"Authorization": f"Bearer {second['revoke_token']}"}
        ).status_code
        == 403
    )
    headers = {"Authorization": f"Bearer {first['revoke_token']}"}
    assert client.get(endpoint, headers=headers).status_code == 204
    assert client.delete(endpoint, headers=headers).status_code == 204
    assert client.get(endpoint, headers=headers).status_code == 410
    assert client.post(endpoint, headers=HEADERS, content=CIPHERTEXT).status_code == 410
    assert (
        client.post(
            second["endpoint"],
            headers={**HEADERS, **build_vapid_headers(second["endpoint"], vapid)},
            content=CIPHERTEXT,
        ).status_code
        == 201
    )


@pytest.mark.parametrize("platform", ["ios", "android"])
def test_delivery_ttl_is_capped_at_one_day(
    relay_app: tuple[TestClient, FastAPI, Mock, Mock],
    platform: relay.Platform,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Cap provider queue lifetime for both platform envelopes."""
    client, _, verify, send = relay_app
    verify.return_value["app_id"] = f"test-{platform}"
    monkeypatch.setattr(relay.time, "time", lambda: 1_800_000_000)
    vapid = generate_vapid_keypair()
    endpoint = register(client, vapid, platform)["endpoint"]
    headers = {**HEADERS, **build_vapid_headers(endpoint, vapid), "TTL": "2419200"}
    assert client.post(endpoint, headers=headers, content=CIPHERTEXT).status_code == 201
    message = send.call_args.args[0]
    if platform == "ios":
        assert message.apns.headers["apns-expiration"] == "1800086400"
    else:
        assert message.android.ttl.total_seconds() == 86400


def test_rate_limit_and_validation(
    relay_app: tuple[TestClient, FastAPI, Mock, Mock],
) -> None:
    """Reject oversized and throttled sends before they reach Firebase."""
    client, app, verify, send = relay_app
    vapid = generate_vapid_keypair()
    endpoint = register(client, vapid, "ios")["endpoint"]
    headers = {**HEADERS, **build_vapid_headers(endpoint, vapid)}
    assert (
        client.post(
            endpoint, content=CIPHERTEXT, headers=build_vapid_headers(endpoint, vapid)
        ).status_code
        == 415
    )
    assert (
        client.post(
            endpoint, content=b"x" * (relay.MAX_CIPHERTEXT + 1), headers=headers
        ).status_code
        == 413
    )
    app.state.redis.eval.return_value = 12
    throttled = client.post(endpoint, content=CIPHERTEXT, headers=headers)
    assert throttled.status_code == 429
    assert throttled.headers["Retry-After"] == "12"
    send.assert_not_called()

    verify.return_value["already_consumed"] = True
    assert (
        client.post(
            "/api/push/v1/register",
            json={
                "fcm_token": TOKEN,
                "attest_token": "synthetic-assertion",
                "platform": "ios",
                "vapid_key": vapid.public_key,
            },
        ).status_code
        == 403
    )
    app.state.redis.pipeline.return_value.execute.return_value = [
        relay.REGISTER_LIMIT + 1,
        True,
    ]
    assert (
        client.post(
            "/api/push/v1/register",
            json={
                "fcm_token": TOKEN,
                "attest_token": "synthetic-assertion",
                "platform": "ios",
                "vapid_key": vapid.public_key,
            },
        ).status_code
        == 429
    )


def test_register_uses_trusted_client_ip_for_rate_limit_bucket(
    relay_app: tuple[TestClient, FastAPI, Mock, Mock],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Distinct visitors behind a trusted Cloudflare/Envoy proxy get separate buckets."""
    from ipaddress import ip_network

    from camply.server.config import TrustedProxyMode, backend_config

    client, app, _, _ = relay_app
    monkeypatch.setattr(
        backend_config, "trusted_proxy_mode", TrustedProxyMode.CLOUDFLARE
    )
    monkeypatch.setattr(
        backend_config, "trusted_proxy_cidrs", [ip_network("10.0.0.0/8")]
    )
    vapid = generate_vapid_keypair()
    body = {
        "fcm_token": TOKEN,
        "attest_token": "synthetic-assertion",
        "platform": "ios",
        "vapid_key": vapid.public_key,
    }
    proxied_a = TestClient(client.app, client=("10.0.0.5", 50000))
    proxied_b = TestClient(client.app, client=("10.0.0.5", 50000))
    proxied_a.post(
        "/api/push/v1/register", json=body, headers={"CF-Connecting-IP": "203.0.113.10"}
    )
    proxied_b.post(
        "/api/push/v1/register",
        json=body,
        headers={"CF-Connecting-IP": "198.51.100.20"},
    )

    keys = [
        call.args[0]
        for call in app.state.redis.pipeline.return_value.incr.call_args_list
    ]
    assert len(keys) == 2
    assert keys[0] != keys[1]
