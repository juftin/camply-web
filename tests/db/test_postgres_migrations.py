"""Opt-in PostgreSQL regression for the revision graph shared by both runtimes."""

import asyncio
import datetime as dt
import os
import subprocess
import time
import uuid
from unittest.mock import AsyncMock

import psycopg
import pytest
import sqlalchemy as sa

from camply.db.config import DatabaseConfig, DatabaseDrivers
from camply.db.migration import upgrade_database
from camply.db.models import (
    NotificationOutbox,
    Offering,
    OfferingCheck,
    OpeningSnapshot,
    UniqueTarget,
    User,
    UserScan,
)
from camply.server.routers.offering_scans import offering_response
from camply.worker import outbox
from camply.worker.engine.offering_scanner import opening_notification
from tests.db.test_permit_monitoring_migration import (
    PILOT_PARENT,
    assert_check_backfill,
    assert_pilot_upgrade,
    seed_campsite_watches,
    seed_covered_permit,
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
        upgrade_database(database, revision="b041c76d2fa8")
        with engine.begin() as connection:
            assert_pilot_upgrade(connection)
            seed_covered_permit(connection)
        upgrade_database(database)
        upgrade_database(database)
        with engine.begin() as connection:
            assert_check_backfill(connection)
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

    asyncio.run(verify_postgres_offering_snapshot(database))
    asyncio.run(verify_postgres_offering_claim(database))


async def verify_postgres_offering_snapshot(database: DatabaseConfig) -> None:
    """Observe a committed poll through a reader with the previous check in memory."""
    target_id, offering_id, scan_id = (uuid.UUID(int=i) for i in (6, 7, 8))
    now = dt.datetime.now(dt.UTC)
    day = now.date() + dt.timedelta(days=2)
    async with database.get_session() as reader:
        scan = await reader.get(UserScan, scan_id)
        target = await reader.get(UniqueTarget, target_id)
        previous = await reader.get(OfferingCheck, (target_id, offering_id))
        assert scan is not None and target is not None and previous is not None
        assert not previous.failed and target.attempt_error_category is None

        # Commit a newly observed snapshot while this reader retains the old target and check.
        async with database.get_session() as writer:
            check = await writer.get(OfferingCheck, (target_id, offering_id))
            assert check is not None
            check.last_checked_at = now
            writer.add(
                OpeningSnapshot(
                    target_id=target_id,
                    offering_id=offering_id,
                    native_key=day.isoformat(),
                    local_date=day,
                    remaining=4,
                    unit="people",
                    observed_at=now,
                )
            )
            await writer.commit()
        async with database.get_session() as writer:
            check = await writer.get(OfferingCheck, (target_id, offering_id))
            written_target = await writer.get(UniqueTarget, target_id)
            assert check is not None and written_target is not None
            check.failed = True
            written_target.attempt_error_category = "provider_error"
            await writer.commit()

        scan.start_date = scan.end_date = day
        offering = await reader.get(Offering, offering_id)
        opening = await reader.get(
            OpeningSnapshot, (target_id, offering_id, day.isoformat())
        )
        assert offering is not None and opening is not None
        intent = NotificationOutbox(
            scan_revision=scan.definition_revision,
            payload=opening_notification(
                offering, scan, [opening], "https://example.test", summary=False
            ).model_dump(mode="json"),
        )
        with pytest.raises(outbox._OfferingAvailabilityPending):
            await outbox._current_offering_payload(reader, intent, scan, target, now)

        detail, openings = await offering_response(reader, scan)
        assert detail.check_status == "failed"
        assert detail.last_checked_at == now
        assert [(opening.remaining, opening.is_stale) for opening in openings] == [
            (4, True)
        ]


async def verify_postgres_offering_claim(database: DatabaseConfig) -> None:
    """A failure committed after validation must defer only the affected alert."""
    target_id, offering_id, scan_id = (uuid.UUID(int=i) for i in (6, 7, 8))
    now = dt.datetime.now(dt.UTC)
    async with database.get_session() as session:
        scan = await session.get(UserScan, scan_id)
        offering = await session.get(Offering, offering_id)
        check = await session.get(OfferingCheck, (target_id, offering_id))
        opening = await session.scalar(
            sa.select(OpeningSnapshot).where(
                OpeningSnapshot.target_id == target_id,
                OpeningSnapshot.offering_id == offering_id,
            )
        )
        assert (
            scan is not None
            and offering is not None
            and check is not None
            and opening is not None
        )
        user = await session.get(User, scan.user_id)
        assert user is not None
        user.notification_providers = ["pushover"]
        user.pushover_token = "synthetic"
        day = opening.local_date
        scan.start_date = scan.end_date = day
        check.failed = False
        healthy = Offering(
            provider_id=offering.provider_id,
            kind=offering.kind,
            facility_id=offering.facility_id,
            native_id="healthy-zone",
            name="Healthy Zone",
            facility_name=offering.facility_name,
            timezone=offering.timezone,
            booking_url=offering.booking_url,
            active=True,
        )
        session.add(healthy)
        await session.flush()
        healthy_scan = UserScan(
            user_id=user.id,
            target_id=target_id,
            offering_id=healthy.id,
            party_size=2,
            provider_id=offering.provider_id,
            destination_type="wilderness_permit",
            destination_name=healthy.name,
            start_date=day,
            end_date=day,
            definition_hash="healthy-zone",
        )
        healthy_opening = OpeningSnapshot(
            target_id=target_id,
            offering_id=healthy.id,
            native_key=day.isoformat(),
            local_date=day,
            remaining=4,
            unit="people",
            observed_at=now,
        )
        session.add_all(
            [
                healthy_scan,
                healthy_opening,
                OfferingCheck(
                    target_id=target_id,
                    offering_id=healthy.id,
                    last_checked_at=now,
                    failed=False,
                ),
            ]
        )
        await session.flush()

        for watched, item, match, due in (
            (scan, offering, opening, now - dt.timedelta(seconds=1)),
            (healthy_scan, healthy, healthy_opening, now),
        ):
            session.add(
                NotificationOutbox(
                    detection_id=uuid.uuid4(),
                    user_id=user.id,
                    scan_id=watched.id,
                    target_id=target_id,
                    channel="pushover",
                    delivery_key=match.native_key,
                    payload=opening_notification(
                        item, watched, [match], "https://example.test", summary=False
                    ).model_dump(mode="json"),
                    payload_kind="offering",
                    scan_revision=watched.definition_revision,
                    created_at=now,
                    next_attempt_at=due,
                )
            )
        await session.commit()

    read_snapshot = outbox.read_offering_snapshot
    published_failure = False

    async def publish_after_read(session, target, offering):
        snapshot = await read_snapshot(session, target, offering)
        nonlocal published_failure
        if offering == offering_id and not published_failure:
            async with database.get_session() as publisher:
                check = await publisher.get(OfferingCheck, (target, offering))
                assert check is not None
                check.failed = True
                await publisher.commit()
            published_failure = True
        return snapshot

    send = AsyncMock(return_value=True)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(outbox, "read_offering_snapshot", publish_after_read)
        await outbox.deliver_next(database, offering_only=True, send=send)
    assert published_failure
    send.assert_awaited_once()
    assert send.await_args.args[1].campsite_name == "Healthy Zone"
    async with database.get_session() as session:
        deferred = await session.scalar(
            sa.select(NotificationOutbox).where(
                NotificationOutbox.scan_id == scan_id,
            )
        )
        assert deferred is not None
        assert (deferred.status, deferred.attempt_count) == ("pending", 0)
