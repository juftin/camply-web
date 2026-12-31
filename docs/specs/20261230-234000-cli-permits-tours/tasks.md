# Tasks: CLI Permits and Tours with YAML Support

- [x] T001 Create Spec-Kit artifacts (`spec.md`, `plan.md`, `tasks.md`) and update `docs/specs/index.md`.
- [x] T002 Add offering DTOs (`src/camply/providers/dto.py`), `ProviderOfferingCapabilities` and async hooks (`src/camply/providers/base.py`), and `RecreationGovProvider` implementations (`src/camply/providers/recreation_gov/provider.py`).
- [x] T003 Build `src/camply/core/offerings.py` with request normalization, target resolution, fail-closed availability checks, and polling loop.
- [x] T004 Extend `src/camply/cli/options.py`, `src/camply/cli/providers.py`, `src/camply/cli/output.py`, and `src/camply/cli/notifications.py`.
- [x] T005 Add `src/camply/cli/permits.py`, `src/camply/cli/tours.py`, and lazy routes in `src/camply/cli/main.py`.
- [x] T006 Extend `src/camply/cli/yaml_config.py` and `src/camply/cli/campsite_batch.py`, then regenerate `docs/cli-yaml-config.schema.json`.
- [x] T007 Update `docs/public/examples/camply.yaml`, `docs/cli.md`, `docs/cli-yaml.md`, `docs/specs/20261110-005958-cli-parity/tasks.md`, and `docs/CHECKLIST.md`.
- [x] T008 Add tests in `tests/providers/test_recreation_gov_cli_offerings.py`, `tests/core/test_offerings.py`, `tests/cli/test_permits_tours.py`, `tests/cli/test_yaml_config.py`, `tests/cli/test_offering_batch.py`, and `tests/cli/test_search.py`.
- [x] T009 Run `task fix`, `task check`, `task backend:test`, and `task backend:packaging:test`, and verify clean git status/diff.
