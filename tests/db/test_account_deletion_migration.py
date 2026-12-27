"""Verify the ``account_data_deletion`` migration on SQLite and PostgreSQL."""

import io
import sqlite3
import uuid
from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic import command

from camply.db.config import DatabaseConfig, DatabaseDrivers
from camply.db.migration import get_alembic_config


def test_account_deletion_migration_round_trips(tmp_path: Path) -> None:
    """Upgrade, inspect schema/FKs/indexes, downgrade, and re-upgrade cleanly."""
    database_file = tmp_path / "account_deletion.db"
    config = get_alembic_config(
        DatabaseConfig(
            DRIVERNAME=DatabaseDrivers.SQLITE,
            HOST=f"/{database_file}",
        )
    )
    command.upgrade(config, revision="d1a967f9320b")
    command.upgrade(config, revision="e4f8a9c1b2d3")

    engine = sa.create_engine(f"sqlite:///{database_file}")
    try:
        with engine.connect() as connection:
            inspector = sa.inspect(connection)
            assert "deleted_identities" in inspector.get_table_names()

            di_cols = {
                col["name"]: col for col in inspector.get_columns("deleted_identities")
            }
            assert set(di_cols) == {"subject_hash", "deleted_at", "expires_at"}
            assert di_cols["subject_hash"]["nullable"] is False
            assert di_cols["deleted_at"]["nullable"] is False
            assert di_cols["expires_at"]["nullable"] is False

            di_indexes = {
                idx["name"]: idx for idx in inspector.get_indexes("deleted_identities")
            }
            assert di_indexes["ix_deleted_identities_expires_at"]["column_names"] == [
                "expires_at"
            ]

            audit_cols = {
                col["name"]: col for col in inspector.get_columns("admin_audit_events")
            }
            assert audit_cols["actor_id"]["nullable"] is True
            audit_fks = [
                fk
                for fk in inspector.get_foreign_keys("admin_audit_events")
                if fk["constrained_columns"] == ["actor_id"]
            ]
            assert len(audit_fks) == 1
            assert audit_fks[0]["referred_table"] == "users"
            assert audit_fks[0]["options"].get("ondelete") == "SET NULL"

            scan_fks = [
                fk
                for fk in inspector.get_foreign_keys("user_scans")
                if fk["constrained_columns"] == ["user_id"]
            ]
            assert len(scan_fks) == 1
            assert scan_fks[0]["referred_table"] == "users"
            assert scan_fks[0]["options"].get("ondelete") == "CASCADE"
    finally:
        engine.dispose()

    command.downgrade(config, revision="d1a967f9320b")
    engine = sa.create_engine(f"sqlite:///{database_file}")
    try:
        with engine.connect() as connection:
            inspector = sa.inspect(connection)
            assert "deleted_identities" not in inspector.get_table_names()
            audit_cols = {
                col["name"]: col for col in inspector.get_columns("admin_audit_events")
            }
            assert audit_cols["actor_id"]["nullable"] is False
    finally:
        engine.dispose()

    command.upgrade(config, revision="e4f8a9c1b2d3")
    with sqlite3.connect(database_file) as connection:
        assert connection.execute(
            "SELECT version_num FROM alembic_version"
        ).fetchall() == [("e4f8a9c1b2d3",)]


def test_account_deletion_migration_cascades_and_sets_null(tmp_path: Path) -> None:
    """Deleting a user cascades owned scans/sessions/push while preserving shared targets and audit history."""
    database_file = tmp_path / "deletion_fk.db"
    config = get_alembic_config(
        DatabaseConfig(
            DRIVERNAME=DatabaseDrivers.SQLITE,
            HOST=f"/{database_file}",
        )
    )
    command.upgrade(config, revision="e4f8a9c1b2d3")

    with sqlite3.connect(database_file) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        user_a = uuid.uuid4().hex
        user_b = uuid.uuid4().hex
        target_id = uuid.uuid4().hex
        scan_a = uuid.uuid4().hex
        scan_b = uuid.uuid4().hex
        audit_id = uuid.uuid4().hex
        session_id = uuid.uuid4().hex
        sub_id = uuid.uuid4().hex
        req_id = uuid.uuid4().hex

        connection.execute(
            "INSERT INTO campgrounds (id, provider_id, name, reservable, enabled) "
            "VALUES ('cg-del', 1, 'Cascade Campground', 1, 1)"
        )
        connection.execute(
            "INSERT INTO users (id, email, is_early_access_user, ntfy_topic) "
            "VALUES (?, ?, 1, ?), (?, ?, 1, ?)",
            (
                user_a,
                "a@example.test",
                f"camply-{user_a[:7]}",
                user_b,
                "b@example.test",
                f"camply-{user_b[:7]}",
            ),
        )
        connection.execute(
            "INSERT INTO unique_targets (id, provider_id, campground_id, start_date, end_date, hash) "
            "VALUES (?, 1, 'cg-del', '2027-07-01', '2027-07-03', 'hash-del')",
            (target_id,),
        )
        for scan_id, uid in ((scan_a, user_a), (scan_b, user_b)):
            connection.execute(
                "INSERT INTO user_scans "
                "(id, user_id, target_id, destination_type, provider_id, campground_id, destination_name, "
                "selected_campgrounds, start_date, end_date, definition_hash, is_active, min_stay_length, require_electric) "
                "VALUES (?, ?, ?, 'campground', 1, 'cg-del', 'Cascade Campground', '[]', '2027-07-01', '2027-07-03', ?, 1, 1, 0)",
                (scan_id, uid, target_id, f"def-{uid}"),
            )
            connection.execute(
                "INSERT INTO scan_targets (scan_id, target_id, coverage_revision, outcome) "
                "VALUES (?, ?, 1, 'pending')",
                (scan_id, target_id),
            )

        connection.execute(
            "INSERT INTO user_sessions (id, user_id, expires_at) VALUES (?, ?, '2099-01-01 00:00:00')",
            (session_id, user_a),
        )
        connection.execute(
            "INSERT INTO web_push_subscriptions (id, user_id, endpoint, p256dh, auth) "
            "VALUES (?, ?, 'https://push.example.test/sub-a', 'key', 'auth')",
            (sub_id, user_a),
        )
        connection.execute(
            "INSERT INTO admin_audit_events (id, actor_id, action, subject_type, subject_id) "
            "VALUES (?, ?, 'user.is_invited', 'user', ?)",
            (audit_id, user_a, user_b),
        )
        connection.execute(
            "INSERT INTO access_requests (id, email, status, reviewed_by_id, user_id) "
            "VALUES (?, 'b@example.test', 'approved', ?, ?)",
            (req_id, user_a, user_b),
        )

        connection.execute("DELETE FROM users WHERE id = ?", (user_a,))

        assert connection.execute("SELECT id FROM user_scans").fetchall() == [(scan_b,)]
        assert connection.execute("SELECT scan_id FROM scan_targets").fetchall() == [
            (scan_b,)
        ]
        assert connection.execute("SELECT id FROM user_sessions").fetchall() == []
        assert (
            connection.execute("SELECT id FROM web_push_subscriptions").fetchall() == []
        )
        assert connection.execute("SELECT id FROM unique_targets").fetchall() == [
            (target_id,)
        ]
        assert connection.execute(
            "SELECT id, actor_id FROM admin_audit_events"
        ).fetchall() == [(audit_id, None)]
        assert connection.execute(
            "SELECT id, reviewed_by_id, user_id FROM access_requests"
        ).fetchall() == [(req_id, None, user_b)]
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []


def test_account_deletion_downgrade_refuses_null_actors(tmp_path: Path) -> None:
    """Downgrading is blocked when audit events reference deleted actors."""
    database_file = tmp_path / "downgrade_guard.db"
    config = get_alembic_config(
        DatabaseConfig(
            DRIVERNAME=DatabaseDrivers.SQLITE,
            HOST=f"/{database_file}",
        )
    )
    command.upgrade(config, revision="e4f8a9c1b2d3")

    with sqlite3.connect(database_file) as connection:
        connection.execute(
            "INSERT INTO admin_audit_events (id, actor_id, action, subject_type, subject_id) "
            "VALUES (?, NULL, 'user.is_invited', 'user', ?)",
            (uuid.uuid4().hex, uuid.uuid4().hex),
        )

    with pytest.raises(RuntimeError, match="deleted administrators"):
        command.downgrade(config, revision="d1a967f9320b")


def test_account_deletion_migration_compiles_for_postgresql() -> None:
    """PostgreSQL compiles upgrade and downgrade DDL cleanly."""
    config = get_alembic_config(DatabaseConfig(DRIVERNAME=DatabaseDrivers.POSTGRES))
    output = io.StringIO()
    config.output_buffer = output
    command.upgrade(config, revision="d1a967f9320b:e4f8a9c1b2d3", sql=True)
    sql = output.getvalue()
    assert "CREATE TABLE deleted_identities" in sql
    assert "CREATE INDEX ix_deleted_identities_expires_at ON deleted_identities" in sql
    assert "DROP CONSTRAINT admin_audit_events_actor_id_fkey" in sql
    assert "DROP NOT NULL" in sql
    assert (
        "ADD CONSTRAINT fk_admin_audit_events_actor_id_users "
        "FOREIGN KEY(actor_id) REFERENCES users (id) ON DELETE SET NULL"
    ) in sql
    assert "DROP CONSTRAINT user_scans_user_id_fkey" in sql
    assert (
        "ADD CONSTRAINT fk_user_scans_user_id_users "
        "FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE"
    ) in sql

    output.truncate(0)
    output.seek(0)
    command.downgrade(config, revision="e4f8a9c1b2d3:d1a967f9320b", sql=True)
    downgrade_sql = output.getvalue()
    assert "DROP CONSTRAINT fk_user_scans_user_id_users" in downgrade_sql
    assert "DROP CONSTRAINT fk_admin_audit_events_actor_id_users" in downgrade_sql
    assert "SET NOT NULL" in downgrade_sql
    assert "DROP INDEX ix_deleted_identities_expires_at" in downgrade_sql
    assert "DROP TABLE deleted_identities" in downgrade_sql
