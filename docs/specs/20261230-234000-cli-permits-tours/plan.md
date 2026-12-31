# Implementation Plan: CLI Permits and Tours with YAML Support

## Architecture

Layered, stateless foreground CLI extension reusing existing Recreation.gov offering parsers and preserving all import-linter boundaries:

1. **Provider Layer**:
   - `src/camply/providers/dto.py`: `OfferingKind`, `OpeningUnit`, `OfferingSearchResult`, `OfferingDescriptor`, `OfferingOpeningDTO`.
   - `src/camply/providers/base.py`: `ProviderOfferingCapabilities`, `BaseProvider.offering_capabilities`, and 6 async offering methods raising `NotImplementedError`.
   - `src/camply/providers/recreation_gov/provider.py`: `offering_capabilities` and concrete implementations reusing `fetch_permit_catalog`, `parse_tour_catalog`, `tour_facility_id`, `fetch_permit_dates`, `fetch_tour_dates`, and `_search_pages_for_filter`.
2. **Core Layer**:
   - `src/camply/core/offerings.py`: `MAX_OFFERING_ELIGIBLE_DATES`, `utc_now`, `OfferingAvailabilityError`, `OfferingDateWindow`, `OfferingSearchRequest`, `OfferingAvailability`, `allowed_offering_weekdays`, `normalize_offering_request`, `resolve_permit_targets`, `resolve_tour_targets`, `has_remaining_offering_dates`, `check_offering_availability`, `monitor_offerings`.
3. **CLI Layer**:
   - `src/camply/cli/options.py`: `party_size`, `yaml_config`.
   - `src/camply/cli/providers.py`: `validate_offering_support`.
   - `src/camply/cli/output.py`: provider capability output and offering discovery/availability text + JSON renderers.
   - `src/camply/cli/notifications.py`: shared `_KeyDeduplicationState`, `OfferingDeduplicationState`, `offering_key`, and `send_offering_notifications`.
   - `src/camply/cli/permits.py`: `list-permits` and `permits` commands.
   - `src/camply/cli/tours.py`: `list-tours` and `tours` commands.
   - `src/camply/cli/main.py`: lazy routing for `list-permits`, `permits`, `list-tours`, and `tours`.
   - `src/camply/cli/yaml_config.py`: `version: 2` discriminated union (`campsite` default, `permit`, `tour`), `OfferingDateWindow`, `party_size` default, type-scoped inheritance, and sanitized diagnostics.
   - `src/camply/cli/campsite_batch.py`: `OfferingSearchOutcome`, `BatchOutcome`, `_run_offering_cycle`, `_watch_offering`, shared client pool across mixed searches.
4. **Schema, Docs, and Tests**:
   - Regenerated `docs/cli-yaml-config.schema.json`.
   - Updated `docs/public/examples/camply.yaml`, `docs/cli.md`, `docs/cli-yaml.md`, `docs/specs/20261110-005958-cli-parity/tasks.md`, `docs/specs/index.md`, `docs/CHECKLIST.md`.
   - Unit, CLI, YAML, JSON Schema, and provider tests.

## Constitution Check

- **I. Reliability & Precision**: Fail-closed availability checks (`OfferingAvailabilityError` on `None`), local-timezone date/departure cutoffs, exact party-size enforcement, and unchanged campsite semantics.
- **II. Type Safety & Static Analysis**: Full annotations, NumPy docstrings, `ruff`, `ty`, and `lint-imports` clean.
- **III. Modern Workflow & Automation**: All verification via `task` commands.
- **IV. Monorepos & Separation of Concerns**: Strict `cli -> core -> providers -> db` layering, optional-free base CLI, lazy command imports.
- **V. Automated Verification**: Comprehensive mocked/fixture tests across provider, core, CLI, YAML, and Draft 2020-12 JSON Schema validation.

## Verification Gates

- `task fix`
- `task check`
- `task backend:test`
- `task backend:packaging:test`
