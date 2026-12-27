# Validation Quickstart

Run these scenarios after implementing the plan. Use synthetic or sanitized provider fixtures and a test notification destination. No live purchase or reservation is needed.

## Setup and checks

1. Run `task install`. Use the repository's [developer guide](../../development/DEVELOPER_GUIDE.md) to start the standalone and distributed environments. Use a fresh database and a previous schema database containing campsite scans in migration tests for each dialect.
2. Run `task backend:test`, `task frontend:test`, `task check`, and `task lint`. Run `task backend:migration:test` with Docker available for the PostgreSQL migration smoke.
3. Repeat the following end-to-end scenarios with standalone SQLite and distributed PostgreSQL plus a test notification destination.

## Scenarios

| Action                                                                                                                                        | Expected result                                                                                                                                                                                           |
| --------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Search Desolation Wilderness and save a one-day overnight zone scan for three people. Replay a finite public member quota of two, then three. | The initial check has zero matches. The second matches the same zone and date and alerts with a provider booking handoff.                                                                                 |
| Search Broadway Tour and save a watch covering the fixture date. Replay two future departures with zero and five seats.                       | Only the five-seat departure matches a party of three. Two positive departures, when replayed, appear separately in Central Time.                                                                         |
| Replay an unchanged response, a failed attempt, a complete sold-out response, then a reopened response.                                       | The failure retains visibly stale results. Sold out clears them. There are two sends per configured channel across the initial detection and reopen. Verify the 60-second delivery goal in a healthy run. |
| Queue an alert, then pause or delete the scan or edit it to exclude the opening before delivery.                                              | Old work is skipped. A second user's eligible scan remains independent.                                                                                                                                   |
| Save scans for two offerings at one facility with overlapping dates.                                                                          | Each shared date is fetched once per pass. Both windows publish their own complete snapshots and match separately. A failed non-overlapping day affects only the watch that needs it.                     |
| Remove Broadway from a search result, then return direct metadata explicitly marking it inactive.                                             | The search omission preserves the offering. The verified inactive detail retires it. A complete Desolation catalog can retire an omitted zone.                                                            |
| Join an already populated target with a new scan, then pause and resume an unchanged watch.                                                   | The new watch alerts on its first successful eligible check. Resume does not duplicate the prior match or restore cancelled work.                                                                         |
| Interrupt processing after the snapshot and outbox commit but before dispatch.                                                                | Both runtimes recover and send the still-eligible delivery once.                                                                                                                                          |
| Open the admin list and detail with both campsite and non-camping scans present.                                                              | Authorized admins see the correct offering kind and label, and campground records still load.                                                                                                             |
| Upgrade an existing database and test reused native IDs across camping, permit, and tour inventory.                                           | Campsite and area scans still load and use checkout-exclusive dates. New inventory remains distinct.                                                                                                      |

See the [HTTP and UI contract](contracts/permit-monitoring.md) for fields and the [provider research](research.md) for anonymous read-only spot checks. Live spot checks supplement deterministic tests and depend on season and provider availability.

## Local verification

- A populated PostgreSQL 17 upgrade preserved an existing campground target with the same native identifier as Desolation Wilderness. The SQLite migration regression checked the same collision and foreign-key integrity.
- With synthetic provider responses and a test notification sender, both offerings passed API discovery, saved-scan creation, matching, and booking handoff. The SQLite standalone runner delivered both alerts in under one second. The distributed polling and recovery tasks, invoked directly with PostgreSQL and a Valkey lock, delivered both persisted alerts in under one second.
- Automated regression cases cover overlapping windows, incomplete provider responses, failed checks, reopened inventory, a new subscriber joining an already populated target, and mixed-inventory admin views.
- The Docker-based PostgreSQL smoke command could not start a container in this workspace because no Docker daemon was available. The PostgreSQL upgrade and distributed task checks above used disposable local services.
- Scheduled delivery regression tests confirm that a failed provider check preserves the same queued alert and its retry budget. Delivery occurs once if the next successful check still matches, and is suppressed if the opening is sold out or the scan is paused. The [Docker-backed migration smoke](https://github.com/juftin/camply-web/actions/runs/52119818646/job/161161834042) passed in PR CI on commit `948b59f`.

- Phase 8 regression tests verified permit subscriptions added during a shared request, isolated failure across overlapping windows, and recovery through both runtime entry points. Populated SQLite and local PostgreSQL 17 upgrades preserved campsite and area watches, existing queued alerts, and overlapping native IDs. The PostgreSQL run exercised the same assertions as the Docker smoke against a disposable local database.

- Phase 9 regression tests verify independent outcomes for permit zones sharing an exact date window, consistent opening reads in PostgreSQL across a concurrent publish, and invalidation of lost openings in queued direct and summary alerts. The migration preserves known permit coverage from the preceding revision.

- The PostgreSQL claim regression commits a failed provider check after the worker reads the snapshot. The affected alert stays queued with zero send attempts, and the healthy offering sharing its target is delivered.

- Release closeout on `2a44c559` verified the full local suite, lint, type checks, API contract, and the [required CI verification](https://github.com/juftin/camply-web/actions/runs/52163275624/job/161315956625), including the [Docker-backed PostgreSQL migration smoke](https://github.com/juftin/camply-web/actions/runs/52163275624/job/161307671969).
