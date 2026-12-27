"""Exercise CLI output helpers that build direct provider links."""

from datetime import date

import pytest

from camply.cli.output import stay_booking_url
from camply.core.search import AvailabilityStay
from camply.providers.dto import CampgroundSearchResult

_CAMPGROUND = CampgroundSearchResult(
    provider_id=1,
    provider_name="Recreation.gov",
    campground_id="232450",
    campground_name="Lower Pines",
    recreation_area_id="parent",
    recreation_area_name="Yosemite",
    state="CA",
    booking_url="https://www.recreation.gov/camping/campgrounds/232450",
)


def stay(booking_url: str, campsite_id: str = "1001") -> AvailabilityStay:
    """Build a deterministic stay around a given provider URL."""
    return AvailabilityStay(
        campground=_CAMPGROUND,
        campsite_id=campsite_id,
        campsite_name="Site 014",
        arrival=date(2030, 7, 10),
        checkout=date(2030, 7, 13),
        booking_url=booking_url,
    )


@pytest.mark.parametrize(
    ("booking_url", "expected"),
    [
        (
            "https://www.recreation.gov/camping/campsites/1001",
            "https://www.recreation.gov/camping/campsites/1001"
            "?startDate=2030-07-10&endDate=2030-07-13",
        ),
        (
            "https://recreation.gov/camping/campsites/1001?foo=bar",
            "https://recreation.gov/camping/campsites/1001"
            "?foo=bar&startDate=2030-07-10&endDate=2030-07-13",
        ),
        (
            "https://www.recreation.gov/camping/campgrounds/232450",
            "https://www.recreation.gov/camping/campsites/1001"
            "?startDate=2030-07-10&endDate=2030-07-13",
        ),
    ],
)
def test_stay_booking_url_adds_dates(booking_url: str, expected: str) -> None:
    """Recreation.gov links upgrade to the campsite page with stay dates."""
    assert stay_booking_url(stay(booking_url)) == expected


@pytest.mark.parametrize(
    "booking_url",
    [
        "https://book.example.invalid/campsites/1001",
        "https://www.recreation.gov/camping/campsite/1001",
        "https://www.recreation.gov/permits/1234",
    ],
)
def test_stay_booking_url_passthrough(booking_url: str) -> None:
    """Other providers and unrecognized paths are returned untouched."""
    assert stay_booking_url(stay(booking_url)) == booking_url
