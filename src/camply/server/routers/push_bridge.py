"""Relay RFC 8291 ciphertext from Camply servers to Firebase Cloud Messaging."""

import base64
import hashlib
import hmac
import json
import re
import secrets
import time
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import timedelta
from typing import Annotated, Literal

import firebase_admin
import jwt
from fastapi import APIRouter, FastAPI, HTTPException, Request, Response
from firebase_admin import app_check, exceptions, messaging
from jwt.exceptions import InvalidTokenError, PyJWKClientError
from pydantic import BaseModel, Field, SecretStr, ValidationError
from redis.asyncio import Redis
from redis.exceptions import RedisError
from starlette.concurrency import run_in_threadpool

from camply.db.notification_config import (
    NATIVE_PUSH_REGISTRATION_DAYS,
    PUSH_RELAY_ENDPOINT_PREFIX,
)
from camply.notifications.web_push import (
    PUSH_MESSAGE_TTL_SECONDS,
    validate_p256_public_key,
)
from camply.server.client_ip import rate_limit_subject, resolve_client_ip
from camply.server.config import BackendConfig

Platform = Literal["ios", "android"]
TOKEN_PATTERN = r"^[A-Za-z0-9_:-]{1,512}$"
ENDPOINT_PATTERN = r"^[A-Za-z0-9_-]{32}$"
SUBSCRIPTION_TTL = NATIVE_PUSH_REGISTRATION_DAYS * 86400
MAX_VAPID_EXPIRY = 86400
REGISTER_LIMIT = 120
push_bridge_router = APIRouter(prefix="/api/push/v1", include_in_schema=False)

MIN_CIPHERTEXT = 103
MAX_CIPHERTEXT = 2900

# Both quotas are checked and incremented in one Redis operation.
QUOTA = """
local retry = 0
for i, limit in ipairs({10, 500}) do
    if tonumber(redis.call('GET', KEYS[i]) or '0') >= limit then
        retry = math.max(retry, 1, redis.call('TTL', KEYS[i]))
    end
end
if retry > 0 then return retry end
for i, seconds in ipairs({60, 86400}) do
    if redis.call('INCR', KEYS[i]) == 1 then
        redis.call('EXPIRE', KEYS[i], seconds)
    end
end
return 0
"""


class Registration(BaseModel):
    """Firebase registration token and limited-use App Check assertion."""

    fcm_token: Annotated[str, Field(pattern=TOKEN_PATTERN)]
    platform: Platform
    attest_token: Annotated[str, Field(min_length=1, max_length=8000)]
    vapid_key: Annotated[str, Field(min_length=1, max_length=128)]


class RelaySubscription(BaseModel):
    """Provider routing material kept inside the hosted relay."""

    token: SecretStr
    platform: Platform
    vapid_key: str
    revocation_hash: str


@asynccontextmanager
async def push_bridge_lifespan(
    app: FastAPI, config: BackendConfig
) -> AsyncGenerator[None, None]:
    """Initialize Firebase and the existing hosted Valkey connection."""
    app.state.origin = config.push_bridge_origin
    app.state.app_ids = {
        "ios": config.push_bridge_ios_app_id,
        "android": config.push_bridge_android_app_id,
    }
    app.state.firebase = firebase_admin.initialize_app(
        options={"httpTimeout": 10}, name="camply-push-bridge"
    )
    app.state.redis = Redis.from_url(
        config.push_bridge_valkey_url or config.valkey_url,
        socket_timeout=3,
        socket_connect_timeout=3,
    )
    try:
        await app.state.redis.ping()
        yield
    finally:
        await app.state.redis.aclose()
        firebase_admin.delete_app(app.state.firebase)


async def bounded_body(request: Request, limit: int) -> bytes:
    """Limit buffered bodies even when the sender omits Content-Length."""
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > limit:
            raise HTTPException(413, "Payload too large")
        body.extend(chunk)
    return bytes(body)


def digest(value: str) -> str:
    """Derive a storage key without repeating bearer secrets in Valkey keys."""
    return hashlib.sha256(value.encode()).hexdigest()


def subscription_key(endpoint_id: str) -> str:
    """Resolve the Valkey key for a relay subscription."""
    if not re.fullmatch(ENDPOINT_PATTERN, endpoint_id):
        raise HTTPException(410, "Subscription expired")
    return f"camply-push:subscription:{digest(endpoint_id)}"


async def load_subscription(cache: Redis, endpoint_id: str) -> RelaySubscription:
    """Load a live routing record from the hosted relay store."""
    try:
        raw = await cache.get(subscription_key(endpoint_id))
    except RedisError as exc:
        raise HTTPException(503, "Subscription store unavailable") from exc
    if raw is None:
        raise HTTPException(410, "Subscription expired")
    try:
        return RelaySubscription.model_validate_json(raw)
    except ValidationError:
        raise HTTPException(503, "Subscription store unavailable") from None


def verify_vapid(authorization: str, expected_key: str, origin: str) -> None:
    """Verify RFC 8292 sender identity, signature, audience and expiry."""
    try:
        scheme, parameters = authorization.split(maxsplit=1)
        if scheme.lower() != "vapid":
            raise ValueError("Invalid authentication scheme")
        claims = dict(item.strip().split("=", 1) for item in parameters.split(","))
        if not hmac.compare_digest(claims["k"], expected_key):
            raise ValueError("Unrecognized sender")
        from cryptography.hazmat.primitives.asymmetric import ec

        key = ec.EllipticCurvePublicKey.from_encoded_point(
            ec.SECP256R1(), validate_p256_public_key(expected_key)
        )
        decoded = jwt.decode(
            claims["t"],
            key,
            algorithms=["ES256"],
            audience=origin,
            options={"require": ["exp", "aud"]},
        )
        if (
            type(decoded["exp"]) is not int
            or decoded["exp"] > int(time.time()) + MAX_VAPID_EXPIRY
        ):
            raise ValueError("Invalid expiration")
    except (InvalidTokenError, ValueError, KeyError, TypeError) as exc:
        raise HTTPException(403, "Invalid VAPID authorization") from exc


@push_bridge_router.post("/register")
async def register(request: Request) -> dict[str, str]:
    """Issue a new endpoint after consuming a fresh app attestation."""
    try:
        registration = Registration.model_validate_json(
            await bounded_body(request, 8192)
        )
        validate_p256_public_key(registration.vapid_key)
    except (ValidationError, ValueError) as exc:
        raise HTTPException(422, "Invalid registration") from exc
    state = request.app.state
    resolved = resolve_client_ip(request)
    source = (
        rate_limit_subject(resolved)
        if resolved is not None
        else (request.client.host if request.client else "unknown")
    )
    bucket = f"camply-push:register:{digest(source)}:{int(time.time()) // 60}"
    try:
        async with state.redis.pipeline() as pipe:
            count, _ = await pipe.incr(bucket).expire(bucket, 120).execute()
    except RedisError as exc:
        raise HTTPException(503, "Registration quota unavailable") from exc
    if count > REGISTER_LIMIT:
        raise HTTPException(429, "Registration limit exceeded", {"Retry-After": "60"})
    try:
        claims = await run_in_threadpool(
            app_check.verify_token,
            registration.attest_token,
            app=state.firebase,
            consume=True,
        )
    except (ValueError, PyJWKClientError) as exc:
        raise HTTPException(403, "Invalid attestation") from exc
    except exceptions.FirebaseError as exc:
        raise HTTPException(503, "Attestation unavailable") from exc
    expected_app_id = state.app_ids[registration.platform]
    if (
        not expected_app_id
        or claims.get("app_id") != expected_app_id
        or claims.get("already_consumed") is not False
    ):
        raise HTTPException(403, "Invalid attestation")
    endpoint_id = secrets.token_urlsafe(24)
    revocation = secrets.token_urlsafe(32)
    # Encode the provider token only in the private Valkey value.
    value = {
        "token": registration.fcm_token,
        "platform": registration.platform,
        "vapid_key": registration.vapid_key,
        "revocation_hash": digest(revocation),
    }
    try:
        stored = await state.redis.set(
            subscription_key(endpoint_id),
            json.dumps(value),
            ex=SUBSCRIPTION_TTL,
            nx=True,
        )
    except RedisError as exc:
        raise HTTPException(503, "Subscription store unavailable") from exc
    if not stored:
        raise HTTPException(503, "Could not allocate subscription")
    return {
        "endpoint": f"{state.origin}{PUSH_RELAY_ENDPOINT_PREFIX}{endpoint_id}",
        "revoke_token": revocation,
    }


async def authorize_device(request: Request, endpoint_id: str) -> RelaySubscription:
    """Authenticate the device without sending its revocation credential to Camply servers."""
    subscription = await load_subscription(request.app.state.redis, endpoint_id)
    scheme, _, credential = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() != "bearer" or not hmac.compare_digest(
        digest(credential), subscription.revocation_hash
    ):
        raise HTTPException(403, "Invalid revocation credential")
    return subscription


@push_bridge_router.get("/push/{endpoint_id}", status_code=204)
async def check_subscription(request: Request, endpoint_id: str) -> Response:
    """Let an enrolled device distinguish a dead relay endpoint from remote removal."""
    subscription = await authorize_device(request, endpoint_id)
    cache: Redis = request.app.state.redis
    token_hash = digest(subscription.token.get_secret_value())
    try:
        dead = await cache.exists(f"camply-push:{{{token_hash}}}:dead")
    except RedisError as exc:
        raise HTTPException(503, "Subscription store unavailable") from exc
    if dead:
        raise HTTPException(410, "Subscription expired")
    return Response(status_code=204)


@push_bridge_router.delete("/push/{endpoint_id}", status_code=204)
async def revoke(request: Request, endpoint_id: str) -> Response:
    """Cancel one endpoint using its separate device-held credential."""
    await authorize_device(request, endpoint_id)
    cache: Redis = request.app.state.redis
    try:
        await cache.delete(subscription_key(endpoint_id))
    except RedisError as exc:
        raise HTTPException(503, "Subscription store unavailable") from exc
    return Response(status_code=204)


def make_message(
    token: str, platform: Platform, ciphertext: bytes, ttl: int
) -> messaging.Message:
    """Wrap the opaque Web Push record in a platform delivery message."""
    encoded = base64.urlsafe_b64encode(ciphertext).rstrip(b"=").decode("ascii")
    if platform == "ios":
        return messaging.Message(
            token=token,
            apns=messaging.APNSConfig(
                headers={
                    "apns-push-type": "alert",
                    "apns-expiration": str(int(time.time()) + ttl if ttl else 0),
                },
                payload=messaging.APNSPayload(
                    aps=messaging.Aps(
                        mutable_content=True,
                        alert=messaging.ApsAlert(body="New notification"),
                    ),
                    p=encoded,
                ),
            ),
        )
    return messaging.Message(
        token=token,
        android=messaging.AndroidConfig(priority="high", ttl=timedelta(seconds=ttl)),
        data={"p": encoded},
    )


@push_bridge_router.post("/push/{endpoint_id}", status_code=201)
async def push(request: Request, endpoint_id: str) -> Response:
    """Authorize the bound Camply sender and forward opaque bytes."""
    state = request.app.state
    cache: Redis = state.redis
    subscription = await load_subscription(cache, endpoint_id)
    verify_vapid(
        request.headers.get("authorization", ""), subscription.vapid_key, state.origin
    )
    if request.headers.get("content-encoding") != "aes128gcm":
        raise HTTPException(415, "Expected aes128gcm")
    raw_ttl = request.headers.get("ttl", str(PUSH_MESSAGE_TTL_SECONDS))
    if not re.fullmatch(r"[0-9]{1,10}", raw_ttl):
        raise HTTPException(400, "Invalid TTL")
    ttl = min(int(raw_ttl), PUSH_MESSAGE_TTL_SECONDS)
    ciphertext = await bounded_body(request, MAX_CIPHERTEXT)
    if len(ciphertext) < MIN_CIPHERTEXT:
        raise HTTPException(400, "Incomplete aes128gcm record")

    fcm_token = subscription.token.get_secret_value()
    token_hash = digest(fcm_token)
    prefix = f"camply-push:{{{token_hash}}}"
    try:
        if await cache.exists(f"{prefix}:dead"):
            raise HTTPException(410, "Subscription expired")
        retry = await cache.eval(QUOTA, 2, f"{prefix}:minute", f"{prefix}:day")
    except RedisError as exc:
        raise HTTPException(503, "Quota store unavailable") from exc
    if retry:
        raise HTTPException(429, "Delivery quota exceeded", {"Retry-After": str(retry)})

    await forward(request, subscription, ciphertext, ttl, endpoint_id)
    return Response(status_code=201)


async def forward(
    request: Request,
    subscription: RelaySubscription,
    ciphertext: bytes,
    ttl: int,
    endpoint_id: str,
) -> None:
    """Send a ciphertext record and classify upstream rejection."""
    token = subscription.token.get_secret_value()
    try:
        await run_in_threadpool(
            messaging.send,
            make_message(token, subscription.platform, ciphertext, ttl),
            app=request.app.state.firebase,
        )
    except messaging.UnregisteredError as exc:
        try:
            cache: Redis = request.app.state.redis
            token_hash = digest(token)
            async with cache.pipeline() as pipe:
                pipe.set(f"camply-push:{{{token_hash}}}:dead", "1", ex=86400)
                pipe.delete(subscription_key(endpoint_id))
                await pipe.execute()
        except RedisError:
            pass
        raise HTTPException(410, "Subscription expired") from exc
    except messaging.QuotaExceededError as exc:
        raise HTTPException(
            429, "Upstream quota exceeded", {"Retry-After": "60"}
        ) from exc
    except exceptions.InvalidArgumentError as exc:
        raise HTTPException(400, "Upstream rejected the message") from exc
    except exceptions.FirebaseError as exc:
        raise HTTPException(503, "Delivery unavailable") from exc
