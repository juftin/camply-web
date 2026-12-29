"""Permit and tour catalog retirement relies on verified metadata."""

from dataclasses import replace
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import select

from camply.db.config import DatabaseConfig
from camply.db.coverage import get_or_create_offering_target
from camply.db.models import Offering, UniqueTarget, UserScan
from camply.providers.recreation_gov.offerings import RecreationOffering
from camply.providers.recreation_gov.provider import RecreationGovProvider
from camply.worker.engine import catalog
from camply.worker.engine.catalog import replace_offering_catalog


@pytest.mark.anyio
async def test_verified_catalog_preserves_stable_identity(
    local_data: tuple[DatabaseConfig, UniqueTarget, UserScan],
) -> None:
    item = RecreationOffering(
        kind="wilderness_permit",
        facility_id="233261",
        native_id="291",
        name="Genevieve",
        facility_name="Desolation Wilderness",
        timezone="America/Los_Angeles",
        booking_url="https://www.recreation.gov/permits/233261",
        party_limit=12,
    )
    database, _, _ = local_data
    async with database.get_session() as session:
        await replace_offering_catalog(session, 1, item.kind, item.facility_id, [item])
        await session.flush()
        added = await session.scalar(select(Offering))
        assert added is not None
        assert added.active
        offering_id = added.id

        await replace_offering_catalog(session, 1, item.kind, item.facility_id, [])
        assert not added.active
        await replace_offering_catalog(session, 1, item.kind, item.facility_id, [item])
        assert added.active and added.id == offering_id


@pytest.mark.anyio
async def test_catalog_keeps_browse_only_listings_without_downgrading_existing_watches(
    local_data: tuple[DatabaseConfig, UniqueTarget, UserScan],
) -> None:
    """Persist discovery metadata even when an optional detail check is unavailable."""
    database, _, _ = local_data
    watched = RecreationOffering(
        kind="scheduled_tour",
        facility_id="401",
        native_id="402",
        name="Evening Tour",
        facility_name="Example Cave",
        timezone="America/Denver",
        booking_url="https://www.recreation.gov/ticket/401/ticket/402",
        party_limit=8,
    )
    browse = replace(
        watched,
        native_id="facility:401",
        reservable=True,
        monitorable=None,
        party_limit=None,
    )
    async with database.get_session() as session:
        await replace_offering_catalog(
            session, 1, watched.kind, watched.facility_id, [watched]
        )
        await session.flush()
        original = await session.scalar(
            select(Offering).where(Offering.native_id == watched.native_id)
        )
        assert original is not None
        await replace_offering_catalog(
            session,
            1,
            watched.kind,
            watched.facility_id,
            [
                browse,
                replace(
                    watched,
                    reservable=False,
                    monitorable=None,
                    party_limit=None,
                    coordinates=(37, -109),
                    recreation_area_id="synthetic-area",
                ),
            ],
            retire_missing=False,
        )
        await session.flush()
        assert original.monitorable and original.party_limit == 8
        assert original.reservable is False
        assert (original.latitude, original.longitude) == (37, -109)
        assert original.recreation_area_id == "synthetic-area"
        await replace_offering_catalog(
            session,
            1,
            watched.kind,
            watched.facility_id,
            [replace(watched, coordinates=None, recreation_area_id=None)],
            retire_missing=False,
        )
        await session.flush()
        assert (original.latitude, original.longitude) == (None, None)
        assert original.recreation_area_id is None
        listing = await session.scalar(
            select(Offering).where(Offering.native_id == browse.native_id)
        )
        assert listing is not None and listing.active and not listing.monitorable
        assert listing.reservable is True
        await replace_offering_catalog(
            session,
            1,
            watched.kind,
            watched.facility_id,
            [replace(browse, reservable=None)],
        )
        assert listing.reservable is True


@pytest.mark.anyio
@pytest.mark.parametrize("kind", ["wilderness_permit", "scheduled_tour"])
async def test_refresh_preserves_watches_on_partial_permits_and_tour_parent_correction(
    local_data: tuple[DatabaseConfig, UniqueTarget, UserScan],
    monkeypatch: pytest.MonkeyPatch,
    kind: str,
) -> None:
    database, window, campsite_scan = local_data
    monkeypatch.setattr(catalog, "db", database)
    item = RecreationOffering(
        kind=kind,
        facility_id="400",
        native_id="410",
        name="Example offering",
        facility_name="Example site",
        timezone="America/Denver",
        booking_url="https://www.recreation.gov/",
        party_limit=8,
    )
    async with database.get_session() as session:
        await replace_offering_catalog(session, 1, kind, item.facility_id, [item])
        await session.flush()
        offering = await session.scalar(select(Offering))
        assert offering is not None
        target = await get_or_create_offering_target(
            session, offering, window.start_date, window.end_date
        )
        scan = UserScan(
            user_id=campsite_scan.user_id,
            target_id=target.id,
            provider_id=1,
            destination_type=kind,
            offering_id=offering.id,
            destination_name=offering.name,
            party_size=2,
            start_date=window.start_date,
            end_date=window.end_date,
            definition_hash="saved-offering",
        )
        session.add(scan)
        await session.flush()
        scan_id, offering_id, target_id = scan.id, offering.id, target.id
        revision, row_version = scan.definition_revision, scan.row_version
        await session.commit()

    provider = RecreationGovProvider()
    partial = replace(item, native_id="411")
    corrected = replace(
        item,
        facility_id="499",
        monitorable=None,
        check_dates=True,
        booking_url="https://www.recreation.gov/ticket/499/ticket/410",
    )
    listings = [partial] if kind == "wilderness_permit" else [corrected]
    monkeypatch.setattr(
        provider, "fetch_offering_catalog", AsyncMock(return_value=listings)
    )
    await catalog.refresh_recreation_offerings(provider, 1)

    async with database.get_session() as session:
        scan = await session.get(UserScan, scan_id)
        offering = await session.get(Offering, offering_id)
        assert scan is not None and scan.offering_id == offering_id
        assert offering is not None and offering.active and offering.monitorable
        if kind == "scheduled_tour":
            assert not offering.check_dates
            assert offering.facility_id == corrected.facility_id
            assert offering.booking_url == corrected.booking_url
            assert scan.target_id != target_id
            assert scan.definition_revision == revision + 1
            assert scan.row_version == row_version + 1
            target = await session.get(UniqueTarget, scan.target_id)
            assert target is not None and target.facility_id == corrected.facility_id
            return
        assert scan.target_id == target_id
        assert scan.definition_revision == revision

    listings.append(replace(item, active=False, monitorable=False))
    await catalog.refresh_recreation_offerings(provider, 1)
    async with database.get_session() as session:
        offering = await session.get(Offering, offering_id)
        scan = await session.get(UserScan, scan_id)
        assert offering is not None and not offering.active
        assert scan is not None and scan.offering_id == offering_id
