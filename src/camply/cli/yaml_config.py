"""Decode and validate campsite, permit, and tour search configuration before starting a batch."""

import json
import re
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Annotated, Any, Literal, Self, get_args

import click
import yaml
from pydantic import (
    BaseModel,
    ConfigDict,
    Discriminator,
    Field,
    StringConstraints,
    Tag,
    ValidationError,
    field_validator,
    model_validator,
)
from pydantic.json_schema import SkipJsonSchema, WithJsonSchema
from pydantic_core import PydanticCustomError
from yaml.nodes import MappingNode, ScalarNode

from camply.cli.discovery import normalize_ids
from camply.cli.notifications import (
    DEFAULT_MAX_NOTIFICATIONS,
    MAX_NOTIFICATIONS_LIMIT,
    ChannelName,
    CLINotificationConfig,
    resolve_notification_config,
)
from camply.cli.providers import (
    find_provider,
    validate_offering_support,
    validate_provider_filters,
)
from camply.core import offerings as core_offerings
from camply.core import search as core_search
from camply.core.offerings import (
    MAX_OFFERING_ELIGIBLE_DATES,
    OfferingSearchRequest,
    allowed_offering_weekdays,
)
from camply.core.search import WEEKDAY_NAMES, SearchRequest, allowed_weekdays
from camply.providers.base import BaseProvider
from camply.providers.dto import CampsiteType, OfferingKind

_CONFIG_VERSION = 2


class ConfigError(ValueError):
    """An actionable configuration error safe to print."""


class _ConfigLoader(yaml.SafeLoader):
    """Preserve ISO date strings and reject repeated YAML mapping keys."""

    def construct_mapping(
        self, node: MappingNode, deep: bool = False
    ) -> dict[Any, Any]:
        keys: set[str] = set()
        for key, _ in node.value:
            if not isinstance(key, ScalarNode) or key.tag != "tag:yaml.org,2002:str":
                raise ConfigError(
                    f"Expected a string key at line {key.start_mark.line + 1}."
                )
            if key.value in keys:
                raise ConfigError(f"Duplicate key at line {key.start_mark.line + 1}.")
            keys.add(key.value)
        return super().construct_mapping(node, deep)


_ConfigLoader.yaml_implicit_resolvers = {
    initial: [
        (tag, pattern)
        for tag, pattern in resolvers
        if tag not in {"tag:yaml.org,2002:timestamp", "tag:yaml.org,2002:bool"}
    ]
    for initial, resolvers in yaml.SafeLoader.yaml_implicit_resolvers.items()
}
_ConfigLoader.add_implicit_resolver(
    "tag:yaml.org,2002:bool", re.compile(r"^(?:true|false)$", re.IGNORECASE), "tTfF"
)


def _ascii_choice_pattern(*choices: str) -> str:
    alternatives = "|".join(
        "".join(f"[{letter.lower()}{letter.upper()}]" for letter in choice)
        for choice in choices
    )
    return rf"^\s*(?:{alternatives})\s*$"


NonBlank = Annotated[str, StringConstraints(pattern=r"\S")]
IsoDay = Annotated[
    str,
    StringConstraints(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$"),
    Field(json_schema_extra={"format": "date"}),
]
RvLength = Annotated[int, Field(ge=1, le=200)]
PartySize = Annotated[int, Field(ge=1)]
DayName = Annotated[
    NonBlank,
    WithJsonSchema(
        {
            "type": "string",
            "pattern": _ascii_choice_pattern(
                *(name for names in WEEKDAY_NAMES for name in names)
            ),
        }
    ),
]
Channel = Annotated[
    str,
    StringConstraints(pattern=_ascii_choice_pattern(*get_args(ChannelName))),
    Field(examples=list(get_args(ChannelName))),
]
SiteType = Annotated[
    str,
    StringConstraints(pattern=_ascii_choice_pattern(*CampsiteType)),
    Field(examples=list(CampsiteType)),
]


class _Input(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class _WeekdayFilters(_Input):
    days: list[DayName] = Field(
        default_factory=list,
        description="English weekday names or abbreviations. An explicit empty list clears inherited weekdays.",
    )
    weekends: bool = Field(
        default=False,
        description="Include Friday and Saturday nights. An explicit false clears an inherited weekend filter.",
    )

    @field_validator("days")
    @classmethod
    def valid_days(cls, value: list[str]) -> list[str]:
        """Validate English weekday names and abbreviations."""
        if any(not day.strip().isascii() for day in value):
            raise ValueError("use English weekday names or abbreviations")
        allowed_weekdays(value, weekends=False)
        return value


class DateWindow(_WeekdayFilters):
    """A check-in and checkout pair in the config file."""

    start_date: IsoDay = Field(description="Inclusive check-in date.")
    end_date: IsoDay = Field(description="Exclusive checkout date.")

    @field_validator("start_date", "end_date")
    @classmethod
    def valid_date(cls, value: str) -> str:
        """Check the calendar date without changing its input representation."""
        try:
            date.fromisoformat(value)
        except ValueError:
            raise ValueError("invalid calendar date") from None
        return value


def _omit_schema_default(schema: dict[str, Any]) -> None:
    schema.pop("default", None)


_OFFERING_WEEKENDS_DESC = (
    "Include Saturday and Sunday dates. An explicit false clears an inherited "
    "weekend filter."
)


class _OfferingWeekdayFilters(_WeekdayFilters):
    weekends: bool = Field(default=False, description=_OFFERING_WEEKENDS_DESC)


class OfferingDateWindow(_OfferingWeekdayFilters):
    """An inclusive date or date range for a permit or tour search."""

    start_date: IsoDay = Field(description="Inclusive start date.")
    end_date: IsoDay | SkipJsonSchema[None] = Field(
        default=None,
        description="Optional inclusive end date. Omit for a single-day window.",
        json_schema_extra=_omit_schema_default,
    )

    @field_validator("start_date", "end_date")
    @classmethod
    def valid_date(cls, value: str | None) -> str | None:
        """Check calendar dates and reject explicit null end dates."""
        if value is None:
            raise ValueError("end_date must be a YYYY-MM-DD date string")
        try:
            date.fromisoformat(value)
        except ValueError:
            raise ValueError("invalid calendar date") from None
        return value


class SearchDefaults(_WeekdayFilters):
    """Settings that may be shared by compatible searches."""

    weekends: bool = Field(
        default=False,
        description=(
            "Include Friday and Saturday nights for campsites, or Saturday and "
            "Sunday dates for permits and tours. An explicit false clears an "
            "inherited weekend filter."
        ),
    )
    nights: int = Field(default=1, ge=1)
    party_size: PartySize = Field(
        default=1,
        description="Minimum available quota or tickets for permit and tour searches.",
    )
    campsite_types: list[SiteType] = Field(default_factory=list)
    electric: bool = False
    accessible: bool = False
    rv_length: RvLength | SkipJsonSchema[None] = Field(
        default=None, json_schema_extra=_omit_schema_default
    )
    interval: int = Field(default=10, ge=5)
    stop_on_match: bool = False
    notifications: list[Channel] = Field(default_factory=list)
    max_notifications: int = Field(
        default=DEFAULT_MAX_NOTIFICATIONS,
        ge=1,
        le=MAX_NOTIFICATIONS_LIMIT,
        description="Maximum notifications per channel per check cycle before collapsing overflow into a summary.",
    )

    @field_validator("rv_length")
    @classmethod
    def shared_rv_length(cls, value: int | None) -> int | None:
        """Require a length when the shared key is explicitly supplied."""
        if value is None and cls is SearchDefaults:
            raise ValueError("shared RV length must be an integer")
        return value


class _CommonSearchFields(_WeekdayFilters):
    """Shared identity, scheduling, and notification fields for every search type."""

    name: NonBlank = Field(description="Unique within the file.")
    provider: NonBlank = Field(
        description="A provider name or alias recognized by camply."
    )
    interval: int = Field(default=10, ge=5)
    stop_on_match: bool = False
    notifications: list[Channel] = Field(default_factory=list)
    max_notifications: int = Field(
        default=DEFAULT_MAX_NOTIFICATIONS,
        ge=1,
        le=MAX_NOTIFICATIONS_LIMIT,
        description="Maximum notifications per channel per check cycle before collapsing overflow into a summary.",
    )
    state_file: NonBlank | SkipJsonSchema[None] = Field(
        default=None, json_schema_extra=_omit_schema_default
    )

    @field_validator("state_file")
    @classmethod
    def defined_state_file(cls, value: str | None) -> str:
        """Reject explicit null paths while allowing omission."""
        if value is None:
            raise ValueError("state file must be a path")
        return value


class SearchInput(_CommonSearchFields):
    """A single named campsite search and its optional overrides."""

    model_config = ConfigDict(
        json_schema_extra={
            "anyOf": [
                {"required": [key], "properties": {key: {"minItems": 1}}}
                for key in ("campgrounds", "recreation_areas")
            ]
        }
    )

    type: Literal["campsite"] = Field(
        default="campsite",
        description="Search inventory type. Omit for campsite searches.",
    )
    nights: int = Field(default=1, ge=1)
    campsite_types: list[SiteType] = Field(default_factory=list)
    electric: bool = False
    accessible: bool = False
    rv_length: RvLength | None = Field(
        default=None,
        description="Minimum compatible RV length. Set to null to clear an inherited length.",
    )
    campgrounds: list[NonBlank] = Field(default_factory=list)
    recreation_areas: list[NonBlank] = Field(default_factory=list)
    campsites: list[NonBlank] = Field(default_factory=list)
    dates: list[DateWindow] = Field(min_length=1)

    @model_validator(mode="after")
    def has_parent(self) -> Self:
        """Require a campground or recreation area."""
        if not self.campgrounds and not self.recreation_areas:
            raise PydanticCustomError(
                "missing_parent", "add a campground or recreation area"
            )
        return self


class PermitSearchInput(_CommonSearchFields):
    """A single named wilderness permit search."""

    weekends: bool = Field(default=False, description=_OFFERING_WEEKENDS_DESC)
    type: Literal["permit"] = Field(description="Search inventory type.")
    permit: NonBlank = Field(description="Exact wilderness permit facility ID.")
    divisions: list[NonBlank] = Field(
        default_factory=list,
        description="Optional permit division IDs or case-insensitive names.",
    )
    party_size: PartySize = Field(
        default=1,
        description="Minimum available permit quota required for your party.",
    )
    dates: list[OfferingDateWindow] = Field(min_length=1)


class TourSearchInput(_CommonSearchFields):
    """A single named scheduled tour search."""

    weekends: bool = Field(default=False, description=_OFFERING_WEEKENDS_DESC)
    type: Literal["tour"] = Field(description="Search inventory type.")
    tours: list[NonBlank] = Field(
        min_length=1,
        description="Exact scheduled tour IDs to monitor.",
    )
    party_size: PartySize = Field(
        default=1,
        description="Minimum available tickets required for your party.",
    )
    dates: list[OfferingDateWindow] = Field(min_length=1)


def _search_discriminator(value: Any) -> str | None:
    """Route omitted ``type`` to campsite searches without matching unknown tags."""
    if isinstance(value, BaseModel):
        return getattr(value, "type", "campsite")
    if isinstance(value, dict):
        tag = value.get("type", "campsite")
        if isinstance(tag, str) and tag in _SEARCH_TAGS:
            return tag
        return None
    return "campsite"


_SEARCH_TAGS = frozenset({"campsite", "permit", "tour"})
SearchEntry = Annotated[
    Annotated[SearchInput, Tag("campsite")]
    | Annotated[PermitSearchInput, Tag("permit")]
    | Annotated[TourSearchInput, Tag("tour")],
    Discriminator(_search_discriminator),
]


class SearchConfig(_Input):
    """The configuration accepted by camply campsites, permits, and tours --yaml-config."""

    model_config = ConfigDict(
        title="Camply CLI YAML configuration",
        json_schema_extra={"$schema": "https://json-schema.org/draft/2020-12/schema"},
    )

    version: int = Field(
        ge=_CONFIG_VERSION,
        le=_CONFIG_VERSION,
        description="CLI YAML configuration format version.",
        json_schema_extra={"const": _CONFIG_VERSION},
    )
    defaults: SearchDefaults = Field(default_factory=SearchDefaults)
    searches: list[SearchEntry] = Field(min_length=1)


_FIELD_NAMES = {
    *SearchConfig.model_fields,
    *SearchDefaults.model_fields,
    *SearchInput.model_fields,
    *PermitSearchInput.model_fields,
    *TourSearchInput.model_fields,
    *DateWindow.model_fields,
    *OfferingDateWindow.model_fields,
}
_LEGACY_KEYS = {"provider", "campgrounds", "recreation_area", "start_date", "end_date"}
_HINTS = {
    "type": "choose campsite, permit, or tour",
    "days": "use English weekday names or abbreviations",
    "rv_length": "use a whole number from 1 to 200 (or null on a search)",
    "party_size": "use a positive whole number",
    "interval": "use a whole number of at least 5 minutes",
    "nights": "use a positive whole number",
    "dates": "provide at least one date window",
    "start_date": "use a valid calendar date in YYYY-MM-DD form",
    "end_date": "use a valid calendar date in YYYY-MM-DD form",
    "notifications": "choose pushover, ntfy, webhook, discord, slack, or telegram",
    "max_notifications": "use a whole number from 1 to 100",
    "campsite_types": "choose TENT, RV, CABIN, or OTHER",
    "tours": "provide at least one non-blank tour ID",
}


_SEARCH_TAG_INDEX = 2


def _clean_error_location(location: tuple[int | str, ...]) -> list[str]:
    """Strip internal union tags under ``searches.<index>`` and mask unknown fields."""
    cleaned: list[str] = []
    for idx, part in enumerate(location):
        if (
            idx == _SEARCH_TAG_INDEX
            and location[0] == "searches"
            and isinstance(location[1], int)
            and isinstance(part, str)
            and part in _SEARCH_TAGS
        ):
            continue
        if isinstance(part, int):
            cleaned.append(str(part))
        else:
            cleaned.append(part if part in _FIELD_NAMES else "<field>")
    return cleaned


def _format_errors(exc: ValidationError) -> str:
    """Format Pydantic validation errors with sanitized paths and hints."""
    lines = []
    for error in exc.errors(
        include_input=False, include_context=False, include_url=False
    ):
        location = error["loc"]
        safe_location = _clean_error_location(location)
        if error["type"] in {"union_tag_invalid", "union_tag_not_found"}:
            prefix = ".".join(safe_location)
            target = f"{prefix}.type" if prefix else "type"
            lines.append(f"{target}: choose campsite, permit, or tour")
            continue
        hint = error["msg"] if error["type"] != "value_error" else "invalid value"
        if error["type"] == "extra_forbidden" and safe_location:
            safe_location[-1] = "<unknown field>"
        elif location and location[-1] == "rv_length" and location[0] == "defaults":
            hint = "use a whole number from 1 to 200"
        else:
            hint = next(
                (_HINTS[part] for part in reversed(location) if part in _HINTS),
                hint,
            )
        lines.append(f"{'.'.join(safe_location) or 'configuration'}: {hint}")
    return "\n".join(lines)


def load_config(path: Path) -> SearchConfig:
    """Read one local YAML document and return validated file fields."""
    try:
        text = path.read_text(encoding="utf-8")
    except (ValueError, OSError):
        raise ConfigError("Could not read the YAML configuration file.") from None
    try:
        data = yaml.load(text, Loader=_ConfigLoader)
    except ConfigError:
        raise
    except yaml.MarkedYAMLError as exc:
        mark = exc.problem_mark
        location = f" at line {mark.line + 1}, column {mark.column + 1}" if mark else ""
        raise ConfigError(f"Invalid YAML configuration{location}.") from None
    except (yaml.YAMLError, RecursionError, ValueError):
        raise ConfigError("Invalid YAML configuration.") from None
    if isinstance(data, dict):
        if (
            "version" not in data
            and "searches" not in data
            and _LEGACY_KEYS & data.keys()
        ):
            raise ConfigError(
                f"This is a legacy flat configuration. Set version: {_CONFIG_VERSION}, move the search into the searches list, and pair dates under dates."
            )
        version = data.get("version")
        if type(version) is not int:
            raise ConfigError(f"version: set version: {_CONFIG_VERSION} as an integer.")
        if version != _CONFIG_VERSION:
            raise ConfigError(
                f"Unsupported configuration version. This release supports version: {_CONFIG_VERSION}. Use a compatible camply release or migrate the file."
            )
    try:
        return SearchConfig.model_validate(data)
    except ValidationError as exc:
        raise ConfigError(_format_errors(exc)) from None


@dataclass(frozen=True)
class PreparedSearch:
    """A search that has passed local validation and can start polling."""

    name: str
    provider_name: str
    provider_id: int
    provider_class: type[BaseProvider]
    areas: tuple[str, ...]
    campgrounds: tuple[str, ...]
    request: SearchRequest
    interval_seconds: int
    notifications: CLINotificationConfig
    state_file: Path | None
    max_notifications: int = DEFAULT_MAX_NOTIFICATIONS
    stop_on_match: bool = False

    @property
    def label(self) -> str:
        """Identify the search and provider safely in terminal diagnostics."""
        return f"{self.name!r} ({self.provider_name})"


@dataclass(frozen=True)
class PreparedPermitSearch:
    """A wilderness permit search that passed local validation and can start polling."""

    name: str
    provider_name: str
    provider_id: int
    provider_class: type[BaseProvider]
    facility_id: str
    divisions: tuple[str, ...]
    request: OfferingSearchRequest
    interval_seconds: int
    notifications: CLINotificationConfig
    state_file: Path | None
    max_notifications: int = DEFAULT_MAX_NOTIFICATIONS
    stop_on_match: bool = False

    @property
    def label(self) -> str:
        """Identify the search and provider safely in terminal diagnostics."""
        return f"{self.name!r} ({self.provider_name})"


@dataclass(frozen=True)
class PreparedTourSearch:
    """A scheduled tour search that passed local validation and can start polling."""

    name: str
    provider_name: str
    provider_id: int
    provider_class: type[BaseProvider]
    tour_ids: tuple[str, ...]
    request: OfferingSearchRequest
    interval_seconds: int
    notifications: CLINotificationConfig
    state_file: Path | None
    max_notifications: int = DEFAULT_MAX_NOTIFICATIONS
    stop_on_match: bool = False

    @property
    def label(self) -> str:
        """Identify the search and provider safely in terminal diagnostics."""
        return f"{self.name!r} ({self.provider_name})"


PreparedOfferingSearch = PreparedPermitSearch | PreparedTourSearch
PreparedBatchSearch = PreparedSearch | PreparedPermitSearch | PreparedTourSearch


def _offering_config_error(exc: ValueError) -> ConfigError:
    """Translate core offering request errors into YAML-native diagnostics."""
    message = str(exc)
    if "Too many eligible dates" in message:
        return ConfigError(
            f"dates: select at most {MAX_OFFERING_ELIGIBLE_DATES} eligible dates "
            "(narrow date windows or add days / weekends)."
        )
    if "No eligible dates remain" in message:
        return ConfigError(
            "dates: no eligible dates remain after applying weekday and date filters."
        )
    return ConfigError("dates: choose valid inclusive dates and weekday filters.")


def _prepare_offering_search(
    search: PermitSearchInput | TourSearchInput,
    state_file: Path | None,
    provider: tuple[str, type[BaseProvider], int],
) -> PreparedOfferingSearch:
    """Validate and resolve a permit or tour search before network calls."""
    name, provider_class, provider_id = provider
    is_permit = isinstance(search, PermitSearchInput)
    kind: OfferingKind = "wilderness_permit" if is_permit else "scheduled_tour"
    validate_offering_support(name, provider_class, kind=kind)
    today = core_offerings.utc_now().date()
    floor_day = today - timedelta(days=1)
    start_dates: list[date] = []
    end_dates: list[date] = []
    window_weekdays: list[set[int]] = []
    for index, window in enumerate(search.dates):
        start = date.fromisoformat(window.start_date)
        end = (
            date.fromisoformat(window.end_date)
            if window.end_date is not None
            else start
        )
        if end < start:
            raise ConfigError(
                f"dates.{index}.end_date: must be on or after start_date."
            )
        if end < floor_day:
            raise ConfigError(
                f"dates.{index}.end_date: choose a window with current or future dates."
            )
        start_dates.append(start)
        end_dates.append(end)
        window_weekdays.append(
            allowed_offering_weekdays(
                window.days if "days" in window.model_fields_set else search.days,
                weekends=(
                    window.weekends
                    if "weekends" in window.model_fields_set
                    else search.weekends
                ),
            )
        )
    try:
        request = core_offerings.normalize_offering_request(
            kind=kind,
            start_dates=start_dates,
            end_dates=end_dates,
            window_weekdays=window_weekdays,
            party_size=search.party_size,
            today=today,
        )
    except ValueError as exc:
        raise _offering_config_error(exc) from None
    try:
        notifications = resolve_notification_config(search.notifications)
    except ValueError as exc:
        raise ConfigError(f"notifications: {exc}") from None
    if isinstance(search, PermitSearchInput):
        facility_id = normalize_ids((search.permit,), "permit")[0]
        divisions = (
            normalize_ids(search.divisions, "divisions") if search.divisions else ()
        )
        return PreparedPermitSearch(
            name=search.name,
            provider_name=name,
            provider_id=provider_id,
            provider_class=provider_class,
            facility_id=facility_id,
            divisions=divisions,
            request=request,
            interval_seconds=search.interval * 60,
            notifications=notifications,
            state_file=state_file,
            max_notifications=search.max_notifications,
            stop_on_match=search.stop_on_match,
        )
    tour_ids = normalize_ids(search.tours, "tours")
    return PreparedTourSearch(
        name=search.name,
        provider_name=name,
        provider_id=provider_id,
        provider_class=provider_class,
        tour_ids=tour_ids,
        request=request,
        interval_seconds=search.interval * 60,
        notifications=notifications,
        state_file=state_file,
        max_notifications=search.max_notifications,
        stop_on_match=search.stop_on_match,
    )


def _prepare_search(
    search: SearchInput,
    state_file: Path | None,
    provider: tuple[str, type[BaseProvider], int],
) -> PreparedSearch:
    name, provider_class, provider_id = provider
    areas = normalize_ids(search.recreation_areas, "recreation_areas")
    campgrounds = normalize_ids(search.campgrounds, "campgrounds")
    today = core_search.utc_today()
    start_dates = []
    end_dates = []
    window_weekdays = []
    for index, window in enumerate(search.dates):
        start = date.fromisoformat(window.start_date)
        end = date.fromisoformat(window.end_date)
        if end <= start:
            raise ConfigError(f"dates.{index}.end_date: must follow start_date.")
        if end <= today:
            raise ConfigError(
                f"dates.{index}.end_date: choose a window with current or future booking nights."
            )
        start_dates.append(start)
        end_dates.append(end)
        window_weekdays.append(
            allowed_weekdays(
                window.days if "days" in window.model_fields_set else search.days,
                weekends=(
                    window.weekends
                    if "weekends" in window.model_fields_set
                    else search.weekends
                ),
            )
        )
    try:
        request = core_search.normalize_request(
            start_dates=start_dates,
            end_dates=end_dates,
            window_weekdays=window_weekdays,
            nights=search.nights,
            campsites=normalize_ids(search.campsites, "campsites"),
            campsite_types=search.campsite_types,
            require_electric=search.electric,
            require_accessible=search.accessible,
            min_rv_length=search.rv_length,
            today=today,
        )
    except ValueError:
        raise ConfigError(
            "dates: choose windows and weekdays that allow the configured number of consecutive nights."
        ) from None
    validate_provider_filters(name, provider_class, request)
    try:
        notifications = resolve_notification_config(search.notifications)
    except ValueError as exc:
        raise ConfigError(f"notifications: {exc}") from None
    return PreparedSearch(
        search.name,
        name,
        provider_id,
        provider_class,
        areas,
        campgrounds,
        request,
        search.interval * 60,
        notifications,
        state_file,
        max_notifications=search.max_notifications,
        stop_on_match=search.stop_on_match,
    )


def _resolve_state_file(
    state_file: str, config_path: Path, directory: Path, state_paths: set[Path]
) -> Path:
    try:
        resolved = (directory / Path(state_file).expanduser()).resolve()
    except (OSError, RuntimeError, ValueError):
        raise ConfigError("state_file: could not resolve this path.") from None
    if resolved == config_path:
        raise ConfigError("state_file: path resolves to the configuration file.")
    if resolved in state_paths:
        raise ConfigError("state_file: path is already used by another search.")
    state_paths.add(resolved)
    return resolved


def prepare_searches(path: Path) -> list[PreparedBatchSearch]:
    """Resolve inherited values and validate all searches before external work."""
    config = load_config(path)
    try:
        config_path = path.resolve()
    except (OSError, RuntimeError, ValueError):
        raise ConfigError("Could not resolve the YAML configuration path.") from None

    defaults = config.defaults.model_dump(exclude_unset=True)
    names: set[str] = set()
    state_paths: set[Path] = set()
    prepared: list[PreparedBatchSearch] = []
    for index, raw in enumerate(config.searches):
        search = raw.model_copy(
            update={
                name: value
                for name, value in defaults.items()
                if name in type(raw).model_fields and name not in raw.model_fields_set
            }
        )
        location = f"searches.{index} {search.name!r}"
        provider = find_provider(search.provider)
        if provider is None:
            raise ConfigError(
                f"{location}: provider: choose a provider listed by camply providers."
            )
        location = f"{location} ({provider[0]})"
        try:
            if search.name in names:
                raise ConfigError("name: choose a unique search name.")
            names.add(search.name)
            state_file = None
            if search.state_file is not None:
                state_file = _resolve_state_file(
                    search.state_file, config_path, path.absolute().parent, state_paths
                )
            if isinstance(search, SearchInput):
                prepared.append(_prepare_search(search, state_file, provider))
            else:
                prepared.append(_prepare_offering_search(search, state_file, provider))
        except click.UsageError as exc:
            raise ConfigError(f"{location}: {exc.format_message()}") from None
        except ConfigError as exc:
            raise ConfigError(f"{location}: {exc}") from None
    return prepared


if __name__ == "__main__":
    Path("docs/cli-yaml-config.schema.json").write_text(
        json.dumps(SearchConfig.model_json_schema(), indent=2) + "\n", encoding="utf-8"
    )
