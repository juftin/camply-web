"""Camply entrypoint and lazy routing to independently owned command modules."""

from importlib import import_module
from importlib.util import find_spec

import click

from camply.__about__ import __application__, __version__
from camply.cli import options

_LAZY_COMMANDS: dict[str, tuple[str, str]] = {
    "serve": ("camply.cli.serve", "serve_group"),
    "db": ("camply.cli.db", "db_group"),
    "providers": ("camply.cli.providers", "providers_cmd"),
    "recreation-areas": ("camply.cli.recreation_areas", "recreation_areas_cmd"),
    "campgrounds": ("camply.cli.campgrounds", "campgrounds_cmd"),
    "list-campsites": ("camply.cli.list_campsites", "list_campsites_cmd"),
    "campsites": ("camply.cli.campsites", "campsites_cmd"),
    "list-permits": ("camply.cli.permits", "list_permits_cmd"),
    "permits": ("camply.cli.permits", "permits_cmd"),
    "list-tours": ("camply.cli.tours", "list_tours_cmd"),
    "tours": ("camply.cli.tours", "tours_cmd"),
    "test-notifications": ("camply.cli.notifications", "test_notifications_cmd"),
}


class CamplyCLI(click.Group):
    """Resolve commands lazily so unrelated groups keep their import boundaries."""

    def list_commands(self, ctx: click.Context) -> list[str]:
        return sorted(set(super().list_commands(ctx)) | _LAZY_COMMANDS.keys())

    def get_command(self, ctx: click.Context, cmd_name: str) -> click.Command | None:
        command = super().get_command(ctx, cmd_name)
        if command is not None:
            return command
        target = _LAZY_COMMANDS.get(cmd_name)
        if target is None:
            return None
        module_name, attr_name = target
        loaded: click.Command = getattr(import_module(module_name), attr_name)
        return loaded


@click.group(
    cls=CamplyCLI,
    name=__application__,
    invoke_without_command=True,
    context_settings={"help_option_names": ["-h", "--help"]},
)
@click.version_option(
    version=__version__,
    prog_name=__application__,
    message="%(prog)s, version %(version)s",
)
@options.provider(root=True)
@options.debug(root=True)
@click.pass_context
def cli(ctx: click.Context, provider: str | None, debug: bool | None) -> None:
    """
    camply, the campsite finder ⛺️.

    Find campsites at sold-out campgrounds.
    """
    ctx.ensure_object(dict)
    ctx.obj.update(provider=provider, debug=debug)
    if ctx.invoked_subcommand is None:
        click.echo(ctx.get_help())


if find_spec("trogon") is not None:

    @cli.command("tui", help="Open the interactive terminal UI.")
    @click.pass_context
    def tui_cmd(ctx: click.Context) -> None:
        """Launch Trogon with Camply's full command tree."""
        from camply.cli.tui import run_tui

        run_tui(cli, ctx.find_root())
