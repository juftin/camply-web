# Feature Specification: Wilderness Permit and Tour Monitoring

**Feature Branch**: `permits-feature-spec`

**Created**: 2026-12-27

**Status**: Draft

**Input**: The Phase 3 permits milestone in the [roadmap](../../PLAN.md#phase-3-provider-coverage-advanced-filtering) and the [GoingToCamp backcountry follow-up](../20261106-035753-going-to-camp/TODO.md#platform-follow-ups-converged-into-docs-plan-md).

## User Scenarios & Testing

### User Story 1 - Watch a backcountry permit (Priority: P1)

As a backcountry traveler, I want to watch a named overnight zone for my trip dates and party size so I can act when an entry permit opens.

**Why this priority**: Seasonal zone quotas are the first verified path for the backcountry gap in the roadmap.

**Independent test**: Find a supported permit, save a scan, and replay sold-out, insufficient-quota, and matching provider responses.

**Acceptance scenarios**

1. **Given** a destination offers both campsites and a zone permit, **when** a visitor searches by destination or permit name, **then** the visitor can identify and select the permit as a distinct offering with its provider and parent destination.
2. **Given** an eligible signed-in user selects an overnight zone and a date range, **when** the user saves a valid party size, **then** the dashboard shows the selected offering, dates, party size, and monitoring status.
3. **Given** a scan for three people and a provider that measures quota per person, **when** only two places are left on one entry date and three on another, **then** only the latter is a match. Open quota at a different zone does not count toward the request.
4. **Given** the provider has a published maximum party size, **when** a user submits a larger party, **then** Camply explains the limit before saving the scan.

### User Story 2 - Watch a scheduled tour (Priority: P2)

As a visitor, I want to watch a named tour across several possible dates so I can find a departure with tickets for my party.

**Why this priority**: Tour openings are part of the roadmap and can differ by departure time on the same day.

**Independent test**: Save a tour scan and replay two departures on the same date with different seat counts.

**Acceptance scenarios**

1. **Given** a supported tour has two departures on the last day of the scan window, **when** both fit the requested party size, **then** the scan detail shows two separately identifiable departures with their provider-local times and booking links.
2. **Given** that one departure has insufficient seats and the other has already started in the provider's time zone, **when** the user views results, **then** neither departure is shown as an actionable match.

### User Story 3 - Act on changes and manage a watch (Priority: P2)

As a user with a saved permit or tour scan, I want timely alerts and clear scan status so I can act on openings and stop monitoring when my plans change.

**Why this priority**: Users depend on alerts during short booking windows and need to know when a check failed.

**Independent test**: Replay matching, unchanged, failed, sold-out, and reopened responses, then exercise scan edits and pause, resume, and deletion.

**Acceptance scenarios**

1. **Given** an active scan and configured notifications, **when** the first check finds a match or a previously lost match reopens, **then** the configured channels report the offering and matching date or departure and provide a path to book with the provider. Repeated checks of the same match do not create repeated alerts.
2. **Given** a prior match, **when** the next check fails, **then** the scan shows that its last known results may be stale and sends no new availability alert. A successful check that confirms no matches clears the corresponding results.
3. **Given** an alert is pending, **when** the scan is paused, deleted, or edited so the opening no longer matches, **then** the pending alert is skipped. The owner can resume monitoring a paused scan.
4. **Given** the provider confirms a saved offering has been withdrawn, **when** the owner opens the scan, **then** the dashboard explains that the offering is unavailable for monitoring and offers edit or delete. A failed or partial refresh or an omission from search does not retire the offering.
5. **Given** another user already watches the same dates and offering, **when** a second user creates a scan and its first eligible check confirms a match, **then** the second user receives an alert and the first user receives no duplicate.
6. **Given** Camply records an opening and restarts before dispatching it, **when** delivery resumes, **then** the recorded alert is recovered if the scan and opening are still eligible.

### Edge Cases

- The start and end dates are inclusive provider-local calendar dates. A single-day window is valid. Past entry dates and departures that have already started age out of matching results and pending alerts.
- A closed, unreleased, sold-out, or unknown slot does not produce an alert. Explicitly unavailable or unsupported inventory counts as empty for the affected date or departure. A response that cannot establish availability for a required date or offering fails the check and preserves the last successful results as stale.
- Identical provider IDs across offerings or providers must resolve to the intended inventory. Quota from different zones, dates, or departures cannot be pooled.
- If the provider no longer shows a previously reported opening, the next successful check removes it. The booking provider displays current availability when users follow the handoff.

## Requirements

### Functional Requirements

- **FR-001**: Camply MUST let visitors discover supported offerings by name or destination and identify the offering type, provider, and parent destination when known. Permit and tour offerings MUST be distinct from campground listings and campground-only filters.
- **FR-002**: Eligible signed-in users MUST be able to create, view, edit, pause, resume, and delete their own scans using the existing dashboard and account eligibility rules. A scan MUST watch one specific offering, one inclusive date window of one to seven days, and one positive whole-number party size. Invalid windows, unsupported targets, and party sizes outside known provider limits MUST be rejected with actionable feedback.
- **FR-003**: Supported backcountry permits MUST match confirmed entry-date availability for the selected zone and requested party size. Matching MUST respect the provider's quota unit and verified party restrictions. Campground stay, equipment, and site filters MUST be unavailable for these scans.
- **FR-004**: Supported tours MUST match confirmed capacity for the requested party at an individual departure. Scan results MUST distinguish multiple departures on a date and show the advertised start time and time zone when a time is supplied. Tour scans MUST exclude campground filters.
- **FR-005**: Monitor offerings in both standalone and distributed deployments, following existing provider request limits. Within a polling pass, scans for the same provider and facility MUST share checks for overlapping dates when the provider response covers both scans. Each user’s matching, results, and notifications MUST be evaluated independently. Private scan details MUST be accessible only to the owner through the user-facing flow.
- **FR-006**: Scan details MUST distinguish first check pending, successful check with matches, successful check with zero matches, failed check, paused scan, and retired offering. The last successful result MAY be retained after a failure but MUST be labeled stale, with its last successful check time. A complete successful refresh MUST clear results it confirms are no longer available.
- **FR-007**: Only matches confirmed for a currently active and eligible scan MAY generate an alert. Configured channels MUST receive alerts for new or reopened matches, without duplicate alerts for unchanged matches or retries. Before delivery, Camply MUST recheck scan eligibility, current preferences, and whether the latest known result still supports the match. A new scan or a changed offering, date window, or party size MUST evaluate its first successful eligible check as a new watch. A paused scan retains its last successful match baseline. On resume, unchanged matches produce no duplicate alerts, and a check can alert for an opening newly matching since that baseline. Pausing invalidates pending alerts, including after resume. A committed detection MUST remain recoverable if dispatch is interrupted.
- **FR-008**: Results and alerts MUST label inventory as a permit or tour and identify the offering and relevant dates or times. The booking handoff MUST lead to the provider's verified offering page or, if unavailable, its verified booking page with enough context for the user to locate the offering. The provider confirms availability, final eligibility, and booking.
- **FR-009**: Existing campsite discovery, scans, matching, and alerts MUST continue to work when permit and tour inventory is introduced. Camping and non-camping records with overlapping provider identifiers MUST remain distinct through discovery, scanning, results, and alerts. Existing authorized admin scan lists and details MUST display mixed inventory with the correct type and label.

### Key Entities

- **Offering** — A provider-owned, discoverable permit zone, access point, or scheduled tour. It has a stable identity, type, display name, booking destination, and parent destination when known.
- **Opening** — Confirmed availability for a single offering on an entry date or at a specific departure, with the relevant local time and usable quota or capacity information.
- **Saved scan** — A user's watch for one offering with date and party preferences, lifecycle state, and the latest check status.
- **Alert** — A notification about a newly matching or reopened opening, delivered through an existing configured channel.

## Success Criteria

### Measurable Outcomes

- **SC-001**: A release acceptance run demonstrates discovery, a saved scan, a confirmed match, and verified booking handoff for at least one Desolation Wilderness overnight zone and one Mammoth Cave scheduled tour. Verify the result and alert flow in both deployment modes.
- **SC-002**: In the acceptance cases, 100% of sufficient-quota entry dates and departures match, with zero matches for out-of-window dates, expired departures, insufficient or unknown capacity, and other offerings' quota.
- **SC-003**: Under normal operation with a reachable notification destination, deliver test alerts within 60 seconds of detection. A match → unchanged → failed → sold out → reopened sequence produces exactly two availability alerts per configured channel.
- **SC-004**: Existing campsite discovery, saved-scan, and alert regression scenarios pass, including a test where different inventory types use the same provider identifier.

## Assumptions

- **Initial permit coverage** — Recreation.gov Desolation Wilderness seasonal overnight zones with verified public member quota. GoingToCamp zones and access points remain a roadmap follow-up pending verification of availability and booking semantics. [Provider research](research.md)
- **Initial tour coverage** — Recreation.gov Mammoth Cave scheduled tours with verified public ticket availability. Additional facilities and inventory modes require their own coverage verification. [Provider research](research.md)
- **First release surface** — Discover and manage scans in the web experience, including the hosted experience on mobile. Foreground CLI commands and YAML support remain deferred under [D06](../20261110-005958-cli-parity/tasks.md#deferred-todo-registry). The first release covers one named offering per scan.
- **Inventory boundaries** — Lottery applications, unscheduled admission and standalone timed-entry passes, multi-zone itineraries, overnight permit routing, and automated purchasing are out of scope. A permit entry-date match is not confirmation of an entire itinerary.
