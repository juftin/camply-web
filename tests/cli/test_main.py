"""Verify the Camply CLI entrypoint reports its program name and version."""

import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import AsyncMock, Mock, call

import pytest
from click.testing import CliRunner

import camply.cli.serve
from camply.__about__ import __application__, __version__
from camply.cli.main import cli


def test_version_reports_program_and_installed_version() -> None:
    """``--version`` prints the distribution name and installed version."""
    result = CliRunner().invoke(cli, ["--version"])
    assert result.exit_code == 0, result.output
    assert result.output == f"{__application__}, version {__version__}\n"


def test_help_names_program() -> None:
    """Both help flags describe the ``camply`` program and its version flag."""
    runner = CliRunner()
    for flag in ("--help", "-h"):
        result = runner.invoke(cli, [flag], prog_name=__application__)
        assert result.exit_code == 0, result.output
        assert f"Usage: {__application__}" in result.output
        assert "--version" in result.output
        assert "campsite finder" in result.output


def test_bare_invocation_prints_help() -> None:
    """Running without arguments prints help and exits successfully."""
    result = CliRunner().invoke(cli, [], prog_name=__application__)
    assert result.exit_code == 0, result.output
    assert f"Usage: {__application__}" in result.output


def test_tui_loads_lazy_commands(monkeypatch: pytest.MonkeyPatch) -> None:
    """Submit a search from the TUI using the current Camply installation."""
    pytest.importorskip("trogon")
    from textual.app import App
    from textual.pilot import Pilot
    from textual.widgets import Checkbox, Input
    from trogon import Trogon
    from trogon.widgets.command_tree import CommandTree

    run = App.run
    execute = Mock()
    monkeypatch.setattr(os, "execv", execute)

    async def inspect_commands(pilot: Pilot[None]) -> None:
        """Build a one-time campsite search with dates and a boolean flag."""
        app = pilot.app
        assert isinstance(app, Trogon)
        try:
            await pilot.pause()
            tree = app.query_one(CommandTree)
            root = tree.root.children[0]
            commands = {node.data.name: node for node in root.children if node.data}
            assert {"campsites", "permits", "tours", "db"} <= commands.keys()
            assert "tui" not in commands
            assert any(
                node.data and node.data.name == "metadata"
                for node in commands["db"].children
            )

            campsites = commands["campsites"]
            assert campsites.data is not None
            options = {option.name[0]: option.key for option in campsites.data.options}
            tree.move_cursor(campsites)
            await pilot.pause()
            for flag, value in {
                "--campground": "123",
                "--campsite": "Loop [/] 8",
                "--start-date": "2030-06-01",
                "--end-date": "2030-06-03",
            }.items():
                app.query_one(f"#{options[flag]} Input", Input).value = value
            app.query_one(
                f"#{options['--search-once']} Checkbox", Checkbox
            ).value = True
            await pilot.pause()
            await pilot.press("ctrl+r")
        finally:
            app.exit()

    def run_headless(app: Trogon) -> None:
        """Launch the real terminal UI in headless mode for the CLI test."""
        run(app, headless=True, size=(120, 40), auto_pilot=inspect_commands)

    monkeypatch.setattr(App, "run", run_headless)
    result = CliRunner().invoke(cli, ["--provider", "RecreationDotGov", "tui"])
    assert result.exit_code == 0, result.output or result.exception
    execute.assert_called_once_with(
        sys.executable,
        [
            sys.executable,
            "-m",
            "camply.cli",
            "--provider",
            "RecreationDotGov",
            "campsites",
            "--search-once",
            "--campground",
            "123",
            "--campsite",
            "Loop [/] 8",
            "--start-date",
            "2030-06-01",
            "--end-date",
            "2030-06-03",
        ],
    )


def test_serve_namespace_lists_all_roles() -> None:
    """The serve group advertises each runtime under one namespace."""
    result = CliRunner().invoke(cli, ["serve", "--help"])

    assert result.exit_code == 0, result.output
    for role in ("frontend", "backend", "worker", "beat"):
        assert role in result.output


@pytest.mark.parametrize("args", [[], ["--host", "0.0.0.0", "--port", "9000"]])
def test_serve_defaults_to_standalone(
    monkeypatch: pytest.MonkeyPatch, args: list[str]
) -> None:
    """Bare serving reuses the standalone launcher in the current Python environment."""
    monkeypatch.setenv("CAMPLY_RUNTIME_MODE", "distributed")
    execute = Mock(side_effect=SystemExit(0))
    monkeypatch.setattr("os.execv", execute)

    result = CliRunner().invoke(cli, ["serve", *args])

    assert result.exit_code == 0, result.output
    execute.assert_called_once_with(
        sys.executable,
        [sys.executable, "-m", "camply.server.standalone", *args],
    )
    import os

    assert os.environ["CAMPLY_RUNTIME_MODE"] == "standalone"


def test_serve_requires_server_extra(monkeypatch: pytest.MonkeyPatch) -> None:
    """Missing server dependencies fail before starting the standalone runtime."""
    from unittest.mock import patch

    monkeypatch.setattr("os.execv", Mock(side_effect=AssertionError("Unexpected exec")))
    with patch("importlib.util.find_spec", return_value=None):
        result = CliRunner().invoke(cli, ["serve"])

    assert result.exit_code == 1
    assert "camply-web[server]" in result.stderr


@pytest.mark.parametrize(
    "args", [["--port", "0"], ["--port", "9000", "backend"], ["unknown"]]
)
def test_serve_rejects_ambiguous_or_invalid_arguments(
    monkeypatch: pytest.MonkeyPatch, args: list[str]
) -> None:
    """Invalid or misplaced standalone arguments cannot silently start another role."""
    execute = Mock()
    monkeypatch.setattr("os.execv", execute)

    result = CliRunner().invoke(cli, ["serve", *args])

    assert result.exit_code == 2, result.output
    execute.assert_not_called()


def test_module_execution_reports_version() -> None:
    """``python -m camply.cli`` resolves to the same entrypoint."""
    result = subprocess.run(
        [sys.executable, "-m", "camply.cli", "--version"],
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    )
    assert result.stdout == f"{__application__}, version {__version__}\n"


def test_frontend_serve_rejects_missing_assets(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Editable installs without a prepared UI report a useful error on stderr."""
    monkeypatch.setattr(
        camply.cli.serve, "__file__", str(tmp_path / "cli" / "serve.py")
    )
    monkeypatch.setattr("shutil.which", lambda name: "/synthetic/bin/nginx")

    result = CliRunner().invoke(cli, ["serve", "frontend"])

    assert result.exit_code == 1
    assert result.stdout == ""
    assert "Frontend assets are missing" in result.stderr


@pytest.mark.parametrize(
    ("command", "module", "arguments"),
    [
        (
            ["serve", "backend", "--bind", "127.0.0.1:9000"],
            "gunicorn",
            [
                "--config",
                "python:camply.server.gunicorn",
                "--bind",
                "127.0.0.1:9000",
                "camply.server.app:app",
            ],
        ),
        (
            ["serve", "worker", "--concurrency=2"],
            "celery",
            [
                "-A",
                "camply.worker.celery_app",
                "worker",
                "-l",
                "info",
                "-Q",
                "celery",
                "--concurrency=4",
                "--concurrency=2",
            ],
        ),
        (
            ["serve", "beat", "--schedule", "/tmp/synthetic-schedule"],
            "celery",
            [
                "-A",
                "camply.worker.celery_app",
                "beat",
                "-l",
                "info",
                "--scheduler",
                "camply.worker.scheduler:HealthScheduler",
                "--max-interval=30",
                "--schedule",
                "/tmp/synthetic-schedule",
            ],
        ),
    ],
)
def test_runtime_commands_replace_the_process(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    command: list[str],
    module: str,
    arguments: list[str],
) -> None:
    """Each launcher preserves default behavior and forwards runtime arguments."""
    from camply.db import migration

    monkeypatch.delenv("SKIP_MIGRATIONS", raising=False)
    monkeypatch.setenv("PATH", "")
    heartbeat = tmp_path / "beat.json"
    heartbeat.write_text("synthetic previous heartbeat")
    monkeypatch.setenv("CAMPLY_BEAT_HEALTH_FILE", str(heartbeat))
    upgrade = Mock()
    execute = Mock(side_effect=SystemExit(0))
    monkeypatch.setattr(migration, "upgrade", upgrade)
    monkeypatch.setattr("os.execv", execute)

    result = CliRunner().invoke(cli, command)

    assert result.exit_code == 0, result.output
    execute.assert_called_once_with(
        sys.executable, [sys.executable, "-m", module, *arguments]
    )
    assert upgrade.call_count == (1 if command[1] == "backend" else 0)
    assert heartbeat.exists() == (command[1] != "beat")


@pytest.mark.parametrize("skip", [False, True])
def test_backend_migration_ownership(
    monkeypatch: pytest.MonkeyPatch, skip: bool
) -> None:
    """Backend launch honors the existing explicit migration skip setting."""
    from camply.db import migration

    monkeypatch.setenv("SKIP_MIGRATIONS", "1" if skip else "0")
    upgrade = Mock()
    monkeypatch.setattr(migration, "upgrade", upgrade)
    monkeypatch.setattr("os.execv", Mock(side_effect=SystemExit(0)))

    result = CliRunner().invoke(cli, ["serve", "backend"])

    assert result.exit_code == 0, result.output
    assert upgrade.call_count == (0 if skip else 1)


@pytest.mark.parametrize(
    ("command", "extra", "modules"),
    [
        (
            ["serve"],
            "server",
            (
                "fastapi",
                "uvicorn",
                "jwt",
                "cryptography",
                "prometheus_client",
            ),
        ),
        (
            ["serve", "backend"],
            "server",
            (
                "fastapi",
                "uvicorn",
                "jwt",
                "cryptography",
                "prometheus_client",
                "gunicorn",
                "uvicorn_worker",
            ),
        ),
        (
            ["serve", "worker"],
            "distributed",
            ("celery", "redis", "prometheus_client", "cryptography"),
        ),
        (
            ["serve", "beat"],
            "distributed",
            ("celery", "redis", "prometheus_client", "cryptography"),
        ),
        (
            ["serve", "beat", "--sync-providers"],
            "distributed",
            ("celery", "redis", "prometheus_client", "cryptography"),
        ),
    ],
)
def test_python_roles_check_dependencies_before_side_effects(
    monkeypatch: pytest.MonkeyPatch,
    command: list[str],
    extra: str,
    modules: tuple[str, ...],
) -> None:
    """Partial extras fail before migrations even when unrelated executables exist."""
    from camply.db import migration

    upgrade = Mock()
    execute = Mock()
    dispatch = Mock()
    monkeypatch.setattr(migration, "upgrade", upgrade)
    monkeypatch.setattr("os.execv", execute)
    monkeypatch.setattr("subprocess.run", dispatch)
    monkeypatch.setattr("shutil.which", lambda name: f"/unrelated/bin/{name}")
    for missing in modules:
        monkeypatch.setattr(
            "importlib.util.find_spec",
            lambda name, missing=missing: None if name == missing else object(),
        )
        result = CliRunner().invoke(cli, command)
        assert result.exit_code == 1, (missing, result.output)
        assert f"camply-web[{extra}]" in result.stderr
        assert missing in result.stderr
        upgrade.assert_not_called()
        execute.assert_not_called()
        dispatch.assert_not_called()


def test_frontend_explains_missing_nginx(monkeypatch: pytest.MonkeyPatch) -> None:
    """The frontend requires a system Nginx installation rather than Python extras."""
    monkeypatch.setattr("shutil.which", lambda name: None)

    result = CliRunner().invoke(cli, ["serve", "frontend"])

    assert result.exit_code == 1
    assert "Nginx" in result.stderr


@pytest.mark.parametrize(
    "backend_url",
    [
        None,
        "",
        "http://api.example.invalid:9000",
        "https://api.example.invalid/base/api/",
    ],
)
def test_frontend_serve_renders_packaged_configuration(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, backend_url: str | None
) -> None:
    """Render the selected upstream and quoted paths while preserving Nginx variables."""
    if backend_url is None:
        monkeypatch.delenv("CAMPLY_BACKEND_URL", raising=False)
    else:
        monkeypatch.setenv("CAMPLY_BACKEND_URL", backend_url)
    package = tmp_path / "installed package" / "camply"
    static = package / "server" / "static"
    static.mkdir(parents=True)
    (static / "index.html").write_text("synthetic frontend")
    monkeypatch.setattr(camply.cli.serve, "__file__", str(package / "cli" / "serve.py"))
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("shutil.which", lambda name: "/synthetic/bin/nginx")
    captured: dict[str, str | list[str]] = {}

    def execute(path: str, args: list[str]) -> None:
        """Capture files before simulated process replacement unwinds temporary state."""
        assert path == "/synthetic/bin/nginx"
        captured["args"] = args
        config = Path(args[args.index("-c") + 1])
        captured["main"] = config.read_text()
        captured["server"] = config.with_name("server.conf").read_text()
        raise SystemExit(0)

    monkeypatch.setattr("os.execv", execute)

    result = CliRunner().invoke(cli, ["serve", "frontend"])

    assert result.exit_code == 0, result.output
    assert captured["args"][-2:] == ["-g", "daemon off;"]
    assert f'root "{static.resolve()}";' in captured["server"]
    assert "try_files $uri $uri/ /index.html;" in captured["server"]
    assert "proxy_set_header Host $host;" in captured["server"]
    expected = backend_url or "http://backend:8000"
    assert f'proxy_pass "{expected}";' in captured["server"]
    assert "${CAMPLY_BACKEND_URL}" not in captured["server"]
    assert "/etc/nginx/conf.d/" not in captured["main"]
    assert "pid nginx.pid;" in captured["main"]


@pytest.mark.parametrize(
    ("sync_providers", "catalog_empty"), [(False, True), (True, True), (True, False)]
)
def test_beat_optionally_dispatches_provider_sync(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    sync_providers: bool,
    catalog_empty: bool,
) -> None:
    """Enqueue the expiring sync before exec only for an opted-in empty catalog."""
    calls = Mock()
    check = AsyncMock(return_value=catalog_empty)
    monkeypatch.setattr("camply.providers.campsite_catalog.catalog_is_empty", check)
    monkeypatch.setenv("CAMPLY_BEAT_HEALTH_FILE", str(tmp_path / "beat.json"))
    calls.attach_mock(Mock(), "dispatch")
    calls.attach_mock(Mock(side_effect=SystemExit(0)), "execute")
    monkeypatch.setattr("subprocess.run", calls.dispatch)
    monkeypatch.setattr("os.execv", calls.execute)
    args = ["serve", "beat", "--schedule", "/tmp/synthetic-schedule"]
    if sync_providers:
        args.append("--sync-providers")

    result = CliRunner().invoke(cli, args)

    assert result.exit_code == 0, result.output
    assert check.await_count == int(sync_providers)
    expected = []
    if sync_providers and catalog_empty:
        expected.append(
            call.dispatch(
                [
                    sys.executable,
                    "-m",
                    "celery",
                    "-A",
                    "camply.worker.celery_app",
                    "call",
                    "catalog.sync_all",
                    "--expires=600",
                ],
                check=True,
            )
        )
    expected.append(
        call.execute(
            sys.executable,
            [
                sys.executable,
                "-m",
                "celery",
                "-A",
                "camply.worker.celery_app",
                "beat",
                "-l",
                "info",
                "--scheduler",
                "camply.worker.scheduler:HealthScheduler",
                "--max-interval=30",
                "--schedule",
                "/tmp/synthetic-schedule",
            ],
        )
    )
    assert calls.mock_calls == expected


def test_beat_stops_when_provider_dispatch_fails(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """A broker dispatch failure is visible and cannot silently start the scheduler."""
    execute = Mock()
    monkeypatch.setattr(
        "camply.providers.campsite_catalog.catalog_is_empty",
        AsyncMock(return_value=True),
    )
    monkeypatch.setenv("CAMPLY_BEAT_HEALTH_FILE", str(tmp_path / "beat.json"))
    monkeypatch.setattr("os.execv", execute)
    monkeypatch.setattr(
        "subprocess.run", Mock(side_effect=subprocess.CalledProcessError(1, "celery"))
    )

    result = CliRunner().invoke(cli, ["serve", "beat", "--sync-providers"])

    assert result.exit_code == 1, result.output
    assert "provider sync" in result.stderr
    execute.assert_not_called()


def test_beat_stops_when_catalog_check_fails(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Surface database failures without dispatching an unverified bootstrap."""
    dispatch = Mock()
    execute = Mock()
    monkeypatch.setenv("CAMPLY_BEAT_HEALTH_FILE", str(tmp_path / "beat.json"))
    monkeypatch.setattr("subprocess.run", dispatch)
    monkeypatch.setattr("os.execv", execute)
    monkeypatch.setattr(
        "camply.providers.campsite_catalog.catalog_is_empty",
        AsyncMock(side_effect=RuntimeError("synthetic database failure")),
    )

    result = CliRunner().invoke(cli, ["serve", "beat", "--sync-providers"])

    assert result.exit_code == 1, result.output
    assert "Could not check whether the provider catalog is empty" in result.stderr
    dispatch.assert_not_called()
    execute.assert_not_called()


def test_beat_help_needs_no_distributed_extra(monkeypatch: pytest.MonkeyPatch) -> None:
    """The startup sync flag is discoverable without loading optional runtimes."""
    monkeypatch.setattr("importlib.util.find_spec", lambda name: None)
    dispatch = Mock()
    execute = Mock()
    monkeypatch.setattr("subprocess.run", dispatch)
    monkeypatch.setattr("os.execv", execute)

    result = CliRunner().invoke(cli, ["serve", "beat", "--help"])

    assert result.exit_code == 0, result.output
    assert "--sync-providers" in result.output
    dispatch.assert_not_called()
    execute.assert_not_called()


def test_db_metadata_subcommand_exposed() -> None:
    """The db subcommands are discoverable and callable via the CLI."""
    runner = CliRunner()
    result_db = runner.invoke(cli, ["db", "--help"])
    assert result_db.exit_code == 0, result_db.output
    for subcommand in ("delete", "info", "metadata", "migrate"):
        assert subcommand in result_db.output

    result = runner.invoke(cli, ["db", "metadata", "--help"])
    assert result.exit_code == 0, result.output
    assert "--provider-id" in result.output
    assert "--provider" in result.output
    assert "all" in result.output


def test_db_metadata_accepts_canonical_names_and_aliases(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """camply db metadata resolves canonical provider names, class aliases, IDs, and 'all'."""
    from unittest.mock import AsyncMock

    from camply.providers import PROVIDERS

    populated: list[int] = []
    enriched: list[int] = []

    for pid, cls in PROVIDERS.items():
        monkeypatch.setattr(
            cls,
            "__init__",
            lambda self: setattr(self, "async_client", AsyncMock()),
        )

        async def _fake_populate(self: object, _pid: int = pid) -> None:
            populated.append(_pid)

        monkeypatch.setattr(cls, "populate_database", _fake_populate)

    async def _fake_enrich(provider: object) -> None:
        enriched.append(getattr(provider, "provider_id", 0))

    monkeypatch.setattr("camply.providers.enrichment.enrich_provider", _fake_enrich)

    runner = CliRunner()
    # Canonical name via --provider-id
    res1 = runner.invoke(cli, ["db", "metadata", "--provider-id", "reservecalifornia"])
    assert res1.exit_code == 0, res1.output
    assert populated == [2]

    # Provider class alias via --provider
    populated.clear()
    res2 = runner.invoke(cli, ["db", "metadata", "--provider", "RecreationGovProvider"])
    assert res2.exit_code == 0, res2.output
    assert populated == [1]

    # Unknown provider name fails with exit code 2
    bad = runner.invoke(cli, ["db", "metadata", "--provider", "NotAProvider"])
    assert bad.exit_code == 2
    assert "camply providers" in bad.stderr


def test_db_metadata_fails_without_provider_record(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Invoking db metadata fails if the provider record does not exist in the database."""
    import asyncio

    from camply.db.config import DatabaseConfig
    from camply.db.models import Base

    database_file = tmp_path / "metadata_test.sqlite"
    test_db_config = DatabaseConfig(
        drivername="sqlite+aiosqlite",
        host=str(database_file),
    )
    monkeypatch.setattr(
        "camply.providers.recreation_gov.provider.db",
        test_db_config,
    )

    async def _init_schema() -> None:
        engine = test_db_config.create_async_engine()
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        await engine.dispose()

    asyncio.run(_init_schema())

    runner = CliRunner()
    result = runner.invoke(cli, ["db", "metadata", "--provider-id", "1"])
    assert result.exit_code != 0
    assert isinstance(result.exception, RuntimeError)
    assert "not found in database" in str(result.exception)


def test_db_info_prints_safe_json_configuration(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Expose safe configured-database details for scripts and operators."""
    import json

    runner = CliRunner()
    sqlite_file = tmp_path / "camply.db"
    for key in (
        "CAMPLY_DB_DRIVERNAME",
        "CAMPLY_DB_USERNAME",
        "CAMPLY_DB_PASSWORD",
        "CAMPLY_DB_HOST",
        "CAMPLY_DB_PORT",
        "CAMPLY_DB_DATABASE",
    ):
        monkeypatch.delenv(key, raising=False)

    default_result = runner.invoke(cli, ["db", "info"])
    assert default_result.exit_code == 0, default_result.output
    default_output = json.loads(default_result.output)
    assert default_output["database_url_is_explicit"] is False
    assert default_output["dialect"] == "sqlite"
    assert default_output["driver"] == "aiosqlite"

    monkeypatch.setenv("CAMPLY_DB_HOST", str(sqlite_file))
    sqlite_result = runner.invoke(cli, ["db", "info"])
    assert sqlite_result.exit_code == 0, sqlite_result.output
    sqlite_output = json.loads(sqlite_result.output)
    assert sqlite_output["database_url_is_explicit"] is True
    assert sqlite_output["path"] == str(sqlite_file.resolve())
    assert sqlite_output["exists"] is False

    sqlite_file.touch()
    sqlite_existing = json.loads(runner.invoke(cli, ["db", "info"]).output)
    assert sqlite_existing["exists"] is True

    monkeypatch.setenv("CAMPLY_DB_DRIVERNAME", "postgresql+psycopg")
    monkeypatch.setenv("CAMPLY_DB_USERNAME", "user")
    monkeypatch.setenv("CAMPLY_DB_PASSWORD", "synthetic-secret")
    monkeypatch.setenv("CAMPLY_DB_HOST", "localhost")
    monkeypatch.setenv("CAMPLY_DB_DATABASE", "camply")

    pg_result = runner.invoke(cli, ["db", "info"])
    assert pg_result.exit_code == 0, pg_result.output
    assert pg_result.output.startswith("{\n  ")
    pg_output = json.loads(pg_result.output)
    assert pg_output["database_url"] == "postgresql+psycopg://user:***@localhost/camply"
    assert pg_output["database_url_is_explicit"] is True
    assert pg_output["dialect"] == "postgresql"
    assert pg_output["driver"] == "psycopg"
    assert pg_output["path"] is None
    assert pg_output["exists"] is None


def test_db_migrate_uses_the_configured_database(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Apply the configured database's pending migrations via the CLI."""
    import camply.cli.db as db_cli

    sqlite_file = tmp_path / "camply.db"
    upgrade = Mock()
    monkeypatch.setenv("CAMPLY_DB_HOST", str(sqlite_file))
    monkeypatch.setattr(db_cli, "upgrade", upgrade)

    result = CliRunner().invoke(cli, ["db", "migrate"])

    assert result.exit_code == 0, result.output
    upgrade.assert_called_once()
    assert upgrade.call_args.kwargs["database_config"].HOST == str(sqlite_file)
    assert result.output == "Database migrations applied.\n"


def test_db_delete_handles_confirmation_and_backends(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Confirm destructive deletes and report file vs. table removal."""
    from unittest.mock import AsyncMock

    import camply.cli.db as db_cli

    runner = CliRunner()
    sqlite_file = tmp_path / "camply.db"
    monkeypatch.setenv("CAMPLY_DB_HOST", str(sqlite_file))
    delete_database = AsyncMock(return_value=True)
    monkeypatch.setattr(db_cli, "delete_database", delete_database)

    aborted = runner.invoke(cli, ["db", "delete"], input="n\n")
    assert aborted.exit_code == 0, aborted.output
    assert "Aborted." in aborted.output
    delete_database.assert_not_awaited()

    deleted_file = runner.invoke(cli, ["db", "delete", "--yes"])
    assert deleted_file.exit_code == 0, deleted_file.output
    delete_database.assert_awaited_once()
    assert deleted_file.output == "SQLite database file deleted.\n"

    delete_tables = AsyncMock(return_value=False)
    monkeypatch.setattr(db_cli, "delete_database", delete_tables)
    monkeypatch.setenv("CAMPLY_DB_DRIVERNAME", "postgresql+psycopg")
    monkeypatch.setenv("CAMPLY_DB_HOST", "localhost")

    deleted_remote = runner.invoke(cli, ["db", "delete", "--yes"])
    assert deleted_remote.exit_code == 0, deleted_remote.output
    delete_tables.assert_awaited_once()
    assert deleted_remote.output == "Database tables deleted.\n"


def test_db_cli_sqlite_lifecycle(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Exercise info, migrate, and delete against a real SQLite database file."""
    import json

    runner = CliRunner()
    sqlite_file = tmp_path / "lifecycle.db"
    monkeypatch.setenv("CAMPLY_DB_DRIVERNAME", "sqlite+aiosqlite")
    monkeypatch.setenv("CAMPLY_DB_HOST", str(sqlite_file))

    before = json.loads(runner.invoke(cli, ["db", "info"]).output)
    assert before["exists"] is False

    migrated = runner.invoke(cli, ["db", "migrate"])
    assert migrated.exit_code == 0, migrated.output
    assert migrated.output == "Database migrations applied.\n"
    assert sqlite_file.is_file()

    after_migrate = json.loads(runner.invoke(cli, ["db", "info"]).output)
    assert after_migrate["exists"] is True

    deleted = runner.invoke(cli, ["db", "delete", "--yes"])
    assert deleted.exit_code == 0, deleted.output
    assert deleted.output == "SQLite database file deleted.\n"
    assert not sqlite_file.exists()


def test_worker_startup_cleans_only_stale_or_preexec_multiproc_files(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Worker startup removes dead/pre-exec .db files while sparing other live PIDs."""
    from camply.cli.serve import _cleanup_worker_multiproc_dir

    live_other = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(10)"])
    try:
        dead_file = tmp_path / "counter_999999.db"
        preexec_self = tmp_path / f"counter_{os.getpid()}.db"
        other_live_file = tmp_path / f"counter_{live_other.pid}.db"
        dead_file.write_bytes(b"dead")
        preexec_self.write_bytes(b"preexec")
        other_live_file.write_bytes(b"other-live")

        monkeypatch.setenv("PROMETHEUS_MULTIPROC_DIR", str(tmp_path))
        _cleanup_worker_multiproc_dir()

        assert not dead_file.exists()
        assert not preexec_self.exists()
        assert other_live_file.exists()
    finally:
        live_other.terminate()
        live_other.wait(timeout=5)


def test_beat_sync_providers_strips_multiproc_env(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Beat's one-shot celery call strips Prometheus multiprocess env vars when set."""
    dispatch = Mock(return_value=subprocess.CompletedProcess([], 0))
    execute = Mock(side_effect=SystemExit(0))
    monkeypatch.setattr(
        "camply.providers.campsite_catalog.catalog_is_empty",
        AsyncMock(return_value=True),
    )
    monkeypatch.setenv("CAMPLY_BEAT_HEALTH_FILE", str(tmp_path / "beat.json"))
    monkeypatch.setenv("PROMETHEUS_MULTIPROC_DIR", str(tmp_path))
    monkeypatch.setenv("CAMPLY_PROMETHEUS_MULTIPROC_DIR", str(tmp_path))
    monkeypatch.setattr("subprocess.run", dispatch)
    monkeypatch.setattr("os.execv", execute)

    result = CliRunner().invoke(cli, ["serve", "beat", "--sync-providers"])

    assert result.exit_code == 0, result.output
    sub_env = dispatch.call_args.kwargs["env"]
    assert "PROMETHEUS_MULTIPROC_DIR" not in sub_env
    assert "CAMPLY_PROMETHEUS_MULTIPROC_DIR" not in sub_env


def test_serve_pid_alive_cleanup_edge_cases_and_beat_unlink_failure(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Cover PID permission checks, non-.db/invalid-pid multiproc cleanup skips, and beat health-file errors."""
    from camply.cli.serve import _cleanup_worker_multiproc_dir, _is_pid_alive

    # PermissionError means the process exists (owned by another user)
    monkeypatch.setattr(os, "kill", Mock(side_effect=PermissionError("EPERM")))
    assert _is_pid_alive(12345) is True

    # Cleanup skips non-.db, non-int pid, non-positive pid, and tolerates OSError on remove
    (tmp_path / "readme.txt").write_text("ignore")
    (tmp_path / "counter_abc.db").write_bytes(b"bad-pid")
    (tmp_path / "counter_0.db").write_bytes(b"zero-pid")
    stale_db = tmp_path / f"counter_{os.getpid()}.db"
    stale_db.write_bytes(b"self-stale")

    monkeypatch.setenv("PROMETHEUS_MULTIPROC_DIR", str(tmp_path))
    monkeypatch.setattr(os, "remove", Mock(side_effect=OSError("busy")))
    _cleanup_worker_multiproc_dir()
    assert (tmp_path / "readme.txt").exists()
    assert (tmp_path / "counter_abc.db").exists()
    assert (tmp_path / "counter_0.db").exists()

    # Beat startup raises ClickException if unlinking the heartbeat file fails
    bad_dir = tmp_path / "beat-dir"
    bad_dir.mkdir()
    monkeypatch.setenv("CAMPLY_BEAT_HEALTH_FILE", str(bad_dir))
    result = CliRunner().invoke(cli, ["serve", "beat"])
    assert result.exit_code != 0
    assert "Cannot prepare the beat heartbeat file." in result.output
