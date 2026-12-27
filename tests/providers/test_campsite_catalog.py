"""Unit and integration tests for bounded campsite catalog ingestion."""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import pytest_asyncio
from sqlalchemy import select

from camply.db.config import DatabaseConfig, DatabaseDrivers
from camply.db.models import Base, Campground, Campsite, Provider
from camply.providers.campsite_catalog import (
    catalog_is_empty,
    due_campgrounds,
    ingest_campground_campsites,
    ingest_provider_campsites,
)
from camply.providers.dto import CampsiteDTO, CampsiteType


def _make_dto(
    site_id: str,
    *,
    name: str = "Site",
    site_type: CampsiteType = CampsiteType.TENT,
    capacity: int = 4,
    is_electric: bool = False,
    is_accessible: bool = False,
    permitted_equipment: list[str] | None = None,
    max_vehicle_length: int | None = None,
    metadata: dict[str, object] | None = None,
) -> CampsiteDTO:
    """Build a synthetic CampsiteDTO for ingestion tests."""
    return CampsiteDTO(
        campsite_id=site_id,
        campsite_name=name,
        campsite_type=site_type,
        capacity=capacity,
        available_dates=[],
        is_electric=is_electric,
        is_accessible=is_accessible,
        permitted_equipment=permitted_equipment or [],
        max_vehicle_length=max_vehicle_length,
        metadata=metadata or {},
    )


def _mock_provider(provider_id: int, sites: list[CampsiteDTO]) -> MagicMock:
    """Create a minimal mock provider implementing list_campsites."""
    provider = MagicMock()
    provider.provider.id = provider_id
    provider.list_campsites = AsyncMock(return_value=sites)
    return provider


@pytest_asyncio.fixture
async def isolated_db(tmp_path: Path) -> AsyncIterator[DatabaseConfig]:
    """Initialize an isolated SQLite database patched into ``campsite_catalog.db``."""
    db_file = tmp_path / "catalog.db"
    test_db = DatabaseConfig(DRIVERNAME=DatabaseDrivers.SQLITE, HOST=f"/{db_file}")
    test_db.open()
    assert test_db._engine is not None
    async with test_db._engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with test_db.get_session() as session:
        session.add(Provider(id=1, name="Recreation.gov", url="https://recreation.gov"))
        await session.commit()
    with patch("camply.providers.campsite_catalog.db", test_db):
        try:
            yield test_db
        finally:
            await test_db.close()


@pytest.mark.asyncio
async def test_ingest_idempotent_update_and_soft_deactivate(
    isolated_db: DatabaseConfig,
) -> None:
    """Upserts are idempotent, update changed fields, and soft-deactivate omitted sites."""
    t0 = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)
    async with isolated_db.get_session() as session:
        session.add(
            Campground(
                id="cg-1", provider_id=1, name="Alpha", enabled=True, reservable=True
            )
        )
        await session.commit()

    provider = _mock_provider(
        1,
        [
            _make_dto(
                "s-1",
                name="  Site 1  ",
                site_type=CampsiteType.RV,
                capacity=6,
                is_electric=True,
                is_accessible=True,
                permitted_equipment=["RV", " RV ", "Trailer", ""],
                max_vehicle_length=35,
                metadata={"loop": "A"},
            ),
            _make_dto("s-2", name="", capacity=-3, max_vehicle_length=0),
        ],
    )

    first = await ingest_campground_campsites(provider, "cg-1", now=t0)
    assert first.status == "success"
    assert first.campsites_upserted == 2
    assert first.campsites_deactivated == 0

    # Re-ingest unchanged -> 0 upserts, 0 deactivations
    repeat = await ingest_campground_campsites(
        provider, "cg-1", now=t0 + timedelta(minutes=5)
    )
    assert repeat.campsites_upserted == 0
    assert repeat.campsites_deactivated == 0

    # Verify normalization & campground facet rollup
    async with isolated_db.get_session() as session:
        s1 = await session.get(Campsite, (1, "cg-1", "s-1"))
        s2 = await session.get(Campsite, (1, "cg-1", "s-2"))
        cg = await session.get(Campground, ("cg-1", 1))
        assert s1 is not None
        assert s1.name == "Site 1"
        assert s1.permitted_equipment == ["RV", "Trailer"]
        assert s1.max_vehicle_length == 35
        assert s2 is not None
        assert s2.name == ""
        assert s2.capacity is None
        assert s2.max_vehicle_length is None
        assert cg is not None
        assert cg.has_electric is True
        assert cg.ada_accessible is True
        assert cg.max_rv_length == 35
        assert cg.campsite_types == ["RV", "TENT"]

    # Complete response omits s-2 and updates s-1
    provider.list_campsites = AsyncMock(
        return_value=[
            _make_dto(
                "s-1",
                name="Site 1 Renovated",
                site_type=CampsiteType.RV,
                is_electric=True,
                max_vehicle_length=40,
            )
        ]
    )
    third = await ingest_campground_campsites(
        provider, "cg-1", now=t0 + timedelta(days=1)
    )
    assert third.campsites_upserted == 1
    assert third.campsites_deactivated == 1

    async with isolated_db.get_session() as session:
        s1 = await session.get(Campsite, (1, "cg-1", "s-1"))
        s2 = await session.get(Campsite, (1, "cg-1", "s-2"))
        cg = await session.get(Campground, ("cg-1", 1))
        assert s1 is not None and s1.name == "Site 1 Renovated" and s1.enabled is True
        assert s2 is not None and s2.enabled is False
        assert cg is not None
        assert cg.max_rv_length == 40
        assert cg.ada_accessible is True  # not downgraded


@pytest.mark.asyncio
async def test_ingest_failure_preserves_existing_sites_and_facets(
    isolated_db: DatabaseConfig,
) -> None:
    """Upstream failures keep existing campsites and verified facets intact."""
    t0 = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)
    async with isolated_db.get_session() as session:
        session.add(
            Campground(
                id="cg-fail", provider_id=1, name="Beta", enabled=True, reservable=True
            )
        )
        await session.commit()

    ok_provider = _mock_provider(
        1,
        [_make_dto("s-1", is_electric=True, max_vehicle_length=28)],
    )
    await ingest_campground_campsites(ok_provider, "cg-fail", now=t0)

    failing_provider = MagicMock()
    failing_provider.provider.id = 1
    failing_provider.list_campsites = AsyncMock(side_effect=RuntimeError("503 boom"))

    t1 = t0 + timedelta(hours=2)
    res = await ingest_campground_campsites(failing_provider, "cg-fail", now=t1)
    assert res.status == "error"

    async with isolated_db.get_session() as session:
        rows = list((await session.scalars(select(Campsite))).all())
        cg = await session.get(Campground, ("cg-fail", 1))
        assert len(rows) == 1
        assert rows[0].enabled is True
        assert cg is not None
        assert cg.has_electric is True
        assert cg.max_rv_length == 28
        # Compare naive/aware safely (SQLite drops tzinfo on round-trip)
        assert cg.campsites_attempted_at.replace(tzinfo=None) == t1.replace(tzinfo=None)
        assert cg.campsites_synced_at.replace(tzinfo=None) == t0.replace(tzinfo=None)


@pytest.mark.asyncio
async def test_due_campgrounds_bounded_ordering_and_backoff(
    isolated_db: DatabaseConfig,
) -> None:
    """Batching prioritizes never-attempted first, excludes disabled/fresh, and backs off failures."""
    now = datetime(2026, 12, 15, 12, 0, tzinfo=timezone.utc)
    async with isolated_db.get_session() as session:
        session.add_all(
            [
                Campground(
                    id="cg-fresh",
                    provider_id=1,
                    name="Fresh",
                    enabled=True,
                    reservable=True,
                    campsites_attempted_at=now - timedelta(days=1),
                    campsites_synced_at=now - timedelta(days=1),
                ),
                Campground(
                    id="cg-backoff",
                    provider_id=1,
                    name="Recent Failure",
                    enabled=True,
                    reservable=True,
                    campsites_attempted_at=now - timedelta(hours=2),
                    campsites_synced_at=None,
                ),
                Campground(
                    id="cg-stale",
                    provider_id=1,
                    name="Stale",
                    enabled=True,
                    reservable=True,
                    campsites_attempted_at=now - timedelta(days=30),
                    campsites_synced_at=now - timedelta(days=30),
                ),
                Campground(
                    id="cg-new",
                    provider_id=1,
                    name="Never Attempted",
                    enabled=True,
                    reservable=True,
                ),
                Campground(
                    id="cg-disabled",
                    provider_id=1,
                    name="Disabled",
                    enabled=False,
                    reservable=True,
                ),
            ]
        )
        await session.commit()

    due = await due_campgrounds(1, limit=2, refresh_days=28, retry_hours=24, now=now)
    assert [cg.id for cg in due] == ["cg-new", "cg-stale"]

    forced = await due_campgrounds(1, limit=10, force=True, now=now)
    assert "cg-disabled" not in [cg.id for cg in forced]
    assert {"cg-fresh", "cg-backoff", "cg-stale", "cg-new"} == {cg.id for cg in forced}

    provider = _mock_provider(1, [_make_dto("s-1")])
    summary = await ingest_provider_campsites(
        provider, limit=1, refresh_days=28, retry_hours=24, now=now
    )
    assert summary.campgrounds_processed == 1
    assert summary.campgrounds_succeeded == 1
    assert summary.has_more is True
    assert await catalog_is_empty() is False


@pytest.mark.asyncio
async def test_due_campgrounds_excludes_disabled_providers(
    isolated_db: DatabaseConfig,
) -> None:
    """Campgrounds belonging to disabled providers are excluded from ingestion."""
    async with isolated_db.get_session() as session:
        session.add(
            Provider(
                id=99,
                name="Disabled Provider",
                url="https://disabled.example",
                enabled=False,
            )
        )
        session.add(
            Campground(
                id="cg-disabled-prov",
                provider_id=99,
                name="Should Skip",
                enabled=True,
                reservable=True,
            )
        )
        await session.commit()

    assert await due_campgrounds(99, limit=10) == []
    assert await due_campgrounds(None, limit=10, force=True) == []


def test_all_registered_providers_implement_list_campsites() -> None:
    """Every registered provider overrides BaseProvider.list_campsites."""
    from camply.providers import PROVIDERS
    from camply.providers.base import BaseProvider

    assert len(PROVIDERS) == 26
    for provider_id, provider_cls in PROVIDERS.items():
        assert provider_cls.list_campsites is not BaseProvider.list_campsites, (
            f"Provider {provider_id} ({provider_cls.__name__}) does not implement list_campsites"
        )
