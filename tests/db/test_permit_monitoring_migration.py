"""Check that the pilot migration preserves existing campground targets."""

import sqlite3
from pathlib import Path

import pytest
from alembic import command

from camply.db.config import DatabaseConfig, DatabaseDrivers
from camply.db.migration import get_alembic_config


def test_pilot_upgrade_preserves_legacy_targets(tmp_path: Path) -> None:
    database = tmp_path / "pilot.db"
    config = get_alembic_config(
        DatabaseConfig(DRIVERNAME=DatabaseDrivers.SQLITE, HOST=f"/{database}")
    )
    command.upgrade(config, "ac54d97f5b21")
    with sqlite3.connect(database) as connection:
        connection.execute(
            "INSERT INTO campgrounds (id, provider_id, name, reservable, enabled) "
            "VALUES ('233261', 1, 'Campground', 1, 1)"
        )
        connection.execute(
            "INSERT INTO unique_targets (id, provider_id, campground_id, start_date, end_date, hash) "
            "VALUES ('00000000000000000000000000000001', 1, '233261', "
            "'2027-06-01', '2027-06-02', 'legacy')"
        )

    command.upgrade(config, "head")
    with sqlite3.connect(database) as connection:
        connection.execute("PRAGMA foreign_keys=ON")
        assert connection.execute(
            "SELECT kind, campground_id, facility_id, hash FROM unique_targets"
        ).fetchall() == [("campground", "233261", None, "legacy")]
        connection.execute(
            "INSERT INTO unique_targets (id, provider_id, kind, facility_id, start_date, end_date, hash) "
            "VALUES ('00000000000000000000000000000002', 1, 'wilderness_permit', '233261', "
            "'2027-06-01', '2027-06-01', 'permit')"
        )
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                "UPDATE unique_targets SET campground_id='233261' WHERE hash='permit'"
            )
        assert not connection.execute("PRAGMA foreign_key_check").fetchall()
