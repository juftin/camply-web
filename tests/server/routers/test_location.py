"""
Location endpoint tests.
"""

from pathlib import Path
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from camply.server.config import backend_config
from camply.server.routers import location as location_module


def test_location_returns_null_when_unconfigured(
    test_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Return null coordinates with no-store when no GeoIP database is configured."""
    monkeypatch.setattr(backend_config, "geoip_db_path", None)
    response = test_client.get("/api/location")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.json() == {"latitude": None, "longitude": None}


@pytest.mark.parametrize("ip", ["127.0.0.1", "10.0.0.1", "100.64.0.1", "not-an-ip"])
def test_resolve_ip_location_skips_non_global_ips(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, ip: str
) -> None:
    """Skip private, loopback, Tailscale CGNAT, and malformed IP addresses."""
    reader = MagicMock()
    monkeypatch.setattr(location_module, "_get_reader", lambda _path: reader)
    assert location_module.resolve_ip_location(ip, tmp_path / "city.mmdb") is None
    reader.get.assert_not_called()


def test_location_uses_forwarded_global_ip_with_mmdb_reader(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Resolve approximate coordinates from trusted proxy forwarding headers."""
    from ipaddress import ip_network

    from camply.server.app import app
    from camply.server.config import TrustedProxyMode

    db_path = tmp_path / "GeoLite2-City.mmdb"
    reader = MagicMock()
    reader.get.return_value = {
        "location": {"latitude": 39.7392, "longitude": -104.9903}
    }
    monkeypatch.setattr(backend_config, "geoip_db_path", db_path)
    monkeypatch.setattr(location_module, "_get_reader", lambda _path: reader)
    monkeypatch.setattr(
        backend_config, "trusted_proxy_mode", TrustedProxyMode.FORWARDED
    )
    monkeypatch.setattr(
        backend_config, "trusted_proxy_cidrs", [ip_network("10.0.0.0/8")]
    )

    fwd_client = TestClient(app, client=("10.0.0.2", 50000))
    response = fwd_client.get(
        "/api/location", headers={"X-Forwarded-For": "93.184.216.34, 10.0.0.1"}
    )
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.json() == {"latitude": 39.7392, "longitude": -104.9903}
    reader.get.assert_called_once_with("93.184.216.34")

    reader.get.reset_mock()
    monkeypatch.setattr(
        backend_config, "trusted_proxy_mode", TrustedProxyMode.CLOUDFLARE
    )
    cf_client = TestClient(app, client=("10.0.0.2", 50000))
    cf_response = cf_client.get(
        "/api/location",
        headers={"CF-Connecting-IP": "93.184.216.35", "X-Forwarded-For": "192.0.2.9"},
    )
    assert cf_response.status_code == 200
    assert cf_response.json() == {"latitude": 39.7392, "longitude": -104.9903}
    reader.get.assert_called_once_with("93.184.216.35")


@pytest.mark.parametrize(
    "record",
    [
        None,
        {},
        {"location": {"latitude": 91.0, "longitude": 0.0}},
        {"location": {"latitude": True, "longitude": 0.0}},
        {"location": {"latitude": None, "longitude": -105.0}},
    ],
)
def test_resolve_ip_location_rejects_invalid_records(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, record: object
) -> None:
    """Return None when the MMDB record is missing or contains invalid coordinates."""
    reader = MagicMock()
    reader.get.return_value = record
    monkeypatch.setattr(location_module, "_get_reader", lambda _path: reader)
    assert (
        location_module.resolve_ip_location("93.184.216.34", tmp_path / "city.mmdb")
        is None
    )


@pytest.mark.parametrize(
    ("lat_header", "lng_header"),
    [
        ("cf-iplatitude", "cf-iplongitude"),
        ("x-vercel-ip-latitude", "x-vercel-ip-longitude"),
        ("cloudfront-viewer-latitude", "cloudfront-viewer-longitude"),
    ],
)
def test_location_reads_supported_proxy_headers(
    test_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    lat_header: str,
    lng_header: str,
) -> None:
    """Resolve approximate coordinates from Cloudflare, Vercel, and CloudFront headers."""
    monkeypatch.setattr(backend_config, "geoip_db_path", None)
    response = test_client.get(
        "/api/location", headers={lat_header: "47.6062", lng_header: "-122.3321"}
    )
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.json() == {"latitude": 47.6062, "longitude": -122.3321}


@pytest.mark.parametrize(
    "headers",
    [
        {"cf-iplatitude": "91.0", "cf-iplongitude": "0.0"},
        {"x-vercel-ip-latitude": "nan", "x-vercel-ip-longitude": "-122.0"},
        {"cloudfront-viewer-latitude": "47.6"},
    ],
)
def test_location_ignores_invalid_or_incomplete_proxy_headers(
    test_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    headers: dict[str, str],
) -> None:
    """Ignore invalid, non-finite, or half-populated proxy geo headers."""
    monkeypatch.setattr(backend_config, "geoip_db_path", None)
    response = test_client.get("/api/location", headers=headers)
    assert response.status_code == 200
    assert response.json() == {"latitude": None, "longitude": None}
