"""
Tests for the db package configuration and utilities.
"""

import pytest

from camply.db.config import DatabaseConfig, DatabaseDrivers
from camply.db.utils import format_description


class TestDatabaseConfig:
    """Tests for DatabaseConfig (DbSettings) env var loading."""

    def test_default_values(self) -> None:
        """Test default config values."""
        config = DatabaseConfig()
        assert config.DRIVERNAME == DatabaseDrivers.SQLITE
        assert config.USERNAME == "camply"

    def test_env_var_overrides(self) -> None:
        """Test that environment variables override defaults."""
        with pytest.MonkeyPatch.context() as mp:
            mp.setenv("CAMPLY_DB_DRIVERNAME", "postgresql+psycopg")
            mp.setenv("CAMPLY_DB_HOST", "localhost")
            mp.setenv("CAMPLY_DB_PORT", "5432")
            mp.setenv("CAMPLY_DB_DATABASE", "test_camply")

            config = DatabaseConfig()
            assert config.DRIVERNAME == DatabaseDrivers.POSTGRES
            assert config.HOST == "localhost"
            assert config.PORT == 5432
            assert config.DATABASE == "test_camply"

    def test_sqlite_url_format(self) -> None:
        """Test that SQLite URL is formatted as a string path."""
        config = DatabaseConfig()
        url = config.url
        url_str = str(url)
        assert url_str.startswith("sqlite+aiosqlite:///")

    def test_postgres_url_format(self) -> None:
        """Test that PostgreSQL URL is formatted properly."""
        with pytest.MonkeyPatch.context() as mp:
            mp.setenv("CAMPLY_DB_DRIVERNAME", "postgresql+psycopg")
            mp.setenv("CAMPLY_DB_HOST", "pg.example.com")
            mp.setenv("CAMPLY_DB_PORT", "5432")
            mp.setenv("CAMPLY_DB_USERNAME", "test_user")
            mp.setenv("CAMPLY_DB_PASSWORD", "test_pass")
            mp.setenv("CAMPLY_DB_DATABASE", "camply_db")

            config = DatabaseConfig()
            url_str = str(config.url)
            assert "postgresql+psycopg" in url_str
            assert "test_user" in url_str
            assert "pg.example.com" in url_str
            assert "5432" in url_str

    def test_create_async_engine_sqlite(self) -> None:
        """Test that create_async_engine returns a SQLite engine."""
        config = DatabaseConfig()
        engine = config.create_async_engine()
        assert engine is not None
        assert "sqlite+aiosqlite" in str(engine.url)
        # Note: dispose() is async on AsyncEngine; skip in sync test

    def test_get_session_maker(self) -> None:
        """Test that get_session_maker returns a session maker."""
        config = DatabaseConfig()
        maker = config.get_session_maker()
        assert maker is not None

    def test_postgres_unmanaged_session_maker_uses_null_pool(self) -> None:
        """Unmanaged Postgres session makers must not leak idle QueuePools."""
        from sqlalchemy.pool import NullPool

        config = DatabaseConfig(
            DRIVERNAME=DatabaseDrivers.POSTGRES,
            HOST="pg.example.com",
            PORT=5432,
            DATABASE="camply",
        )
        maker = config.get_session_maker()
        engine = maker.kw["bind"]
        assert isinstance(engine.sync_engine.pool, NullPool)

    def test_postgres_statement_timeout_and_pool_settings(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """PostgreSQL engines apply statement_timeout and QueuePool bounds safely."""
        from unittest.mock import MagicMock

        from sqlalchemy.pool import NullPool

        import camply.db.config as db_config_mod

        fake_engine = MagicMock()
        create_mock = MagicMock(return_value=fake_engine)
        monkeypatch.setattr(db_config_mod, "create_async_engine", create_mock)

        config = DatabaseConfig(
            DRIVERNAME=DatabaseDrivers.POSTGRES,
            HOST="pg.example.com",
            PORT=5432,
            DATABASE="camply",
            STATEMENT_TIMEOUT_MS=12000,
            POOL_SIZE=7,
            MAX_OVERFLOW=14,
            POOL_TIMEOUT=45,
        )

        config.create_async_engine()
        kwargs = create_mock.call_args.kwargs
        assert kwargs["connect_args"]["options"] == "-c statement_timeout=12000"
        assert kwargs["pool_pre_ping"] is True
        assert kwargs["pool_size"] == 7
        assert kwargs["max_overflow"] == 14
        assert kwargs["pool_timeout"] == 45

        config.create_async_engine(
            connect_args={"options": "-c search_path=public"},
            poolclass=NullPool,
        )
        null_pool_kwargs = create_mock.call_args.kwargs
        assert (
            null_pool_kwargs["connect_args"]["options"]
            == "-c search_path=public -c statement_timeout=12000"
        )
        assert "pool_size" not in null_pool_kwargs
        assert "max_overflow" not in null_pool_kwargs
        assert "pool_timeout" not in null_pool_kwargs

        config.create_async_engine(
            connect_args={"options": "-c statement_timeout=5000"},
        )
        existing_kwargs = create_mock.call_args.kwargs
        assert existing_kwargs["connect_args"]["options"] == "-c statement_timeout=5000"

        config.create_async_engine(statement_timeout_ms=0)
        disabled_kwargs = create_mock.call_args.kwargs
        assert "connect_args" not in disabled_kwargs

    def test_migrations_disable_statement_timeout(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Online Alembic migrations run with statement_timeout_ms=0."""
        import asyncio
        import importlib.util
        from contextlib import nullcontext
        from pathlib import Path
        from types import SimpleNamespace
        from unittest.mock import AsyncMock, MagicMock

        import alembic

        fake_context = SimpleNamespace(
            config=SimpleNamespace(attributes={}),
            is_offline_mode=lambda: True,
            configure=MagicMock(),
            begin_transaction=nullcontext,
            run_migrations=MagicMock(),
        )
        monkeypatch.setattr(alembic, "context", fake_context)

        env_path = (
            Path(__file__).resolve().parents[2] / "src/camply/db/migrations/env.py"
        )
        spec = importlib.util.spec_from_file_location(
            "camply_test_migrations_env", env_path
        )
        assert spec is not None and spec.loader is not None
        migrations_env = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migrations_env)

        fake_conn = AsyncMock()
        fake_conn.__aenter__.return_value = fake_conn
        fake_engine = MagicMock()
        fake_engine.connect.return_value = fake_conn
        fake_engine.dispose = AsyncMock()
        create_mock = MagicMock(return_value=fake_engine)

        monkeypatch.setattr(DatabaseConfig, "create_async_engine", create_mock)
        asyncio.run(migrations_env.run_migrations_online_async())
        create_mock.assert_called_once_with(statement_timeout_ms=0)


class TestDbModelUtils:
    """Tests for the db utils module."""

    def test_format_description(self) -> None:
        """Test format_description removes excess whitespace."""
        raw = """
            This is a
            multi-line
            description.
        """
        formatted = format_description(raw)
        assert formatted == "This is a multi-line description."
        assert "\n" not in formatted
