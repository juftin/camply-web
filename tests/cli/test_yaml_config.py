"""Validate the YAML loader and the editor contract with shared fixtures."""

import json
from datetime import date
from pathlib import Path

import pytest
import yaml
from jsonschema import Draft202012Validator, FormatChecker

from camply.cli.yaml_config import (
    ConfigError,
    SearchConfig,
    SearchDefaults,
    load_config,
    prepare_searches,
)

SCHEMA = Path("docs/cli-yaml-config.schema.json")
SEARCH = {
    "name": "trip",
    "provider": "RecreationDotGov",
    "campgrounds": ["001"],
    "dates": [{"start_date": "2030-06-01", "end_date": "2030-06-05"}],
}


def test_checked_in_schema_matches_model():
    assert json.loads(SCHEMA.read_text()) == SearchConfig.model_json_schema()


def test_documented_example_matches_defaults():
    path = Path("docs/public/examples/camply.yaml")
    schema = json.loads(SCHEMA.read_text())
    Draft202012Validator(schema, format_checker=FormatChecker()).validate(
        yaml.safe_load(path.read_text())
    )
    config = load_config(path)
    assert config.version == 2
    assert config.defaults.model_dump(exclude_unset=True) == (
        SearchDefaults().model_dump(exclude_none=True)
    )


@pytest.mark.parametrize(
    "fields", [{}, {"version": 1}, {"version": 3}, {"version": "2"}, {"version": True}]
)
def test_config_requires_supported_integer_version(tmp_path, fields):
    path = tmp_path / "camply.yaml"
    document = {"searches": [SEARCH], **fields}
    path.write_text(json.dumps(document))
    schema = Draft202012Validator(json.loads(SCHEMA.read_text()))
    assert not schema.is_valid(document)
    with pytest.raises(ConfigError, match=r"version.*version: 2"):
        load_config(path)


@pytest.mark.parametrize(
    ("changes", "valid"),
    [
        ({}, True),
        ({"rv_length": None, "notifications": [], "electric": False}, True),
        ({"rv_length": "28"}, False),
        ({"state_file": None}, False),
        ({"campgrounds": [1]}, False),
        ({"campgrounds": []}, False),
        ({"dates": []}, False),
        ({"dates": [SEARCH["dates"][0] | {"days": [], "weekends": False}]}, True),
        ({"dates": [SEARCH["dates"][0] | {"days": ["Funday"]}]}, False),
        ({"dates": [SEARCH["dates"][0] | {"weekends": "true"}]}, False),
        ({"dates": [SEARCH["dates"][0] | {"nights": 2}]}, False),
        ({"date_windows": SEARCH["dates"]}, False),
        ({"electric": "true"}, False),
        ({"interval": 4}, False),
        ({"notifications": ["secret-marker"]}, False),
        ({"notifications": ["pu\u017fhover"]}, False),
        ({"notifications": [" PUSHOVER ", "ntfy"]}, True),
        ({"notifications": ["webhook", "discord", "slack", "telegram"]}, True),
        ({"max_notifications": 1, "stop_on_match": True}, True),
        ({"max_notifications": 0}, False),
        ({"max_notifications": 101}, False),
        ({"stop_on_match": "true"}, False),
        ({"days": ["Tues", " thURs ", "Sunday"]}, True),
        ({"days": ["Funday"]}, False),
        ({"days": ["\u017funday"]}, False),
        ({"secret-marker": 1}, False),
    ],
)
def test_editor_and_input_model(tmp_path, changes, valid):
    path = tmp_path / "trips.yaml"
    document = {"version": 2, "searches": [SEARCH | changes]}
    path.write_text(json.dumps(document))
    schema = json.loads(SCHEMA.read_text())
    Draft202012Validator.check_schema(schema)
    assert Draft202012Validator(schema).is_valid(document) == valid
    if valid:
        assert load_config(path).searches[0].campgrounds == ["001"]
    else:
        with pytest.raises(ConfigError) as error:
            load_config(path)
        assert "secret-marker" not in str(error.value)
        assert "pu\u017fhover" not in str(error.value)


def test_invalid_default_weekday_is_rejected_even_with_override(tmp_path):
    path = tmp_path / "trips.yaml"
    document = {
        "defaults": {"days": ["Funday"]},
        "version": 2,
        "searches": [SEARCH | {"days": ["Mon"]}],
    }
    path.write_text(json.dumps(document))
    assert not Draft202012Validator(json.loads(SCHEMA.read_text())).is_valid(document)
    with pytest.raises(ConfigError, match=r"defaults\.days"):
        load_config(path)


def test_shared_rv_length_cannot_clear_a_filter(tmp_path):
    path = tmp_path / "camply.yaml"
    document = {"version": 2, "defaults": {"rv_length": None}, "searches": [SEARCH]}
    path.write_text(json.dumps(document))
    assert not Draft202012Validator(json.loads(SCHEMA.read_text())).is_valid(document)
    with pytest.raises(ConfigError, match=r"defaults\.rv_length"):
        load_config(path)


def test_weekday_filters_inherit_independently_across_three_levels(tmp_path):
    path = tmp_path / "camply.yaml"
    path.write_text(
        """version: 2
defaults: {days: [Sun], weekends: true}
searches:
  - name: shared
    provider: RecreationDotGov
    campgrounds: ['001']
    dates:
      - {start_date: 2030-06-07, end_date: 2030-06-11}
  - name: mixed
    provider: RecreationDotGov
    campgrounds: ['001']
    days: [Fri]
    dates:
      - {start_date: 2030-06-07, end_date: 2030-06-11}
      - {start_date: 2030-06-14, end_date: 2030-06-18, weekends: false}
      - {start_date: 2030-06-21, end_date: 2030-06-25, days: [Sun]}
      - {start_date: 2030-06-28, end_date: 2030-07-02, days: [], weekends: false}
"""
    )
    shared, mixed = prepare_searches(path)
    assert shared.request.eligible_dates == {date(2030, 6, day) for day in (7, 8, 9)}
    assert mixed.request.eligible_dates == {
        date(2030, 6, day) for day in (7, 8, 14, 21, 22, 23, 28, 29, 30)
    } | {date(2030, 7, 1)}


def test_overlapping_date_ranges_union_their_eligible_nights(tmp_path):
    path = tmp_path / "camply.yaml"
    path.write_text(
        """version: 2
searches:
  - name: overlapping
    provider: RecreationDotGov
    campgrounds: ['001']
    nights: 2
    dates:
      - {start_date: 2030-06-07, end_date: 2030-06-10, days: [Fri]}
      - {start_date: 2030-06-07, end_date: 2030-06-09, days: [Sat]}
"""
    )
    (search,) = prepare_searches(path)
    assert search.request.eligible_dates == {date(2030, 6, 7), date(2030, 6, 8)}


@pytest.mark.parametrize(
    ("source", "diagnostic"),
    [
        ("searches: []\nsearches: []", "Duplicate"),
        ("searches: []\n---\nsearches: []", "line"),
        ("provider: RecreationDotGov", "legacy"),
        ("", "configuration"),
        ("version: 2\ndefaults: {rv_length: null}\nsearches: []", "defaults.rv_length"),
    ],
)
def test_yaml_document_errors(tmp_path, source, diagnostic):
    path = tmp_path / "trips.yaml"
    path.write_text(source)
    with pytest.raises(ConfigError, match=diagnostic):
        load_config(path)


def test_yaml_dates_and_field_presence(tmp_path):
    path = tmp_path / "trips.yaml"
    path.write_text(
        """version: 2
defaults: {rv_length: 28, electric: true, notifications: [ntfy]}
searches:
  - name: trip
    provider: RecreationDotGov
    campgrounds: ['001']
    dates:
      - {start_date: 2030-06-01, end_date: '2030-06-05'}
      - {start_date: 2030-06-08, end_date: '2030-06-12'}
    rv_length: null
    electric: false
    notifications: []
"""
    )
    search = load_config(path).searches[0]
    assert [window.start_date for window in search.dates] == [
        "2030-06-01",
        "2030-06-08",
    ]
    assert {"rv_length", "electric", "notifications"} <= search.model_fields_set


def test_yaml_config_error_paths_unreadable_past_window_impossible_weekdays_and_duplicates(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Reject unreadable files, past date windows, impossible weekday combos, duplicate names, and unresolvable paths."""
    from camply.cli.yaml_config import _resolve_state_file

    # Unreadable file raises ConfigError
    missing = tmp_path / "does-not-exist.yaml"
    with pytest.raises(ConfigError, match="Could not read"):
        load_config(missing)

    # Past booking window
    past_cfg = tmp_path / "past.yaml"
    past_cfg.write_text(
        """
version: 2
searches:
  - name: past-trip
    provider: RecreationDotGov
    campgrounds: ["232447"]
    dates:
      - {start_date: "2020-06-01", end_date: "2020-06-05"}
"""
    )
    with pytest.raises(ConfigError, match="current or future booking nights"):
        prepare_searches(past_cfg)

    # Weekdays cannot satisfy consecutive nights
    impossible_cfg = tmp_path / "impossible.yaml"
    impossible_cfg.write_text(
        """
version: 2
searches:
  - name: impossible-nights
    provider: RecreationDotGov
    campgrounds: ["232447"]
    nights: 3
    days: ["mon", "wed"]
    dates:
      - {start_date: "2030-06-03", end_date: "2030-06-10"}
"""
    )
    with pytest.raises(ConfigError, match="consecutive nights"):
        prepare_searches(impossible_cfg)

    # Duplicate search names
    dup_cfg = tmp_path / "dup.yaml"
    dup_cfg.write_text(
        """
version: 2
searches:
  - name: yosemite
    provider: RecreationDotGov
    campgrounds: ["232447"]
    dates:
      - {start_date: "2030-06-03", end_date: "2030-06-05"}
  - name: yosemite
    provider: RecreationDotGov
    campgrounds: ["232447"]
    dates:
      - {start_date: "2030-06-06", end_date: "2030-06-08"}
"""
    )
    with pytest.raises(ConfigError, match="unique search name"):
        prepare_searches(dup_cfg)

    # Path resolution errors in _resolve_state_file and prepare_searches
    def _raise_oserror(self: Path, *_args: object, **_kwargs: object) -> Path:
        raise OSError("symlink loop")

    monkeypatch.setattr(Path, "resolve", _raise_oserror)
    with pytest.raises(ConfigError, match="could not resolve this path"):
        _resolve_state_file("state.json", tmp_path / "cfg.yaml", tmp_path, set())
    with pytest.raises(ConfigError, match="Could not resolve the YAML"):
        prepare_searches(dup_cfg)


@pytest.mark.parametrize(
    ("search", "valid"),
    [
        (SEARCH | {"type": "campsite"}, True),
        (
            {
                "name": "desolation",
                "type": "permit",
                "provider": "RecreationDotGov",
                "permit": "233261",
                "dates": [{"start_date": "2030-06-01"}],
            },
            True,
        ),
        (
            {
                "name": "desolation",
                "type": "permit",
                "provider": "RecreationDotGov",
                "permit": "233261",
                "divisions": ["291"],
                "party_size": 3,
                "dates": [{"start_date": "2030-06-01", "end_date": "2030-06-04"}],
            },
            True,
        ),
        (
            {
                "name": "broadway",
                "type": "tour",
                "provider": "RecreationDotGov",
                "tours": ["92"],
                "party_size": 2,
                "dates": [{"start_date": "2030-06-01"}],
            },
            True,
        ),
        (SEARCH | {"type": "secret-marker"}, False),
        (SEARCH | {"party_size": 2}, False),
        (
            {
                "name": "bad-permit-electric",
                "type": "permit",
                "provider": "RecreationDotGov",
                "permit": "233261",
                "electric": True,
                "dates": [{"start_date": "2030-06-01"}],
            },
            False,
        ),
        (
            {
                "name": "bad-tour-permit-key",
                "type": "tour",
                "provider": "RecreationDotGov",
                "tours": ["92"],
                "permit": "233261",
                "dates": [{"start_date": "2030-06-01"}],
            },
            False,
        ),
        (
            {
                "name": "bad-tour-empty",
                "type": "tour",
                "provider": "RecreationDotGov",
                "tours": [],
                "dates": [{"start_date": "2030-06-01"}],
            },
            False,
        ),
        (
            {
                "name": "bad-permit-null-end",
                "type": "permit",
                "provider": "RecreationDotGov",
                "permit": "233261",
                "dates": [{"start_date": "2030-06-01", "end_date": None}],
            },
            False,
        ),
        (
            {
                "name": "bad-permit-party-zero",
                "type": "permit",
                "provider": "RecreationDotGov",
                "permit": "233261",
                "party_size": 0,
                "dates": [{"start_date": "2030-06-01"}],
            },
            False,
        ),
    ],
)
def test_discriminated_search_types_match_schema_and_model(
    tmp_path: Path, search: dict[str, object], valid: bool
) -> None:
    """Draft 2020-12 schema and Pydantic agree on campsite, permit, and tour entries."""
    path = tmp_path / "mixed.yaml"
    document = {"version": 2, "searches": [search]}
    path.write_text(json.dumps(document))
    validator = Draft202012Validator(json.loads(SCHEMA.read_text()))
    assert validator.is_valid(document) == valid
    if valid:
        assert len(load_config(path).searches) == 1
    else:
        with pytest.raises(ConfigError) as error:
            load_config(path)
        assert "secret-marker" not in str(error.value)


def test_defaults_inheritance_is_scoped_by_search_type(tmp_path: Path) -> None:
    """Shared campsite defaults do not leak into permits/tours and vice versa."""
    path = tmp_path / "scoped.yaml"
    path.write_text(
        json.dumps(
            {
                "version": 2,
                "defaults": {"rv_length": 28, "nights": 2, "party_size": 3},
                "searches": [
                    SEARCH,
                    {
                        "name": "permit",
                        "type": "permit",
                        "provider": "RecreationDotGov",
                        "permit": "233261",
                        "dates": [{"start_date": "2030-06-01"}],
                    },
                    {
                        "name": "tour",
                        "type": "tour",
                        "provider": "RecreationDotGov",
                        "tours": ["92"],
                        "party_size": 2,
                        "dates": [{"start_date": "2030-06-01"}],
                    },
                ],
            }
        )
    )
    from camply.cli.yaml_config import (
        PreparedPermitSearch,
        PreparedSearch,
        PreparedTourSearch,
    )

    camp, permit, tour = prepare_searches(path)
    assert isinstance(camp, PreparedSearch)
    assert isinstance(permit, PreparedPermitSearch)
    assert isinstance(tour, PreparedTourSearch)
    assert camp.request.min_rv_length == 28
    assert camp.request.nights == 2
    assert permit.request.party_size == 3
    assert tour.request.party_size == 2


def test_schema_weekends_descriptions_and_yaml_error_sanitization(
    tmp_path: Path,
) -> None:
    """Schema explains Sat/Sun for offerings, preserves nested paths, and omits CLI flags."""
    schema = json.loads(SCHEMA.read_text())
    assert (
        "Friday and Saturday nights"
        in schema["$defs"]["DateWindow"]["properties"]["weekends"]["description"]
    )
    for model_name in ("OfferingDateWindow", "PermitSearchInput", "TourSearchInput"):
        assert (
            "Saturday and Sunday dates"
            in schema["$defs"][model_name]["properties"]["weekends"]["description"]
        )

    nested_unknown = tmp_path / "nested.yaml"
    nested_unknown.write_text(
        json.dumps(
            {
                "version": 2,
                "searches": [
                    {
                        "name": "p",
                        "type": "permit",
                        "provider": "RecreationDotGov",
                        "permit": "233261",
                        "dates": [{"start_date": "2030-06-01", "permit": "nope"}],
                    }
                ],
            }
        )
    )
    with pytest.raises(ConfigError, match=r"searches\.0\.dates\.0\.<unknown field>"):
        load_config(nested_unknown)

    too_many_dates = tmp_path / "many.yaml"
    too_many_dates.write_text(
        json.dumps(
            {
                "version": 2,
                "searches": [
                    {
                        "name": "p",
                        "type": "permit",
                        "provider": "RecreationDotGov",
                        "permit": "233261",
                        "dates": [
                            {"start_date": "2030-06-01", "end_date": "2030-07-15"}
                        ],
                    }
                ],
            }
        )
    )
    with pytest.raises(ConfigError) as exc_info:
        prepare_searches(too_many_dates)
    assert "31 eligible dates" in str(exc_info.value)
    assert "--day" not in str(exc_info.value)
    assert "--weekends" not in str(exc_info.value)


def test_offering_yaml_rejects_unsupported_provider(tmp_path: Path) -> None:
    """Unsupported providers fail preflight during ``prepare_searches``."""
    path = tmp_path / "bad_provider.yaml"
    path.write_text(
        json.dumps(
            {
                "version": 2,
                "searches": [
                    {
                        "name": "ca-permit",
                        "type": "permit",
                        "provider": "ReserveCalifornia",
                        "permit": "233261",
                        "dates": [{"start_date": "2030-06-01"}],
                    }
                ],
            }
        )
    )
    with pytest.raises(ConfigError, match="does not support wilderness permits"):
        prepare_searches(path)
