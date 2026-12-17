"""Cached UseDirect destination photos and practical park information.

Attributes
----------
_ENTERPRISES : dict[int, str]
    Verified image-directory names on the configured public booking origins.
_IMAGE_PREFIX_BYTES : int
    Maximum decoded prefix consumed while validating a static destination image.
_IMAGE_MISS_FRESHNESS : timedelta
    Minimum time before probing a confirmed missing image again.
"""

import re
from collections.abc import Iterable
from datetime import datetime, timedelta, timezone
from functools import partial
from typing import TYPE_CHECKING
from urllib.parse import quote, unquote

import structlog
from pydantic import BaseModel, Field
from sqlalchemy import update

from camply.db.config import db
from camply.db.models import Campground
from camply.providers.details import (
    DestinationDetails,
    DestinationFact,
    DestinationLink,
    DestinationPhoto,
    public_url,
)
from camply.providers.enrichment import Destination, refresh_destinations
from camply.providers.utils import parse_vehicle_length_feet

if TYPE_CHECKING:
    from camply.providers.usedirect.provider import UseDirectProvider

_ENTERPRISES = {
    2: "California",
    3: "Florida",
    4: "Virginia",
    5: "Minnesota",
    6: "Ohio",
    7: "Arizona",
    8: "Missouri",
    9: "FairfaxFCPA",
    10: "OregonMetro",
    11: "NorthernTerritory",
}
_GRID_MAP_HOSTS = {
    2: "https://www.reservecalifornia.com/images",
    7: "https://arizona-content.usedirect.com/images",
    8: "https://msp-content.usedirect.com/images",
    9: "https://fairfax.usedirect.com/FairfaxFCPAWeb/images",
    11: "https://parkbookings.nt.gov.au/Web/images",
}
logger = structlog.get_logger(__name__)

_IMAGE_PREFIX_BYTES = 32
_IMAGE_MISS_FRESHNESS = timedelta(days=90)


class UseDirectDetails(DestinationDetails):
    """Persist image lookup state alongside the public detail snapshot."""

    facility_map_source_url: str | None = None
    photo_misses: dict[str, str] = Field(default_factory=dict)


def facility_map_url(provider_id: int, raw: object) -> str | None:
    """Resolve the grid map on a verified deployment-specific asset host."""
    if (
        not isinstance(raw, str)
        or (asset_root := _GRID_MAP_HOSTS.get(provider_id)) is None
    ):
        return None
    path = unquote(raw.strip())
    enterprise = _ENTERPRISES[provider_id]
    if not re.fullmatch(
        rf"{enterprise}/Facilities/[a-zA-Z0-9 _().-]+\.(?i:jpe?g|png|webp)", path
    ):
        return None
    filename = path.rsplit("/", 1)[-1].lower()
    if filename.startswith(("no_place_template.", "no-image.", "nomapimage.")):
        return None
    return f"{asset_root}/{quote(path)}"


class ParkInformation(BaseModel):
    """Require the supported response fields before replacing a cached snapshot."""

    PlaceId: int
    Website: str | None
    ParkHeadquartersHours: str | None
    DayUseParkHours: str | None
    BackCountyTrailCampOfficeHours: str | None
    TrailerMaxLength: str | int | None
    CamperMotorHomeMaxLength: str | int | None
    DisplayMaxTrailerLengthOnWeb: bool


def _value(value: str | int | None) -> str | None:
    """Discard source placeholders without inventing hours or measurement units."""
    if value is None:
        return None
    text = str(value).strip()
    return (
        text
        if text.lower()
        not in {"", "0", "0.0", "not available", "n/a", "none", "unknown"}
        else None
    )


async def _image_exists(provider: "UseDirectProvider", url: str) -> bool:
    """Read only an image prefix, never following a different asset destination."""
    async with provider.async_client.stream(
        "GET", url, headers=provider.headers, timeout=15.0, follow_redirects=False
    ) as response:
        if response.status_code in {404, 410}:
            return False
        response.raise_for_status()
        content_type = response.headers.get("Content-Type", "").split(";", 1)[0].lower()
        prefix = await anext(response.aiter_bytes(chunk_size=_IMAGE_PREFIX_BYTES), b"")
        valid = (
            (content_type == "image/jpeg" and prefix.startswith(b"\xff\xd8\xff"))
            or (content_type == "image/png" and prefix.startswith(b"\x89PNG\r\n\x1a\n"))
            or (
                content_type == "image/webp"
                and prefix.startswith(b"RIFF")
                and prefix[8:12] == b"WEBP"
            )
        )
        if not valid:
            raise ValueError("UseDirect returned invalid destination image content")
        return True


def _park_facts(details: DestinationDetails, information: ParkInformation) -> None:
    """Populate supported park facts without guessing placeholder values or units."""
    website = public_url(information.Website or "")
    if website is not None:
        details.links = [DestinationLink(label="Official park website", url=website)]
    for label, raw in (
        ("Park office", information.ParkHeadquartersHours),
        ("Day use", information.DayUseParkHours),
        ("Backcountry office", information.BackCountyTrailCampOfficeHours),
    ):
        if value := _value(raw):
            details.hours.append(DestinationFact(label=label, value=value))
    if information.DisplayMaxTrailerLengthOnWeb:
        for label, raw_limit in (
            ("Maximum trailer length", information.TrailerMaxLength),
            (
                "Maximum camper/motorhome length",
                information.CamperMotorHomeMaxLength,
            ),
        ):
            if value := _value(raw_limit):
                details.vehicle_limits.append(DestinationFact(label=label, value=value))


async def _refresh_media(
    provider: "UseDirectProvider",
    destination: Destination,
    legacy_url: str,
    source_url: str,
    candidate: str | None,
) -> UseDirectDetails:
    """Refresh the photo cache and publish a known map independently."""
    now = datetime.now(tz=timezone.utc)
    previous_misses = destination.previous_details.get("photo_misses")
    expires = (
        previous_misses.get(legacy_url) if isinstance(previous_misses, dict) else None
    )
    details = UseDirectDetails(source_url=source_url, fetched_at=now)
    if candidate:
        details.links = [
            DestinationLink(label="Provider campground map", url=candidate)
        ]
    try:
        if isinstance(expires, str) and expires > now.isoformat():
            details.photo_misses[legacy_url] = expires
        elif await _image_exists(provider, legacy_url):
            details.photos = [
                DestinationPhoto(url=legacy_url, source_url=source_url, is_primary=True)
            ]
        else:
            details.photo_misses[legacy_url] = (now + _IMAGE_MISS_FRESHNESS).isoformat()
    except Exception:
        if not candidate:
            raise
        # Publish the API-supplied map while leaving the photo due for retry.
        if destination.previous_details:
            details.photos = DestinationDetails.model_validate(
                destination.previous_details
            ).photos
        logger.warning(
            "UseDirect photo probe failed; campground map retained",
            provider_id=provider.provider.id,
            campground_id=destination.id,
        )
    else:
        details.facility_map_source_url = candidate
    return details


async def fetch_details(
    provider: "UseDirectProvider", destination: Destination
) -> DestinationDetails | None:
    """Fetch one destination's own photo and supported park-level practical facts."""
    enterprise = _ENTERPRISES.get(provider.provider.id)
    if enterprise is None or destination.entity_type not in {
        "campground",
        "recreation_area",
    }:
        return None
    if not re.fullmatch(r"[0-9]+", destination.id):
        raise ValueError("UseDirect enrichment requires a numeric destination ID")
    if destination.entity_type == "recreation_area":
        source_url = provider.get_rec_area_url(destination.id)
        folder = "Place"
        response = await provider._request(
            "GET", f"fd/placeinfo/additional-place-info/{destination.id}"
        )
        information = ParkInformation.model_validate_json(response.content)
        if information.PlaceId != int(destination.id):
            raise ValueError("UseDirect returned another park's information")
    else:
        source_url = provider.get_campground_url(
            destination.id, rec_area_id=destination.recreation_area_id
        )
        folder = "Facility"
        information = None
    legacy_url = (
        f"{provider.booking_url.rstrip('/')}/images/{enterprise}/ParkImages/"
        f"{folder}/{destination.id}.jpg"
    )
    candidate = destination.facility_map_url if folder == "Facility" else None
    details = await _refresh_media(
        provider, destination, legacy_url, source_url, candidate
    )
    if information is not None:
        _park_facts(details, information)
    return details


def max_vehicle_length(values: Iterable[object]) -> int | None:
    """Return the largest parseable published UseDirect vehicle limit."""
    return max(
        (
            length
            for value in values
            if isinstance(value, (str, int, float))
            if (length := parse_vehicle_length_feet(value)) is not None
        ),
        default=None,
    )


async def enrich_metadata(provider: "UseDirectProvider") -> None:
    """Refresh a bounded stale destination batch independently of catalog ingestion."""
    updated = False

    async def apply_park_limits(
        destination: Destination, details: DestinationDetails
    ) -> None:
        nonlocal updated
        if destination.entity_type != "recreation_area":
            return
        max_len = max_vehicle_length(fact.value for fact in details.vehicle_limits)
        async with db.get_session() as session:
            async with session.begin():
                await session.execute(
                    update(Campground)
                    .where(
                        Campground.provider_id == provider.provider.id,
                        Campground.recreation_area_id == destination.id,
                        Campground.enabled.is_(True),
                        Campground.reservable.is_(True),
                    )
                    .values(max_rv_length=max_len)
                )
        updated = True

    await refresh_destinations(
        provider_id=provider.provider.id,
        fetch=partial(fetch_details, provider),
        on_details=apply_park_limits,
    )
    if updated:
        async with db.get_session() as session:
            async with session.begin():
                await provider.populate_search_table(session, commit=False)
