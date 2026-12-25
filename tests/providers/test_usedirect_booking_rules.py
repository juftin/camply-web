"""Unit tests for Florida residency window, electric classification, and UseDirect URLs."""

from __future__ import annotations

from datetime import date, timedelta

from camply.providers.usedirect.models.api import (
    AvailabilityUnit,
    SearchFilters,
    UnitTypeGroup,
    _is_electric_from_unit,
)
from camply.providers.usedirect.variations import (
    FairfaxCountyParksProvider,
    FloridaStateParksProvider,
    NorthernTerritoryProvider,
    OregonMetroProvider,
    ReserveCaliforniaProvider,
    VirginiaStateParksProvider,
)


def test_florida_residency_advance_window_isolated() -> None:
    """Florida tags only the 10-to-11-month window; other providers return None."""
    today = date(2026, 1, 1)
    assert (
        FloridaStateParksProvider.booking_window_notice(
            today + timedelta(days=200), today=today
        )
        is None
    )
    assert (
        FloridaStateParksProvider.booking_window_notice(
            today + timedelta(days=304), today=today
        )
        is None
    )
    assert (
        FloridaStateParksProvider.booking_window_notice(
            today + timedelta(days=315), today=today
        )
        == "fl_resident_only"
    )
    assert (
        FloridaStateParksProvider.booking_window_notice(
            today + timedelta(days=335), today=today
        )
        == "fl_resident_only"
    )
    assert (
        FloridaStateParksProvider.booking_window_notice(
            today + timedelta(days=336), today=today
        )
        is None
    )
    assert (
        ReserveCaliforniaProvider.booking_window_notice(
            today + timedelta(days=315), today=today
        )
        is None
    )
    assert (
        VirginiaStateParksProvider.booking_window_notice(
            today + timedelta(days=315), today=today
        )
        is None
    )


def test_usedirect_electric_classification_with_negation_precedence() -> None:
    """Explicit indicators classify electric=True; negations and unknowns stay False."""
    for label in (
        "RV Electric",
        "Standard (E)",
        "30 Amp Site",
        "50 Amp Back-In",
        "W/E Hookup",
        "Full Hookup",
    ):
        low = label.lower()
        assert (
            _is_electric_from_unit(low, low.replace("-", "").replace(" ", "")) is True
        )

    for label in (
        "Non-Electric Tent",
        "No Electric",
        "Unelectrified",
        "Unpowered RV 30 Amp",
        "No Hookups",
        "Tent Only",
        "Water/Sewer Only",
        "Standard Site",
    ):
        low = label.lower()
        assert (
            _is_electric_from_unit(low, low.replace("-", "").replace(" ", "")) is False
        )


def test_usedirect_fallback_deep_links_clean_for_blank_and_valid_ids() -> None:
    """Fairfax, Oregon Metro, and Northern Territory return clean booking URLs."""
    for cls in (
        FairfaxCountyParksProvider,
        OregonMetroProvider,
        NorthernTerritoryProvider,
    ):
        assert cls.get_rec_area_url("123") == cls.booking_url
        assert cls.get_rec_area_url("   ") == cls.booking_url
        assert cls.get_campground_url("456", rec_area_id="123") == cls.booking_url
        assert cls.get_campground_url("  ", rec_area_id="123") == cls.booking_url
        assert cls.get_campground_url("456", rec_area_id=None) == cls.booking_url

    # Hash-route providers also guard blank/whitespace IDs cleanly
    assert (
        VirginiaStateParksProvider.get_rec_area_url("  ")
        == VirginiaStateParksProvider.booking_url
    )
    assert (
        VirginiaStateParksProvider.get_campground_url("456", rec_area_id="   ")
        == VirginiaStateParksProvider.booking_url
    )
    assert (
        VirginiaStateParksProvider.get_campground_url("456", rec_area_id="123")
        == f"{VirginiaStateParksProvider.booking_url}/#!park/123/456"
    )


def test_unit_to_dto_uses_explicit_electric_unit_labels() -> None:
    """When group name omits hookups, explicit unit labels classify electricity."""
    filters = SearchFilters(
        UnitTypesGroups=[
            UnitTypeGroup(UnitTypesGroupId=1, UnitTypesGroupName="Standard Site")
        ],
        NightlySleepingUnits=[],
    )
    electric_unit = AvailabilityUnit(
        UnitId=10,
        Name="Site 10 - 30 Amp",
        ShortName="10",
        UnitTypeGroupId=1,
        AllowWebBooking=True,
        IsWebViewable=True,
        UseType=4,
    )
    plain_unit = AvailabilityUnit(
        UnitId=11,
        Name="Site 11",
        ShortName="11",
        UnitTypeGroupId=1,
        AllowWebBooking=True,
        IsWebViewable=True,
        UseType=4,
    )
    electric_dto = electric_unit.to_dto(
        filters=filters,
        start_date=date(2026, 7, 1),
        end_date=date(2026, 7, 3),
        allow_empty_dates=True,
    )
    plain_dto = plain_unit.to_dto(
        filters=filters,
        start_date=date(2026, 7, 1),
        end_date=date(2026, 7, 3),
        allow_empty_dates=True,
    )
    assert electric_dto is not None and electric_dto.is_electric is True
    assert plain_dto is not None and plain_dto.is_electric is False
