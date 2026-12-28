"""Verify the permit migration against saved campsite and area watches."""

import uuid
from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic import command
from sqlalchemy.engine import Connection

from camply.db.config import DatabaseConfig, DatabaseDrivers
from camply.db.migration import get_alembic_config

PILOT_PARENT = "ac54d97f5b21"
TARGET_ID = uuid.UUID(int=1).hex
CAMPSITE_SCAN_ID = uuid.UUID(int=2).hex
AREA_SCAN_ID = uuid.UUID(int=3).hex
OWNER_ID = uuid.UUID(int=4).hex


def seed_campsite_watches(connection: Connection) -> None:
    """Create both campsite variants and a queued delivery using the old schema."""
    connection.execute(
        sa.text(
            "INSERT INTO recreation_areas (id, provider_id, name, reservable, enabled) "
            "VALUES ('pilot-area', 1, 'Synthetic area', true, true)"
        )
    )
    connection.execute(
        sa.text(
            "INSERT INTO campgrounds (id, provider_id, name, reservable, enabled) "
            "VALUES ('233261', 1, 'Synthetic campground', true, true)"
        )
    )
    connection.execute(
        sa.text(
            "INSERT INTO users (id, email, is_early_access_user) VALUES (:owner, 'pilot@example.test', false)"
        ),
        {"owner": OWNER_ID},
    )
    connection.execute(
        sa.text(
            "INSERT INTO unique_targets (id, provider_id, campground_id, start_date, end_date, hash) "
            "VALUES (:target, 1, '233261', '2027-06-01', '2027-06-02', 'legacy')"
        ),
        {"target": TARGET_ID},
    )
    connection.execute(
        sa.text(
            "INSERT INTO user_scans (id, user_id, target_id, destination_type, "
            "provider_id, campground_id, recreation_area_id, coverage_mode, destination_name, "
            "selected_campgrounds, start_date, end_date, definition_hash, is_active, min_stay_length, require_electric) "
            "VALUES (:scan, :owner, :target, :kind, 1, :campground, :area, :mode, :kind, "
            "'[]', '2027-06-01', '2027-06-02', :kind, true, 1, false)"
        ),
        [
            {
                "scan": CAMPSITE_SCAN_ID,
                "owner": OWNER_ID,
                "target": TARGET_ID,
                "kind": "campground",
                "campground": "233261",
                "area": None,
                "mode": None,
            },
            {
                "scan": AREA_SCAN_ID,
                "owner": OWNER_ID,
                "target": None,
                "kind": "recreation_area",
                "campground": None,
                "area": "pilot-area",
                "mode": "all",
            },
        ],
    )
    connection.execute(
        sa.text(
            "INSERT INTO scan_targets (scan_id, target_id) VALUES (:scan, :target)"
        ),
        [
            {"scan": scan, "target": TARGET_ID}
            for scan in (CAMPSITE_SCAN_ID, AREA_SCAN_ID)
        ],
    )
    connection.execute(
        sa.text(
            "INSERT INTO notification_outbox (id, detection_id, user_id, scan_id, target_id, "
            "delivery_key, payload, status, attempt_count, next_attempt_at, created_at) "
            "VALUES (:id, :id, :owner, :scan, :target, 'legacy-delivery', '{}', 'pending', 0, "
            "CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
        ),
        {
            "id": uuid.UUID(int=5).hex,
            "owner": OWNER_ID,
            "scan": CAMPSITE_SCAN_ID,
            "target": TARGET_ID,
        },
    )


def assert_pilot_upgrade(connection: Connection) -> None:
    """Verify retained relationships and typed pilot storage after upgrade."""
    assert connection.execute(
        sa.text("SELECT kind, campground_id, facility_id, hash FROM unique_targets")
    ).all() == [("campground", "233261", None, "legacy")]
    assert connection.execute(
        sa.text(
            "SELECT s.destination_type, s.coverage_mode, t.hash FROM user_scans s "
            "JOIN scan_targets st ON st.scan_id=s.id JOIN unique_targets t ON st.target_id=t.id "
            "ORDER BY s.destination_type"
        )
    ).all() == [("campground", None, "legacy"), ("recreation_area", "all", "legacy")]
    assert connection.execute(
        sa.text(
            "SELECT n.delivery_key, n.payload_kind, n.status, s.destination_type "
            "FROM notification_outbox n JOIN user_scans s ON n.scan_id=s.id"
        )
    ).one() == ("legacy-delivery", "campground", "pending", "campground")

    target, offering, scan = (uuid.UUID(int=i).hex for i in (6, 7, 8))
    connection.execute(
        sa.text(
            "INSERT INTO unique_targets (id, provider_id, kind, facility_id, start_date, end_date, hash) "
            "VALUES (:id, 1, 'wilderness_permit', '233261', '2027-06-01', '2027-06-01', 'permit')"
        ),
        {"id": target},
    )
    connection.execute(
        sa.text(
            "INSERT INTO offerings (id, provider_id, kind, facility_id, native_id, name, facility_name, timezone, booking_url) "
            "VALUES (:id, 1, 'wilderness_permit', '233261', '233261', 'Zone', 'Park', 'America/Los_Angeles', "
            "'https://www.recreation.gov/permits/233261')"
        ),
        {"id": offering},
    )
    connection.execute(
        sa.text(
            "INSERT INTO user_scans (id, user_id, target_id, destination_type, provider_id, "
            "offering_id, party_size, observed_definition_revision, last_matching_openings, destination_name, "
            "selected_campgrounds, start_date, end_date, definition_hash, is_active, min_stay_length, require_electric) "
            "VALUES (:scan, :owner, :target, 'wilderness_permit', 1, :offering, 2, 1, "
            "'[\"2027-06-01\"]', 'Zone', '[]', '2027-06-01', '2027-06-01', 'permit', true, 1, false)"
        ),
        {"scan": scan, "owner": OWNER_ID, "target": target, "offering": offering},
    )
    assert connection.execute(
        sa.text(
            "SELECT s.observed_definition_revision, o.native_id, t.kind FROM user_scans s "
            "JOIN offerings o ON s.offering_id=o.id JOIN unique_targets t ON s.target_id=t.id "
            "WHERE s.definition_hash='permit'"
        )
    ).one() == (1, "233261", "wilderness_permit")
    scans = sa.Table("user_scans", sa.MetaData(), autoload_with=connection)
    assert connection.scalar(
        sa.select(scans.c.last_matching_openings).where(
            scans.c.definition_hash == "permit"
        )
    ) == ["2027-06-01"]

    for invalid in (
        "UPDATE unique_targets SET campground_id='233261' WHERE hash='permit'",
        "UPDATE user_scans SET end_date='2027-05-31' WHERE definition_hash='permit'",
        "UPDATE user_scans SET party_size=0 WHERE definition_hash='permit'",
    ):
        with pytest.raises(sa.exc.IntegrityError), connection.begin_nested():
            connection.execute(sa.text(invalid))


def seed_covered_permit(connection: Connection) -> None:
    """Seed a successful permit window using the preceding coverage column."""
    targets = sa.Table("unique_targets", sa.MetaData(), autoload_with=connection)
    connection.execute(
        targets.update()
        .where(targets.c.hash == "permit")
        .values(
            checked_permit_zones=["233261"],
            last_checked_at=sa.func.current_timestamp(),
        )
    )


def assert_check_backfill(connection: Connection) -> None:
    """Keep known coverage and its timestamp when upgrading a populated pilot."""
    assert connection.execute(
        sa.text(
            "SELECT c.last_checked_at = t.last_checked_at, c.failed, o.native_id "
            "FROM offering_checks c JOIN unique_targets t ON t.id=c.target_id "
            "JOIN offerings o ON o.id=c.offering_id"
        )
    ).one() == (True, False, "233261")


def test_pilot_upgrade_preserves_legacy_targets(tmp_path: Path) -> None:
    """Populate a previous SQLite schema and check the resulting upgrade."""
    database = tmp_path / "pilot.db"
    config = get_alembic_config(
        DatabaseConfig(DRIVERNAME=DatabaseDrivers.SQLITE, HOST=f"/{database}")
    )
    engine = sa.create_engine(f"sqlite:///{database}")
    try:
        command.upgrade(config, PILOT_PARENT)
        with engine.begin() as connection:
            seed_campsite_watches(connection)
        command.upgrade(config, "b041c76d2fa8")
        with engine.begin() as connection:
            connection.exec_driver_sql("PRAGMA foreign_keys=ON")
            assert_pilot_upgrade(connection)
            seed_covered_permit(connection)
        command.upgrade(config, "head")
        with engine.begin() as connection:
            connection.exec_driver_sql("PRAGMA foreign_keys=ON")
            assert_check_backfill(connection)
            assert not connection.exec_driver_sql("PRAGMA foreign_key_check").all()
    finally:
        engine.dispose()
