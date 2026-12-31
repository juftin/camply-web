"""Discover Recreation.gov wilderness permits and monitor entry-date availability."""

from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING

import click

from camply.cli import options
from camply.cli.discovery import DISPLAY_LIMIT, discovery_query, normalize_ids
from camply.cli.execution import run
from camply.cli.notifications import (
    DEFAULT_MAX_NOTIFICATIONS,
    CLINotificationConfig,
    OfferingDeduplicationState,
    resolve_notification_config,
    send_offering_notifications,
)
from camply.cli.options import ISODate, resolve_debug
from camply.cli.output import (
    diagnostic,
    logger,
    render_offering_descriptors_json,
    render_offering_search,
    render_offering_search_json,
    render_offerings,
    render_offerings_json,
    render_permit_divisions,
)
from camply.cli.providers import selected_provider, validate_offering_support

if TYPE_CHECKING:
    from camply.core.offerings import OfferingAvailability, OfferingSearchRequest
    from camply.providers.base import BaseProvider


@click.command(name="list-permits")
@options.provider()
@options.debug()
@click.option(
    "--permit",
    multiple=True,
    help="Exact permit facility ID to list divisions/zones; repeat to combine.",
)
@options.search()
@options.state()
@options.limit()
@options.json_output()
@click.pass_context
def list_permits_cmd(
    ctx: click.Context,
    provider: str | None,
    debug: bool | None,
    permit: tuple[str, ...],
    search: str,
    state: str | None,
    limit: int = DISPLAY_LIMIT,
    json_output: bool = False,
) -> None:
    """Search wilderness permits, or list divisions/zones for selected permit IDs."""
    name, provider_class = selected_provider(ctx, provider)
    if permit and state is not None:
        raise click.UsageError("--state cannot be combined with --permit.")
    validate_offering_support(name, provider_class, kind="wilderness_permit")
    permit_ids = normalize_ids(permit, "--permit") if permit else ()
    query = None if permit_ids else discovery_query(search, state, limit=limit)
    diagnostic(
        f"Discovering wilderness permits on {name}.",
        resolve_debug(ctx, debug),
        provider=name,
        stderr_only=json_output,
    )

    async def discover() -> None:
        instance = provider_class()
        try:
            if permit_ids:
                needle = search.strip().casefold()
                divisions = []
                for permit_id in permit_ids:
                    for item in await instance.list_permit_divisions(permit_id):
                        if not item.active:
                            continue
                        if needle and (
                            needle not in item.offering_id.casefold()
                            and needle not in item.name.casefold()
                        ):
                            continue
                        divisions.append(item)
                divisions.sort(
                    key=lambda item: (
                        item.facility_id,
                        item.name.casefold(),
                        item.offering_id,
                    )
                )
                if json_output:
                    render_offering_descriptors_json(divisions, limit=limit)
                else:
                    render_permit_divisions(divisions, limit=limit)
                return

            assert query is not None
            results = await instance.search_permits(
                query.query, state=query.state, limit=query.limit
            )
            if json_output:
                render_offering_search_json(results, limit=limit)
            else:
                render_offering_search(
                    results,
                    kind="wilderness_permit",
                    empty="No matching wilderness permits found.",
                    limit=limit,
                )
        finally:
            await instance.async_client.aclose()

    run(discover)


def _announce_permit_watch(
    name: str,
    debug_enabled: bool,
    json_output: bool,
    request: "OfferingSearchRequest",
    *,
    search_once: bool = False,
) -> None:
    """Initialize logging and emit initial permit monitoring diagnostics."""
    summary = (
        f"Checking wilderness permit availability once on {name}."
        if search_once
        else f"Watching wilderness permit availability on {name}; cancel with Ctrl-C."
    )
    diagnostic(summary, debug_enabled, provider=name, stderr_only=json_output)
    for warning in request.warnings:
        logger.warning("Warning: %s", warning)
    logger.info(
        "%s entry date(s) selected for party size %s, ranging from %s to %s",
        len(request.eligible_dates),
        request.party_size,
        min(request.eligible_dates).isoformat(),
        max(request.eligible_dates).isoformat(),
    )


async def _execute_permit_watch(
    provider_class: type["BaseProvider"],
    permit_id: str,
    divisions: tuple[str, ...],
    request: "OfferingSearchRequest",
    notification_config: CLINotificationConfig,
    dedup_state: OfferingDeduplicationState,
    *,
    effective_interval: float,
    search_once: bool,
    stop_on_match: bool,
    max_notifications: int,
    json_output: bool,
) -> None:
    """Resolve permit divisions, monitor openings, and close the provider client."""
    from camply.core.offerings import (
        has_remaining_offering_dates,
        monitor_offerings,
        resolve_permit_targets,
    )

    async def handle_openings(openings: list["OfferingAvailability"]) -> None:
        if json_output:
            render_offerings_json(openings)
        else:
            render_offerings(openings, kind="wilderness_permit")
        new_openings = dedup_state.record_cycle(openings)
        if notification_config.channels and new_openings:
            await send_offering_notifications(
                notification_config,
                new_openings,
                max_notifications=max_notifications,
            )
        if stop_on_match and openings and not search_once:
            logger.info("Match found; stopping watch (--stop-on-match).")

    def handle_error(exc: Exception) -> None:
        logger.error(
            "Provider request failed (%s); retrying on next check.",
            type(exc).__name__,
        )

    def handle_expired() -> None:
        logger.info("All requested permit dates have passed; stopping watch.")

    instance = provider_class()
    try:
        targets = await resolve_permit_targets(
            instance,
            permit_id,
            divisions=divisions,
            party_size=request.party_size,
        )
        if not has_remaining_offering_dates(targets, request):
            raise ValueError(
                "All requested dates have passed in the permit's local time zone."
            )
        logger.info("Watching %s division(s) for permit #%s", len(targets), permit_id)
        await monitor_offerings(
            instance,
            targets,
            request,
            handle_openings,
            interval=effective_interval,
            once=search_once,
            stop_on_match=stop_on_match,
            on_error=None if search_once else handle_error,
            on_expired=handle_expired,
        )
    finally:
        await instance.async_client.aclose()


@click.command(name="permits")
@options.yaml_config()
@options.provider()
@options.debug()
@click.option(
    "--permit",
    default=None,
    help="Exact wilderness permit facility ID to watch.",
)
@click.option(
    "--division",
    multiple=True,
    help="Permit division/zone ID or case-insensitive name; repeat to combine.",
)
@click.option(
    "--start-date",
    type=ISODate(),
    multiple=True,
    help="Inclusive entry date. Repeat to watch multiple dates or ranges.",
)
@click.option(
    "--end-date",
    type=ISODate(),
    multiple=True,
    help="Optional inclusive end date paired with --start-date (defaults to single day).",
)
@options.party_size()
@click.option(
    "--day",
    multiple=True,
    help="Eligible weekday name or abbreviation; repeat to combine.",
)
@click.option(
    "--weekends",
    is_flag=True,
    help="Include Saturday and Sunday entry dates.",
)
@options.notifications()
@options.max_notifications()
@options.state_file()
@options.search_once()
@options.stop_on_match()
@options.interval()
@options.json_output()
@click.pass_context
def permits_cmd(
    ctx: click.Context,
    provider: str | None,
    debug: bool | None,
    permit: str | None,
    division: tuple[str, ...],
    start_date: tuple[date, ...],
    end_date: tuple[date, ...],
    party_size: int,
    day: tuple[str, ...],
    weekends: bool,
    notifications: tuple[str, ...],
    max_notifications: int = DEFAULT_MAX_NOTIFICATIONS,
    state_file: Path | None = None,
    search_once: bool = False,
    stop_on_match: bool = False,
    interval: int = 10,
    json_output: bool = False,
    yaml_config: Path | None = None,
) -> None:
    """Watch wilderness permit availability immediately and until cancelled (Ctrl-C)."""
    from camply.core.offerings import normalize_offering_request
    from camply.core.search import POLL_INTERVAL_SECONDS

    if yaml_config is None:
        if permit is None:
            raise click.MissingParameter(
                ctx=ctx, param_hint="--permit", param_type="option"
            )
        if not start_date:
            raise click.MissingParameter(
                ctx=ctx, param_hint="--start-date", param_type="option"
            )
    if search_once and stop_on_match:
        raise click.UsageError("--search-once cannot be combined with --stop-on-match.")
    if (
        search_once
        and ctx.get_parameter_source("interval")
        == click.core.ParameterSource.COMMANDLINE
    ):
        raise click.UsageError("--interval cannot be combined with --search-once.")
    if json_output and not search_once:
        raise click.UsageError("--json requires --search-once on permits.")
    if yaml_config is not None:
        from camply.cli.campsite_batch import run_batch

        run_batch(
            ctx,
            yaml_config,
            debug=resolve_debug(ctx, debug),
            once=search_once,
            stop_on_match=stop_on_match,
            json_output=json_output,
        )
        return

    assert permit is not None
    name, provider_class = selected_provider(ctx, provider)
    validate_offering_support(name, provider_class, kind="wilderness_permit")
    permit_id = normalize_ids((permit,), "--permit")[0]
    divisions = normalize_ids(division, "--division") if division else ()
    try:
        request = normalize_offering_request(
            kind="wilderness_permit",
            start_dates=start_date,
            end_dates=end_date or None,
            days=day,
            weekends=weekends,
            party_size=party_size,
        )
        notification_config = resolve_notification_config(notifications)
    except ValueError as exc:
        raise click.UsageError(str(exc)) from exc

    _announce_permit_watch(
        name,
        resolve_debug(ctx, debug),
        json_output,
        request,
        search_once=search_once,
    )
    dedup_state = OfferingDeduplicationState.load(state_file)
    effective_interval = (
        interval * 60.0
        if ctx.get_parameter_source("interval")
        == click.core.ParameterSource.COMMANDLINE
        else POLL_INTERVAL_SECONDS
    )

    run(
        lambda: _execute_permit_watch(
            provider_class,
            permit_id,
            divisions,
            request,
            notification_config,
            dedup_state,
            effective_interval=effective_interval,
            search_once=search_once,
            stop_on_match=stop_on_match,
            max_notifications=max_notifications,
            json_output=json_output,
        )
    )
