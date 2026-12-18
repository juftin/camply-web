# Tasks

- [x] Audit and check off completed roadmap items in `docs/PLAN.md` and `docs/CHECKLIST.md`.
- [x] Add strict scan request schema validation with bounded filter lists and API tests.
- [x] Add direct Recreation.gov campsite URLs with clearing dates in provider, CLI, frontend, and scan API paths.
- [x] Attach `campsite_id`/`campground_id` to single-opening summary alerts and percent-encoded web push routes.
- [x] Validate encoded notification routes in the native push allowlist.
- [x] Gate the stale-availability notice on active, complete scans and match campsite by campground.
- [x] Raise the stale-notice dismiss button to a 44px touch target.
- [x] Move the Capacitor badge and replace the container version badge with `ghcr`.
- [x] Add backend and frontend regression tests; run `task fix`, `task lint`, `task check`, and `task test`.
- [x] Cover native notification route allowlists and single-site recreation-area summary links.
- [x] Refresh notification-linked scan results before evaluating the stale notice and use the selected calendar dates in card links.
- [x] Preserve oversized saved scan filters on unrelated edits and cap new selections in the campground picker.
