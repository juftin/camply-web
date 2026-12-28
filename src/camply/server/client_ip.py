"""Unified trusted client IP resolution across proxy topologies."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from ipaddress import IPv4Address, IPv6Address, IPv6Network, ip_address
from typing import Any

from fastapi import Request
from pydantic import IPvAnyNetwork

from camply.server.config import BackendConfig, TrustedProxyMode, backend_config


def canonical_ip(value: str) -> IPv4Address | IPv6Address | None:
    """Parse an IP literal and normalize IPv4-mapped IPv6 addresses to IPv4."""
    cleaned = value.strip()
    if not cleaned or "%" in cleaned:
        return None
    try:
        address = ip_address(cleaned)
    except ValueError:
        return None
    if isinstance(address, IPv6Address) and address.ipv4_mapped is not None:
        return address.ipv4_mapped
    return address


def rate_limit_subject(address: IPv4Address | IPv6Address | None) -> str:
    """Group IPv6 clients by /64 prefix to prevent trivial address rotation."""
    if address is None:
        return "unknown"
    if isinstance(address, IPv6Address):
        return str(IPv6Network((address, 64), strict=False))
    return str(address)


def _is_trusted_proxy(
    address: IPv4Address | IPv6Address | None,
    trusted_cidrs: Sequence[IPvAnyNetwork],
) -> bool:
    """Return True when ``address`` falls inside one of the trusted proxy CIDRs."""
    if address is None:
        return False
    return any(address in network for network in trusted_cidrs)


def _rightmost_untrusted_xff(
    request: Request,
    trusted_cidrs: Sequence[IPvAnyNetwork],
) -> IPv4Address | IPv6Address | None:
    """Resolve the visitor IP from ``X-Forwarded-For``, failing safe on invalid hops."""
    tokens = [
        token
        for raw_header in request.headers.getlist("x-forwarded-for")
        for token in raw_header.split(",")
    ]
    if not tokens:
        return None
    first_parsed: IPv4Address | IPv6Address | None = None
    for token in reversed(tokens):
        candidate = canonical_ip(token)
        if candidate is None:
            return None
        first_parsed = candidate
        if not _is_trusted_proxy(candidate, trusted_cidrs):
            return candidate
    return first_parsed


def resolve_client_ip(
    request: Request,
    config: BackendConfig | None = None,
) -> IPv4Address | IPv6Address | None:
    """Derive the visitor IP honoring ``CAMPLY_TRUSTED_PROXY_MODE`` and CIDRs."""
    cfg = config or backend_config
    peer = canonical_ip(request.client.host) if request.client else None
    if cfg.trusted_proxy_mode == TrustedProxyMode.DIRECT:
        return peer
    if not _is_trusted_proxy(peer, cfg.trusted_proxy_cidrs):
        return peer
    if cfg.trusted_proxy_mode == TrustedProxyMode.CLOUDFLARE:
        cf_headers = request.headers.getlist("cf-connecting-ip")
        if len(cf_headers) == 1:
            cf_ip = canonical_ip(cf_headers[0])
            if cf_ip is not None:
                return cf_ip
        return _rightmost_untrusted_xff(request, cfg.trusted_proxy_cidrs) or peer
    return _rightmost_untrusted_xff(request, cfg.trusted_proxy_cidrs) or peer


def route_path_from_scope(scope: Mapping[str, Any]) -> str:
    """Return the ASGI request path with any mounted ``root_path`` prefix stripped."""
    path = str(scope.get("path", ""))
    root_path = str(scope.get("root_path", ""))
    if not root_path or not path.startswith(root_path):
        return path
    if path == root_path:
        return ""
    if path[len(root_path)] == "/":
        return path[len(root_path) :]
    return path
