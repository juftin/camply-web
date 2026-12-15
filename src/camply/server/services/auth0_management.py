"""Optional Auth0 Management API client for deleting external Auth0 identities."""

from __future__ import annotations

import time
from dataclasses import dataclass
from http import HTTPStatus
from urllib.parse import quote

import httpx2
import structlog

from camply.server.config import backend_config

logger = structlog.getLogger(__name__)

_TOKEN_CACHE_SAFETY_MARGIN: float = 60.0
_REQUEST_TIMEOUT_SECONDS: float = 10.0

_management_transport: httpx2.AsyncBaseTransport | None = None


class Auth0ManagementError(Exception):
    """Raised when Auth0 Management API credentials or deletion requests fail."""


@dataclass
class _M2MTokenCacheEntry:
    """In-memory Auth0 Management API bearer token with expiration time."""

    access_token: str
    expires_at: float


_token_cache: dict[tuple[str, str, str], _M2MTokenCacheEntry] = {}


def reset_management_token_cache() -> None:
    """Clear cached Auth0 Management API tokens (for testing and rotation)."""
    _token_cache.clear()


def _effective_audience(domain: str) -> str:
    """Resolve the configured Management API audience or canonical tenant default."""
    return backend_config.auth0_management_audience or f"https://{domain}/api/v2/"


async def _fetch_m2m_token(
    client: httpx2.AsyncClient,
    *,
    domain: str,
    client_id: str,
    client_secret: str,
    audience: str,
) -> str:
    """Acquire and cache a client-credentials token for the Auth0 Management API."""
    cache_key = (domain, client_id, audience)
    cached = _token_cache.get(cache_key)
    now = time.monotonic()
    if cached is not None and now < cached.expires_at:
        return cached.access_token

    token_url = f"https://{domain}/oauth/token"
    payload = {
        "grant_type": "client_credentials",
        "client_id": client_id,
        "client_secret": client_secret,
        "audience": audience,
    }
    try:
        resp = await client.post(token_url, json=payload)
    except (httpx2.RequestError, TimeoutError) as exc:
        logger.warning(
            "auth0_management_token_request_failed",
            error_type=type(exc).__name__,
        )
        raise Auth0ManagementError(
            "Unable to contact Auth0 Management token endpoint."
        ) from exc

    if resp.status_code != HTTPStatus.OK:
        logger.warning(
            "auth0_management_token_http_error",
            status_code=resp.status_code,
        )
        raise Auth0ManagementError(
            f"Auth0 Management token endpoint returned {resp.status_code}."
        )

    try:
        data = resp.json()
    except Exception as exc:
        raise Auth0ManagementError("Invalid Auth0 Management token response.") from exc

    access_token = data.get("access_token") if isinstance(data, dict) else None
    if not isinstance(access_token, str) or not access_token.strip():
        raise Auth0ManagementError(
            "Auth0 Management token response missing access_token."
        )

    raw_expires = data.get("expires_in", 3600)
    expires_in = (
        float(raw_expires)
        if isinstance(raw_expires, (int, float)) and not isinstance(raw_expires, bool)
        else 3600.0
    )
    ttl = max(0.0, expires_in - _TOKEN_CACHE_SAFETY_MARGIN)
    if ttl > 0:
        _token_cache[cache_key] = _M2MTokenCacheEntry(
            access_token=access_token,
            expires_at=time.monotonic() + ttl,
        )
    return access_token


async def delete_auth0_user(auth0_id: str) -> bool:
    """
    Delete an Auth0 user identity via the Management API v2 when configured.

    Parameters
    ----------
    auth0_id : str
        Auth0 subject identifier (e.g. ``auth0|123`` or ``google-oauth2|123``).

    Returns
    -------
    bool
        ``True`` if the external Auth0 user was deleted (or already absent), or
        ``False`` when Management API integration is not configured.

    Raises
    ------
    Auth0ManagementError
        If Auth0 Management API credentials fail or the upstream endpoint
        returns an error or times out.
    """
    if not backend_config.auth0_management_enabled or not auth0_id.strip():
        return False

    domain = backend_config.auth0_domain
    client_id = backend_config.auth0_management_client_id
    client_secret = backend_config.auth0_management_client_secret
    assert domain is not None
    assert client_id is not None
    assert client_secret is not None

    audience = _effective_audience(domain)
    encoded_id = quote(auth0_id, safe="")
    url = f"https://{domain}/api/v2/users/{encoded_id}"

    async with httpx2.AsyncClient(
        timeout=_REQUEST_TIMEOUT_SECONDS,
        transport=_management_transport,
    ) as client:
        for attempt in (0, 1):
            token = await _fetch_m2m_token(
                client,
                domain=domain,
                client_id=client_id,
                client_secret=client_secret,
                audience=audience,
            )
            try:
                resp = await client.delete(
                    url,
                    headers={"Authorization": f"Bearer {token}"},
                )
            except (httpx2.RequestError, TimeoutError) as exc:
                logger.warning(
                    "auth0_management_delete_request_failed",
                    error_type=type(exc).__name__,
                )
                raise Auth0ManagementError(
                    "Unable to contact Auth0 Management API."
                ) from exc

            if resp.status_code in {
                HTTPStatus.OK,
                HTTPStatus.ACCEPTED,
                HTTPStatus.NO_CONTENT,
                HTTPStatus.NOT_FOUND,
            }:
                return True
            if resp.status_code == HTTPStatus.UNAUTHORIZED and attempt == 0:
                _token_cache.pop((domain, client_id, audience), None)
                continue

            logger.warning(
                "auth0_management_delete_http_error",
                status_code=resp.status_code,
            )
            raise Auth0ManagementError(
                f"Auth0 Management API returned {resp.status_code}."
            )

    raise Auth0ManagementError("Auth0 Management API authentication failed.")
