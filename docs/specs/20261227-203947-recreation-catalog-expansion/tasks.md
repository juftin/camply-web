# Implementation tasks

- [x] T001 Verify public catalog identities, parent links, and pagination with representative fixtures.
- [x] T002 Ingest the complete public catalog and persist offering-level monitoring eligibility while retaining existing watch IDs.
- [x] T003 Generalize scheduled tours and member-quota permits across facility IDs. Verify per-offering failures and keep Desolation's season and party limit scoped to Desolation.
- [x] T004 Expose browse-only and monitorable options in Explore and enforce eligibility at scan creation and polling.
- [x] T005 Run provider, API, worker, UI, migration, and contract verification.

## Phase 1: Convergence

- [x] T006 CRITICAL: Preserve permit watches when a facility refresh omits a division. In `src/camply/worker/engine/catalog.py` and the Recreation.gov permit adapter, distinguish explicitly withdrawn divisions and omissions from known-complete authoritative catalogs from omissions of unknown completeness. Test a partial division response that retains an existing watch and a separate confirmed withdrawal per Constitution I, acceptance criterion 5, plan step 1, and T002 (contradicts).
- [x] T007 Let a public permit division qualify for the supported member-quota model on the user's requested dates when the near-term catalog sample is inconclusive. Retain booking links for unknown and unsupported listings, and do not treat unavailable or ambiguous quota as a match. Cover seasonal and advance-release inventory outside the refresh probe per monitoring scope, plan steps 2 and 4, and T003–T004 (partial).
- [x] T008 Resolve the parent facility from validated direct tour metadata when search omits or misstates the parent. Use the confirmed parent for the booking URL and polling, and preserve existing watch identities across catalog refreshes. Test missing and stale search parents with a supported tour per acceptance criteria 1 and 5, monitoring scope, plan steps 1–3, and T001–T003 (partial).
- [x] T009 Validate permit and tour search entries independently of the page envelope so a malformed listing does not hide valid records on that page or later pages. Preserve strict pagination safeguards and existing watches during unreliable refreshes. Add a mixed-validity multi-page catalog fixture per acceptance criteria 1, 4, and 5, plan step 1, and T001–T002 (partial).
