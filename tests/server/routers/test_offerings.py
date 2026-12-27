"""API coverage for monitored permit zones and tours."""

import datetime as dt
import uuid

import pytest

from camply.db.models import Offering
from tests.server import conftest


@pytest.mark.parametrize("kind", ["wilderness_permit", "scheduled_tour"])
def test_offering_discovery_and_watch_lifecycle(test_client, kind):
    offering_id = uuid.uuid4()
    conftest.seed_data(
        add_rows=[
            Offering(
                id=offering_id,
                kind=kind,
                provider_id=1,
                facility_id="pilot",
                native_id=kind,
                timezone="America/Chicago",
                name="Example offering",
                facility_name="Synthetic park",
                booking_url="https://www.recreation.gov/",
                party_limit=4,
                active=True,
            )
        ]
    )
    offers = test_client.get(
        "/api/offerings", params={"kind": kind, "q": "Synthetic park"}
    )
    assert offers.status_code == 200, offers.text
    assert any(row["offering_id"] == str(offering_id) for row in offers.json())
    day = (dt.date.today() + dt.timedelta(days=2)).isoformat()
    body = {
        "destination_type": kind,
        "offering_id": str(offering_id),
        "start_date": day,
        "end_date": day,
        "party_size": 2,
    }
    assert (
        test_client.post("/api/scans", json={**body, "party_size": 5}).status_code
        == 422
    )
    assert (
        test_client.post("/api/scans", json={**body, "min_stay_length": 1}).status_code
        == 422
    )
    created = test_client.post("/api/scans", json=body)
    assert created.status_code == 201, created.text
    scan = created.json()
    assert scan["destination_type"] == kind
    assert scan["check_status"] == "pending"
    path = "/api/scans/" + scan["id"]
    assert test_client.get(path).json()["openings"] == []
    assert (
        test_client.patch(path, json={"is_active": False}).json()["check_status"]
        == "paused"
    )
    assert (
        test_client.patch(path, json={"is_active": True, "party_size": 3}).json()[
            "party_size"
        ]
        == 3
    )
    admin = test_client.get("/api/admin/scans/" + scan["id"])
    assert admin.status_code == 200, admin.text
    assert admin.json()["destination_type"] == kind
    admin_list = test_client.get("/api/admin/scans")
    assert admin_list.status_code == 200, admin_list.text
    assert any(
        row["id"] == scan["id"] and row["destination_type"] == kind
        for row in admin_list.json()["scans"]
    )
    assert test_client.delete(path).status_code == 204
