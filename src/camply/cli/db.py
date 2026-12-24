"""
Database and provider metadata CLI commands.
"""

import asyncio
import json

import click
import rich.traceback

from camply.db.config import DatabaseConfig
from camply.db.migration import delete_database, sqlite_database_path, upgrade
from camply.providers import PROVIDERS

rich.traceback.install(
    show_locals=False,
    suppress=[click, asyncio],
)


@click.group(name="db")
def db_group() -> None:
    """Inspect, migrate, or delete the configured application database."""


def _database_info(database_config: DatabaseConfig | None = None) -> dict[str, object]:
    """Return safe JSON-serializable details for the configured database."""
    resolved_config = database_config or DatabaseConfig()
    parsed_url = resolved_config.url
    database_path = sqlite_database_path(resolved_config)
    return {
        "database_url": parsed_url.render_as_string(hide_password=True),
        "database_url_is_explicit": bool(resolved_config.model_fields_set),
        "dialect": parsed_url.get_backend_name(),
        "driver": parsed_url.get_driver_name(),
        "path": str(database_path) if database_path is not None else None,
        "exists": database_path.is_file() if database_path is not None else None,
    }


@db_group.command(name="info")
def info_cmd() -> None:
    """Print safe configured-database details as JSON."""
    click.echo(json.dumps(_database_info(), indent=2, sort_keys=True))


@db_group.command(name="migrate")
def migrate_cmd() -> None:
    """Apply all pending database migrations."""
    try:
        upgrade(database_config=DatabaseConfig())
    except RuntimeError as exc:
        raise click.ClickException(str(exc)) from exc
    click.echo("Database migrations applied.")


@db_group.command(name="delete")
@click.option(
    "--yes",
    is_flag=True,
    help="Confirm dropping every Camply application table.",
)
def delete_cmd(yes: bool) -> None:
    """Delete the configured SQLite file or drop application tables remotely."""
    database_config = DatabaseConfig()
    safe_url = database_config.url.render_as_string(hide_password=True)
    if not yes and not click.confirm(
        f"Drop every Camply table in {safe_url}?",
        default=False,
    ):
        click.echo("Aborted.")
        return
    try:
        database_file_deleted = asyncio.run(delete_database(database_config))
    except RuntimeError as exc:
        raise click.ClickException(str(exc)) from exc
    if database_file_deleted:
        click.echo("SQLite database file deleted.")
    else:
        click.echo("Database tables deleted.")


def _resolve_metadata_provider_ids(
    provider_id: str | None,
    provider: str | None,
) -> list[int]:
    """Resolve a numeric ID, canonical provider name, class alias, or 'all'."""
    from camply.cli.providers import provider_entries

    selected = provider if provider is not None else (provider_id or "1")
    hint = "--provider" if provider is not None else "--provider-id"
    cleaned = selected.strip()
    if cleaned.casefold() == "all":
        return list(PROVIDERS.keys())
    if cleaned.isdigit() and int(cleaned) in PROVIDERS:
        return [int(cleaned)]
    for name, (provider_class, identity) in provider_entries().items():
        if cleaned.casefold() in {name.casefold(), provider_class.__name__.casefold()}:
            return [int(identity.id)]
    raise click.BadParameter(
        f"Unsupported provider {selected!r}. Run 'camply providers' for supported names, or pass a numeric ID or 'all'.",
        param_hint=hint,
    )


@db_group.command(
    name="metadata",
    help="Populate provider metadata independently of availability scans.\n\n"
    + "; ".join(
        f"{provider_id} = {provider_cls.__name__.removesuffix('Provider')}"
        for provider_id, provider_cls in PROVIDERS.items()
    ),
)
@click.option(
    "--provider-id",
    default=None,
    help="Provider ID or canonical name to populate, or 'all' (default: 1).",
)
@click.option(
    "--provider",
    default=None,
    help="Canonical provider name, ID, or 'all' to populate.",
)
def metadata_cmd(
    provider_id: str | None = None,
    provider: str | None = None,
) -> None:
    """
    Populate the Database with Provider Data.

    Parameters
    ----------
    provider_id : str or None
        Specific provider ID or canonical name to populate, or 'all' to populate all registered providers.
    provider : str or None
        Specific canonical provider name, ID, or 'all' to populate.
    """
    target_ids = _resolve_metadata_provider_ids(provider_id, provider)

    async def populate() -> None:
        """Populate the selected provider (or all providers) and release HTTP connections."""
        for pid in target_ids:
            provider_instance = PROVIDERS[pid]()
            try:
                await provider_instance.populate_database()
                from camply.providers.enrichment import enrich_provider

                await enrich_provider(provider_instance)
            finally:
                await provider_instance.async_client.aclose()

    asyncio.run(populate())


@db_group.command(
    name="campsites",
    help="Ingest individual campsite metadata for due campgrounds in bounded batches.",
)
@click.option(
    "--provider-id",
    default=None,
    help="Provider ID or canonical name to ingest, or 'all' (default: all).",
)
@click.option(
    "--provider",
    default=None,
    help="Canonical provider name, ID, or 'all' to ingest.",
)
@click.option(
    "--limit",
    default=25,
    show_default=True,
    type=click.IntRange(min=1),
    help="Maximum number of campgrounds to ingest in this run.",
)
@click.option(
    "--force",
    is_flag=True,
    help="Ignore refresh and retry timestamps when selecting campgrounds.",
)
@click.option(
    "--json",
    "as_json",
    is_flag=True,
    help="Emit a machine-readable JSON summary to stdout.",
)
def campsites_cmd(
    provider_id: str | None = None,
    provider: str | None = None,
    limit: int = 25,
    force: bool = False,
    as_json: bool = False,
) -> None:
    """Ingest individual campsite metadata and site-level attributes."""
    from camply.providers.campsite_catalog import (
        DEFAULT_REFRESH_DAYS,
        DEFAULT_RETRY_HOURS,
        CatalogIngestionSummary,
        ingest_provider_campsites,
    )

    selected_provider_id = provider_id if provider_id is not None else "all"
    target_ids = _resolve_metadata_provider_ids(selected_provider_id, provider)

    async def run() -> CatalogIngestionSummary:
        """Process selected providers up to ``limit`` total campgrounds."""
        remaining = limit
        providers_processed = 0
        campgrounds_processed = 0
        campgrounds_succeeded = 0
        campgrounds_failed = 0
        campsites_upserted = 0
        campsites_deactivated = 0
        has_more = False

        for pid in target_ids:
            if remaining <= 0:
                has_more = True
                break
            provider_instance = PROVIDERS[pid]()
            try:
                summary = await ingest_provider_campsites(
                    provider_instance,
                    limit=remaining,
                    refresh_days=DEFAULT_REFRESH_DAYS,
                    retry_hours=DEFAULT_RETRY_HOURS,
                    force=force,
                )
            finally:
                await provider_instance.async_client.aclose()
            providers_processed += 1
            campgrounds_processed += summary.campgrounds_processed
            campgrounds_succeeded += summary.campgrounds_succeeded
            campgrounds_failed += summary.campgrounds_failed
            campsites_upserted += summary.campsites_upserted
            campsites_deactivated += summary.campsites_deactivated
            has_more = has_more or summary.has_more
            remaining -= summary.campgrounds_processed

        return CatalogIngestionSummary(
            status="success",
            providers_processed=providers_processed,
            campgrounds_processed=campgrounds_processed,
            campgrounds_succeeded=campgrounds_succeeded,
            campgrounds_failed=campgrounds_failed,
            campsites_upserted=campsites_upserted,
            campsites_deactivated=campsites_deactivated,
            has_more=has_more,
        )

    result = asyncio.run(run())
    if as_json:
        click.echo(json.dumps(result.to_dict(), indent=2, sort_keys=True))
    else:
        click.echo(
            f"Ingested {result.campsites_upserted} campsites across "
            f"{result.campgrounds_succeeded}/{result.campgrounds_processed} campgrounds "
            f"(deactivated: {result.campsites_deactivated}, failed: {result.campgrounds_failed})."
        )
