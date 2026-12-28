"""Publish campsite alerts to the user's ntfy server with SSRF protection."""

from __future__ import annotations

import ipaddress
import json
import time
from typing import Any
from urllib.parse import urlsplit

import httpx2
import jiter

from camply.db.notification_config import ntfy_config
from camply.notifications._ssrf import (
    is_allowed_destination_ip,
    resolve_pinned_addresses,
    resolve_proxy_url,
)
from camply.notifications.base import BaseNotificationProvider, NotificationDTO

_REQUEST_TIMEOUT_SECONDS = 10.0


class NtfyDestinationError(ValueError):
    """A custom ntfy server resolved outside allowed public or configured networks."""


async def resolve_ntfy_addresses(url: httpx2.URL) -> tuple[str, ...]:
    """Resolve and validate target IPs for a custom ntfy server URL."""
    return await resolve_pinned_addresses(
        url,
        default_port=443 if url.scheme == "https" else 80,
        timeout_seconds=_REQUEST_TIMEOUT_SECONDS,
        allowed_private_networks=ntfy_config.allowed_private_networks,
        error_cls=NtfyDestinationError,
        error_message="Custom ntfy server address is outside the allowed networks",
        resolve_error_message="Could not resolve ntfy server hostname",
    )


def _is_operator_publish_url(server_url: str) -> bool:
    """Return True when ``server_url`` matches the operator's internal publish URL."""
    configured = ntfy_config.publish_url
    if not configured:
        return False
    return server_url.rstrip("/") == configured.rstrip("/")


def validate_ntfy_destination_literal(server_url: str) -> None:
    """Reject literal private or reserved IPs in a custom ntfy server URL."""
    host = urlsplit(server_url).hostname
    if not host:
        return
    try:
        literal_ip = ipaddress.ip_address(host)
    except ValueError:
        return
    if not _is_operator_publish_url(server_url) and not is_allowed_destination_ip(
        literal_ip, ntfy_config.allowed_private_networks
    ):
        raise NtfyDestinationError(
            "Custom ntfy server address is outside the allowed networks"
        )


class NtfyProvider(BaseNotificationProvider):
    """Use JSON publishing to preserve Unicode titles and messages."""

    def __init__(
        self,
        client: httpx2.AsyncClient | None = None,
        *,
        allow_private_destinations: bool = False,
    ) -> None:
        self._client = client
        self._allow_private_destinations = allow_private_destinations

    @property
    def provider_id(self) -> str:
        return "ntfy"

    async def send_alert(
        self, user_config: dict[str, Any], payload: NotificationDTO
    ) -> None:
        """Publish an alert and require explicit upstream acceptance."""
        if not await self.send_accepted(user_config, payload):
            raise ValueError("ntfy did not accept the notification")

    async def _post_pinned(
        self,
        *,
        target_url: str,
        data: dict[str, Any],
        headers: dict[str, str],
    ) -> bytes:
        """Send JSON to vetted, DNS-pinned IP addresses without following redirects."""
        parsed = httpx2.URL(target_url)
        addresses = await resolve_ntfy_addresses(parsed)
        pinned_headers = {
            **headers,
            "Host": parsed.netloc.decode("ascii"),
            "Content-Type": "application/json",
        }
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")

        proxy = resolve_proxy_url(parsed)

        extensions: dict[str, Any] = {
            "timeout": httpx2.Timeout(_REQUEST_TIMEOUT_SECONDS).as_dict()
        }
        if parsed.scheme == "https":
            extensions["sni_hostname"] = parsed.host

        async with httpx2.AsyncHTTPTransport(proxy=proxy) as transport:
            deadline = time.monotonic() + _REQUEST_TIMEOUT_SECONDS
            response: httpx2.Response | None = None
            request: httpx2.Request | None = None
            for index, address in enumerate(addresses):
                remaining = max(0.0, deadline - time.monotonic())
                attempt_extensions = {
                    **extensions,
                    "timeout": {
                        **extensions["timeout"],
                        "connect": remaining / (len(addresses) - index),
                    },
                }
                request = httpx2.Request(
                    "POST",
                    parsed.copy_with(host=address),
                    content=body,
                    headers=pinned_headers,
                    extensions=attempt_extensions,
                )
                try:
                    response = await transport.handle_async_request(request)
                    break
                except (httpx2.ConnectError, httpx2.ConnectTimeout):
                    if index == len(addresses) - 1:
                        raise

            assert response is not None and request is not None
            response.request = request
            try:
                content = await response.aread()
                response.raise_for_status()
                return content
            finally:
                await response.aclose()

    async def send_accepted(
        self, user_config: dict[str, Any], payload: NotificationDTO
    ) -> bool:
        """Return true only for an accepted message on the intended topic."""
        topic = user_config["topic"]
        data = {
            "topic": topic,
            "title": payload.title,
            "message": payload.message,
            "priority": 4,
        }
        if payload.booking_url:
            data["click"] = payload.booking_url
        headers: dict[str, str] = {}
        if token := user_config.get("access_token"):
            headers["Authorization"] = f"Bearer {token}"

        target_url = user_config["server_url"].rstrip("/") + "/"

        def _is_accepted(content: bytes) -> bool:
            """Return True when the JSON response confirms delivery to ``topic``."""
            body = jiter.from_json(content)
            return (
                isinstance(body, dict)
                and body.get("event") == "message"
                and body.get("topic") == topic
                and bool(body.get("id"))
            )

        async def _publish(client: httpx2.AsyncClient) -> bool:
            """Post directly with an ``httpx2.AsyncClient`` without redirects."""
            response = await client.post(
                url=target_url,
                json=data,
                headers=headers,
                timeout=_REQUEST_TIMEOUT_SECONDS,
                follow_redirects=False,
            )
            response.raise_for_status()
            return _is_accepted(response.content)

        if self._client is not None:
            return await _publish(self._client)

        if self._allow_private_destinations or _is_operator_publish_url(
            user_config["server_url"]
        ):
            async with httpx2.AsyncClient() as client:
                return await _publish(client)

        content = await self._post_pinned(
            target_url=target_url,
            data=data,
            headers=headers,
        )
        return _is_accepted(content)
