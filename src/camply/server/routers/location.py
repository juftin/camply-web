"""
Approximate IP geolocation endpoint backed by an optional local MMDB file.
"""

from __future__ import annotations

import importlib
import ipaddress
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import structlog
from fastapi import APIRouter, Request, Response
from pydantic import BaseModel

from camply.server.client_ip import resolve_client_ip
from camply.server.config import backend_config

logger = structlog.getLogger(__name__)

location_router = APIRouter(tags=["location"])

_GEO_HEADER_PAIRS: tuple[tuple[str, str], ...] = (
    ("cf-iplatitude", "cf-iplongitude"),
    ("x-vercel-ip-latitude", "x-vercel-ip-longitude"),
    ("cloudfront-viewer-latitude", "cloudfront-viewer-longitude"),
)


@dataclass
class _ReaderState:
    """Process-local cache for the optional MMDB reader."""

    path: Path | None = None
    reader: Any | None = None
    missing_dependency_warned: bool = False


_state = _ReaderState()


class LocationResponse(BaseModel):
    """Approximate visitor coordinates when available."""

    latitude: float | None = None
    longitude: float | None = None


def _get_reader(db_path: Path) -> Any | None:
    """Open and cache a local MMDB reader if maxminddb is installed."""
    if _state.path == db_path and _state.reader is not None:
        return _state.reader
    if _state.reader is not None:
        try:
            _state.reader.close()
        except Exception:
            pass
        _state.path = None
        _state.reader = None
    if not db_path.is_file():
        logger.warning("Configured GeoIP database does not exist", path=str(db_path))
        return None
    try:
        maxminddb = importlib.import_module("maxminddb")
    except ModuleNotFoundError:
        if not _state.missing_dependency_warned:
            _state.missing_dependency_warned = True
            logger.warning(
                "CAMPLY_GEOIP_DB_PATH is set, but 'maxminddb' is not installed"
            )
        return None
    try:
        reader = maxminddb.open_database(str(db_path))
    except Exception as exc:
        logger.warning(
            "Failed to open GeoIP database",
            path=str(db_path),
            error=str(exc),
        )
        return None
    _state.path = db_path
    _state.reader = reader
    return reader


def _client_ip(request: Request) -> str | None:
    """Read the middleware-resolved client IP or derive it via the trusted proxy policy."""
    cached = getattr(request.state, "camply_client_ip", None)
    if isinstance(cached, str) and cached:
        return cached
    resolved = resolve_client_ip(request)
    return str(resolved) if resolved is not None else None


def _valid_coord(value: Any, limit: float) -> float | None:
    """Return a finite coordinate within [-limit, limit], or None."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    coord = float(value)
    if not math.isfinite(coord) or abs(coord) > limit:
        return None
    return coord


def _parse_header_coord(raw: str | None, limit: float) -> float | None:
    """Parse a string coordinate header into a finite float within [-limit, limit]."""
    if not raw or not raw.strip():
        return None
    try:
        coord = float(raw.strip())
    except ValueError:
        return None
    if not math.isfinite(coord) or abs(coord) > limit:
        return None
    return coord


def _coords_from_headers(request: Request) -> tuple[float, float] | None:
    """Read approximate visitor coordinates from supported CDN/proxy headers."""
    for lat_header, lng_header in _GEO_HEADER_PAIRS:
        latitude = _parse_header_coord(request.headers.get(lat_header), 90.0)
        longitude = _parse_header_coord(request.headers.get(lng_header), 180.0)
        if latitude is not None and longitude is not None:
            return (latitude, longitude)
    return None


def _parse_global_ip(ip_str: str | None) -> str | None:
    """Return a normalized global IP string, or None for private/invalid inputs."""
    if not ip_str:
        return None
    try:
        parsed_ip = ipaddress.ip_address(ip_str)
    except ValueError:
        return None
    return str(parsed_ip) if parsed_ip.is_global else None


def resolve_ip_location(
    ip_str: str | None, db_path: Path | None
) -> tuple[float, float] | None:
    """Look up approximate coordinates for a global IP using an optional MMDB file."""
    normalized_ip = _parse_global_ip(ip_str)
    if normalized_ip is None or db_path is None:
        return None
    reader = _get_reader(db_path)
    if reader is None:
        return None
    try:
        record = reader.get(normalized_ip)
    except Exception:
        return None
    location = record.get("location") if isinstance(record, dict) else None
    if not isinstance(location, dict):
        return None
    latitude = _valid_coord(location.get("latitude"), 90.0)
    longitude = _valid_coord(location.get("longitude"), 180.0)
    return (
        (latitude, longitude)
        if latitude is not None and longitude is not None
        else None
    )


@location_router.get("/location", response_model=LocationResponse)
def get_location(request: Request, response: Response) -> LocationResponse:
    """Return approximate coordinates from proxy headers or the local GeoIP MMDB file."""
    response.headers["Cache-Control"] = "no-store"
    coords = _coords_from_headers(request) or resolve_ip_location(
        _client_ip(request), backend_config.geoip_db_path
    )
    if coords is None:
        return LocationResponse()
    return LocationResponse(latitude=coords[0], longitude=coords[1])
