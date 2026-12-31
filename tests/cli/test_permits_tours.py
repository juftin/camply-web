"""CLI tests for list-permits, permits, list-tours, and tours commands."""

import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from click.testing import CliRunner

from camply.cli.main import cli
from camply.cli.notifications import send_offering_notifications
from camply.core import offerings as core_offerings
from camply.core.offerings import OfferingAvailability
from camply.providers.base import BaseProvider
from camply.providers.dto import (
    OfferingDescriptor,
    OfferingOpeningDTO,
    OfferingSearchResult,
)
from camply.providers.recreation_gov.provider import RecreationGovProvider

NOW = datetime(2027, 6, 1, 15, 0, tzinfo=UTC)
DAY = date(2027, 6, 2)


def _permit_descriptor(
    offering_id: str = "291",
    *,
    monitorable: bool | None = True,
    check_dates: bool = False,
    active: bool = True,
) -> OfferingDescriptor:
    """Create a synthetic Desolation division descriptor."""
    return OfferingDescriptor(
        kind="wilderness_permit",
        provider_id=1,
        provider_name="Recreation.gov",
        facility_id="233261",
        facility_name="Desolation Wilderness Permit",
        offering_id=offering_id,
        name="03 Genevieve",
        timezone="America/Los_Angeles",
        booking_url="https://www.recreation.gov/permits/233261/registration/detailed-availability",
        party_limit=12,
        active=active,
        monitorable=monitorable,
        check_dates=check_dates,
    )


def _tour_descriptor(
    offering_id: str = "92",
    *,
    facility_id: str = "234640",
    facility_name: str = "Mammoth Cave Tours",
    name: str = "Broadway Tour",
) -> OfferingDescriptor:
    """Create a synthetic scheduled tour descriptor."""
    return OfferingDescriptor(
        kind="scheduled_tour",
        provider_id=1,
        provider_name="Recreation.gov",
        facility_id=facility_id,
        facility_name=facility_name,
        offering_id=offering_id,
        name=name,
        timezone="America/Chicago",
        booking_url=f"https://www.recreation.gov/ticket/{facility_id}/ticket/{offering_id}",
        party_limit=8,
        active=True,
        monitorable=None,
        check_dates=True,
    )


def _stub_recgov(monkeypatch: pytest.MonkeyPatch) -> AsyncMock:
    """Prevent HTTP client construction while tracking client closure."""
    client = AsyncMock()
    monkeypatch.setattr(
        RecreationGovProvider,
        "__init__",
        lambda self: setattr(self, "async_client", client),
    )
    monkeypatch.setattr(core_offerings, "utc_now", lambda: NOW)
    return client


def test_providers_reports_offering_capabilities() -> None:
    """``providers`` and ``providers --json`` advertise Recreation.gov offerings."""
    text = CliRunner().invoke(cli, ["providers"])
    assert text.exit_code == 0
    assert "permits; tours" in text.stdout

    as_json = CliRunner().invoke(cli, ["providers", "--json"])
    assert as_json.exit_code == 0
    payload = json.loads(as_json.stdout)
    recgov = next(row for row in payload if row["name"] == "RecreationDotGov")
    assert recgov["offering_capabilities"] == {
        "wilderness_permits": True,
        "scheduled_tours": True,
    }
    california = next(row for row in payload if row["name"] == "ReserveCalifornia")
    assert california["offering_capabilities"] == {
        "wilderness_permits": False,
        "scheduled_tours": False,
    }


@pytest.mark.parametrize(
    "args",
    [
        ["list-permits", "--provider", "ReserveCalifornia"],
        [
            "permits",
            "--provider",
            "ReserveCalifornia",
            "--permit",
            "233261",
            "--start-date",
            "2027-06-02",
        ],
        ["list-tours", "--provider", "ReserveCalifornia"],
        [
            "tours",
            "--provider",
            "ReserveCalifornia",
            "--tour",
            "92",
            "--start-date",
            "2027-06-02",
        ],
    ],
)
def test_unsupported_provider_rejected_before_network(
    monkeypatch: pytest.MonkeyPatch, args: list[str]
) -> None:
    """Providers without offering support fail with exit code 2 before I/O."""
    init = AsyncMock(side_effect=AssertionError("Provider should not be constructed"))
    monkeypatch.setattr(BaseProvider, "__init__", init)
    result = CliRunner().invoke(cli, args)
    assert result.exit_code == 2
    assert "does not support" in result.stderr
    init.assert_not_called()


def test_list_permits_search_output_badges_and_conflicts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """``list-permits`` renders parent park names cleanly and accurate status badges."""
    client = _stub_recgov(monkeypatch)
    conflict = CliRunner().invoke(
        cli, ["list-permits", "--permit", "233261", "--state", "CA"]
    )
    assert conflict.exit_code == 2
    assert "cannot be combined" in conflict.stderr

    search_hit = OfferingSearchResult(
        kind="wilderness_permit",
        provider_id=1,
        provider_name="Recreation.gov",
        offering_id="233261",
        name="Desolation Wilderness",
        facility_id="233261",
        facility_name="Desolation Wilderness",
        recreation_area_id="1075",
        recreation_area_name="Eldorado National Forest",
        state="CA",
        booking_url="https://www.recreation.gov/permits/233261",
    )
    monkeypatch.setattr(
        RecreationGovProvider, "search_permits", AsyncMock(return_value=[search_hit])
    )
    res_text = CliRunner().invoke(
        cli, ["list-permits", "--search", "desolation", "--state", "CA"]
    )
    assert res_text.exit_code == 0, res_text.output
    assert (
        "Eldorado National Forest - Desolation Wilderness, CA (#233261)"
        in res_text.stdout
    )
    assert res_text.stdout.count("(#233261)") == 1

    divisions = [
        _permit_descriptor("291", monitorable=True, check_dates=False),
        _permit_descriptor("292", monitorable=None, check_dates=True),
        _permit_descriptor("293", monitorable=None, check_dates=False),
        _permit_descriptor("294", active=False),
    ]
    monkeypatch.setattr(
        RecreationGovProvider,
        "list_permit_divisions",
        AsyncMock(return_value=divisions),
    )
    div_text = CliRunner().invoke(cli, ["list-permits", "--permit", "233261"])
    assert div_text.exit_code == 0, div_text.output
    assert "[monitorable, max 12 people]" in div_text.stdout
    assert "[check dates, max 12 people]" in div_text.stdout
    assert "[not monitorable, max 12 people]" in div_text.stdout
    assert "#294" not in div_text.stdout
    assert client.aclose.await_count == 2


def test_list_tours_search_and_json(monkeypatch: pytest.MonkeyPatch) -> None:
    """``list-tours`` filters by query/facility and emits pure JSON on stdout."""
    client = _stub_recgov(monkeypatch)
    hit = OfferingSearchResult(
        kind="scheduled_tour",
        provider_id=1,
        provider_name="Recreation.gov",
        offering_id="92",
        name="Broadway Tour",
        facility_id="234640",
        facility_name="Mammoth Cave Tours",
        state="KY",
        booking_url="https://www.recreation.gov/ticket/234640/ticket/92",
    )
    search_mock = AsyncMock(return_value=[hit])
    monkeypatch.setattr(RecreationGovProvider, "search_tours", search_mock)

    result = CliRunner().invoke(
        cli, ["list-tours", "--search", "broadway", "--facility", "234640", "--json"]
    )
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout)[0]["offering_id"] == "92"
    search_mock.assert_awaited_once_with(
        "broadway", state=None, facility_id="234640", limit=51
    )
    client.aclose.assert_awaited_once()


def test_permits_and_tours_flag_validation() -> None:
    """Flag-mode commands require targets/dates and enforce single-pass JSON rules."""
    runner = CliRunner()
    assert runner.invoke(cli, ["permits"]).exit_code == 2
    assert runner.invoke(cli, ["permits", "--permit", "233261"]).exit_code == 2
    assert runner.invoke(cli, ["tours"]).exit_code == 2
    assert (
        runner.invoke(
            cli,
            [
                "permits",
                "--permit",
                "233261",
                "--start-date",
                "2027-06-02",
                "--json",
            ],
        ).exit_code
        == 2
    )
    assert (
        runner.invoke(
            cli,
            [
                "tours",
                "--tour",
                "92",
                "--start-date",
                "2027-06-02",
                "--search-once",
                "--stop-on-match",
            ],
        ).exit_code
        == 2
    )
    assert (
        runner.invoke(
            cli,
            [
                "tours",
                "--tour",
                "92",
                "--start-date",
                "2027-06-02",
                "--search-once",
                "--interval",
                "10",
            ],
        ).exit_code
        == 2
    )


def test_permits_full_replay_dedup_alerts_and_failure_preservation(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """End-to-end open -> unchanged -> failed -> closed -> reopened emits 2 alerts."""
    _stub_recgov(monkeypatch)
    monkeypatch.setenv("NTFY_TOPIC", "synthetic-topic")
    deliver = AsyncMock(return_value=True)
    monkeypatch.setattr("camply.cli.notifications._send_to_channel", deliver)
    monkeypatch.setattr(
        RecreationGovProvider,
        "list_permit_divisions",
        AsyncMock(return_value=[_permit_descriptor("291")]),
    )
    opening = OfferingOpeningDTO(
        offering_id="291",
        native_key=DAY.isoformat(),
        local_date=DAY,
        remaining=4,
        unit="people",
    )
    state_file = tmp_path / "permits.json"
    args = [
        "permits",
        "--permit",
        "233261",
        "--division",
        "291",
        "--start-date",
        DAY.isoformat(),
        "--party-size",
        "2",
        "--notifications",
        "ntfy",
        "--state-file",
        str(state_file),
        "--search-once",
        "--json",
    ]
    steps = [
        ({(DAY, "291"): [opening]}, 0),  # open -> alert #1
        ({(DAY, "291"): [opening]}, 0),  # unchanged -> suppressed
        ({(DAY, "291"): None}, 1),  # failed -> error, state preserved
        ({(DAY, "291"): []}, 0),  # closed -> state cleared
        ({(DAY, "291"): [opening]}, 0),  # reopened -> alert #2
    ]
    runner = CliRunner()
    for response, expected_exit in steps:
        monkeypatch.setattr(
            RecreationGovProvider,
            "find_permit_openings",
            AsyncMock(return_value=response),
        )
        result = runner.invoke(cli, args)
        assert result.exit_code == expected_exit, result.stderr
        if expected_exit == 1:
            assert "Incomplete or unverified" in result.stderr
            assert json.loads(state_file.read_text())["seen_openings"] == [
                f"1:wilderness_permit:233261:291:{DAY.isoformat()}"
            ]
    assert deliver.await_count == 2


def test_tours_renders_local_timezone_for_start_and_close(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """``tours`` converts both ``starts_at`` and ``closes_at`` to facility local time."""
    _stub_recgov(monkeypatch)
    monkeypatch.setattr(
        RecreationGovProvider, "get_tour", AsyncMock(return_value=_tour_descriptor())
    )
    start_utc = datetime(2027, 6, 2, 19, 0, tzinfo=UTC)  # 2:00 PM CDT
    opening = OfferingOpeningDTO(
        offering_id="92",
        native_key="dep-1",
        local_date=DAY,
        remaining=5,
        unit="tickets",
        starts_at=start_utc,
        closes_at=start_utc - timedelta(hours=1),
    )
    monkeypatch.setattr(
        RecreationGovProvider,
        "find_tour_openings",
        AsyncMock(return_value={(DAY, "92"): [opening]}),
    )

    text_res = CliRunner().invoke(
        cli,
        ["tours", "--tour", "92", "--start-date", DAY.isoformat(), "--search-once"],
    )
    assert text_res.exit_code == 0, text_res.output
    assert "Broadway Tour (#92)" in text_res.stdout
    assert "2:00 PM CDT" in text_res.stdout
    assert "5 tickets remaining" in text_res.stdout

    json_res = CliRunner().invoke(
        cli,
        [
            "tours",
            "--tour",
            "92",
            "--start-date",
            DAY.isoformat(),
            "--search-once",
            "--json",
        ],
    )
    assert json_res.exit_code == 0, json_res.output
    payload = json.loads(json_res.stdout)
    assert payload[0]["starts_at"] == "2027-06-02T14:00:00-05:00"
    assert payload[0]["closes_at"] == "2027-06-02T13:00:00-05:00"
    assert payload[0]["timezone"] == "America/Chicago"


@pytest.mark.asyncio
async def test_multi_facility_tour_overflow_summarizes_facilities(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Overflow alerts summarize all affected facility names and strip leading zero."""
    from camply.cli.notifications import resolve_notification_config

    monkeypatch.setenv("NTFY_TOPIC", "synthetic-topic")
    config = resolve_notification_config(["ntfy"])
    deliver = AsyncMock(return_value=True)
    monkeypatch.setattr("camply.cli.notifications._send_to_channel", deliver)

    t1 = _tour_descriptor("92", facility_id="234640", facility_name="Mammoth Cave")
    t2 = _tour_descriptor("93", facility_id="234641", facility_name="Carlsbad Caverns")
    start_utc = datetime(2027, 6, 2, 14, 0, tzinfo=UTC)  # 9:00 AM CDT
    items = [
        OfferingAvailability(
            offering=t1,
            opening_id="dep-1",
            local_date=DAY,
            remaining=3,
            unit="tickets",
            starts_at=start_utc,
            booking_url=t1.booking_url,
        ),
        OfferingAvailability(
            offering=t1,
            opening_id="dep-2",
            local_date=DAY,
            remaining=3,
            unit="tickets",
            starts_at=start_utc + timedelta(hours=1),
            booking_url=t1.booking_url,
        ),
        OfferingAvailability(
            offering=t2,
            opening_id="dep-3",
            local_date=DAY,
            remaining=3,
            unit="tickets",
            starts_at=start_utc + timedelta(hours=2),
            booking_url=t2.booking_url,
        ),
    ]
    await send_offering_notifications(
        config, items, label="'tours' (RecreationDotGov)", max_notifications=2
    )
    assert deliver.await_count == 2
    direct_payload = deliver.await_args_list[0].args[2]
    assert "9:00 AM CDT" in direct_payload.message
    assert "09:00 AM CDT" not in direct_payload.message
    summary_payload = deliver.await_args_list[1].args[2]
    assert summary_payload.park_name == "Mammoth Cave and Carlsbad Caverns"
    assert summary_payload.metadata == {"summary": True, "opening_count": 2}
