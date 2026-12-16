"""Verify the message migration on existing SQLite and PostgreSQL schemas."""

import io
from pathlib import Path

import pytest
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
            foreign_keys = inspector.get_foreign_keys("admin_messages")
            assert {fk["constrained_columns"][0] for fk in foreign_keys} == {
                "sender_id",
                "initiator_admin_id",
            }
            assert all(
                fk["referred_table"] == "users"
                and fk["options"]["ondelete"] == "CASCADE"
                for fk in foreign_keys
            )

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
    command.upgrade(config, revision="e4f8a9c1b2d3:63cedbbf58cf", sql=True)
    sql = output.getvalue()
    assert "CREATE TABLE admin_messages" in sql
    assert "FOREIGN KEY(sender_id) REFERENCES users (id) ON DELETE CASCADE" in sql
    assert "CREATE TABLE admin_message_replies" in sql
    assert (
        "FOREIGN KEY(message_id) REFERENCES admin_messages (id) ON DELETE CASCADE"
        in sql
    )
    assert "FOREIGN KEY(author_id) REFERENCES users (id) ON DELETE CASCADE" in sql
    assert (
        "FOREIGN KEY(initiator_admin_id) REFERENCES users (id) ON DELETE CASCADE" in sql
    )


def test_reply_migration_preserves_existing_messages(tmp_path: Path) -> None:
    """Verify an existing message across upgrade, cascade, and downgrade."""
    database = tmp_path / "threads.sqlite"
    config = get_alembic_config(
        DatabaseConfig(DRIVERNAME=DatabaseDrivers.SQLITE, HOST=f"/{database}")
    )
    command.upgrade(config, revision="be51f5ec66dc")
    engine = sa.create_engine(f"sqlite:///{database}")
    owner, thread, reply = "a" * 32, "b" * 32, "c" * 32
    try:
        with engine.begin() as connection:
            connection.exec_driver_sql(
                "INSERT INTO users (id, email, is_early_access_user, ntfy_topic) "
                "VALUES (?, ?, ?, ?)",
                (owner, "camper@example.test", True, "thread-migration-test"),
            )
            connection.exec_driver_sql(
                "INSERT INTO admin_messages (id, sender_id, subject, message) "
                "VALUES (?, ?, ?, ?)",
                (thread, owner, "Scan help", "Why did my scan stop?"),
            )

        command.upgrade(config, revision="1ddb87f5175b")
        with engine.begin() as connection:
            connection.exec_driver_sql("PRAGMA foreign_keys=ON")
            connection.exec_driver_sql(
                "INSERT INTO admin_message_replies "
                "(id, message_id, author_id, author_is_admin, message) "
                "VALUES (?, ?, ?, ?, ?)",
                (reply, thread, owner, False, "I checked the dates."),
            )

        command.upgrade(config, revision="head")
        with engine.connect() as connection:
            connection.exec_driver_sql("PRAGMA foreign_keys=ON")
            assert (
                connection.scalar(sa.text("SELECT message FROM admin_message_replies"))
                == "I checked the dates."
            )
            assert (
                connection.scalar(
                    sa.text("SELECT initiator_admin_id FROM admin_messages")
                )
                is None
            )
            connection.exec_driver_sql(
                "DELETE FROM admin_messages WHERE id = ?", (thread,)
            )
            assert (
                connection.scalar(sa.text("SELECT COUNT(*) FROM admin_message_replies"))
                == 0
            )
            connection.rollback()

        with engine.begin() as connection:
            connection.exec_driver_sql(
                "UPDATE admin_messages SET initiator_admin_id = ? WHERE id = ?",
                (owner, thread),
            )
        with pytest.raises(RuntimeError, match="Administrator-started conversations"):
            command.downgrade(config, revision="1ddb87f5175b")
        with engine.begin() as connection:
            connection.exec_driver_sql(
                "UPDATE admin_messages SET initiator_admin_id = NULL"
            )

        command.downgrade(config, revision="be51f5ec66dc")
        with engine.connect() as connection:
            assert not sa.inspect(connection).has_table("admin_message_replies")
            assert (
                connection.scalar(sa.text("SELECT subject FROM admin_messages"))
                == "Scan help"
            )
    finally:
        engine.dispose()
