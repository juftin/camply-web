"""Verify the ``mobile_devices`` migration on SQLite and PostgreSQL."""

import io
import sqlite3
import uuid
from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic import command

from camply.db.config import DatabaseConfig, DatabaseDrivers
from camply.db.migration import get_alembic_config


def test_mobile_device_migration_round_trips(tmp_path: Path) -> None:
    """Upgrade, inspect schema/indexes/constraints, downgrade, and re-upgrade cleanly."""
    database_file = tmp_path / "mobile_devices.db"
    config = get_alembic_config(
        DatabaseConfig(
            DRIVERNAME=DatabaseDrivers.SQLITE,
            HOST=f"/{database_file}",
        )
    )
    command.upgrade(config, revision="c7e4f9a2d813")
    command.upgrade(config, revision="c7e4a9b2f108")

    engine = sa.create_engine(f"sqlite:///{database_file}")
    try:
        with engine.connect() as connection:
            inspector = sa.inspect(connection)
            assert "mobile_devices" in inspector.get_table_names()

            columns = {
                column["name"]: column
                for column in inspector.get_columns("mobile_devices")
            }
            assert set(columns) == {
                "id",
                "user_id",
                "platform",
                "push_token",
                "device_name",
                "created_at",
                "updated_at",
                "last_seen_at",
            }
            assert columns["id"]["nullable"] is False
            assert columns["user_id"]["nullable"] is False
            assert columns["platform"]["nullable"] is False
            assert columns["push_token"]["nullable"] is False
            assert columns["device_name"]["nullable"] is True
            assert columns["created_at"]["nullable"] is False
            assert columns["updated_at"]["nullable"] is False
            assert columns["last_seen_at"]["nullable"] is False

            foreign_keys = inspector.get_foreign_keys("mobile_devices")
            assert len(foreign_keys) == 1
            assert foreign_keys[0]["referred_table"] == "users"
            assert foreign_keys[0]["constrained_columns"] == ["user_id"]
            assert foreign_keys[0]["options"]["ondelete"] == "CASCADE"

            indexes = {
                idx["name"]: idx for idx in inspector.get_indexes("mobile_devices")
            }
            assert indexes["ix_mobile_devices_user_id"]["column_names"] == ["user_id"]
            assert indexes["ix_mobile_devices_push_token"]["column_names"] == [
                "push_token"
            ]
            assert indexes["ix_mobile_devices_push_token"]["unique"] == 1
    finally:
        engine.dispose()

    command.downgrade(config, revision="c7e4f9a2d813")
    with sqlite3.connect(database_file) as connection:
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            ).fetchall()
        }
        assert "mobile_devices" not in tables
        assert connection.execute(
            "SELECT version_num FROM alembic_version"
        ).fetchall() == [("c7e4f9a2d813",)]

    command.upgrade(config, revision="head")
    with sqlite3.connect(database_file) as connection:
        assert connection.execute(
            "SELECT version_num FROM alembic_version"
        ).fetchall() == [("c7e4a9b2f108",)]


def test_mobile_device_migration_constraints_and_cascade(tmp_path: Path) -> None:
    """Enforce platform check, token uniqueness, and user cascade delete."""
    database_file = tmp_path / "mobile_devices_cascade.db"
    config = get_alembic_config(
        DatabaseConfig(
            DRIVERNAME=DatabaseDrivers.SQLITE,
            HOST=f"/{database_file}",
        )
    )
    command.upgrade(config, revision="head")

    with sqlite3.connect(database_file) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        user_a = uuid.uuid4().hex
        user_b = uuid.uuid4().hex
        dev_a = uuid.uuid4().hex
        dev_b = uuid.uuid4().hex
        connection.execute(
            "INSERT INTO users (id, email, is_early_access_user, ntfy_topic) "
            "VALUES (?, ?, 0, ?), (?, ?, 0, ?)",
            (
                user_a,
                "a@example.test",
                f"camply-{user_a[:7]}",
                user_b,
                "b@example.test",
                f"camply-{user_b[:7]}",
            ),
        )
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                "INSERT INTO mobile_devices (id, user_id, platform, push_token) "
                "VALUES (?, ?, ?, ?)",
                (uuid.uuid4().hex, user_a, "web", "synthetic-invalid-platform"),
            )
        connection.execute(
            "INSERT INTO mobile_devices (id, user_id, platform, push_token, device_name) "
            "VALUES (?, ?, 'ios', ?, 'iPhone'), (?, ?, 'android', ?, 'Pixel')",
            (dev_a, user_a, "token-a", dev_b, user_b, "token-b"),
        )
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                "INSERT INTO mobile_devices (id, user_id, platform, push_token) "
                "VALUES (?, ?, 'ios', ?)",
                (uuid.uuid4().hex, user_b, "token-a"),
            )
        connection.execute("DELETE FROM users WHERE id = ?", (user_a,))
        remaining = connection.execute(
            "SELECT id, user_id FROM mobile_devices"
        ).fetchall()
        assert remaining == [(dev_b, user_b)]
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []


def test_mobile_device_migration_compiles_for_postgresql() -> None:
    """PostgreSQL compiles ``mobile_devices`` creation, constraints, indexes, and downgrade."""
    config = get_alembic_config(DatabaseConfig(DRIVERNAME=DatabaseDrivers.POSTGRES))
    output = io.StringIO()
    config.output_buffer = output
    command.upgrade(config, revision="c7e4f9a2d813:c7e4a9b2f108", sql=True)
    sql = output.getvalue()
    assert "CREATE TABLE mobile_devices" in sql
    assert "TIMESTAMP WITH TIME ZONE" in sql
    assert "FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE" in sql
    assert "ck_mobile_devices_platform" in sql
    assert "CREATE INDEX ix_mobile_devices_user_id ON mobile_devices" in sql
    assert "CREATE UNIQUE INDEX ix_mobile_devices_push_token ON mobile_devices" in sql

    output.truncate(0)
    output.seek(0)
    command.downgrade(config, revision="c7e4a9b2f108:c7e4f9a2d813", sql=True)
    downgrade_sql = output.getvalue()
    assert "DROP INDEX ix_mobile_devices_push_token" in downgrade_sql
    assert "DROP INDEX ix_mobile_devices_user_id" in downgrade_sql
    assert "DROP TABLE mobile_devices" in downgrade_sql
