# Implementation Plan: Wilderness Permit and Tour Monitoring

**Branch** `permits-feature-spec` · **Date** 2026-12-27 · [Feature specification](spec.md)

## Summary

Add web discovery, saved monitoring, results, and existing-channel alerts for verified Recreation.gov wilderness permits and scheduled tours. Start with Desolation Wilderness seasonal overnight zones and Mammoth Cave scheduled tours. GoingToCamp remains a coverage follow-up. [Provider research](research.md)

## Technical Context

- **Languages and dependencies** — Python 3.11+ with the repo's 3.15 default, FastAPI, SQLAlchemy/Alembic, existing async provider transport, React and TypeScript, and generated OpenAPI client types.
- **Storage and runtimes** — SQLite standalone and PostgreSQL distributed, with shared poller, catalog, and match logic. Reuse standalone outbox and distributed delivery.
- **Testing** — Sanitized provider fixtures, pytest domain/API/migration and runtime tests, and Vitest UI tests. Run the same user-visible scenarios in both deployment modes.
- **Constraints** — Respect existing provider cooldowns and active-scan limits. Bound date ranges and fan-out. Capture the amount of provider work per facility check and verify alerts within 60 seconds of detection under normal delivery conditions.
- **Scope** — Verified public inventory only. One named offering per saved scan. Existing web and hosted mobile experience. See the spec for additional boundaries.

## Constitution Check

| Principle                 | Before research                                                    | After design                                                                                                                      |
| ------------------------- | ------------------------------------------------------------------ | --------------------------------------------------------------------------------------------------------------------------------- |
| Reliability and precision | Verify read-only upstream inventory before committing to coverage. | Verified pilot sources, explicit quota units and booking windows, timestamps, fail-closed parsing, and shared alert revalidation. |
| Type safety               | Use typed provider, API and UI models.                             | Discriminated scan/result contracts and regenerated clients. Check both storage dialects.                                         |
| Workflow                  | Use existing task workflows.                                       | Validation commands and runtime scenarios documented in the quickstart.                                                           |
| Boundaries                | Preserve the base package and optional runtime dependencies.       | Provider code owns wire parsing, database code owns state, and runtime adapters call the shared engine.                           |
| Automated verification    | Use test-first coverage for integration and critical transitions.  | Start with sanitized positive and negative fixtures, exercise the migration from campsite data, and verify both deployment paths. |

## Project Structure

- `src/camply/providers/recreation_gov/` — Supported-facility inventory profiles, metadata lookup, and read-only availability parsing. Keep the campground adapter's public contract.
- `src/camply/db/models/`, `src/camply/db/migrations/` — Typed offering catalog, shared targets, and opening snapshots. Keep matching rules accessible to worker, API, and delivery.
- `src/camply/worker/engine/` — Catalog and scanner dispatch by target kind, freshness, matching transitions, and notification candidates. Integrate through `worker/runtime.py` and the existing distributed scanner tasks.
- `src/camply/server/routers/` and `src/camply/server/schemas.py` — Offering discovery, typed scan variants, and existing scan lifecycle and authorization.
- `src/frontend/` — Discovery inventory selector, offer-specific scan fields, dashboard and scan detail. Keep campsite-only result components on campsite routes.
- `tests/` and colocated frontend tests — Fixtures, parity and failure scenarios, including existing campsite flows.

## Implementation Sequence

1. Record sanitized pilot fixtures and implement typed metadata and availability parsing. Verify finite online permit quota, zero and positive seat counts, booking windows, stable identities, local dates, and rejected unknown or reserved inventory. Capture metadata and availability separately.
2. Migrate the offering catalog, target discrimination, opening snapshots, and per-scan match baselines. Use a complete Desolation division catalog for retirement and direct detail for individually verified Mammoth Cave tour IDs. Preserve historical campsite target hashes and response fields.
3. Group due watches by provider, inventory kind, and facility in each polling pass. Fetch the union of requested dates with permit chunks of up to three contiguous days and one tour request per facility date. Fan out to the existing 1–7 day target windows and publish only complete current attempts. A failed request affects only targets that require it.
4. Commit typed outbox rows in the same database transaction as each successful snapshot and match-baseline update. Use the existing standalone outbox consumer and a recoverable distributed drain for pilot rows. A dispatch wakeup can speed up delivery, and periodic recovery must find committed rows after a missed wakeup. Bind rows to the scan definition revision and opening and revalidate current state before delivery.
5. Expose typed discovery and scan lifecycle contracts, regenerate the frontend client, and connect the discovery and dashboard flows. Verify account rules, shared scan limits, edit and pause behavior, empty and stale states, mobile layout, and provider handoff. Preserve authorized admin scan list and detail behavior for mixed inventory with typed serialization. Publish user coverage and operational caveats alongside the release.

## Design Artifacts

- [Provider research](research.md)
- [Data model and state transitions](data-model.md)
- [HTTP and UI contract](contracts/permit-monitoring.md)
- [Validation quickstart](quickstart.md)
