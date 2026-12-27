"""Opt-in PostgreSQL regression for the revision graph shared by both runtimes."""

import os
import subprocess
import time

import psycopg
import pytest
import sqlalchemy as sa

from camply.db.config import DatabaseConfig, DatabaseDrivers
from camply.db.migration import upgrade_database
from tests.db.test_permit_monitoring_migration import (
    PILOT_PARENT,
    assert_pilot_upgrade,
    seed_campsite_watches,
)


@pytest.mark.skipif(
    os.environ.get("CAMPLY_POSTGRES_SMOKE") != "1",
    reason="Run task backend:migration:test",
)
def test_postgres_populated_upgrade() -> None:
    """Upgrade a populated prior release in a disposable, loopback-only database."""
    container = subprocess.check_output(
        [
            "docker",
            "run",
            "--detach",
            "--rm",
            "--publish",
            "127.0.0.1::5432",
            "--env",
            "POSTGRES_HOST_AUTH_METHOD=trust",
            "postgres:17-alpine",
        ],
        text=True,
    ).strip()
    try:
        port = int(
            subprocess.check_output(["docker", "port", container, "5432"], text=True)
            .strip()
            .rsplit(":", 1)[1]
        )
        deadline = time.monotonic() + 30
        while True:
            try:
                with psycopg.connect(
                    host="127.0.0.1",
                    port=port,
                    user="postgres",
                    dbname="postgres",
                    connect_timeout=1,
                ) as connection:
                    connection.execute("SELECT 1")
                break
            except psycopg.OperationalError:
                assert time.monotonic() < deadline, (
                    "Test-owned PostgreSQL did not start"
                )
                time.sleep(0.1)
        verify_postgres_populated_upgrade(port)
    finally:
        subprocess.run(
            ["docker", "rm", "--force", container], check=False, capture_output=True
        )


def verify_postgres_populated_upgrade(port: int) -> None:
    """Exercise the upgrade against a disposable PostgreSQL listener."""
    database = DatabaseConfig(
        DRIVERNAME=DatabaseDrivers.POSTGRES,
        HOST="127.0.0.1",
        PORT=port,
        USERNAME="postgres",
        DATABASE="postgres",
    )
    upgrade_database(database, revision="09367969f1a4")
    with psycopg.connect(
        host=database.HOST, port=port, user="postgres", dbname="postgres"
    ) as connection:
        before = connection.execute(
            "SELECT id, name FROM providers ORDER BY id"
        ).fetchall()
    upgrade_database(database, revision=PILOT_PARENT)
    engine = sa.create_engine(
        f"postgresql+psycopg://postgres@127.0.0.1:{port}/postgres"
    )
    try:
        with engine.begin() as connection:
            seed_campsite_watches(connection)
        upgrade_database(database)
        upgrade_database(database)
        with engine.begin() as connection:
            assert_pilot_upgrade(connection)
    finally:
        engine.dispose()
    with psycopg.connect(
        host=database.HOST, port=port, user="postgres", dbname="postgres"
    ) as connection:
        assert connection.execute(
            "SELECT id, name FROM providers ORDER BY id"
        ).fetchall() == [
            *before,
            (12, "Washington State Parks"),
            (13, "ReserveAmerica"),
            (14, "Wisconsin State Parks"),
            (15, "Michigan State Parks"),
            (16, "Tacoma Power Parks"),
            (17, "Parks Canada"),
            (18, "BC Parks"),
            (19, "Ontario Parks"),
            (20, "Nova Scotia Parks"),
            (21, "Manitoba Parks"),
            (22, "Newfoundland & Labrador Provincial Parks"),
            (23, "Gatineau Park"),
            (24, "Long Point Region"),
            (25, "Maitland Valley"),
            (26, "St. Clair Region"),
        ]
        assert connection.execute(
            "SELECT url FROM providers WHERE id = 13"
        ).fetchone() == ("https://www.reserveamerica.com",)
        assert connection.execute(
            "SELECT COUNT(*) FROM notification_outbox"
        ).fetchone() == (1,)
        assert connection.execute("SELECT COUNT(*) FROM scan_targets").fetchone() == (
            2,
        )
        assert (
            connection.execute(
                "SELECT catalog_revision FROM providers WHERE id = 1"
            ).fetchone()[0]
            == 0
        )
        assert connection.execute(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_name = 'user_scans' AND column_name IN ('min_rv_length', 'require_accessible') "
            "ORDER BY column_name"
        ).fetchall() == [("min_rv_length",), ("require_accessible",)]
        assert connection.execute(
            "SELECT to_regclass('offerings'), to_regclass('opening_snapshots')"
        ).fetchone() == ("offerings", "opening_snapshots")
        connection.execute(
            "INSERT INTO unique_targets (id, provider_id, kind, facility_id, start_date, end_date, hash) "
            "VALUES ('00000000-0000-0000-0000-000000000009', 1, 'scheduled_tour', '234640', "
            "'2027-01-02', '2027-01-02', 'synthetic-tour')"
        )
        with pytest.raises(psycopg.errors.CheckViolation), connection.transaction():
            connection.execute(
                "UPDATE unique_targets SET facility_id=NULL WHERE hash='synthetic-tour'"
            )
