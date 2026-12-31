"""Build Trogon forms from Camply's Click commands."""

import os
import shlex
import sys
from copy import copy

import click
from click.core import UNSET
from textual.app import App
from trogon import Trogon


def _trogon_command(command: click.Command, ctx: click.Context) -> click.Command:
    """Resolve lazy commands and adapt Click metadata for Trogon's form builder."""
    adapted = copy(command)
    adapted.params = [copy(param) for param in command.params]
    for param in adapted.params:
        # Trogon treats None as empty and recognizes booleans by singleton identity.
        if param.default is UNSET:
            param.default = None
        if isinstance(param.type, click.types.BoolParamType):
            param.type = click.BOOL

    if isinstance(adapted, click.Group):
        adapted.commands = {
            name: _trogon_command(subcommand, ctx)
            for name in adapted.list_commands(ctx)
            if (subcommand := adapted.get_command(ctx, name)) is not None
            and not subcommand.hidden
        }
    return adapted


def run_tui(cli: click.Group, ctx: click.Context) -> None:
    """Open the terminal UI and run the selected command in this installation."""
    root_args: list[str] = []
    if (provider := ctx.params.get("provider")) is not None:
        root_args.extend(["--provider", provider])
    if (debug := ctx.params.get("debug")) is not None:
        root_args.append("--debug" if debug else "--no-debug")

    display = ["camply", *root_args]
    app = Trogon(_trogon_command(cli, ctx), app_name=shlex.join(display))
    # Run the UI through Textual so Camply can handle replay and print plain text.
    App.run(app)
    if app.execute_on_exit and app.post_run_command:
        click.echo(f"Running {shlex.join([*display, *app.post_run_command])}")
        os.execv(
            sys.executable,
            [sys.executable, "-m", "camply.cli", *root_args, *app.post_run_command],
        )
