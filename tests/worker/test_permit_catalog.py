"""Permit and tour catalog retirement relies on verified metadata."""

import pytest
from sqlalchemy import select

from camply.db.models import Offering
from camply.providers.recreation_gov.offerings import RecreationOffering
from camply.worker.engine.catalog import replace_offering_catalog


@pytest.mark.anyio
async def test_verified_catalog_preserves_stable_identity(local_data):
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
