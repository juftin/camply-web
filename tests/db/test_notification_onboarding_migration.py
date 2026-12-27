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


def test_multi_notification_providers_migration_backfills_and_widens_outbox_uq(
    tmp_path: Path,
) -> None:
    """Upgrade converts legacy notification_provider to JSON list and widens outbox UQ."""
    database_file = tmp_path / "multi_providers.db"
    config = get_alembic_config(
        DatabaseConfig(
            DRIVERNAME=DatabaseDrivers.SQLITE,
            HOST=f"/{database_file}",
        )
    )
    command.upgrade(config, revision="b4d8e2c6a910")

    u_wp = uuid.uuid4().hex
    u_ntfy = uuid.uuid4().hex
    u_po_set = uuid.uuid4().hex
    u_po_empty = uuid.uuid4().hex
    det_id = uuid.uuid4().hex
    target_id = uuid.uuid4().hex
    scan_id = uuid.uuid4().hex
    with sqlite3.connect(database_file) as connection:
        connection.executemany(
            "INSERT INTO users (id, email, is_early_access_user, ntfy_topic, notification_provider, pushover_token) "
            "VALUES (?, ?, 1, ?, ?, ?)",
            [
                (u_wp, "wp@example.test", f"t-{u_wp[:6]}", "web_push", None),
                (u_ntfy, "ntfy@example.test", f"t-{u_ntfy[:6]}", "ntfy", None),
                (u_po_set, "po@example.test", f"t-{u_po_set[:6]}", "pushover", "key1"),
                (
                    u_po_empty,
                    "empty@example.test",
                    f"t-{u_po_empty[:6]}",
                    "pushover",
                    None,
                ),
            ],
        )
        connection.execute(
            "INSERT INTO campgrounds (id, provider_id, name, reservable, enabled) "
            "VALUES ('cg-multi', 1, 'Multi Camp', 1, 1)"
        )
        connection.execute(
            "INSERT INTO unique_targets (id, provider_id, campground_id, start_date, end_date, hash) "
            "VALUES (?, 1, 'cg-multi', '2027-07-01', '2027-07-05', 'hash-multi')",
            (target_id,),
        )
        connection.execute(
            "INSERT INTO user_scans "
            "(id, user_id, target_id, campground_id, destination_type, provider_id, destination_name, selected_campgrounds, "
            "start_date, end_date, definition_hash, definition_revision, coverage_revision, row_version, "
            "is_active, min_stay_length, require_electric, require_accessible) "
            "VALUES (?, ?, ?, 'cg-multi', 'campground', 1, 'Multi Camp', '[]', '2027-07-01', '2027-07-05', 'def-hash', 1, 1, 1, 1, 1, 0, 0)",
            (scan_id, u_wp, target_id),
        )
        connection.commit()

    command.upgrade(config, revision="c9e3a5b7d102")

    with sqlite3.connect(database_file) as connection:
        rows = dict(
            connection.execute(
                "SELECT email, notification_providers FROM users"
            ).fetchall()
        )
        assert rows["wp@example.test"] == '["web_push"]'
        assert rows["ntfy@example.test"] == '["ntfy"]'
        assert rows["po@example.test"] == '["pushover"]'
        assert rows["empty@example.test"] == "[]"

        # Two channels can coexist for the same (detection_id, scan_id, delivery_key).
        for ch in ("web_push", "ntfy"):
            connection.execute(
                "INSERT INTO notification_outbox "
                "(id, detection_id, scan_id, channel, delivery_key, payload, status, attempt_count, next_attempt_at, created_at) "
                "VALUES (?, ?, ?, ?, 'summary', '{}', 'pending', 0, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)",
                (uuid.uuid4().hex, det_id, scan_id, ch),
            )
        connection.commit()
        assert connection.execute(
            "SELECT COUNT(*) FROM notification_outbox WHERE detection_id = ?",
            (det_id,),
        ).fetchone() == (2,)

    command.downgrade(config, revision="b4d8e2c6a910")
    with sqlite3.connect(database_file) as connection:
        assert connection.execute(
            "SELECT COUNT(*) FROM notification_outbox WHERE detection_id = ?",
            (det_id,),
        ).fetchone() == (1,)
        restored = dict(
            connection.execute(
                "SELECT email, notification_provider FROM users"
            ).fetchall()
        )
        assert restored["wp@example.test"] == "web_push"
        assert restored["ntfy@example.test"] == "ntfy"
        assert restored["po@example.test"] == "pushover"
        assert restored["empty@example.test"] == "pushover"

    command.upgrade(config, revision="c9e3a5b7d102")
    with sqlite3.connect(database_file) as connection:
        assert connection.execute(
            "SELECT version_num FROM alembic_version"
        ).fetchall() == [("c9e3a5b7d102",)]
