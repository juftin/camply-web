"""
Tests for Recreation.gov Provider
"""

import asyncio
import datetime
import os
from pathlib import Path
from unittest.mock import AsyncMock, patch

import httpx2
import pytest

from camply.providers.dto import CampsiteType
from camply.providers.recreation_gov.models.api import CampsiteAvailabilityResponse
from camply.providers.recreation_gov.provider import (
    RecreationGovProvider,
    check_is_electric,
    map_campsite_type,
)


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_catalog_http_failure_keeps_cached_archive(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Keep a previous archive and surface the upstream HTTP status for reporting."""
    monkeypatch.setattr(
        "camply.providers.recreation_gov.provider.platformdirs.user_data_dir",
        lambda **_kwargs: str(tmp_path),
    )
    archive = tmp_path / "RIDBFullExport_V1_JSON.zip"
    archive.write_bytes(b"previous archive")
    os.utime(archive, (0, 0))
    provider = RecreationGovProvider()
    await provider.async_client.aclose()
    async with httpx2.AsyncClient(
        transport=httpx2.MockTransport(lambda _request: httpx2.Response(503))
    ) as client:
        provider.async_client = client
        with pytest.raises(httpx2.HTTPStatusError) as error:
            await provider.download_offline_data()
    assert error.value.response.status_code == 503
    assert archive.read_bytes() == b"previous archive"


def test_map_campsite_type():
    """
    Test that campsite type strings are parsed correctly into standardized enums.
    """
    assert map_campsite_type("Standard Tent Only") == CampsiteType.TENT
    assert map_campsite_type("Tent Only Nonelectric") == CampsiteType.TENT
    assert map_campsite_type("RV Electric") == CampsiteType.RV
    assert map_campsite_type("RV Nonelectric") == CampsiteType.RV
    assert map_campsite_type("Cabin") == CampsiteType.CABIN
    assert map_campsite_type("Yurt") == CampsiteType.CABIN
    assert map_campsite_type("Group Picnic Area") == CampsiteType.OTHER
    assert map_campsite_type(None) == CampsiteType.OTHER


def test_check_is_electric():
    """
    Test electric hookup checking logic from attributes and type.
    """
    from camply.providers.recreation_gov.models.api import (
        RecDotGovAttribute,
        RecDotGovCampsite,
    )

    # 1. Electric in type
    campsite_with_type = RecDotGovCampsite(
        campsite_id=1,
        name="1",
        type="Electric RV",
    )
    assert check_is_electric(campsite_with_type) is True

    # 2. Electric in attributes
    campsite_with_attr = RecDotGovCampsite(
        campsite_id=2,
        name="2",
        attributes=[
            RecDotGovAttribute(
                attribute_id=1,
                attribute_name="Electricity Hookup",
                attribute_value="50 Amp",
            )
        ],
    )
    assert check_is_electric(campsite_with_attr) is True

    # 3. Not electric
    campsite_non_electric = RecDotGovCampsite(
        campsite_id=3,
        name="3",
        attributes=[
            RecDotGovAttribute(
                attribute_id=1,
                attribute_name="Electricity Hookup",
                attribute_value="No",
            )
        ],
    )
    assert check_is_electric(campsite_non_electric) is False


@pytest.mark.anyio
async def test_availability_excludes_checkout_at_month_boundary(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Checkout is excluded from the result and from the queried months."""
    provider = RecreationGovProvider()
    arrival = datetime.date(2030, 12, 31)
    checkout = datetime.date(2031, 1, 1)
    response = CampsiteAvailabilityResponse.model_validate(
        {
            "campsites": {
                "1": {
                    "site": "001",
                    "availabilities": {
                        "2030-12-30T00:00:00Z": "Available",
                        "2030-12-31T00:00:00Z": "Available",
                        "2031-01-01T00:00:00Z": "Available",
                    },
                }
            }
        }
    )
    monthly = AsyncMock(return_value=response)
    monkeypatch.setattr(provider, "make_recdotgov_availability_request", monthly)
    monkeypatch.setattr(
        provider, "paginate_recdotgov_campsites", AsyncMock(return_value=[])
    )

    try:
        sites = await provider.find_availabilities(
            "10", start_date=arrival, end_date=checkout
        )
    finally:
        await provider.async_client.aclose()

    monthly.assert_awaited_once_with(campground_id=10, month=arrival.replace(day=1))
    assert [(site.campsite_id, site.available_dates) for site in sites] == [
        ("1", [arrival])
    ]


@pytest.mark.anyio
@pytest.mark.parametrize("cancel_search", [False, True])
async def test_availability_drains_requests_when_search_stops(
    monkeypatch, cancel_search
):
    """A failed or cancelled check waits for its outstanding requests to stop."""
    metadata_started = asyncio.Event()
    metadata_finished = asyncio.Event()
    monthly_started = asyncio.Event()
    monthly_finished = asyncio.Event()
    error = ValueError("synthetic monthly request failure")
    metadata_task = None

    async def metadata(*, facility_id):
        nonlocal metadata_task
        metadata_task = asyncio.current_task()
        metadata_started.set()
        try:
            await asyncio.Future()
        finally:
            await asyncio.sleep(0)
            metadata_finished.set()

    async def monthly(*, campground_id, month):
        await metadata_started.wait()
        monthly_started.set()
        if not cancel_search:
            raise error
        try:
            await asyncio.Future()
        finally:
            await asyncio.sleep(0)
            monthly_finished.set()

    provider = RecreationGovProvider()
    monkeypatch.setattr(provider, "paginate_recdotgov_campsites", metadata)
    monkeypatch.setattr(provider, "make_recdotgov_availability_request", monthly)
    search = asyncio.create_task(
        provider.find_availabilities(
            "234708", datetime.date(2026, 9, 1), datetime.date(2026, 9, 2)
        )
    )
    try:
        if cancel_search:
            await asyncio.wait_for(monthly_started.wait(), timeout=2)
            search.cancel()
            with pytest.raises(asyncio.CancelledError):
                await search
            assert monthly_finished.is_set()
        else:
            with pytest.raises(ValueError) as exc:
                await asyncio.wait_for(search, timeout=2)
            assert exc.value is error
        assert metadata_finished.is_set()
    finally:
        if metadata_task is not None and not metadata_task.done():
            metadata_task.cancel()
            await asyncio.gather(metadata_task, return_exceptions=True)
        await provider.async_client.aclose()


@pytest.mark.anyio
async def test_sync_metadata():
    """
    Test that sync_metadata calls populate_database.
    """
    provider = RecreationGovProvider()
    with patch.object(
        provider, "populate_database", new_callable=AsyncMock
    ) as mock_populate:
        await provider.sync_metadata()
        mock_populate.assert_called_once()


@pytest.mark.anyio
async def test_recreation_gov_populate_fails_without_provider_record(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Provider metadata refresh must fail if the database record is missing."""
    from types import SimpleNamespace

    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    from camply.db.models import Base

    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    maker = async_sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(
        "camply.providers.recreation_gov.provider.db",
        SimpleNamespace(get_session=maker),
    )
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    provider = RecreationGovProvider()
    try:
        with pytest.raises(RuntimeError, match=r"Provider .* not found in database"):
            await provider.populate_database()
    finally:
        await provider.async_client.aclose()
        await engine.dispose()


def _build_synthetic_catalog(today: datetime.date) -> tuple[object, object, object]:
    """Build synthetic valid area, campground, and empty campground payloads."""
    from camply.providers.recreation_gov.models.campgrounds import (
        RecDotGovCampground,
        RecDotGovCampgroundData,
    )
    from camply.providers.recreation_gov.models.recreation_area import (
        RecDotGovRecreationArea,
        RecDotGovRecreationAreaData,
    )

    valid_areas = RecDotGovRecreationAreaData(
        RECDATA=[
            RecDotGovRecreationArea(
                RecAreaID="area-1",
                OrgRecAreaID=None,
                ParentOrgID=None,
                RecAreaName="Valid Area",
                RecAreaDescription="Desc",
                RecAreaLongitude=-119.5,
                RecAreaLatitude=37.7,
                Reservable=True,
                Enabled=True,
                LastUpdatedDate=today,
            ),
            RecDotGovRecreationArea(
                RecAreaID="nameless",
                OrgRecAreaID=None,
                ParentOrgID=None,
                RecAreaName="",
                RecAreaDescription=None,
                RecAreaLongitude=-119.5,
                RecAreaLatitude=37.7,
                Reservable=True,
                Enabled=True,
                LastUpdatedDate=today,
            ),
        ]
    )
    valid_cgs = RecDotGovCampgroundData(
        RECDATA=[
            RecDotGovCampground(
                FacilityID="cg-1",
                ParentRecAreaID="area-1",
                FacilityName="Valid CG",
                FacilityDescription="Desc",
                FacilityTypeDescription="Campground",
                FacilityLongitude=-119.5,
                FacilityLatitude=37.7,
                Reservable=True,
                Enabled=True,
            )
        ]
    )
    return valid_areas, valid_cgs, RecDotGovCampgroundData(RECDATA=[])


async def _setup_atomic_catalog_db(
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[object, object]:
    """Create an isolated SQLite DB seeded with stale area and campground rows."""
    from types import SimpleNamespace

    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    from camply.db.models import Base, Campground, Provider, RecreationArea

    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    maker = async_sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(
        "camply.providers.recreation_gov.provider.db",
        SimpleNamespace(get_session=maker),
    )
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    async with maker() as session:
        session.add(Provider(id=1, name="Recreation.gov", url="https://recreation.gov"))
        session.add(RecreationArea(id="stale-area", provider_id=1, name="Stale Area"))
        session.add(
            Campground(
                id="stale-cg",
                provider_id=1,
                recreation_area_id="stale-area",
                name="Stale CG",
            )
        )
        await session.commit()
    return engine, maker


@pytest.mark.anyio
async def test_recreation_gov_atomic_catalog_sync_and_enrichment_isolation(
    monkeypatch: pytest.MonkeyPatch, tmp_path: datetime.date | object
) -> None:
    """Reject partial datasets cleanly, soft-disable removed rows, and isolate enrichment failures."""
    from pathlib import Path

    from sqlalchemy import select

    from camply.db.models import Campground, Provider, RecreationArea

    assert isinstance(tmp_path, Path)
    engine, maker = await _setup_atomic_catalog_db(monkeypatch)

    provider = RecreationGovProvider()
    archive = tmp_path / "ridb.zip"
    archive.write_bytes(b"synthetic")
    monkeypatch.setattr(
        provider, "download_offline_data", AsyncMock(return_value=archive)
    )
    valid_areas, valid_cgs, empty_cgs = _build_synthetic_catalog(
        datetime.date(2027, 7, 1)
    )

    def fake_read(_path: Path, data: object) -> object:
        return (
            valid_areas
            if getattr(data, "json_file", "").startswith("RecAreas")
            else empty_cgs
        )

    monkeypatch.setattr(
        "camply.providers.recreation_gov.provider._read_catalog", fake_read
    )
    try:
        with pytest.raises(ValueError, match=r"Incomplete Recreation\.gov catalog"):
            await provider.populate_database()
        async with maker() as session:
            assert (await session.get(Provider, 1)).catalog_revision == 0
            assert (await session.get(Campground, ("stale-cg", 1))).enabled is True

        def fake_read_complete(_path: Path, data: object) -> object:
            return (
                valid_areas
                if getattr(data, "json_file", "").startswith("RecAreas")
                else valid_cgs
            )

        monkeypatch.setattr(
            "camply.providers.recreation_gov.provider._read_catalog",
            fake_read_complete,
        )
        await provider.populate_database()
        async with maker() as session:
            assert (await session.get(Provider, 1)).catalog_revision == 1
            stale_cg = await session.get(Campground, ("stale-cg", 1))
            stale_area = await session.get(RecreationArea, ("stale-area", 1))
            assert stale_cg is not None and stale_cg.enabled is False
            assert stale_area is not None and stale_area.enabled is False
            assert (await session.get(RecreationArea, ("nameless", 1))) is None
            areas = (await session.scalars(select(RecreationArea))).all()
            assert any(area.id == "area-1" and area.enabled for area in areas)

        monkeypatch.setattr(
            provider,
            "enrich_metadata",
            AsyncMock(side_effect=RuntimeError("enrichment failed")),
        )
        with pytest.raises(RuntimeError, match="enrichment failed"):
            await provider.enrich_metadata()
        async with maker() as session:
            assert (await session.get(Provider, 1)).catalog_revision == 1
            assert (await session.get(Campground, ("cg-1", 1))).enabled is True
    finally:
        await provider.async_client.aclose()
        await engine.dispose()


def _write_ridb_zip(archive: object, payloads: dict[str, object]) -> None:
    """Write synthetic RIDB JSON members into a zip archive."""
    import json
    import zipfile
    from pathlib import Path

    assert isinstance(archive, Path)
    with zipfile.ZipFile(archive, "w") as zf:
        for name, data in payloads.items():
            zf.writestr(name, json.dumps(data))


@pytest.mark.anyio
async def test_recreation_gov_ridb_zip_populates_discovery_capabilities(
    monkeypatch: pytest.MonkeyPatch, tmp_path: datetime.date | object
) -> None:
    """Stream RIDB campsite, attribute, and permitted-equipment files into Campground & Search."""
    from pathlib import Path

    from sqlalchemy import select

    from camply.db.models import Campground, Search

    assert isinstance(tmp_path, Path)
    engine, maker = await _setup_atomic_catalog_db(monkeypatch)
    archive = tmp_path / "ridb.zip"
    payloads: dict[str, object] = {
        "RecAreas_API_v1.json": {
            "RECDATA": [
                {
                    "RecAreaID": "area-1",
                    "OrgRecAreaID": None,
                    "ParentOrgID": None,
                    "RecAreaName": "Synthetic Alpine Park",
                    "RecAreaDescription": "Park",
                    "RecAreaLongitude": -119.5,
                    "RecAreaLatitude": 37.7,
                    "Reservable": True,
                    "Enabled": True,
                    "LastUpdatedDate": "2027-07-01",
                }
            ]
        },
        "RecAreaAddresses_API_v1.json": {"RECDATA": []},
        "Facilities_API_v1.json": {
            "RECDATA": [
                {
                    "FacilityID": "cg-water-only",
                    "ParentRecAreaID": "area-1",
                    "FacilityName": "Water Only Tent CG",
                    "FacilityDescription": "Tent sites with water",
                    "FacilityTypeDescription": "Campground",
                    "FacilityLongitude": -119.5,
                    "FacilityLatitude": 37.7,
                    "Reservable": True,
                    "Enabled": True,
                },
                {
                    "FacilityID": "cg-full",
                    "ParentRecAreaID": "area-1",
                    "FacilityName": "Full Hookup RV CG",
                    "FacilityDescription": "RV sites",
                    "FacilityTypeDescription": "Campground",
                    "FacilityLongitude": -119.4,
                    "FacilityLatitude": 37.8,
                    "Reservable": True,
                    "Enabled": True,
                },
            ]
        },
        "FacilityAddresses_API_v1.json": {"RECDATA": []},
        "Campsites_API_v1.json": {
            "RECDATA": [
                {
                    "CampsiteID": 1001,
                    "FacilityID": "cg-water-only",
                    "CampsiteName": "T01",
                    "CampsiteType": "TENT ONLY NONELECTRIC",
                    "TypeOfUse": "Overnight",
                    "CampsiteAccessible": False,
                },
                {
                    "CampsiteID": 1002,
                    "FacilityID": "cg-water-only",
                    "CampsiteName": "DAY01",
                    "CampsiteType": "DAY USE PICNIC",
                    "TypeOfUse": "Day",
                    "CampsiteAccessible": True,
                },
                {
                    "CampsiteID": 2001,
                    "FacilityID": "cg-full",
                    "CampsiteName": "RV01",
                    "CampsiteType": "RV ELECTRIC",
                    "TypeOfUse": "Overnight",
                    "CampsiteAccessible": True,
                },
            ]
        },
        "CampsiteAttributes_API_v1.json": {
            "RECDATA": [
                {
                    "EntityID": 1001,
                    "AttributeName": "Water Hookup",
                    "AttributeValue": "Yes",
                },
                {
                    "EntityID": 1001,
                    "AttributeName": "Sewer Hookup",
                    "AttributeValue": "Yes",
                },
                {
                    "EntityID": 1001,
                    "AttributeName": "Electricity Hookup",
                    "AttributeValue": "No",
                },
                {
                    "EntityID": 1001,
                    "AttributeName": "Pets Allowed",
                    "AttributeValue": "Domestic",
                },
                {
                    "EntityID": 2001,
                    "AttributeName": "Water Hookup",
                    "AttributeValue": "Yes",
                },
                {
                    "EntityID": 2001,
                    "AttributeName": "Electricity Hookup",
                    "AttributeValue": "50 Amp",
                },
            ]
        },
        "PermittedEquipment_API_v1.json": {
            "RECDATA": [
                {"CampsiteID": 1001, "EquipmentName": "Tent", "MaxLength": 14.0},
                {"CampsiteID": 2001, "EquipmentName": "RV", "MaxLength": 38.9},
                {"CampsiteID": 2001, "EquipmentName": "Trailer", "MaxLength": 32.0},
                {"CampsiteID": 2001, "EquipmentName": "Tent", "MaxLength": 12.0},
            ]
        },
    }
    _write_ridb_zip(archive, payloads)

    provider = RecreationGovProvider()
    monkeypatch.setattr(
        provider, "download_offline_data", AsyncMock(return_value=archive)
    )
    try:
        await provider.populate_database()
        async with maker() as session:
            water_only = await session.get(Campground, ("cg-water-only", 1))
            full = await session.get(Campground, ("cg-full", 1))
            assert water_only is not None
            assert (
                water_only.has_water,
                water_only.has_sewer,
                water_only.has_electric,
                water_only.pets_allowed,
                water_only.ada_accessible,
                water_only.max_rv_length,
                water_only.campsite_types,
            ) == (True, True, False, True, False, None, ["TENT"])
            assert full is not None
            assert (
                full.has_electric,
                full.has_water,
                full.has_sewer,
                full.ada_accessible,
                full.max_rv_length,
                sorted(full.campsite_types or []),
            ) == (True, True, False, True, 38, ["RV", "TENT"])

            area_search = (
                await session.scalars(
                    select(Search).where(
                        Search.provider_id == 1,
                        Search.entity_type == "RecreationArea",
                        Search.recreation_area_id == "area-1",
                    )
                )
            ).one()
            assert (
                area_search.has_electric,
                area_search.has_water,
                area_search.has_sewer,
                area_search.pets_allowed,
                area_search.ada_accessible,
                area_search.max_rv_length,
                sorted(area_search.campsite_types or []),
            ) == (True, True, True, True, True, 38, ["RV", "TENT"])

        # Re-sync with cg-full losing overnight sites clears stale capabilities
        campsites_data = payloads["Campsites_API_v1.json"]
        assert isinstance(campsites_data, dict)
        campsites_data["RECDATA"] = campsites_data["RECDATA"][:2]
        _write_ridb_zip(archive, payloads)
        await provider.populate_database()
        async with maker() as session:
            cleared_full = await session.get(Campground, ("cg-full", 1))
            assert cleared_full is not None
            assert (
                cleared_full.has_electric,
                cleared_full.has_water,
                cleared_full.ada_accessible,
                cleared_full.max_rv_length,
                cleared_full.campsite_types,
            ) == (False, False, False, None, None)
    finally:
        await provider.async_client.aclose()
        await engine.dispose()


def test_recreation_gov_site_dto_extracts_equipment_and_vehicle_length() -> None:
    """Recreation.gov site DTO normalizes permitted_equipment and floors RV/trailer length only."""
    from types import SimpleNamespace

    from camply.providers.recreation_gov.models.api import (
        RecDotGovAttribute,
        RecDotGovCampsite,
        RecDotGovEquipment,
    )

    provider = RecreationGovProvider()
    rv_meta = RecDotGovCampsite(
        campsite_id=101,
        name="Site 101",
        type="RV ELECTRIC",
        accessible=True,
        permitted_equipment=[
            RecDotGovEquipment(equipment_name="RV", max_length=34.7),
            RecDotGovEquipment(equipment_name="Trailer", max_length=28.0),
            RecDotGovEquipment(equipment_name="Tent", max_length=20.0),
        ],
    )
    site_stub = SimpleNamespace(
        site="Site 101",
        campsite_type="RV ELECTRIC",
        max_num_people=6,
        loop="Loop A",
        type_of_use="Overnight",
    )
    dto = provider._create_campsite_dto(
        campsite_id=101,
        site_data=site_stub,
        meta_site=rv_meta,
        available_dates=[datetime.date(2030, 7, 1)],
    )
    assert dto.permitted_equipment == ["RV", "Tent", "Trailer"]
    assert dto.max_vehicle_length == 34

    tent_meta = RecDotGovCampsite(
        campsite_id=102,
        name="Site 102",
        type="TENT ONLY NONELECTRIC",
        permitted_equipment=[
            RecDotGovEquipment(equipment_name="Tent", max_length=16.0)
        ],
        attributes=[
            RecDotGovAttribute(
                attribute_id=1, attribute_name="Driveway Length", attribute_value="18"
            )
        ],
    )
    tent_dto = provider._create_campsite_dto(
        campsite_id=102,
        site_data=SimpleNamespace(
            site="Site 102",
            campsite_type="TENT ONLY NONELECTRIC",
            max_num_people=4,
            loop="Loop B",
            type_of_use="Overnight",
        ),
        meta_site=tent_meta,
        available_dates=[datetime.date(2030, 7, 1)],
    )
    assert tent_dto.permitted_equipment == ["Tent"]
    assert tent_dto.max_vehicle_length is None

    zero_meta = RecDotGovCampsite(
        campsite_id=103,
        name="Site 103",
        type="RV NONELECTRIC",
        permitted_equipment=[RecDotGovEquipment(equipment_name="RV", max_length=0.0)],
    )
    zero_dto = provider._create_campsite_dto(
        campsite_id=103,
        site_data=SimpleNamespace(
            site="Site 103",
            campsite_type="RV NONELECTRIC",
            max_num_people=6,
            loop="Loop C",
            type_of_use="Overnight",
        ),
        meta_site=zero_meta,
        available_dates=[datetime.date(2030, 7, 1)],
    )
    assert zero_dto.permitted_equipment == ["RV"]
    assert zero_dto.max_vehicle_length is None


@pytest.mark.anyio
async def test_recreation_gov_attribute_accumulation_multimonth_merge_and_download(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Accumulate ADA/RV attributes, merge multi-month campsite dates, and stream offline export."""
    from contextlib import asynccontextmanager
    from types import SimpleNamespace

    from camply.providers.recreation_gov.provider import (
        _apply_ridb_attribute,
        _FacilityCapabilityAccumulator,
    )

    caps = _FacilityCapabilityAccumulator()
    _apply_ridb_attribute(caps, attr_name="ADA Accessible", attr_val="Yes")
    _apply_ridb_attribute(caps, attr_name="Max Vehicle Length", attr_val="32")
    _apply_ridb_attribute(caps, attr_name="RV Max Length", attr_val="40")
    assert caps.ada_accessible is True
    assert caps.max_rv_length == 40

    provider = RecreationGovProvider()
    try:
        avail_map: dict = {}
        empty_site = SimpleNamespace(
            site="Site 1",
            campsite_type="TENT",
            max_num_people=4,
            loop="A",
            type_of_use="Overnight",
            availabilities={datetime.datetime(2030, 7, 1): "Reserved"},
        )
        provider._process_single_campsite(
            campsite_id=1,
            site_data=empty_site,
            start_date=datetime.date(2030, 7, 1),
            end_date=datetime.date(2030, 7, 3),
            unavail_statuses={"Reserved"},
            metadata_map={},
            avail_dto_map=avail_map,
        )
        assert avail_map == {}

        month1_site = SimpleNamespace(
            site="Site 1",
            campsite_type="TENT",
            max_num_people=4,
            loop="A",
            type_of_use="Overnight",
            availabilities={datetime.datetime(2030, 7, 31): "Available"},
        )
        month2_site = SimpleNamespace(
            site="Site 1",
            campsite_type="TENT",
            max_num_people=4,
            loop="A",
            type_of_use="Overnight",
            availabilities={datetime.datetime(2030, 8, 1): "Available"},
        )
        provider._process_single_campsite(
            campsite_id=1,
            site_data=month1_site,
            start_date=datetime.date(2030, 7, 31),
            end_date=datetime.date(2030, 8, 2),
            unavail_statuses={"Reserved"},
            metadata_map={},
            avail_dto_map=avail_map,
        )
        provider._process_single_campsite(
            campsite_id=1,
            site_data=month2_site,
            start_date=datetime.date(2030, 7, 31),
            end_date=datetime.date(2030, 8, 2),
            unavail_statuses={"Reserved"},
            metadata_map={},
            avail_dto_map=avail_map,
        )
        assert avail_map["1"].available_dates == [
            datetime.date(2030, 7, 31),
            datetime.date(2030, 8, 1),
        ]

        # Streamed offline export download path
        monkeypatch.setattr(
            "camply.providers.recreation_gov.provider.platformdirs.user_data_dir",
            lambda **_kwargs: str(tmp_path),
        )

        class _FakeStreamResponse:
            headers = {"Content-Length": "10"}
            num_bytes_downloaded = 0

            def raise_for_status(self) -> None:
                """Represent the successful upstream response."""

            async def aiter_bytes(self):
                for chunk in (b"hello", b"world"):
                    self.num_bytes_downloaded += len(chunk)
                    yield chunk

        @asynccontextmanager
        async def _fake_stream(*_args: object, **_kwargs: object):
            yield _FakeStreamResponse()

        monkeypatch.setattr(provider.async_client, "stream", _fake_stream)
        downloaded = await provider.download_offline_data()
        assert downloaded.read_bytes() == b"helloworld"
    finally:
        await provider.async_client.aclose()
