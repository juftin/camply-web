"""Verify the message migration on existing SQLite and PostgreSQL schemas."""

import io
from pathlib import Path

import sqlalchemy as sa
from alembic import command

from camply.db.config import DatabaseConfig, DatabaseDrivers
from camply.db.migration import get_alembic_config


def test_message_migration_round_trip(tmp_path: Path) -> None:
    """Upgrade an existing SQLite database and remove the inbox on downgrade."""
    database = tmp_path / "messages.sqlite"
    config = get_alembic_config(
        DatabaseConfig(DRIVERNAME=DatabaseDrivers.SQLITE, HOST=f"/{database}")
    )
    command.upgrade(config, revision="e4f8a9c1b2d3")
    command.upgrade(config, revision="head")

    engine = sa.create_engine(f"sqlite:///{database}")
    try:
        with engine.connect() as connection:
            inspector = sa.inspect(connection)
            assert inspector.has_table("admin_messages")
            (fk,) = inspector.get_foreign_keys("admin_messages")
            assert fk["constrained_columns"] == ["sender_id"]
            assert fk["referred_table"] == "users"
            assert fk["options"]["ondelete"] == "CASCADE"

        command.downgrade(config, revision="e4f8a9c1b2d3")
        with engine.connect() as connection:
            inspector = sa.inspect(connection)
            assert not inspector.has_table("admin_messages")
            assert inspector.has_table("users")
    finally:
        engine.dispose()


def test_message_migration_compiles_for_postgresql() -> None:
    """Check PostgreSQL DDL without requiring a running server."""
    config = get_alembic_config(DatabaseConfig(DRIVERNAME=DatabaseDrivers.POSTGRES))
    output = io.StringIO()
    config.output_buffer = output
    command.upgrade(config, revision="e4f8a9c1b2d3:be51f5ec66dc", sql=True)
    sql = output.getvalue()
    assert "CREATE TABLE admin_messages" in sql
    assert "FOREIGN KEY(sender_id) REFERENCES users (id) ON DELETE CASCADE" in sql
