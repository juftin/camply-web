"""Configure Rich CLI logging and log discovery and availability in classic camply style."""

import asyncio
import json
import logging
import os
import sys
from collections.abc import Mapping, Sequence
from datetime import date
from typing import TYPE_CHECKING
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from zoneinfo import ZoneInfo

import click
import rich.traceback
from rich.console import Console
from rich.logging import RichHandler
from rich.measure import Measurement
from rich.text import Text

from camply.__about__ import __version__
from camply.cli.discovery import DISPLAY_LIMIT, identity_key
from camply.providers.dto import (
    OfferingDescriptor,
    OfferingKind,
    OfferingSearchResult,
    ProviderSearchResult,
    SearchEntityType,
)

if TYPE_CHECKING:
    from camply.core.offerings import OfferingAvailability
    from camply.core.search import AvailabilityStay, CampsiteCatalogEntry
    from camply.db.models import Provider
    from camply.providers.base import BaseProvider

CAMPLY_LOG_LEVEL = logging.INFO + 1
logging.addLevelName(CAMPLY_LOG_LEVEL, "CAMPLY")
logger = logging.getLogger("camply.cli")

_LOG_PREFIX_WIDTH = 64
_PROBE_WIDTH = 2000
_DEFAULT_HEIGHT = 25


class CamplyRichHandler(RichHandler):
    """Rich logging handler that styles custom CAMPLY log levels and prevents truncation."""

    def get_level_text(self, record: logging.LogRecord) -> Text:
        """Render the custom CAMPLY level with standard Rich info styling."""
        if record.levelno == CAMPLY_LOG_LEVEL:
            return Text.styled(record.levelname.ljust(8), "logging.level.info")
        return super().get_level_text(record)

    def emit(self, record: logging.LogRecord) -> None:
        """Ensure non-interactive logs are not wrapped or truncated at 80 columns."""
        renderable = self.render_message(record, self.format(record))
        probe = self.console.options.update_width(_PROBE_WIDTH)
        needed = (
            Measurement.get(self.console, probe, renderable).maximum + _LOG_PREFIX_WIDTH
        )
        old_width, old_height = self.console._width, self.console._height
        if (
            not self.console.is_terminal or self.console.is_dumb_terminal
        ) and self.console.width < needed:
            self.console._width = needed
            self.console._height = old_height or _DEFAULT_HEIGHT
        try:
            super().emit(record)
        finally:
            if not self.console.record:
                self.console._width, self.console._height = old_width, old_height


def log_camply(message: str, *args: object) -> None:
    """Log a message at the custom CAMPLY notification level."""
    logger.log(CAMPLY_LOG_LEVEL, message, *args)


def set_up_logging(*, debug: bool = False, stderr_only: bool = False) -> logging.Logger:
    """Configure Rich (or Python) CLI logging with stdout/stderr stream separation."""
    if debug:
        log_level: int = logging.DEBUG
    else:
        env_level = os.environ.get("LOG_LEVEL", "INFO").strip().upper()
        resolved = getattr(logging, env_level, logging.INFO)
        log_level = (
            resolved
            if isinstance(resolved, int) and resolved > logging.DEBUG
            else logging.INFO
        )
    handler_mode = os.environ.get("CAMPLY_LOG_HANDLER", "rich").strip().lower()
    if handler_mode == "python":
        formatter: logging.Formatter = logging.Formatter(
            "%(asctime)s [%(levelname)8s]: %(message)s"
        )
        stdout_handler: logging.Handler = logging.StreamHandler(sys.stdout)
        stderr_handler: logging.Handler = logging.StreamHandler(sys.stderr)
        stdout_handler.setLevel(log_level)
        stderr_handler.setLevel(log_level)
    else:
        formatter = logging.Formatter(datefmt="[%Y-%m-%d %H:%M:%S]", fmt="%(message)s")
        stdout_handler = CamplyRichHandler(
            level=log_level,
            console=Console(stderr=False),
            rich_tracebacks=True,
            omit_repeated_times=False,
            show_path=False,
        )
        stderr_handler = CamplyRichHandler(
            level=log_level,
            console=Console(stderr=True),
            rich_tracebacks=True,
            omit_repeated_times=False,
            show_path=False,
        )
    stdout_handler.setFormatter(formatter)
    stderr_handler.setFormatter(formatter)
    if stderr_only:
        logger.handlers = [stderr_handler]
    else:
        stdout_handler.addFilter(
            lambda record: record.levelno in (logging.INFO, CAMPLY_LOG_LEVEL)
        )
        stderr_handler.addFilter(
            lambda record: record.levelno not in (logging.INFO, CAMPLY_LOG_LEVEL)
        )
        logger.handlers = [stdout_handler, stderr_handler]
    logger.setLevel(log_level)
    logger.propagate = False
    rich.traceback.install(show_locals=False, suppress=[click, asyncio])
    log_camply("camply, the campsite finder ⛺️")
    if debug:
        logger.debug("Setting up camply debugging")
        logger.debug("Camply Version: %s", __version__)
        logger.debug("Python Version: %s", sys.version.split(" ")[0])
        logger.debug("Platform: %s", sys.platform)
    return logger


def diagnostic(
    message: str,
    debug: bool,
    *,
    provider: str | None = None,
    stderr_only: bool = False,
) -> None:
    """Initialize CLI logging, announce the selected provider and emit debug diagnostics."""
    set_up_logging(debug=debug, stderr_only=stderr_only)
    if provider is not None:
        logger.info('Using Camply Provider: "%s"', provider)
    logger.debug("Debug: %s", message)


def _format_recreation_area_name(
    name: str | None, state: str | None, country: str | None = None
) -> str:
    """Format a recreation-area name with state or country suffix like classic camply."""
    area = name or ""
    location = state or country or ""
    if area and location:
        return f"{area}, {location}"
    return area or location


def format_recreation_area_log(result: ProviderSearchResult) -> str:
    """Format a recreation-area search result in classic camply log style."""
    area = _format_recreation_area_name(
        result.recreation_area_name, result.state, result.country
    )
    return f"⛰  {area} (#{result.recreation_area_id})"


def format_campground_log(result: ProviderSearchResult) -> str:
    """Format a campground search result in classic camply log style."""
    area = _format_recreation_area_name(
        result.recreation_area_name, result.state, result.country
    )
    if result.recreation_area_id is not None:
        prefix = f"⛰  {area} (#{result.recreation_area_id}) - "
    elif area:
        prefix = f"⛰  {area} - "
    else:
        prefix = ""
    return f"{prefix}🏕  {result.campground_name} (#{result.campground_id})"


def _format_filter_capabilities(provider_class: type["BaseProvider"]) -> str:
    """Describe site-attribute filters supported by a provider."""
    caps = provider_class.filter_capabilities
    supported: list[str] = []
    if caps.preferred_types:
        supported.append("campsite type")
    if caps.require_electric:
        supported.append("electric hookup")
    if caps.require_accessible:
        supported.append("ADA accessibility")
    if caps.min_rv_length:
        supported.append("RV length")
    return f"filters: {', '.join(supported)}" if supported else "filters: none"


def _format_offering_capabilities(provider_class: type["BaseProvider"]) -> str:
    """Describe non-camping offering capabilities supported by a provider."""
    caps = provider_class.offering_capabilities
    supported: list[str] = []
    if caps.wilderness_permits:
        supported.append("permits")
    if caps.scheduled_tours:
        supported.append("tours")
    return "; ".join(supported)


def render_providers(
    entries: Mapping[str, tuple[type["BaseProvider"], "Provider"]],
) -> None:
    """Log supported camping providers and capabilities in classic camply style."""
    logger.info("camply currently supports %s providers:", len(entries))
    for name, (provider_class, identity) in entries.items():
        areas = (
            "no recreation-area catalog"
            if name == "ReserveAmerica"
            else "recreation-area discovery"
        )
        filters = _format_filter_capabilities(provider_class)
        offerings = _format_offering_capabilities(provider_class)
        extra = f"; {offerings}" if offerings else ""
        logger.info(
            '    "%s":    %s (%s; campground discovery; campground availability; %s%s)',
            name,
            identity.name,
            areas,
            filters,
            extra,
        )


def render_discovery(
    results: Sequence[ProviderSearchResult],
    *,
    empty: str,
    limit: int = DISPLAY_LIMIT,
) -> None:
    """Log unique discovery results in classic camply style and report truncation."""
    ordered = sorted(
        {identity_key(result): result for result in results}.values(),
        key=identity_key,
    )
    if not ordered:
        logger.info(empty)
        return
    displayed = ordered[:limit]
    is_rec_area = all(
        result.entity_type == SearchEntityType.RECREATION_AREA for result in displayed
    )
    if is_rec_area:
        logger.info("%s recreation areas found.", len(displayed))
        for result in displayed:
            logger.info(format_recreation_area_log(result))
    else:
        logger.info("%s Matching Campgrounds Found", len(displayed))
        for result in displayed:
            logger.info(format_campground_log(result))
    if len(ordered) > limit:
        logger.warning(
            "Showing %s results; more results exist. Narrow --search or --state.",
            limit,
        )


def stay_booking_url(stay: "AvailabilityStay") -> str:
    """Resolve a direct campsite booking URL with stay dates when using Recreation.gov."""
    parsed = urlsplit(stay.booking_url)
    if parsed.netloc not in {"www.recreation.gov", "recreation.gov"}:
        return stay.booking_url
    if parsed.path.startswith("/camping/campgrounds/"):
        path = f"/camping/campsites/{stay.campsite_id}"
    elif parsed.path.startswith("/camping/campsites/"):
        path = parsed.path
    else:
        return stay.booking_url
    query = dict(parse_qsl(parsed.query))
    query.update(
        {
            "startDate": stay.arrival.isoformat(),
            "endDate": stay.checkout.isoformat(),
        }
    )
    return urlunsplit(("https", parsed.netloc, path, urlencode(query), ""))


_stay_booking_url = stay_booking_url


def render_stays(stays: list["AvailabilityStay"]) -> None:
    """Log qualifying stays grouped by arrival date and campground in classic camply style."""
    emoji = "⛺️" if stays else "❌"
    logger.info(
        "%s%s Reservable Campsites Matching Search Preferences",
        f"{emoji} " * 4,
        len(stays),
    )
    if not stays:
        logger.info("No matching campsite stays found in this check.")
        return
    by_arrival: dict[date, list[AvailabilityStay]] = {}
    for stay in sorted(
        stays,
        key=lambda item: (
            item.arrival,
            item.campground.recreation_area_name or "",
            item.campground.campground_name,
            (item.checkout - item.arrival).days,
            item.campsite_id,
        ),
    ):
        by_arrival.setdefault(stay.arrival, []).append(stay)
    for arrival, date_stays in by_arrival.items():
        logger.info(
            "📅 %s 🏕  %s sites",
            arrival.strftime("%a, %B %d"),
            len(date_stays),
        )
        by_location: dict[tuple[str, str], list[AvailabilityStay]] = {}
        for stay in date_stays:
            target = stay.campground
            rec_area = _format_recreation_area_name(
                target.recreation_area_name, target.state, target.country
            )
            by_location.setdefault((rec_area, target.campground_name), []).append(stay)
        for (rec_area, campground_name), campground_stays in by_location.items():
            location_label = (
                f"{rec_area}  🏕  {campground_name}"
                if rec_area
                else f"🏕  {campground_name}"
            )
            logger.info(
                "\t⛰️  %s: ⛺ %s sites",
                location_label,
                len(campground_stays),
            )
            by_nights: dict[int, set[str]] = {}
            for stay in campground_stays:
                nights = (stay.checkout - stay.arrival).days
                url = _stay_booking_url(stay)
                if url:
                    by_nights.setdefault(nights, set()).add(url)
            for nights, urls in sorted(by_nights.items()):
                suffix = "s" if nights > 1 else ""
                for url in sorted(urls):
                    logger.info("\t\t🔗 %s (%s night%s)", url, nights, suffix)


def render_providers_json(
    entries: Mapping[str, tuple[type["BaseProvider"], "Provider"]],
) -> None:
    """Emit supported camping providers and filter capabilities as JSON on stdout."""
    payload = [
        {
            "name": name,
            "display_name": identity.name,
            "provider_id": identity.id,
            "url": identity.url,
            "recreation_area_discovery": name != "ReserveAmerica",
            "filter_capabilities": {
                "preferred_types": provider_class.filter_capabilities.preferred_types,
                "require_electric": provider_class.filter_capabilities.require_electric,
                "require_accessible": provider_class.filter_capabilities.require_accessible,
                "min_rv_length": provider_class.filter_capabilities.min_rv_length,
            },
            "offering_capabilities": {
                "wilderness_permits": provider_class.offering_capabilities.wilderness_permits,
                "scheduled_tours": provider_class.offering_capabilities.scheduled_tours,
            },
        }
        for name, (provider_class, identity) in entries.items()
    ]
    click.echo(json.dumps(payload, indent=2))


def render_discovery_json(
    results: Sequence[ProviderSearchResult],
    *,
    limit: int = DISPLAY_LIMIT,
) -> None:
    """Emit unique discovery results as JSON on stdout and log truncation to stderr."""
    ordered = sorted(
        {identity_key(result): result for result in results}.values(),
        key=identity_key,
    )
    displayed = ordered[:limit]
    if len(ordered) > limit:
        logger.warning(
            "Showing %s results; more results exist. Narrow --search or --state.",
            limit,
        )
    click.echo(
        json.dumps([item.model_dump(mode="json") for item in displayed], indent=2)
    )


def serialize_stays(
    stays: Sequence["AvailabilityStay"],
) -> list[dict[str, str | int | None]]:
    """Represent stays with the existing CLI JSON fields."""
    return [
        {
            "provider_id": stay.campground.provider_id,
            "provider_name": stay.campground.provider_name,
            "recreation_area_id": stay.campground.recreation_area_id,
            "recreation_area_name": stay.campground.recreation_area_name,
            "campground_id": stay.campground.campground_id,
            "campground_name": stay.campground.campground_name,
            "campsite_id": stay.campsite_id,
            "campsite_name": stay.campsite_name,
            "arrival": stay.arrival.isoformat(),
            "checkout": stay.checkout.isoformat(),
            "nights": (stay.checkout - stay.arrival).days,
            "booking_url": stay_booking_url(stay),
        }
        for stay in stays
    ]


def render_stays_json(stays: Sequence["AvailabilityStay"]) -> None:
    """Emit qualifying stays as a JSON array on stdout."""
    click.echo(json.dumps(serialize_stays(stays), indent=2))


def _format_site_badges(entry: "CampsiteCatalogEntry") -> str:
    """Summarize key site capabilities concisely for terminal catalog output."""
    parts = [entry.campsite_type.value]
    if entry.is_electric:
        parts.append("Electric")
    if entry.is_accessible:
        parts.append("ADA")
    if entry.max_vehicle_length is not None:
        parts.append(f"Max {entry.max_vehicle_length}ft")
    if entry.loop:
        parts.append(f"Loop: {entry.loop}")
    return f"[{', '.join(parts)}]"


def render_campsite_catalog(
    entries: Sequence["CampsiteCatalogEntry"],
    *,
    limit: int = DISPLAY_LIMIT,
) -> None:
    """Log campsite catalog entries grouped by campground in classic camply style."""
    if not entries:
        logger.info("No matching campsites found for these selectors and filters.")
        return
    displayed = list(entries[:limit])
    logger.info("%s Matching Campsites Found", len(displayed))
    grouped: dict[tuple[int, str], list[CampsiteCatalogEntry]] = {}
    for entry in displayed:
        grouped.setdefault(
            (entry.campground.provider_id, entry.campground.campground_id), []
        ).append(entry)
    for sites in grouped.values():
        logger.info(format_campground_log(sites[0].campground))
        for site in sites:
            logger.info(
                "\t⛺ %s (#%s) %s",
                site.campsite_name,
                site.campsite_id,
                _format_site_badges(site),
            )
    if len(entries) > limit:
        logger.warning(
            "Showing %s results; more campsites exist. Pass --limit or narrow filters.",
            limit,
        )


def serialize_campsite_catalog(
    entries: Sequence["CampsiteCatalogEntry"],
) -> list[dict[str, object]]:
    """Represent campsite catalog entries as JSON-ready dictionaries."""
    return [
        {
            "provider_id": entry.campground.provider_id,
            "provider_name": entry.campground.provider_name,
            "recreation_area_id": entry.campground.recreation_area_id,
            "recreation_area_name": entry.campground.recreation_area_name,
            "campground_id": entry.campground.campground_id,
            "campground_name": entry.campground.campground_name,
            "campsite_id": entry.campsite_id,
            "campsite_name": entry.campsite_name,
            "campsite_type": entry.campsite_type.value,
            "capacity": entry.capacity,
            "is_electric": entry.is_electric,
            "is_accessible": entry.is_accessible,
            "max_vehicle_length": entry.max_vehicle_length,
            "permitted_equipment": list(entry.permitted_equipment),
            "loop": entry.loop,
            "booking_url": entry.booking_url,
        }
        for entry in entries
    ]


def render_campsite_catalog_json(
    entries: Sequence["CampsiteCatalogEntry"],
    *,
    limit: int = DISPLAY_LIMIT,
) -> None:
    """Emit campsite catalog entries as JSON on stdout and log truncation to stderr."""
    displayed = entries[:limit]
    if len(entries) > limit:
        logger.warning(
            "Showing %s results; more campsites exist. Pass --limit or narrow filters.",
            limit,
        )
    click.echo(json.dumps(serialize_campsite_catalog(displayed), indent=2))


def _offering_search_sort_key(
    item: OfferingSearchResult,
) -> tuple[int, str, str, str, str]:
    """Order offering search results deterministically by provider, parent, name, and ID."""
    return (
        item.provider_id,
        item.kind,
        (item.facility_name or "").casefold(),
        item.name.casefold(),
        item.offering_id,
    )


def _format_offering_search_line(item: OfferingSearchResult) -> str:
    """Format one permit facility or scheduled tour search result for terminal output."""
    icon = "🥾" if item.kind == "wilderness_permit" else "🎟 "
    location = item.state or item.country or ""
    suffix = f", {location}" if location else ""
    if item.kind == "wilderness_permit":
        parent = (
            f"{item.recreation_area_name} - "
            if item.recreation_area_name and item.recreation_area_name != item.name
            else ""
        )
    else:
        parent = (
            f"{item.facility_name} (#{item.facility_id}) - "
            if item.facility_name
            and item.facility_name != item.name
            and item.facility_id
            else ""
        )
    return f"{icon} {parent}{item.name}{suffix} (#{item.offering_id})"


def render_offering_search(
    results: Sequence[OfferingSearchResult],
    *,
    kind: OfferingKind,
    empty: str,
    limit: int = DISPLAY_LIMIT,
) -> None:
    """Log unique permit or tour discovery results and warn when truncated."""
    ordered = sorted(
        {
            (item.provider_id, item.kind, item.offering_id): item for item in results
        }.values(),
        key=_offering_search_sort_key,
    )
    if not ordered:
        logger.info(empty)
        return
    displayed = ordered[:limit]
    noun = "Permits" if kind == "wilderness_permit" else "Tours"
    logger.info("%s Matching %s Found", len(displayed), noun)
    for item in displayed:
        logger.info(_format_offering_search_line(item))
    if len(ordered) > limit:
        logger.warning(
            "Showing %s results; more results exist. Narrow --search or --state.",
            limit,
        )


def render_offering_search_json(
    results: Sequence[OfferingSearchResult],
    *,
    limit: int = DISPLAY_LIMIT,
) -> None:
    """Emit unique permit or tour discovery results as JSON on stdout."""
    ordered = sorted(
        {
            (item.provider_id, item.kind, item.offering_id): item for item in results
        }.values(),
        key=_offering_search_sort_key,
    )
    displayed = ordered[:limit]
    if len(ordered) > limit:
        logger.warning(
            "Showing %s results; more results exist. Narrow --search or --state.",
            limit,
        )
    click.echo(
        json.dumps([item.model_dump(mode="json") for item in displayed], indent=2)
    )


def _division_badges(division: OfferingDescriptor) -> str:
    """Summarize monitoring status and party limit for a permit division."""
    if not division.active or (
        division.monitorable is not True and not division.check_dates
    ):
        status = "not monitorable"
    elif division.monitorable is True:
        status = "monitorable"
    else:
        status = "check dates"
    parts = [status]
    if division.party_limit is not None:
        parts.append(f"max {division.party_limit} people")
    return f"[{', '.join(parts)}]"


def render_permit_divisions(
    divisions: Sequence[OfferingDescriptor],
    *,
    limit: int = DISPLAY_LIMIT,
) -> None:
    """Log permit divisions grouped by permit facility with monitoring badges."""
    if not divisions:
        logger.info("No matching permit divisions found for these selectors.")
        return
    displayed = list(divisions[:limit])
    logger.info("%s Matching Permit Divisions Found", len(displayed))
    grouped: dict[tuple[int, str], list[OfferingDescriptor]] = {}
    for item in displayed:
        grouped.setdefault((item.provider_id, item.facility_id), []).append(item)
    for items in grouped.values():
        first = items[0]
        logger.info(
            "🥾 %s (#%s) [%s]", first.facility_name, first.facility_id, first.timezone
        )
        for division in items:
            logger.info(
                "\t📍 %s (#%s) %s",
                division.name,
                division.offering_id,
                _division_badges(division),
            )
    if len(divisions) > limit:
        logger.warning(
            "Showing %s results; more divisions exist. Pass --limit or narrow --search.",
            limit,
        )


def render_offering_descriptors_json(
    descriptors: Sequence[OfferingDescriptor],
    *,
    limit: int = DISPLAY_LIMIT,
) -> None:
    """Emit offering descriptors as JSON on stdout and log truncation to stderr."""
    displayed = descriptors[:limit]
    if len(descriptors) > limit:
        logger.warning(
            "Showing %s results; more results exist. Pass --limit or narrow --search.",
            limit,
        )
    click.echo(
        json.dumps([item.model_dump(mode="json") for item in displayed], indent=2)
    )


def _format_local_time(item: "OfferingAvailability") -> str:
    """Format a tour departure time in the offering's local time zone."""
    if item.starts_at is None:
        return ""
    local_dt = item.starts_at.astimezone(ZoneInfo(item.offering.timezone))
    return local_dt.strftime("%I:%M %p %Z").lstrip("0")


def render_offerings(
    openings: Sequence["OfferingAvailability"],
    *,
    kind: OfferingKind,
) -> None:
    """Log matching permit dates or tour departures grouped by date and offering."""
    label = "Permits" if kind == "wilderness_permit" else "Tours"
    icon = "🥾" if kind == "wilderness_permit" else "🎟 "
    badge = icon if openings else "❌"
    logger.info(
        "%s%s Available %s Matching Search Preferences",
        f"{badge} " * 4,
        len(openings),
        label,
    )
    if not openings:
        noun = "permit" if kind == "wilderness_permit" else "tour"
        logger.info("No matching %s openings found in this check.", noun)
        return
    by_date: dict[date, list[OfferingAvailability]] = {}
    for item in openings:
        by_date.setdefault(item.local_date, []).append(item)
    for local_date, date_items in by_date.items():
        logger.info(
            "📅 %s %s %s openings",
            local_date.strftime("%a, %B %d"),
            icon,
            len(date_items),
        )
        by_offering: dict[tuple[str, str, str, str], list[OfferingAvailability]] = {}
        for item in date_items:
            by_offering.setdefault(
                (
                    item.offering.facility_id,
                    item.offering.facility_name,
                    item.offering.offering_id,
                    item.offering.name,
                ),
                [],
            ).append(item)
        for (
            _,
            facility_name,
            offering_id,
            offering_name,
        ), items in by_offering.items():
            logger.info(
                "\t%s %s — %s (#%s)", icon, facility_name, offering_name, offering_id
            )
            for item in items:
                time_label = _format_local_time(item)
                time_part = f"{time_label} · " if time_label else ""
                logger.info(
                    "\t\t🔗 %s%s %s remaining — %s",
                    time_part,
                    item.remaining,
                    item.unit,
                    item.booking_url,
                )


def serialize_offerings(
    openings: Sequence["OfferingAvailability"],
) -> list[dict[str, object]]:
    """Represent permit and tour openings as JSON-ready dictionaries."""
    results: list[dict[str, object]] = []
    for item in openings:
        tz = ZoneInfo(item.offering.timezone)
        local_start = (
            item.starts_at.astimezone(tz).isoformat()
            if item.starts_at is not None
            else None
        )
        local_close = (
            item.closes_at.astimezone(tz).isoformat()
            if item.closes_at is not None
            else None
        )
        results.append(
            {
                "provider_id": item.offering.provider_id,
                "provider_name": item.offering.provider_name,
                "kind": item.offering.kind,
                "facility_id": item.offering.facility_id,
                "facility_name": item.offering.facility_name,
                "offering_id": item.offering.offering_id,
                "offering_name": item.offering.name,
                "opening_id": item.opening_id,
                "local_date": item.local_date.isoformat(),
                "timezone": item.offering.timezone,
                "starts_at": local_start,
                "closes_at": local_close,
                "remaining": item.remaining,
                "unit": item.unit,
                "booking_url": item.booking_url,
            }
        )
    return results


def render_offerings_json(openings: Sequence["OfferingAvailability"]) -> None:
    """Emit qualifying permit or tour openings as a JSON array on stdout."""
    click.echo(json.dumps(serialize_offerings(openings), indent=2))
