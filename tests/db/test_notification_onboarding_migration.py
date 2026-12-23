"""Verify the ``notification_onboarding`` migration round-trips and backfills existing users."""

import sqlite3
import uuid
from pathlib import Path

import sqlalchemy as sa
from alembic import command

from camply.db.config import DatabaseConfig, DatabaseDrivers
from camply.db.migration import get_alembic_config


def test_notification_onboarding_migration_round_trips_and_backfills(
    tmp_path: Path,
) -> None:
    """Upgrade backfills pre-existing users while leaving newly inserted users null."""
    database_file = tmp_path / "notification_onboarding.db"
    config = get_alembic_config(
        DatabaseConfig(
            DRIVERNAME=DatabaseDrivers.SQLITE,
            HOST=f"/{database_file}",
        )
    )
    command.upgrade(config, revision="8f9b0edc2a71")

    existing_id = uuid.uuid4().hex
    with sqlite3.connect(database_file) as connection:
        connection.execute(
            "INSERT INTO users (id, email, is_early_access_user, ntfy_topic, notification_provider) "
            "VALUES (?, 'existing@example.test', 1, ?, 'pushover')",
            (existing_id, f"camply-{existing_id[:7]}"),
        )
        connection.commit()

    command.upgrade(config, revision="a7c9e1f3b5d2")

    engine = sa.create_engine(f"sqlite:///{database_file}")
    try:
        with engine.connect() as connection:
            inspector = sa.inspect(connection)
            cols = {col["name"]: col for col in inspector.get_columns("users")}
            assert "notification_onboarding_completed_at" in cols
            assert cols["notification_onboarding_completed_at"]["nullable"] is True
    finally:
        engine.dispose()

    new_id = uuid.uuid4().hex
    with sqlite3.connect(database_file) as connection:
        existing_val = connection.execute(
            "SELECT notification_onboarding_completed_at FROM users WHERE id = ?",
            (existing_id,),
        ).fetchone()
        assert existing_val is not None
        assert existing_val[0] is not None

        connection.execute(
            "INSERT INTO users (id, email, is_early_access_user, ntfy_topic, notification_provider) "
            "VALUES (?, 'new@example.test', 1, ?, 'pushover')",
            (new_id, f"camply-{new_id[:7]}"),
        )
        connection.commit()
        new_val = connection.execute(
            "SELECT notification_onboarding_completed_at FROM users WHERE id = ?",
            (new_id,),
        ).fetchone()
        assert new_val == (None,)

    command.downgrade(config, revision="8f9b0edc2a71")
    engine = sa.create_engine(f"sqlite:///{database_file}")
    try:
        with engine.connect() as connection:
            inspector = sa.inspect(connection)
            cols = {col["name"]: col for col in inspector.get_columns("users")}
            assert "notification_onboarding_completed_at" not in cols
    finally:
        engine.dispose()

    command.upgrade(config, revision="a7c9e1f3b5d2")
    with sqlite3.connect(database_file) as connection:
        assert connection.execute(
            "SELECT version_num FROM alembic_version"
        ).fetchall() == [("a7c9e1f3b5d2",)]
        # Re-upgrade backfills any user rows present at migration time.
        rows = connection.execute(
            "SELECT notification_onboarding_completed_at FROM users"
        ).fetchall()
        assert len(rows) == 2
        assert all(row[0] is not None for row in rows)


def test_web_push_client_type_migration_round_trips(tmp_path: Path) -> None:
    """Upgrade adds nullable client_type column on web_push_subscriptions and downgrade removes it."""
    database_file = tmp_path / "web_push_client_type.db"
    config = get_alembic_config(
        DatabaseConfig(
            DRIVERNAME=DatabaseDrivers.SQLITE,
            HOST=f"/{database_file}",
        )
    )
    command.upgrade(config, revision="a7c9e1f3b5d2")
    command.upgrade(config, revision="b4d8e2c6a910")

    engine = sa.create_engine(f"sqlite:///{database_file}")
    try:
        with engine.connect() as connection:
            cols = {
                col["name"]: col
                for col in sa.inspect(connection).get_columns("web_push_subscriptions")
            }
            assert "client_type" in cols
            assert cols["client_type"]["nullable"] is True
    finally:
        engine.dispose()

    command.downgrade(config, revision="a7c9e1f3b5d2")
    engine = sa.create_engine(f"sqlite:///{database_file}")
    try:
        with engine.connect() as connection:
            cols = {
                col["name"]: col
                for col in sa.inspect(connection).get_columns("web_push_subscriptions")
            }
            assert "client_type" not in cols
    finally:
        engine.dispose()

    command.upgrade(config, revision="b4d8e2c6a910")
    with sqlite3.connect(database_file) as connection:
        assert connection.execute(
            "SELECT version_num FROM alembic_version"
        ).fetchall() == [("b4d8e2c6a910",)]
