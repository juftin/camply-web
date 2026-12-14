"""Verify that the base distribution supports providers and installed SQLite resources."""

from collections.abc import Callable

from .conftest import Installation


def test_base_imports_and_metadata(install: Callable[[str], Installation]) -> None:
    """Base imports neither install optional runtimes nor bootstrap their applications."""
    install("").run("""
        import importlib.metadata as metadata
        import importlib.util
        import sys
        from pathlib import Path
        import camply
        from camply import __about__
        from camply.db.config import db
        from camply.providers import PROVIDERS

        for module in ('fastapi', 'uvicorn', 'celery', 'redis', 'psycopg', 'sentry_sdk', 'firebase_admin', 'pytest', 'importlinter', 'grimp', 'zensical'):
            assert importlib.util.find_spec(module) is None, module
        assert not any(name.startswith(('camply.server', 'camply.worker')) for name in sys.modules)
        distribution = metadata.distribution('camply-web')
        assert distribution.metadata['Requires-Python'] == '>=3.11'
        assert set(distribution.metadata.get_all('Provides-Extra')) == {'server', 'distributed', 'postgres', 'sentry', 'push-bridge'}
        assert __about__.__version__ == distribution.version
        assert Path(camply.__file__).with_name('py.typed').is_file()
        assert sorted(PROVIDERS) == list(range(1, 27))
        assert PROVIDERS[13].__name__ == "ReserveAmericaProvider"
        assert PROVIDERS[26].__name__ == "StClairRegionProvider"
        assert db.DRIVERNAME.value == 'sqlite+aiosqlite'
        scripts = {entry.name: entry.value for entry in distribution.entry_points if entry.group == 'console_scripts'}
        assert 'populate-database' not in scripts
        assert scripts['camply'] == 'camply.cli.main:cli'
    """)


def test_cli_version_is_offline(install: Callable[[str], Installation]) -> None:
    """The base ``camply`` entry point reports its version without optional runtimes."""
    install("").run("""
        import importlib.metadata as metadata
        import subprocess
        import sys
        from pathlib import Path
        result = subprocess.run([str(Path(sys.executable).with_name('camply')), '--version'],
                                check=True, capture_output=True, text=True)
        assert result.stdout == f"camply, version {metadata.version('camply-web')}\\n"
        result = subprocess.run([sys.executable, '-c', 'import sys, camply.cli.main; print(sorted(m for m in sys.modules if m.startswith(("camply.server", "camply.worker", "camply.providers", "camply.db"))))'],
                                check=True, capture_output=True, text=True)
        assert result.stdout == '[]\\n'
    """)


def test_population_help_is_offline(install: Callable[[str], Installation]) -> None:
    """The CLI population command lists its flags without a provider call."""
    install("").run("""
        import subprocess
        import sys
        from pathlib import Path
        result = subprocess.run([str(Path(sys.executable).with_name('camply')), 'db', 'metadata', '--help'],
                                check=True, capture_output=True, text=True)
        assert '--provider-id' in result.stdout
        assert 'all' in result.stdout
        assert 'ReserveCalifornia' in result.stdout
    """)


def test_frontend_serve_finds_assets_without_server(
    install: Callable[[str], Installation],
) -> None:
    """Base installs render Nginx configuration using their own packaged assets."""
    install("").run(
        """
        import json
        import sys
        from pathlib import Path
        from unittest.mock import patch
        import camply
        from camply.cli.main import cli
        from click.testing import CliRunner

        expected = (Path(camply.__file__).parent / 'server' / 'static').resolve()

        def execute(executable: str, args: list[str]) -> None:
            '''Check rendered configuration before replacing the process.'''
            assert executable == '/synthetic/nginx'
            config = Path(args[args.index('-c') + 1])
            server = config.with_name('server.conf').read_text()
            assert 'root ' + json.dumps(str(expected), ensure_ascii=False) + ';' in server
            assert (expected / 'index.html').is_file()
            assert (expected / 'assets').is_dir()
            assert 'try_files $uri $uri/ /index.html;' in server
            assert 'proxy_pass "http://synthetic-api.invalid:9000";' in server
            assert 'proxy_ssl_server_name on;' in server
            raise SystemExit(0)

        with patch('shutil.which', return_value='/synthetic/nginx'), patch('os.execv', side_effect=execute):
            result = CliRunner().invoke(cli, ['serve', 'frontend'])
        assert result.exit_code == 0, result.output
        assert result.output == ''
        assert not any(name.startswith(('camply.server', 'camply.worker', 'camply.providers', 'camply.db')) for name in sys.modules)
    """,
        settings={"CAMPLY_BACKEND_URL": "http://synthetic-api.invalid:9000"},
    )


def test_installed_migrations_preserve_history(
    install: Callable[[str], Installation],
) -> None:
    """Upgrade fresh and earlier-revision SQLite files using wheel-owned resources."""
    install("").run("""
        import asyncio
        from pathlib import Path
        import sqlalchemy as sa
        from alembic import command
        from alembic.script import ScriptDirectory
        from camply.db.config import DatabaseConfig
        from camply.db.migration import get_alembic_config

        for scenario in ('fresh', 'earlier'):
            path = Path.cwd() / f'{scenario}.sqlite'
            path.unlink(missing_ok=True)
            config = get_alembic_config(DatabaseConfig(HOST=f'/{path}'))
            scripts = ScriptDirectory.from_config(config)
            assert len(scripts.get_heads()) == 1
            assert Path(scripts.dir, 'env.py').is_file()
            assert Path(scripts.dir, 'script.py.mako').is_file()
            if scenario == 'earlier':
                command.upgrade(config, '067d9d721253')
                with sa.create_engine(f'sqlite:///{path}').begin() as connection:
                    connection.execute(sa.text("INSERT INTO providers (id, name, url, enabled) VALUES (9001, 'Synthetic Provider', 'https://example.invalid', 1)"))
                command.upgrade(config, 'd027a1b2c3d4')
                with sa.create_engine(f'sqlite:///{path}').begin() as connection:
                    connection.execute(sa.text("INSERT INTO users (id, email, is_admin, is_early_access_user, scanning_enabled) VALUES ('u1', 'wheel@example.test', 0, 1, 1)"))
                    connection.execute(sa.text("INSERT INTO campgrounds (id, provider_id, name, reservable, enabled) VALUES ('cg1', 9001, 'Wheel Camp', 1, 1)"))
                    connection.execute(sa.text("INSERT INTO unique_targets (id, provider_id, campground_id, start_date, end_date, hash) VALUES ('t1', 9001, 'cg1', '2027-07-01', '2027-07-03', 'wheel-hash')"))
                    connection.execute(sa.text("INSERT INTO user_scans (id, user_id, target_id, is_active, min_stay_length, require_electric) VALUES ('s1', 'u1', 't1', 1, 1, 0)"))
            command.upgrade(config, 'head')
            with sa.create_engine(f'sqlite:///{path}').connect() as connection:
                assert connection.execute(sa.text('SELECT version_num FROM alembic_version')).scalar_one() == scripts.get_current_head()
                if scenario == 'earlier':
                    assert connection.execute(sa.text('SELECT name FROM providers WHERE id=9001')).scalar_one() == 'Synthetic Provider'
                    assert connection.execute(sa.text("SELECT destination_type FROM user_scans WHERE id='s1'")).scalar_one() == 'campground'
                    assert connection.execute(sa.text('SELECT count(*) FROM scan_targets')).scalar_one() == 1
    """)


def test_runtime_help_and_missing_dependencies(
    install: Callable[[str], Installation],
) -> None:
    """Base installs expose launcher help and useful errors without runtime imports."""
    install("").run("""
        import os
        import sys
        from unittest.mock import patch
        from click.testing import CliRunner
        from camply.cli.main import cli

        for command, hint in (
            (['serve'], 'camply-web[server]'),
            (['serve', 'frontend'], 'Nginx'),
            (['serve', 'backend'], 'camply-web[server]'),
            (['serve', 'worker'], 'camply-web[distributed]'),
            (['serve', 'beat'], 'camply-web[distributed]'),
            (['serve', 'healthcheck', 'worker'], 'camply-web[distributed]'),
        ):
            help_result = CliRunner().invoke(cli, [*command, '--help'])
            assert help_result.exit_code == 0, help_result.output
            unrelated = None if command == ['serve', 'frontend'] else '/unrelated/bin/runtime'
            with patch.dict(os.environ, {'PATH': ''}), patch('shutil.which', return_value=unrelated):
                result = CliRunner().invoke(cli, command)
            assert result.exit_code == 1, result.output
            assert hint in result.stderr, result.stderr
        assert not any(name.startswith(('camply.server', 'camply.worker', 'camply.db', 'camply.providers')) for name in sys.modules)
    """)


def test_healthchecks_without_optional_runtimes(
    install: Callable[[str], Installation],
) -> None:
    """Base installs can probe HTTP and beat state without bootstrapping any service."""
    install("").run("""
        import json
        import os
        import sys
        import time
        from contextlib import nullcontext
        from pathlib import Path
        from unittest.mock import patch
        import httpx2
        from click.testing import CliRunner
        from camply.cli.main import cli

        for role in ([], ['backend'], ['frontend'], ['worker'], ['beat']):
            result = CliRunner().invoke(cli, ['serve', 'healthcheck', *role, '--help'])
            assert result.exit_code == 0, result.output
        for role in ([], ['backend'], ['frontend']):
            with patch('httpx2.stream', return_value=nullcontext(httpx2.Response(200))):
                result = CliRunner().invoke(cli, ['serve', 'healthcheck', *role])
            assert result.exit_code == 0, result.output
        path = Path.cwd() / 'synthetic-beat.json'
        path.write_text(json.dumps({'pid': os.getpid(), 'timestamp': time.time()}))
        result = CliRunner().invoke(cli, ['serve', 'healthcheck', 'beat', '--heartbeat-file', str(path)])
        assert result.exit_code == (1 if os.name == 'nt' else 0), result.output
        path.unlink()
        assert not any(name.startswith(('camply.server', 'camply.worker', 'camply.providers', 'camply.db')) for name in sys.modules)
    """)


def test_base_provider_cooldown_and_proxy_config_without_optional_extras(
    install: Callable[[str], Installation],
) -> None:
    """Base wheel supports shared provider cooldown and opt-in proxy pools without extras."""
    install("").run(
        """
        import asyncio
        import importlib.util
        import sys
        from unittest.mock import AsyncMock, MagicMock
        import httpx2
        from camply.providers.base import BaseProvider, RetryStrategy, RetryTransport
        from camply.providers.errors import ProxyPoolExhaustedError
        from camply.providers.proxy import ProxyPool
        from camply.providers.transport_config import ProviderTransportConfig

        for module in ('prometheus_client', 'celery', 'redis', 'fastapi', 'sentry_sdk'):
            assert importlib.util.find_spec(module) is None, module

        cfg = ProviderTransportConfig()
        endpoints = cfg.parsed_proxies()
        assert len(endpoints) == 2
        assert endpoints[0].label == 'proxy-0 (http://proxy1.invalid:8080)'
        assert 'alice' not in repr(cfg) and 'supersecret' not in repr(cfg)
        assert 'alice' not in repr(endpoints[0]) and 'supersecret' not in repr(endpoints[0])

        async def exercise() -> None:
            pool = ProxyPool(
                endpoints,
                quarantine_seconds=30.0,
                max_wait_seconds=60.0,
                exhausted_policy='fail',
            )
            transport = RetryTransport(
                retry_strategy=RetryStrategy(max_retries=2, jitter=False),
                provider_name='BaseWheelProvider',
                proxy_pool=pool,
            )
            p0 = MagicMock(spec=httpx2.AsyncHTTPTransport)
            p1 = MagicMock(spec=httpx2.AsyncHTTPTransport)
            p0.handle_async_request = AsyncMock(
                return_value=httpx2.Response(
                    429,
                    headers={'Retry-After': '15'},
                    request=httpx2.Request('GET', 'https://example.invalid'),
                )
            )
            p1.handle_async_request = AsyncMock(
                return_value=httpx2.Response(
                    200,
                    request=httpx2.Request('GET', 'https://example.invalid'),
                )
            )
            p0.aclose = AsyncMock()
            p1.aclose = AsyncMock()
            transport._proxy_transports[0] = p0
            transport._proxy_transports[1] = p1
            transport._inner = MagicMock(spec=httpx2.AsyncHTTPTransport)
            transport._inner.handle_async_request = AsyncMock(
                side_effect=AssertionError('direct egress must never be used')
            )
            transport._inner.aclose = AsyncMock()

            resp = await transport.handle_async_request(
                httpx2.Request('GET', 'https://example.invalid')
            )
            assert resp.status_code == 200
            p0.handle_async_request.assert_awaited_once()
            p1.handle_async_request.assert_awaited_once()
            transport._inner.handle_async_request.assert_not_awaited()

            pool.quarantine(1, provider_name='BaseWheelProvider', reason='403')
            try:
                await transport.handle_async_request(
                    httpx2.Request('GET', 'https://example.invalid')
                )
            except ProxyPoolExhaustedError as exc:
                assert 'alice' not in str(exc)
                assert 'supersecret' not in str(exc)
            else:
                raise AssertionError('Expected ProxyPoolExhaustedError')

            await transport.aclose()
            p0.aclose.assert_awaited_once()
            p1.aclose.assert_awaited_once()

        asyncio.run(exercise())
        assert BaseProvider is not None
        assert not any(name.startswith(('camply.server', 'camply.worker')) for name in sys.modules)
        """,
        settings={
            "CAMPLY_PROXY_URLS": (
                "http://alice:supersecret@proxy1.invalid:8080,"
                "http://proxy2.invalid:8080"
            ),
            "CAMPLY_PROXY_EXHAUSTED_POLICY": "fail",
        },
    )
