"""Run named, independently scheduled campsite, permit, and tour searches."""

import asyncio
import json
from collections.abc import Sequence
from pathlib import Path
from typing import Literal, TypedDict

import click

from camply.cli.discovery import resolve_targets
from camply.cli.execution import run
from camply.cli.notifications import (
    OfferingDeduplicationState,
    StayDeduplicationState,
    send_offering_notifications,
    send_stay_notifications,
)
from camply.cli.output import (
    diagnostic,
    logger,
    render_offerings,
    render_stays,
    serialize_offerings,
    serialize_stays,
)
from camply.cli.yaml_config import (
    ConfigError,
    PreparedBatchSearch,
    PreparedOfferingSearch,
    PreparedPermitSearch,
    PreparedSearch,
    prepare_searches,
)
from camply.core.offerings import (
    OfferingAvailability,
    OfferingValidationError,
    check_offering_availability,
    has_any_unexpired_utc_date,
    has_remaining_offering_dates,
    resolve_permit_targets,
    resolve_tour_targets,
)
from camply.core.search import (
    AvailabilityStay,
    check_availability,
    has_remaining_stays,
)
from camply.providers.base import BaseProvider
from camply.providers.dto import CampgroundSearchResult, OfferingDescriptor


class SearchOutcome(TypedDict):
    """One single-pass campsite result in configuration order."""

    name: str
    provider: str
    status: Literal["ok", "error"]
    stays: list[dict[str, str | int | None]]


class OfferingSearchOutcome(TypedDict):
    """One single-pass permit or tour result in configuration order."""

    name: str
    type: Literal["permit", "tour"]
    provider: str
    status: Literal["ok", "error"]
    openings: list[dict[str, object]]


BatchOutcome = SearchOutcome | OfferingSearchOutcome


def _outcome(
    search: PreparedSearch,
    status: Literal["ok", "error"],
    stays: list[AvailabilityStay],
    *,
    json_output: bool,
) -> SearchOutcome:
    """Build one search outcome entry in configuration order."""
    return {
        "name": search.name,
        "provider": search.provider_name,
        "status": status,
        "stays": serialize_stays(stays) if json_output else [],
    }


def _log_startup_warnings(search: PreparedSearch) -> None:
    """Emit per-search target-precedence and clamped-date warnings once."""
    if search.areas and search.campgrounds:
        logger.warning(
            "%s: explicit campgrounds take precedence over recreation areas.",
            search.label,
        )
    if search.request.warnings:
        logger.warning(
            "%s: past arrival dates were adjusted to today (UTC).", search.label
        )


async def _run_cycle(
    search: PreparedSearch,
    clients: dict[int, BaseProvider],
    targets: list[CampgroundSearchResult] | None,
) -> tuple[
    list[CampgroundSearchResult] | None,
    list[AvailabilityStay],
    Literal["ok", "error"],
]:
    """Resolve targets if needed and run one provider availability check."""
    try:
        provider = clients.get(search.provider_id)
        if provider is None:
            provider = search.provider_class()
            clients[search.provider_id] = provider
        if targets is None:
            targets = await resolve_targets(provider, search.areas, search.campgrounds)
        stays = await check_availability(provider, targets, search.request)
    except Exception as exc:
        logger.error(
            "%s: Provider check failed (%s). Check target IDs and provider connectivity.",
            search.label,
            type(exc).__name__,
        )
        return targets, [], "error"
    return targets, stays, "ok"


async def _watch(
    search: PreparedSearch,
    clients: dict[int, BaseProvider],
    *,
    once: bool,
    stop_on_match: bool,
    json_output: bool,
) -> SearchOutcome:
    state = StayDeduplicationState.load(search.state_file, label=search.label)
    targets: list[CampgroundSearchResult] | None = None
    effective_stop = stop_on_match or search.stop_on_match
    _log_startup_warnings(search)
    while True:
        if not once and not has_remaining_stays(search.request):
            logger.info(
                "%s: All requested booking dates have passed; stopping search.",
                search.label,
            )
            return _outcome(search, "ok", [], json_output=False)
        targets, stays, status = await _run_cycle(search, clients, targets)
        if status == "ok":
            if not json_output:
                logger.info("%s", search.label)
                render_stays(stays)
            new_stays = state.record_cycle(stays)
            await send_stay_notifications(
                search.notifications,
                new_stays,
                label=search.label,
                max_notifications=search.max_notifications,
            )
            if effective_stop and stays and not once:
                logger.info(
                    "%s: Match found; stopping search (--stop-on-match).",
                    search.label,
                )
                return _outcome(search, status, [], json_output=False)
        if once:
            return _outcome(search, status, stays, json_output=json_output)
        if not has_remaining_stays(search.request):
            logger.info(
                "%s: All requested booking dates have passed; stopping search.",
                search.label,
            )
            return _outcome(search, "ok", [], json_output=False)
        await asyncio.sleep(min(search.interval_seconds, 2**53))


_OfferingCycleStatus = Literal["ok", "error", "permanent_error", "expired"]


def _offering_outcome(
    search: PreparedOfferingSearch,
    status: Literal["ok", "error"],
    openings: list[OfferingAvailability],
    *,
    json_output: bool,
) -> OfferingSearchOutcome:
    """Build one permit or tour outcome entry in configuration order."""
    search_type: Literal["permit", "tour"] = (
        "permit" if isinstance(search, PreparedPermitSearch) else "tour"
    )
    return {
        "name": search.name,
        "type": search_type,
        "provider": search.provider_name,
        "status": status,
        "openings": serialize_offerings(openings) if json_output else [],
    }


async def _run_offering_cycle(
    search: PreparedOfferingSearch,
    clients: dict[int, BaseProvider],
    targets: list[OfferingDescriptor] | None,
) -> tuple[
    list[OfferingDescriptor] | None,
    list[OfferingAvailability],
    _OfferingCycleStatus,
]:
    """Resolve offering targets if needed and run one provider check."""
    try:
        provider = clients.get(search.provider_id)
        if provider is None:
            provider = search.provider_class()
            clients[search.provider_id] = provider
        if targets is None:
            if isinstance(search, PreparedPermitSearch):
                targets = await resolve_permit_targets(
                    provider,
                    search.facility_id,
                    divisions=search.divisions,
                    party_size=search.request.party_size,
                )
            else:
                targets = await resolve_tour_targets(
                    provider,
                    search.tour_ids,
                    party_size=search.request.party_size,
                )
        if not has_remaining_offering_dates(targets, search.request):
            return targets, [], "expired"
        openings = await check_offering_availability(provider, targets, search.request)
    except OfferingValidationError as exc:
        logger.error("%s: %s", search.label, exc)
        return targets, [], "permanent_error"
    except Exception as exc:
        logger.error(
            "%s: Provider check failed (%s). Check offering IDs and provider connectivity.",
            search.label,
            type(exc).__name__,
        )
        return targets, [], "error"
    return targets, openings, "ok"


def _offering_expired(
    targets: list[OfferingDescriptor] | None,
    search: PreparedOfferingSearch,
) -> bool:
    """Return ``True`` when an offering watch has no remaining dates to check."""
    if targets is not None:
        return not has_remaining_offering_dates(targets, search.request)
    return not has_any_unexpired_utc_date(search.request)


async def _record_offering_cycle(
    search: PreparedOfferingSearch,
    state: OfferingDeduplicationState,
    openings: list[OfferingAvailability],
    *,
    json_output: bool,
) -> None:
    """Render, deduplicate, and notify newly observed offering openings."""
    if not json_output:
        logger.info("%s", search.label)
        render_offerings(openings, kind=search.request.kind)
    new_openings = state.record_cycle(openings)
    await send_offering_notifications(
        search.notifications,
        new_openings,
        label=search.label,
        max_notifications=search.max_notifications,
    )


async def _watch_offering(
    search: PreparedOfferingSearch,
    clients: dict[int, BaseProvider],
    *,
    once: bool,
    stop_on_match: bool,
    json_output: bool,
) -> OfferingSearchOutcome:
    """Monitor one configured permit or tour search in the foreground batch."""
    state = OfferingDeduplicationState.load(search.state_file, label=search.label)
    targets: list[OfferingDescriptor] | None = None
    effective_stop = stop_on_match or search.stop_on_match
    if search.request.warnings:
        logger.warning(
            "%s: past dates were adjusted pending offering time-zone checks.",
            search.label,
        )
    while True:
        if not once and _offering_expired(targets, search):
            logger.info(
                "%s: All requested dates have passed; stopping search.",
                search.label,
            )
            return _offering_outcome(search, "ok", [], json_output=False)
        targets, openings, status = await _run_offering_cycle(search, clients, targets)
        if status == "expired":
            log = logger.error if once else logger.info
            msg = (
                "%s: All requested dates have passed in the offering's local time zone."
                if once
                else "%s: All requested dates have passed; stopping search."
            )
            log(msg, search.label)
            return _offering_outcome(
                search, "error" if once else "ok", [], json_output=json_output and once
            )
        if status == "permanent_error":
            return _offering_outcome(search, "error", [], json_output=json_output)
        if status == "ok":
            await _record_offering_cycle(
                search, state, openings, json_output=json_output
            )
            if effective_stop and openings and not once:
                logger.info(
                    "%s: Match found; stopping search (--stop-on-match).",
                    search.label,
                )
                return _offering_outcome(search, "ok", [], json_output=False)
        if once:
            return _offering_outcome(
                search,
                "ok" if status == "ok" else "error",
                openings,
                json_output=json_output,
            )
        if _offering_expired(targets, search):
            logger.info(
                "%s: All requested dates have passed; stopping search.",
                search.label,
            )
            return _offering_outcome(search, "ok", [], json_output=False)
        await asyncio.sleep(min(search.interval_seconds, 2**53))


async def execute_batch(
    searches: Sequence[PreparedBatchSearch],
    *,
    once: bool,
    json_output: bool,
    stop_on_match: bool = False,
) -> list[BatchOutcome]:
    """Share provider clients and release them after all searches are drained."""
    clients: dict[int, BaseProvider] = {}
    tasks: list[asyncio.Task[BatchOutcome]] = [
        asyncio.create_task(
            _watch(
                search,
                clients,
                once=once,
                stop_on_match=stop_on_match,
                json_output=json_output,
            )
        )
        if isinstance(search, PreparedSearch)
        else asyncio.create_task(
            _watch_offering(
                search,
                clients,
                once=once,
                stop_on_match=stop_on_match,
                json_output=json_output,
            )
        )
        for search in searches
    ]
    try:
        return await asyncio.gather(*tasks)
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        for provider in clients.values():
            try:
                await provider.async_client.aclose()
            except Exception as exc:
                logger.warning(
                    "Could not close %s client (%s).",
                    type(provider).__name__,
                    type(exc).__name__,
                )


def run_batch(
    ctx: click.Context,
    path: Path,
    *,
    debug: bool,
    once: bool,
    json_output: bool,
    stop_on_match: bool = False,
) -> None:
    """Preflight file mode and run the foreground batch."""
    explicit = click.core.ParameterSource.COMMANDLINE
    if ctx.find_root().get_parameter_source("provider") == explicit:
        raise click.UsageError("--yaml-config cannot be combined with --provider.")
    for option in ctx.command.params:
        name = option.name
        if (
            name is not None
            and name
            not in {
                "yaml_config",
                "debug",
                "search_once",
                "stop_on_match",
                "json_output",
            }
            and ctx.get_parameter_source(name) == explicit
        ):
            raise click.UsageError(
                f"--yaml-config cannot be combined with {option.opts[0]}."
            )
    try:
        searches = prepare_searches(path)
    except ConfigError as exc:
        raise click.UsageError(str(exc)) from None

    diagnostic("Watching configured searches.", debug, stderr_only=json_output)
    results = run(
        lambda: execute_batch(
            searches,
            once=once,
            stop_on_match=stop_on_match,
            json_output=json_output,
        )
    )
    if json_output:
        click.echo(json.dumps(results, indent=2))
    if any(result["status"] == "error" for result in results):
        ctx.exit(1)
