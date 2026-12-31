# Feature Specification: CLI Permits and Tours with YAML Support

**Feature Branch**: `check-cli-permits-tours`

**Created**: 2026-12-30

**Status**: Draft

**Input**: Add Recreation.gov wilderness permits and scheduled tours to the foreground `camply` CLI with `version: 2` YAML configuration support, closing CLI parity item D06 for verified Recreation.gov inventory.

## User Scenarios & Testing

### User Story 1 - Discover and watch wilderness permits (Priority: P1)

As a backcountry traveler, I want to search Recreation.gov permits, list a permit's divisions/zones, and watch entry dates for my party size from my terminal without setting up a database or web server.

**Why this priority**: Closes the core foreground CLI gap for wilderness permits.

**Independent test**: Run `camply list-permits`, `camply list-permits --permit 233261`, and `camply permits --permit 233261 --division 291 --start-date 2027-06-01 --end-date 2027-06-03 --party-size 2 --search-once --json` against synthetic provider responses.

**Acceptance scenarios**

1. **Given** a supported provider (`RecreationDotGov`), **when** the user runs `camply list-permits --search desolation --state CA`, **then** matching permit facilities are displayed (or emitted as JSON with `--json`).
2. **Given** a permit facility ID, **when** the user runs `camply list-permits --permit 233261`, **then** active divisions/zones are displayed with IDs, names, monitoring status, and party limits. Passing `--state` with `--permit` is rejected.
3. **Given** a valid permit, optional `--division` IDs or case-insensitive names, inclusive date windows, and `--party-size`, **when** the user runs `camply permits`, **then** matching entry dates with sufficient remaining quota are reported and incomplete/unverified responses fail closed.
4. **Given** an unsupported provider such as `ReserveCalifornia`, **when** the user runs `camply list-permits` or `camply permits`, **then** the CLI rejects the command with exit code 2 before any network request.

### User Story 2 - Discover and watch scheduled tours (Priority: P1)

As a visitor, I want to search Recreation.gov tours and watch specific tour departures for my party size across inclusive dates with local departure times shown clearly.

**Why this priority**: Tours share the offering monitoring model and expose departure-level seat capacity.

**Independent test**: Run `camply list-tours --search mammoth` and `camply tours --tour 92 --start-date 2027-01-02 --party-size 2 --search-once --json` against synthetic provider responses.

**Acceptance scenarios**

1. **Given** a supported provider, **when** the user runs `camply list-tours` with optional `--search`, `--state`, `--facility`, and `--limit`, **then** matching tours are displayed or emitted as JSON.
2. **Given** one or more tour IDs and inclusive dates (with optional `--end-date` defaulting to single-day windows), **when** the user runs `camply tours`, **then** open future departures with sufficient tickets and active primary booking windows are displayed with local-timezone start times and direct booking URLs.
3. **Given** an inactive, non-reservable, or non-`STANDARD` tour, or a party size exceeding `max_guests_per_reservation`, **when** targets are resolved, **then** the CLI rejects the watch with an actionable error.

### User Story 3 - Mix campsites, permits, and tours in `camply.yaml` (Priority: P1)

As a trip planner, I want to manage campsite, permit, and tour watches together in one `version: 2` YAML file with shared defaults, per-search overrides, and single-pass JSON output.

**Why this priority**: Multi-search YAML is the primary way CLI users monitor multiple trips together.

**Independent test**: Validate mixed YAML files against both `docs/cli-yaml-config.schema.json` and `load_config`, and execute single-pass JSON and continuous batch runs via `camply campsites`, `camply permits`, and `camply tours --yaml-config`.

**Acceptance scenarios**

1. **Given** an existing `version: 2` YAML file with no `type` key on campsite searches, **when** parsed and executed, **then** every search defaults to `type: campsite` and retains the exact campsite JSON outcome shape (`name`, `provider`, `status`, `stays`).
2. **Given** a mixed YAML file with `type: campsite`, `type: permit`, and `type: tour` searches and shared `defaults` (including `rv_length: 28` and `party_size: 2`), **when** prepared, **then** defaults inherit strictly to fields supported by each search type and cross-type fields are rejected.
3. **Given** `--search-once --json` on a mixed YAML file, **when** one search fails and others succeed, **then** outcomes are emitted in file order (`stays` for campsites, `openings` with `type` for permits/tours) and the process exits with code 1.

### User Story 4 - Receive notifications and deduplicate openings (Priority: P2)

As a user watching permits or tours, I want alerts across all six CLI notification channels with overflow capping and JSON state-file persistence so unchanged openings do not spam me and failed checks do not reset alert history.

**Why this priority**: Matches the ergonomics and reliability of `camply campsites`.

**Independent test**: Replay open -> unchanged -> failed -> closed -> reopened sequences with `--state-file` and verify exactly two alerts are emitted and overflow collapses into one summary alert.

## Requirements

### Functional Requirements

- **FR-001**: Keep base CLI dependencies optional-free and preserve import-linter layers (`cli -> core -> providers -> db`). Lazy-load `list-permits`, `permits`, `list-tours`, and `tours` from `camply.cli.main`.
- **FR-002**: Add provider-agnostic `OfferingSearchResult`, `OfferingDescriptor`, `OfferingOpeningDTO`, `ProviderOfferingCapabilities`, and 6 async methods on `BaseProvider`, implemented on `RecreationGovProvider`.
- **FR-003**: Report permit and tour capabilities in `camply providers` and `camply providers --json` (`offering_capabilities`).
- **FR-004**: Use inclusive provider-local calendar dates for permits and tours. Omitting `--end-date` (or `end_date` in YAML) defaults to single-day windows matching `start_date`. Apply `--weekends` / `weekends` to Saturday and Sunday dates (not Friday/Saturday campsite nights).
- **FR-005**: Enforce `MAX_OFFERING_ELIGIBLE_DATES = 31` per offering request and fail closed via `OfferingAvailabilityError` whenever any requested `(day, offering_id)` returns `None`.
- **FR-006**: Reject unsupported providers, lottery/inactive/non-monitorable permit divisions, inactive/non-reservable/non-`STANDARD` tours, and party sizes exceeding known provider limits.
- **FR-007**: Share provider HTTP clients across mixed batch searches and close every client deterministically on exit or cancellation.
- **FR-008**: Keep `version: 2` YAML backwards compatible, keep `docs/cli-yaml-config.schema.json` synchronized with `SearchConfig.model_json_schema()`, keep `docs/public/examples/camply.yaml` defaults aligned with `SearchDefaults()`, and never leak raw invalid input values in `ConfigError` messages.
- **FR-009**: Support all 6 CLI notification channels (`pushover`, `ntfy`, `webhook`, `discord`, `slack`, `telegram`), `--max-notifications` overflow summaries, and FIFO-safe atomic JSON state-file persistence (`seen_openings`).

### Edge Cases

- Past dates use a UTC-1-day grace window during initial request normalization and are filtered against each offering's exact `ZoneInfo(timezone)` date once targets are resolved.
- Tour departures whose `starts_at <= now` or `closes_at <= now` are excluded from results and alerts.
- Known remaining quota below `party_size` is a successful empty result, not an error.
- Contiguous divisions of the same permit or tours at the same facility batch into shared facility availability requests.
- Duplicate search `name` or resolved `state_file` paths across mixed search types are rejected before any network request or file write.
