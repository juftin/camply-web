"""Discover Recreation.gov scheduled tours and monitor departure availability."""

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
    render_offering_search,
    render_offering_search_json,
    render_offerings,
    render_offerings_json,
)
from camply.cli.providers import selected_provider, validate_offering_support

if TYPE_CHECKING:
    from camply.core.offerings import OfferingAvailability, OfferingSearchRequest
    from camply.providers.base import BaseProvider


@click.command(name="list-tours")
@options.provider()
@options.debug()
@options.search()
@options.state()
@click.option(
    "--facility",
    default=None,
    help="Filter tours to a specific ticket facility ID.",
)
@options.limit()
@options.json_output()
@click.pass_context
def list_tours_cmd(
    ctx: click.Context,
    provider: str | None,
    debug: bool | None,
    search: str,
    state: str | None,
    facility: str | None,
    limit: int = DISPLAY_LIMIT,
    json_output: bool = False,
) -> None:
    """Search scheduled tours across public ticket facilities."""
    name, provider_class = selected_provider(ctx, provider)
    validate_offering_support(name, provider_class, kind="scheduled_tour")
    facility_id = (
        normalize_ids((facility,), "--facility")[0] if facility is not None else None
    )
    query = discovery_query(search, state, limit=limit)
    diagnostic(
        f"Discovering scheduled tours on {name}.",
        resolve_debug(ctx, debug),
        provider=name,
        stderr_only=json_output,
    )

    async def discover() -> None:
        instance = provider_class()
        try:
            results = await instance.search_tours(
                query.query,
                state=query.state,
                facility_id=facility_id,
                limit=query.limit,
            )
            if json_output:
                render_offering_search_json(results, limit=limit)
            else:
                render_offering_search(
                    results,
                    kind="scheduled_tour",
                    empty="No matching scheduled tours found.",
                    limit=limit,
                )
        finally:
            await instance.async_client.aclose()

    run(discover)


def _announce_tour_watch(
    name: str,
    debug_enabled: bool,
    json_output: bool,
    request: "OfferingSearchRequest",
    *,
    search_once: bool = False,
) -> None:
    """Initialize logging and emit initial tour monitoring diagnostics."""
    summary = (
        f"Checking scheduled tour availability once on {name}."
        if search_once
        else f"Watching scheduled tour availability on {name}; cancel with Ctrl-C."
    )
    diagnostic(summary, debug_enabled, provider=name, stderr_only=json_output)
    for warning in request.warnings:
        logger.warning("Warning: %s", warning)
    logger.info(
        "%s tour date(s) selected for party size %s, ranging from %s to %s",
        len(request.eligible_dates),
        request.party_size,
        min(request.eligible_dates).isoformat(),
        max(request.eligible_dates).isoformat(),
    )


async def _execute_tour_watch(
    provider_class: type["BaseProvider"],
    tour_ids: tuple[str, ...],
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
    """Resolve tours, monitor departure openings, and close the provider client."""
    from camply.core.offerings import (
        has_remaining_offering_dates,
        monitor_offerings,
        resolve_tour_targets,
    )

    async def handle_openings(openings: list["OfferingAvailability"]) -> None:
        if json_output:
            render_offerings_json(openings)
        else:
            render_offerings(openings, kind="scheduled_tour")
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
        logger.info("All requested tour dates have passed; stopping watch.")

    instance = provider_class()
    try:
        targets = await resolve_tour_targets(
            instance,
            tour_ids,
            party_size=request.party_size,
        )
        if not has_remaining_offering_dates(targets, request):
            raise ValueError(
                "All requested dates have passed in the tour's local time zone."
            )
        logger.info("Watching %s scheduled tour(s)", len(targets))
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


@click.command(name="tours")
@options.yaml_config()
@options.provider()
@options.debug()
@click.option(
    "--tour",
    multiple=True,
    help="Exact scheduled tour ID to watch; repeat to combine tours.",
)
@click.option(
    "--start-date",
    type=ISODate(),
    multiple=True,
    help="Inclusive tour date. Repeat to watch multiple dates or ranges.",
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
    help="Include Saturday and Sunday tour dates.",
)
@options.notifications()
@options.max_notifications()
@options.state_file()
@options.search_once()
@options.stop_on_match()
@options.interval()
@options.json_output()
@click.pass_context
def tours_cmd(
    ctx: click.Context,
    provider: str | None,
    debug: bool | None,
    tour: tuple[str, ...],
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
    """Watch scheduled tour availability immediately and until cancelled (Ctrl-C)."""
    from camply.core.offerings import normalize_offering_request
    from camply.core.search import POLL_INTERVAL_SECONDS

    if yaml_config is None:
        if not tour:
            raise click.MissingParameter(
                ctx=ctx, param_hint="--tour", param_type="option"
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
        raise click.UsageError("--json requires --search-once on tours.")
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

    name, provider_class = selected_provider(ctx, provider)
    validate_offering_support(name, provider_class, kind="scheduled_tour")
    tour_ids = normalize_ids(tour, "--tour")
    try:
        request = normalize_offering_request(
            kind="scheduled_tour",
            start_dates=start_date,
            end_dates=end_date or None,
            days=day,
            weekends=weekends,
            party_size=party_size,
        )
        notification_config = resolve_notification_config(notifications)
    except ValueError as exc:
        raise click.UsageError(str(exc)) from exc

    _announce_tour_watch(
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
        lambda: _execute_tour_watch(
            provider_class,
            tour_ids,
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
