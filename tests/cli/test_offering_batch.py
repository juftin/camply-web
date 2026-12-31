"""Tests for mixed campsite, permit, and tour YAML batch execution."""

import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from click.testing import CliRunner

from camply.cli.campsite_batch import execute_batch
from camply.cli.main import cli
from camply.cli.yaml_config import prepare_searches
from camply.core import offerings as core_offerings
from camply.core import search as core_search
from camply.providers.dto import (
    CampgroundSearchResult,
    OfferingDescriptor,
    OfferingOpeningDTO,
)
from camply.providers.recreation_gov.provider import RecreationGovProvider

NOW = datetime(2027, 6, 1, 15, 0, tzinfo=UTC)
DAY = date(2027, 6, 2)


def _write_mixed_yaml(path: Path) -> None:
    """Write a version 2 YAML file mixing campsite, permit, and tour searches."""
    path.write_text(
        json.dumps(
            {
                "version": 2,
                "defaults": {"rv_length": 28, "party_size": 2},
                "searches": [
                    {
                        "name": "camp",
                        "provider": "RecreationDotGov",
                        "campgrounds": ["232450"],
                        "dates": [
                            {"start_date": "2027-06-02", "end_date": "2027-06-03"}
                        ],
                    },
                    {
                        "name": "permit",
                        "type": "permit",
                        "provider": "RecreationDotGov",
                        "permit": "233261",
                        "divisions": ["291"],
                        "dates": [{"start_date": "2027-06-02"}],
                    },
                    {
                        "name": "tour",
                        "type": "tour",
                        "provider": "RecreationDotGov",
                        "tours": ["92"],
                        "dates": [{"start_date": "2027-06-02"}],
                    },
                ],
            }
        )
    )


def _permit_target(party_limit: int = 12) -> OfferingDescriptor:
    """Create a synthetic Desolation division descriptor."""
    return OfferingDescriptor(
        kind="wilderness_permit",
        provider_id=1,
        provider_name="Recreation.gov",
        facility_id="233261",
        facility_name="Desolation Wilderness",
        offering_id="291",
        name="03 Genevieve",
        timezone="America/Los_Angeles",
        booking_url="https://www.recreation.gov/permits/233261",
        party_limit=party_limit,
    )


def _tour_target() -> OfferingDescriptor:
    """Create a synthetic Mammoth Cave tour descriptor."""
    return OfferingDescriptor(
        kind="scheduled_tour",
        provider_id=1,
        provider_name="Recreation.gov",
        facility_id="234640",
        facility_name="Mammoth Cave",
        offering_id="92",
        name="Broadway Tour",
        timezone="America/Chicago",
        booking_url="https://www.recreation.gov/ticket/234640/ticket/92",
        party_limit=8,
        monitorable=None,
        check_dates=True,
    )


def test_mixed_yaml_runs_on_all_three_commands_and_shares_client(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Mixed batch runs via campsites/permits/tours, preserving order and JSON shape."""
    yaml_path = tmp_path / "camply.yaml"
    _write_mixed_yaml(yaml_path)

    clients: list[AsyncMock] = []

    def init_client(self: RecreationGovProvider) -> None:
        client = AsyncMock()
        clients.append(client)
        self.async_client = client

    monkeypatch.setattr(RecreationGovProvider, "__init__", init_client)
    monkeypatch.setattr(core_search, "utc_today", lambda: DAY)
    monkeypatch.setattr(core_offerings, "utc_now", lambda: NOW)

    cg = CampgroundSearchResult(
        provider_id=1,
        provider_name="Recreation.gov",
        campground_id="232450",
        campground_name="Lower Pines",
        booking_url="https://www.recreation.gov/camping/campgrounds/232450",
    )
    monkeypatch.setattr(
        RecreationGovProvider, "get_campground", AsyncMock(return_value=cg)
    )
    monkeypatch.setattr(
        RecreationGovProvider, "find_availabilities", AsyncMock(return_value=[])
    )
    monkeypatch.setattr(
        RecreationGovProvider,
        "list_permit_divisions",
        AsyncMock(return_value=[_permit_target()]),
    )
    monkeypatch.setattr(
        RecreationGovProvider,
        "find_permit_openings",
        AsyncMock(
            return_value={
                (DAY, "291"): [
                    OfferingOpeningDTO(
                        offering_id="291",
                        native_key=DAY.isoformat(),
                        local_date=DAY,
                        remaining=3,
                        unit="people",
                    )
                ]
            }
        ),
    )
    monkeypatch.setattr(
        RecreationGovProvider, "get_tour", AsyncMock(return_value=_tour_target())
    )
    monkeypatch.setattr(
        RecreationGovProvider,
        "find_tour_openings",
        AsyncMock(
            return_value={
                (DAY, "92"): [
                    OfferingOpeningDTO(
                        offering_id="92",
                        native_key="dep-1",
                        local_date=DAY,
                        remaining=4,
                        unit="tickets",
                        starts_at=NOW + timedelta(days=1),
                        closes_at=NOW + timedelta(hours=12),
                    )
                ]
            }
        ),
    )

    for cmd in ("campsites", "permits", "tours"):
        clients.clear()
        result = CliRunner().invoke(
            cli, [cmd, "--yaml-config", str(yaml_path), "--search-once", "--json"]
        )
        assert result.exit_code == 0, result.stderr
        outcomes = json.loads(result.stdout)
        assert [row["name"] for row in outcomes] == ["camp", "permit", "tour"]
        assert set(outcomes[0].keys()) == {"name", "provider", "status", "stays"}
        assert outcomes[1]["type"] == "permit"
        assert outcomes[1]["openings"][0]["offering_id"] == "291"
        assert outcomes[2]["type"] == "tour"
        assert outcomes[2]["openings"][0]["offering_id"] == "92"
        assert len(clients) == 1
        clients[0].aclose.assert_awaited_once()


def test_mixed_yaml_partial_failure_exits_nonzero_and_preserves_success(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One failing offering search sets exit code 1 while keeping other results."""
    yaml_path = tmp_path / "camply.yaml"
    _write_mixed_yaml(yaml_path)

    client = AsyncMock()
    monkeypatch.setattr(
        RecreationGovProvider,
        "__init__",
        lambda self: setattr(self, "async_client", client),
    )
    monkeypatch.setattr(core_search, "utc_today", lambda: DAY)
    monkeypatch.setattr(core_offerings, "utc_now", lambda: NOW)
    monkeypatch.setattr(
        RecreationGovProvider,
        "get_campground",
        AsyncMock(
            return_value=CampgroundSearchResult(
                provider_id=1,
                provider_name="Recreation.gov",
                campground_id="232450",
                campground_name="Lower Pines",
                booking_url="https://www.recreation.gov/camping/campgrounds/232450",
            )
        ),
    )
    monkeypatch.setattr(
        RecreationGovProvider, "find_availabilities", AsyncMock(return_value=[])
    )
    monkeypatch.setattr(
        RecreationGovProvider,
        "list_permit_divisions",
        AsyncMock(side_effect=ValueError("permit unavailable")),
    )
    monkeypatch.setattr(
        RecreationGovProvider, "get_tour", AsyncMock(return_value=_tour_target())
    )
    monkeypatch.setattr(
        RecreationGovProvider,
        "find_tour_openings",
        AsyncMock(return_value={(DAY, "92"): []}),
    )

    result = CliRunner().invoke(
        cli, ["permits", "--yaml-config", str(yaml_path), "--search-once", "--json"]
    )
    assert result.exit_code == 1
    outcomes = json.loads(result.stdout)
    assert [(row["name"], row["status"]) for row in outcomes] == [
        ("camp", "ok"),
        ("permit", "error"),
        ("tour", "ok"),
    ]
    assert outcomes[1]["openings"] == []
    client.aclose.assert_awaited_once()


@pytest.mark.asyncio
async def test_grace_window_expired_date_preserves_state_in_both_modes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """UTC-1-day grace date past locally errors in once mode and preserves state."""
    state_file = tmp_path / "permit_state.json"
    state_file.write_text(
        json.dumps(
            {
                "version": 1,
                "seen_openings": ["1:wilderness_permit:233261:291:2027-06-01"],
            }
        )
    )
    yaml_path = tmp_path / "expired.yaml"
    yaml_path.write_text(
        json.dumps(
            {
                "version": 2,
                "searches": [
                    {
                        "name": "expired-permit",
                        "type": "permit",
                        "provider": "RecreationDotGov",
                        "permit": "233261",
                        "divisions": ["291"],
                        "state_file": str(state_file),
                        "dates": [{"start_date": "2027-06-01"}],
                    }
                ],
            }
        )
    )
    # 2027-06-02 10:00 UTC is 2027-06-02 03:00 PDT, so 2027-06-01 is past locally.
    monkeypatch.setattr(
        core_offerings, "utc_now", lambda: datetime(2027, 6, 2, 10, 0, tzinfo=UTC)
    )
    client = AsyncMock()
    monkeypatch.setattr(
        RecreationGovProvider,
        "__init__",
        lambda self: setattr(self, "async_client", client),
    )
    monkeypatch.setattr(
        RecreationGovProvider,
        "list_permit_divisions",
        AsyncMock(return_value=[_permit_target()]),
    )
    searches = prepare_searches(yaml_path)

    once_outcomes = await execute_batch(searches, once=True, json_output=True)
    assert once_outcomes[0]["status"] == "error"
    assert json.loads(state_file.read_text())["seen_openings"] == [
        "1:wilderness_permit:233261:291:2027-06-01"
    ]

    cont_outcomes = await execute_batch(searches, once=False, json_output=False)
    assert cont_outcomes[0]["status"] == "ok"
    assert json.loads(state_file.read_text())["seen_openings"] == [
        "1:wilderness_permit:233261:291:2027-06-01"
    ]


@pytest.mark.asyncio
async def test_permanent_validation_error_stops_and_failed_resolution_expires(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Oversized party stops immediately; failed target resolution expires after UTC grace."""
    oversized = tmp_path / "oversized.yaml"
    oversized.write_text(
        json.dumps(
            {
                "version": 2,
                "searches": [
                    {
                        "name": "huge-party",
                        "type": "permit",
                        "provider": "RecreationDotGov",
                        "permit": "233261",
                        "divisions": ["291"],
                        "party_size": 20,
                        "dates": [{"start_date": "2027-06-05"}],
                    }
                ],
            }
        )
    )
    client = AsyncMock()
    monkeypatch.setattr(
        RecreationGovProvider,
        "__init__",
        lambda self: setattr(self, "async_client", client),
    )
    monkeypatch.setattr(core_offerings, "utc_now", lambda: NOW)
    monkeypatch.setattr(
        RecreationGovProvider,
        "list_permit_divisions",
        AsyncMock(return_value=[_permit_target(party_limit=12)]),
    )
    sleep = AsyncMock()
    monkeypatch.setattr("camply.cli.campsite_batch.asyncio.sleep", sleep)

    outcomes = await execute_batch(
        prepare_searches(oversized), once=False, json_output=False
    )
    assert outcomes[0]["status"] == "error"
    sleep.assert_not_awaited()

    failing = tmp_path / "failing.yaml"
    failing.write_text(
        json.dumps(
            {
                "version": 2,
                "searches": [
                    {
                        "name": "transient-expire",
                        "type": "permit",
                        "provider": "RecreationDotGov",
                        "permit": "233261",
                        "dates": [{"start_date": "2027-06-02"}],
                    }
                ],
            }
        )
    )
    ticks = iter(
        [
            datetime(2027, 6, 1, 12, 0, tzinfo=UTC),  # prepare_searches
            datetime(2027, 6, 1, 12, 0, tzinfo=UTC),  # pre-loop check
            datetime(2027, 6, 5, 12, 0, tzinfo=UTC),  # post-failure expiry check
        ]
    )
    monkeypatch.setattr(core_offerings, "utc_now", lambda: next(ticks))
    monkeypatch.setattr(
        RecreationGovProvider,
        "list_permit_divisions",
        AsyncMock(side_effect=RuntimeError("temporary outage")),
    )
    exp_outcomes = await execute_batch(
        prepare_searches(failing), once=False, json_output=False
    )
    assert exp_outcomes[0]["status"] == "ok"


@pytest.mark.parametrize(
    "args",
    [
        ["permits", "--permit", "233261"],
        ["permits", "--party-size", "2"],
        ["tours", "--tour", "92"],
        ["tours", "--start-date", "2027-06-02"],
    ],
)
def test_permits_and_tours_reject_flags_combined_with_yaml_config(
    tmp_path: Path, args: list[str]
) -> None:
    """Per-search flags cannot be combined with ``--yaml-config``."""
    yaml_path = tmp_path / "camply.yaml"
    _write_mixed_yaml(yaml_path)
    result = CliRunner().invoke(cli, [*args, "--yaml-config", str(yaml_path)])
    assert result.exit_code == 2
    assert "cannot be combined" in result.stderr
