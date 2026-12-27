"""Translate GoingToCamp catalog media and localized visitor information."""

import re
from datetime import datetime
from typing import Any
from urllib.parse import urlsplit

from camply.providers.details import (
    MAX_PHOTOS,
    DestinationDetails,
    DestinationLink,
    DestinationPhoto,
    public_url,
)
from camply.providers.going_to_camp.models.metadata import (
    ResourceLocation,
    TransactionLocation,
    preferred_localized,
)


def catalog_details(
    location: ResourceLocation | TransactionLocation,
    source_url: str,
    fetched_at: datetime,
) -> dict[str, Any] | None:
    """Keep media on the deployment's own image origin and retain localized details."""
    origin = urlsplit(source_url).netloc
    photos: list[DestinationPhoto] = []
    seen: set[str] = set()
    for entry in location.photos if isinstance(location.photos, list) else ():
        rendition = entry.get("photoUrlResult") if isinstance(entry, dict) else None
        if not isinstance(rendition, dict):
            continue
        for raw in (rendition.get("avifUrl"), rendition.get("url")):
            if not isinstance(raw, str) or not (url := public_url(raw)):
                continue
            parsed = urlsplit(url)
            if (
                parsed.scheme == "https"
                and parsed.netloc == origin
                and re.fullmatch(
                    r"/images/[a-fA-F0-9-]{36}\.(?:jpe?g|png|webp|avif)", parsed.path
                )
                and not parsed.query
                and not parsed.fragment
            ):
                if url not in seen:
                    photos.append(
                        DestinationPhoto(
                            url=url, source_url=source_url, is_primary=not photos
                        )
                    )
                    seen.add(url)
                break
        if len(photos) == MAX_PHOTOS:
            break

    text = preferred_localized(location.localizedValues)
    directions = (
        text.drivingDirections.strip() if text and text.drivingDirections else None
    )
    website = (
        (public_url(text.website) or public_url(text.websiteUrl)) if text else None
    )
    if not (photos or directions or website):
        return None
    return DestinationDetails(
        source_url=source_url,
        fetched_at=fetched_at,
        photos=photos,
        directions=directions or None,
        links=[DestinationLink(label="Official website", url=website)]
        if website
        else [],
    ).model_dump(mode="json")
