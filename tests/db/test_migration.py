"""Exercise the packaged migration history independently of checkout paths."""

import sqlite3
from pathlib import Path

import pytest
from alembic import command
from alembic.script import ScriptDirectory
from sqlalchemy import inspect

from camply.db.config import DatabaseConfig, DatabaseDrivers
from camply.db.migration import (
    delete_database,
    drop_all_tables,
    get_alembic_config,
    upgrade_database,
)


def test_migration_config_uses_packaged_history() -> None:
    """Runtime configuration finds the complete graph without developer hooks."""
    config = get_alembic_config()
    scripts = ScriptDirectory.from_config(config)
    assert scripts.get_heads() == ["30c4b85b2ade"]
    assert len(list(scripts.walk_revisions())) == 57
    assert config.config_file_name is None
    assert config.get_section("post_write_hooks") is None
    assert (Path(scripts.dir) / "env.py").is_file()
    assert (Path(scripts.dir) / "script.py.mako").is_file()


@pytest.mark.parametrize("earlier_revision", [None, "067d9d721253"])
def test_migration_upgrade_is_cwd_independent(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    earlier_revision: str | None,
) -> None:
    """Fresh and previously versioned SQLite databases upgrade from another cwd."""
    database_file = tmp_path / "synthetic.sqlite"
    config = get_alembic_config(
        DatabaseConfig(
            DRIVERNAME=DatabaseDrivers.SQLITE,
            HOST=f"/{database_file}",
        )
    )
    monkeypatch.chdir(tmp_path)
    if earlier_revision:
        command.upgrade(config, revision=earlier_revision)
        with sqlite3.connect(database_file) as connection:
            connection.execute(
                "INSERT INTO providers (id, name, url, enabled) VALUES (?, ?, ?, ?)",
                (999, "Synthetic provider", "https://synthetic.example.test", True),
            )
    command.upgrade(config, revision="head")
    with sqlite3.connect(database_file) as connection:
        assert connection.execute(
            "SELECT version_num FROM alembic_version"
        ).fetchone() == ("30c4b85b2ade",)
        if earlier_revision:
            assert connection.execute(
                "SELECT name FROM providers WHERE id = 999"
            ).fetchone() == ("Synthetic provider",)


def test_existing_pushover_account_keeps_server_token_source(tmp_path: Path) -> None:
    """Upgrading adds the source without replacing the saved recipient key."""
    database_file = tmp_path / "pushover.sqlite"
    config = get_alembic_config(
        DatabaseConfig(DRIVERNAME=DatabaseDrivers.SQLITE, HOST=f"/{database_file}")
    )
    command.upgrade(config, "19c042a8ed73")
    with sqlite3.connect(database_file) as connection:
        connection.execute(
            "INSERT INTO users (id, email, pushover_token, is_early_access_user) VALUES (?, ?, ?, false)",
            (
                "10000000000000000000000000000000",
                "synthetic@example.test",
                "synthetic-user-key",
            ),
        )
    command.upgrade(config, "head")
    with sqlite3.connect(database_file) as connection:
        assert connection.execute(
            "SELECT pushover_token, pushover_app_token_source, pushover_app_token FROM users"
        ).fetchone() == ("synthetic-user-key", "server", None)


def test_discovery_backfill_on_existing_catalog(tmp_path: Path) -> None:
    """Backfill browse-only campgrounds and recalculate park eligibility on upgrade."""
    database_file = tmp_path / "catalog.sqlite"
    config = get_alembic_config(
        DatabaseConfig(DRIVERNAME=DatabaseDrivers.SQLITE, HOST=f"/{database_file}")
    )
    command.upgrade(config, "e9a5a092b7ce")
    with sqlite3.connect(database_file) as connection:
        connection.execute(
            "INSERT INTO recreation_areas (id, provider_id, name, reservable, enabled) "
            "VALUES ('example', 1, 'Example Park', true, true)"
        )
        connection.execute(
            "INSERT INTO campgrounds (id, provider_id, recreation_area_id, name, reservable, enabled) "
            "VALUES ('walk', 1, 'example', 'Walk-up Camp', false, true), "
            "('retired', 1, 'example', 'Retired Camp', false, false), "
            "('legacy-day-use', 12, NULL, 'Picnic Area', false, true)"
        )
        connection.execute(
            "INSERT INTO search (id, entity_type, provider_id, provider_name, recreation_area_id, "
            "recreation_area_name, reservable, has_electric, has_water, has_sewer, pets_allowed, ada_accessible) "
            "VALUES ('RecreationArea/1/example/', 'RecreationArea', 1, 'Recreation.gov', "
            "'example', 'Example Park', true, false, false, false, false, false)"
        )
    command.upgrade(config, "head")
    with sqlite3.connect(database_file) as connection:
        assert connection.execute(
            "SELECT id, reservable FROM search ORDER BY id"
        ).fetchall() == [
            ("Campground/1/example/walk", 0),
            ("RecreationArea/1/example/", 0),
        ]
    command.downgrade(config, "e9a5a092b7ce")
    with sqlite3.connect(database_file) as connection:
        assert connection.execute("SELECT id, reservable FROM search").fetchall() == [
            ("RecreationArea/1/example/", 1),
        ]


def test_drop_all_tables_removes_schema_and_migration_state(
    tmp_path: Path,
) -> None:
    """Allow a later migration to rebuild a fully deleted database schema."""
    import asyncio

    database = DatabaseConfig(
        DRIVERNAME=DatabaseDrivers.SQLITE,
        HOST=f"/{tmp_path / 'reset.db'}",
    )
    upgrade_database(database)

    asyncio.run(drop_all_tables(database))

    async def get_tables() -> list[str]:
        engine = database.create_async_engine()
        try:
            async with engine.connect() as connection:
                return await connection.run_sync(
                    lambda sync_connection: inspect(sync_connection).get_table_names()
                )
        finally:
            await engine.dispose()

    assert asyncio.run(get_tables()) == []

    upgrade_database(database)
    assert {"alembic_version", "providers", "users", "user_scans"} <= set(
        asyncio.run(get_tables())
    )


@pytest.mark.asyncio
async def test_delete_database_removes_sqlite_file_and_sidecars(
    tmp_path: Path,
) -> None:
    """Remove every file that preserves a deleted SQLite database state."""
    database_path = tmp_path / "camply.db"
    database = DatabaseConfig(
        DRIVERNAME=DatabaseDrivers.SQLITE,
        HOST=f"/{database_path}",
    )
    sidecars = (
        database_path.with_name("camply.db-journal"),
        database_path.with_name("camply.db-shm"),
        database_path.with_name("camply.db-wal"),
    )
    for path in (database_path, *sidecars):
        path.touch()

    assert await delete_database(database) is True
    assert not any(path.exists() for path in (database_path, *sidecars))
