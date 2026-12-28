"""Unit tests for unified trusted client IP resolution and IPv6 bucketing."""

from __future__ import annotations

from ipaddress import ip_address, ip_network

from fastapi import Request

from camply.server.client_ip import (
    canonical_ip,
    rate_limit_subject,
    resolve_client_ip,
)
from camply.server.config import BackendConfig, TrustedProxyMode


def _request(
    peer: str | None,
    headers: list[tuple[str, str]] | None = None,
) -> Request:
    """Construct a synthetic Starlette request with peer IP and raw headers."""
    raw_headers = [
        (k.lower().encode("latin-1"), v.encode("latin-1")) for k, v in (headers or [])
    ]
    scope = {
        "type": "http",
        "method": "GET",
        "path": "/api/search",
        "headers": raw_headers,
        "client": (peer, 50000) if peer is not None else None,
    }
    return Request(scope)


def test_canonical_ip_and_subject_grouping() -> None:
    """IPv4-mapped IPv6 normalizes to IPv4, zone IDs are rejected, and IPv6 groups by /64."""
    assert canonical_ip("::ffff:203.0.113.5") == ip_address("203.0.113.5")
    assert canonical_ip("fe80::1%eth0") is None
    assert canonical_ip("not-an-ip") is None
    assert rate_limit_subject(ip_address("203.0.113.5")) == "203.0.113.5"
    assert (
        rate_limit_subject(ip_address("2001:db8:1234:5678::1"))
        == rate_limit_subject(ip_address("2001:db8:1234:5678:ffff::99"))
        == "2001:db8:1234:5678::/64"
    )
    assert rate_limit_subject(None) == "unknown"


def test_direct_mode_ignores_forwarding_headers() -> None:
    """Direct mode always returns the socket peer regardless of spoofed headers."""
    cfg = BackendConfig(trusted_proxy_mode=TrustedProxyMode.DIRECT)
    req = _request(
        "198.51.100.10",
        [
            ("CF-Connecting-IP", "203.0.113.99"),
            ("X-Forwarded-For", "203.0.113.1"),
        ],
    )
    assert resolve_client_ip(req, cfg) == ip_address("198.51.100.10")


def test_cloudflare_mode_requires_trusted_peer() -> None:
    """Cloudflare mode honors CF-Connecting-IP only from trusted proxy CIDRs."""
    cfg = BackendConfig(
        trusted_proxy_mode=TrustedProxyMode.CLOUDFLARE,
        trusted_proxy_cidrs=[ip_network("10.0.0.0/8")],
    )
    trusted_req = _request(
        "10.42.0.5",
        [
            ("CF-Connecting-IP", "203.0.113.7"),
            ("X-Forwarded-For", "198.51.100.9, 10.42.0.1"),
        ],
    )
    assert resolve_client_ip(trusted_req, cfg) == ip_address("203.0.113.7")

    # Duplicate CF-Connecting-IP headers fall back to rightmost untrusted XFF hop.
    dup_req = _request(
        "10.42.0.5",
        [
            ("CF-Connecting-IP", "203.0.113.7"),
            ("CF-Connecting-IP", "203.0.113.8"),
            ("X-Forwarded-For", "192.0.2.1, 198.51.100.9, 10.42.0.1"),
        ],
    )
    assert resolve_client_ip(dup_req, cfg) == ip_address("198.51.100.9")

    untrusted_req = _request(
        "198.51.100.25",
        [("CF-Connecting-IP", "203.0.113.7")],
    )
    assert resolve_client_ip(untrusted_req, cfg) == ip_address("198.51.100.25")


def test_forwarded_mode_uses_rightmost_untrusted_hop() -> None:
    """Forwarded mode resists spoofed leftmost X-Forwarded-For entries."""
    cfg = BackendConfig(
        trusted_proxy_mode=TrustedProxyMode.FORWARDED,
        trusted_proxy_cidrs=[ip_network("10.0.0.0/8"), ip_network("172.16.0.0/12")],
    )
    req = _request(
        "10.0.0.2",
        [("X-Forwarded-For", "192.0.2.100, 203.0.113.42, 172.16.0.5")],
    )
    assert resolve_client_ip(req, cfg) == ip_address("203.0.113.42")

    all_trusted = _request(
        "10.0.0.2",
        [("X-Forwarded-For", "10.0.0.8, 172.16.0.5")],
    )
    assert resolve_client_ip(all_trusted, cfg) == ip_address("10.0.0.8")

    malformed = _request(
        "10.0.0.2",
        [("X-Forwarded-For", "203.0.113.9, unknown, 10.0.0.1")],
    )
    assert resolve_client_ip(malformed, cfg) == ip_address("10.0.0.2")
