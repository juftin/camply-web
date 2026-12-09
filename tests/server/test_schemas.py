"""
Tests for Pydantic schema validation in the backend package.
"""

import datetime as dt

import pytest
from pydantic import ValidationError

from camply.db import eligibility
from camply.server.models.campgrounds import Campground
from camply.server.schemas import ScanResponse


@pytest.mark.parametrize(
    ("days_until_checkout", "is_active", "expected"),
    [
        (0, True, "expired"),
        (-2, False, "expired"),
        (1, True, "active"),
        (1, False, "paused"),
    ],
)
def test_scan_response_status(
    days_until_checkout: int,
    is_active: bool,
    expected: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Saved scan status uses local checkout and takes precedence over pause."""
    now = dt.datetime(2030, 1, 4, 12, 0, tzinfo=dt.timezone.utc)
    monkeypatch.setattr(eligibility, "utc_now", lambda: now)
    checkout = now.date() + dt.timedelta(days=days_until_checkout)
    scan = ScanResponse(
        id="b0cb43c1-bbc3-42e0-8213-a8162545c772",
        provider_id=1,
        campground_id="park",
        start_date=checkout - dt.timedelta(days=3),
        end_date=checkout,
        status=eligibility.scan_lifecycle_status(checkout, is_active=is_active),
        is_active=is_active,
        min_stay_length=1,
        require_electric=False,
        created_at=now,
    )

    assert scan.model_dump(mode="json")["status"] == expected


def test_scan_expiration_respects_campground_local_timezone() -> None:
    """Expiration follows campground IANA timezone with AoE fallback and westernmost area tie-break."""
    checkout = dt.date(2026, 7, 11)
    yosemite = (37.8651, -119.5383)  # America/Los_Angeles (UTC-7 in July)
    acadia = (44.3386, -68.2733)  # America/New_York (UTC-4 in July)

    # 2026-07-11 05:00 UTC = 01:00 EDT (Acadia expired) / 22:00 PDT Jul 10 (Yosemite active)
    five_am_utc = dt.datetime(2026, 7, 11, 5, 0, tzinfo=dt.timezone.utc)
    assert eligibility.scan_has_expired(
        checkout, latitude=acadia[0], longitude=acadia[1], now=five_am_utc
    )
    assert not eligibility.scan_has_expired(
        checkout, latitude=yosemite[0], longitude=yosemite[1], now=five_am_utc
    )

    # 2026-07-11 07:00 UTC = 00:00 PDT Jul 11 (Yosemite now expired)
    seven_am_utc = dt.datetime(2026, 7, 11, 7, 0, tzinfo=dt.timezone.utc)
    assert eligibility.scan_has_expired(
        checkout, latitude=yosemite[0], longitude=yosemite[1], now=seven_am_utc
    )

    # Multi-timezone recreation area stays active until westernmost campground reaches checkout
    area_tz = eligibility.scan_timezone([acadia, yosemite], now=five_am_utc)
    assert not eligibility.scan_has_expired(checkout, tz=area_tz, now=five_am_utc)
    assert eligibility.scan_has_expired(checkout, tz=area_tz, now=seven_am_utc)

    # Missing or placeholder (0, 0) coordinates fall back to Anywhere-on-Earth (UTC-12)
    before_aoe = dt.datetime(2026, 7, 11, 11, 59, tzinfo=dt.timezone.utc)
    at_aoe = dt.datetime(2026, 7, 11, 12, 0, tzinfo=dt.timezone.utc)
    assert not eligibility.scan_has_expired(
        checkout, latitude=None, longitude=None, now=before_aoe
    )
    assert not eligibility.scan_has_expired(
        checkout, latitude=0.0, longitude=0.0, now=before_aoe
    )
    assert eligibility.scan_has_expired(
        checkout, latitude=None, longitude=None, now=at_aoe
    )


class TestCampgroundSchema:
    """Tests for the Campground Pydantic model."""

    def test_full_campground(self) -> None:
        """
        A campground with all fields populated should be valid.
        """
        cg = Campground(
            id="full_id",
            provider_id=1,
            recreation_area_id="rec_1",
            name="Full Campground",
            description="A nice campground",
            country="US",
            state="CO",
            longitude=-105.0,
            latitude=40.0,
            reservable=True,
            enabled=True,
        )
        assert cg.id == "full_id"
        assert cg.provider_id == 1
        assert cg.recreation_area_id == "rec_1"
        assert cg.name == "Full Campground"
        assert cg.description == "A nice campground"
        assert cg.country == "US"
        assert cg.state == "CO"
        assert cg.longitude == -105.0
        assert cg.latitude == 40.0
        assert cg.reservable is True
        assert cg.enabled is True
        assert cg.url is not None

    def test_campground_default_reservable(self) -> None:
        """
        reservable defaults to True.
        """
        cg = Campground(
            id="test",
            provider_id=1,
            recreation_area_id=None,
            name="Test",
            description=None,
            country=None,
            state=None,
            longitude=None,
            latitude=None,
        )
        assert cg.reservable is True

    def test_campground_default_enabled(self) -> None:
        """
        enabled defaults to True.
        """
        cg = Campground(
            id="test",
            provider_id=1,
            recreation_area_id=None,
            name="Test",
            description=None,
            country=None,
            state=None,
            longitude=None,
            latitude=None,
        )
        assert cg.enabled is True

    def test_campground_missing_required_id(self) -> None:
        """
        Campground without id should raise ValidationError.
        """
        with pytest.raises(ValidationError) as exc_info:
            Campground(  # type: ignore[call-arg]
                provider_id=1,
                recreation_area_id=None,
                name="No ID",
                description=None,
                country=None,
                state=None,
                longitude=None,
                latitude=None,
            )
        errors = exc_info.value.errors()
        field_names = {e["loc"][0] for e in errors}
        assert "id" in field_names

    def test_campground_missing_required_name(self) -> None:
        """
        Campground without name should raise ValidationError.
        """
        with pytest.raises(ValidationError) as exc_info:
            Campground(  # type: ignore[call-arg]
                id="test",
                provider_id=1,
                recreation_area_id=None,
                description=None,
                country=None,
                state=None,
                longitude=None,
                latitude=None,
            )
        errors = exc_info.value.errors()
        field_names = {e["loc"][0] for e in errors}
        assert "name" in field_names

    def test_campground_invalid_provider_id_type(self) -> None:
        """
        Provider_id must be an int; Pydantic v2 coerces str to int.
        """
        cg = Campground(
            id="test",
            provider_id="1",  # type: ignore[arg-type]
            recreation_area_id=None,
            name="Coerced",
            description=None,
            country=None,
            state=None,
            longitude=None,
            latitude=None,
        )
        assert cg.provider_id == 1

    def test_campground_recreation_area_id_none(self) -> None:
        """
        recreation_area_id can be explicitly set to None.
        """
        cg = Campground(
            id="test",
            provider_id=1,
            recreation_area_id=None,
            name="Test",
            description=None,
            country=None,
            state=None,
            longitude=None,
            latitude=None,
        )
        assert cg.recreation_area_id is None

    def test_campground_description_none(self) -> None:
        """
        description can be explicitly set to None.
        """
        cg = Campground(
            id="test",
            provider_id=1,
            recreation_area_id=None,
            name="Test",
            description=None,
            country=None,
            state=None,
            longitude=None,
            latitude=None,
        )
        assert cg.description is None

    def test_campground_invalid_id_type(self) -> None:
        """
        id must be a string; passing an int should raise ValidationError.
        """
        with pytest.raises(ValidationError) as exc_info:
            Campground(
                id=123,  # type: ignore[arg-type]
                provider_id=1,
                recreation_area_id=None,
                name="Invalid",
                description=None,
                country=None,
                state=None,
                longitude=None,
                latitude=None,
            )
        errors = exc_info.value.errors()
        field_names = {e["loc"][0] for e in errors}
        assert "id" in field_names


class TestScanResponseDatetime:
    """Tests for UtcDateTime serialization in ScanResponse."""

    def test_naive_datetime_serialized_with_utc_z(self) -> None:
        """
        Naive datetimes from SQLAlchemy are converted to UTC aware datetimes
        and serialized with the 'Z' suffix to avoid client-side timezone mismatch.
        """
        import datetime
        import json
        import uuid

        from camply.server.schemas import ScanResponse

        naive_dt = datetime.datetime(2026, 10, 14, 3, 54, 33)
        scan = ScanResponse(
            id=uuid.uuid4(),
            provider_id=1,
            campground_id="123",
            start_date=datetime.date(2026, 11, 1),
            end_date=datetime.date(2026, 11, 3),
            status="active",
            is_active=True,
            min_stay_length=1,
            require_electric=False,
            last_checked_at=naive_dt,
            created_at=naive_dt,
        )

        assert scan.last_checked_at is not None
        assert scan.last_checked_at.tzinfo == datetime.timezone.utc
        assert scan.created_at.tzinfo == datetime.timezone.utc

        data = json.loads(scan.model_dump_json())
        assert data["last_checked_at"] == "2026-10-14T03:54:33Z"
        assert data["created_at"] == "2026-10-14T03:54:33Z"

    def test_aware_datetime_serialized_with_utc_z(self) -> None:
        """
        Aware datetimes are preserved and serialized with the 'Z' suffix.
        """
        import datetime
        import json
        import uuid

        from camply.server.schemas import ScanResponse

        aware_dt = datetime.datetime(
            2026, 10, 14, 3, 54, 33, tzinfo=datetime.timezone.utc
        )
        scan = ScanResponse(
            id=uuid.uuid4(),
            provider_id=1,
            campground_id="123",
            start_date=datetime.date(2026, 11, 1),
            end_date=datetime.date(2026, 11, 3),
            status="active",
            is_active=True,
            min_stay_length=1,
            require_electric=False,
            last_checked_at=aware_dt,
            created_at=aware_dt,
        )

        data = json.loads(scan.model_dump_json())
        assert data["last_checked_at"] == "2026-10-14T03:54:33Z"
        assert data["created_at"] == "2026-10-14T03:54:33Z"

    def test_none_last_checked_at_remains_none(self) -> None:
        """
        Optional last_checked_at can be None and serializes to null in JSON.
        """
        import datetime
        import json
        import uuid

        from camply.server.schemas import ScanResponse

        created_dt = datetime.datetime(2026, 10, 14, 3, 54, 33)
        scan = ScanResponse(
            id=uuid.uuid4(),
            provider_id=1,
            campground_id="123",
            start_date=datetime.date(2026, 11, 1),
            end_date=datetime.date(2026, 11, 3),
            status="active",
            is_active=True,
            min_stay_length=1,
            require_electric=False,
            last_checked_at=None,
            created_at=created_dt,
        )

        assert scan.last_checked_at is None
        data = json.loads(scan.model_dump_json())
        assert data["last_checked_at"] is None
