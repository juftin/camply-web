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
