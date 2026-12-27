# Implementation plan

1. Audit unchecked roadmap items in `docs/PLAN.md` against the code and check off items already implemented. Tighten scan request schemas with `extra="forbid"` and bounded filter lists. Verify API and scan tests.
2. Add a provider campsite URL helper with a Recreation.gov override and keep the CLI stay link rewrite. Extend the frontend URL builder to upgrade Recreation.gov campground links and append selected stay dates. Verify CLI, provider, and availability tests.
3. Carry `campsite_id` and `campground_id` through scanner opening metadata, single-opening summaries, and web push routes (percent-encoded). Accept the encoded route in the native push allowlist. Verify notification and web push tests.
4. Show the stale-availability notice only for active scans with complete coverage, matching campsite and campground. Use a 44px dismiss target. Verify found-campsite and scan-detail tests.
5. Update README badges and roadmap checklists.

Provider URLs stay typed and provider-specific. Notification route construction belongs to the web push module, with the frontend parsing query parameters. Stale-notice state stays local to the found-campsites view.

## Review follow-up

1. Preserve encoded site identifiers through both native notification handlers and area summaries. Verify that multi-site summaries retain their general results link.
2. Refresh availability when opening a campsite notification and defer the stale notice until the refresh succeeds. Verify with fresh cached data and a failed refresh.
3. Pass the selected stay to the card booking action. Keep request bounds on submitted selections, validate merged scan definitions independently, and preserve unchanged saved selections in the editor. Verify the booking URL and PATCH compatibility.
