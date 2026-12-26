"""Migration and constraint tests for the campsites catalog schema."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic import command

from camply.db.config import DatabaseConfig, DatabaseDrivers
from camply.db.migration import get_alembic_config


def test_campsite_catalog_migration_round_trips(tmp_path: Path) -> None:
    """Migration f6b2c3d4e5a6 upgrades and downgrades cleanly with FK/check constraints."""
    database_file = tmp_path / "campsite_catalog.db"
    config = get_alembic_config(
        DatabaseConfig(
            DRIVERNAME=DatabaseDrivers.SQLITE,
            HOST=f"/{database_file}",
        )
    )
    command.upgrade(config, revision="e5a1c2d3f4b5")
    command.upgrade(config, revision="f6b2c3d4e5a6")

    engine = sa.create_engine(f"sqlite:///{database_file}")
    try:
        with engine.connect() as connection:
            inspector = sa.inspect(connection)
            assert "campsites" in inspector.get_table_names()
            campsite_cols = {col["name"] for col in inspector.get_columns("campsites")}
            assert {
                "provider_id",
                "campground_id",
                "campsite_id",
                "name",
                "campsite_type",
                "capacity",
                "is_electric",
                "is_accessible",
                "permitted_equipment",
                "max_vehicle_length",
                "enabled",
                "site_metadata",
                "created_at",
                "updated_at",
            } <= campsite_cols
            cg_cols = {col["name"] for col in inspector.get_columns("campgrounds")}
            assert {"campsites_attempted_at", "campsites_synced_at"} <= cg_cols
            cg_indexes = {idx["name"] for idx in inspector.get_indexes("campgrounds")}
            assert "ix_campgrounds_campsites_due" in cg_indexes
            site_indexes = {idx["name"] for idx in inspector.get_indexes("campsites")}
            assert "ix_campsites_campground_enabled" in site_indexes
    finally:
        engine.dispose()

    # Check constraints and ON DELETE CASCADE
    with sqlite3.connect(database_file) as conn:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute(
            "INSERT INTO campgrounds (id, provider_id, name, reservable, enabled) "
            "VALUES ('cg-1', 1, 'Pine Creek', 1, 1)"
        )
        conn.execute(
            "INSERT INTO campsites (provider_id, campground_id, campsite_id, name, capacity, max_vehicle_length) "
            "VALUES (1, 'cg-1', 'site-1', 'Site 1', 6, 30)"
        )
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO campsites (provider_id, campground_id, campsite_id, name, max_vehicle_length) "
                "VALUES (1, 'cg-1', 'site-bad-len', 'Bad', 0)"
            )
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO campsites (provider_id, campground_id, campsite_id, name, capacity) "
                "VALUES (1, 'cg-1', 'site-bad-cap', 'Bad', -1)"
            )
        conn.execute("DELETE FROM campgrounds WHERE id = 'cg-1' AND provider_id = 1")
        remaining = conn.execute("SELECT count(*) FROM campsites").fetchone()[0]
        assert remaining == 0
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []

    command.downgrade(config, revision="e5a1c2d3f4b5")
    engine = sa.create_engine(f"sqlite:///{database_file}")
    try:
        with engine.connect() as connection:
            inspector = sa.inspect(connection)
            assert "campsites" not in inspector.get_table_names()
            cg_cols = {col["name"] for col in inspector.get_columns("campgrounds")}
            assert "campsites_attempted_at" not in cg_cols
            assert "campsites_synced_at" not in cg_cols
    finally:
        engine.dispose()

    command.upgrade(config, revision="head")
    with sqlite3.connect(database_file) as conn:
        assert conn.execute("SELECT version_num FROM alembic_version").fetchall() == [
            ("fb4ce8d9ab7f",)
        ]
