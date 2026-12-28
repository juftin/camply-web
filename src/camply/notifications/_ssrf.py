"""Shared DNS-pinned SSRF destination validation and proxy helpers."""

from __future__ import annotations

import asyncio
import ipaddress
import socket
from collections.abc import Sequence
from urllib.request import getproxies, proxy_bypass

import httpx2
from pydantic import IPvAnyNetwork


def is_allowed_destination_ip(
    address: ipaddress.IPv4Address | ipaddress.IPv6Address,
    allowed_private_networks: Sequence[IPvAnyNetwork],
) -> bool:
    """Return True when ``address`` is globally routable or explicitly allowlisted."""
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped:
        address = address.ipv4_mapped
    if (
        address.is_global
        and not address.is_multicast
        and not address.is_reserved
        and not (isinstance(address, ipaddress.IPv6Address) and address.is_site_local)
    ):
        return True
    return any(address in network for network in allowed_private_networks)


def resolve_proxy_url(url: httpx2.URL) -> str | None:
    """Resolve an HTTP(S) proxy URL for ``url``, honoring ``NO_PROXY`` rules."""
    proxies = getproxies()
    proxy = proxies.get(url.scheme) or proxies.get("all")
    if proxy and "://" not in proxy:
        proxy = f"http://{proxy}"
    if proxy and proxy_bypass(url.netloc.decode("ascii")):
        return None
    return proxy


async def resolve_pinned_addresses(
    url: httpx2.URL,
    *,
    default_port: int,
    timeout_seconds: float,
    allowed_private_networks: Sequence[IPvAnyNetwork],
    error_cls: type[Exception],
    error_message: str,
    resolve_error_message: str | None = None,
) -> tuple[str, ...]:
    """Resolve and validate target IPs for a pinned outbound HTTP(S) request.

    Parameters
    ----------
    url : httpx2.URL
        Destination URL whose hostname and port will be resolved.
    default_port : int
        Port to resolve when ``url.port`` is unset.
    timeout_seconds : float
        Maximum time in seconds allowed for DNS resolution.
    allowed_private_networks : Sequence[IPvAnyNetwork]
        Operator-allowlisted non-global CIDR ranges.
    error_cls : type[Exception]
        Exception class raised when resolution fails or yields no allowed IPs.
    error_message : str
        Message passed to ``error_cls`` when no allowed IP addresses remain.
    resolve_error_message : str | None, default=None
        When set, wrap ``OSError`` and ``TimeoutError`` in ``error_cls`` with
        this message instead of propagating the raw network exception.

    Returns
    -------
    tuple[str, ...]
        Deduplicated allowed IP literal strings in resolution order.

    Raises
    ------
    Exception
        ``error_cls`` if no allowed addresses resolve (or if DNS fails and
        ``resolve_error_message`` is provided).
    OSError
        When DNS resolution fails and ``resolve_error_message`` is ``None``.
    TimeoutError
        When DNS resolution times out and ``resolve_error_message`` is ``None``.
    """
    port = url.port or default_port
    try:
        async with asyncio.timeout(timeout_seconds):
            records = await asyncio.get_running_loop().getaddrinfo(
                url.host, port, type=socket.SOCK_STREAM
            )
    except (OSError, TimeoutError) as exc:
        if resolve_error_message is not None:
            raise error_cls(resolve_error_message) from exc
        raise
    addresses: list[str] = []
    for record in records:
        address = ipaddress.ip_address(record[4][0])
        if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped:
            address = address.ipv4_mapped
        if is_allowed_destination_ip(address, allowed_private_networks):
            addresses.append(str(address))
    if not addresses:
        raise error_cls(error_message)
    return tuple(dict.fromkeys(addresses))
