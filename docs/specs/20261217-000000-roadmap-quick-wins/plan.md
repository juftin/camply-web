# Implementation plan

1. Audit unchecked roadmap items in `docs/PLAN.md` against the code and check off items already implemented. Tighten scan request schemas with `extra="forbid"` and bounded filter lists. Verify API and scan tests.
2. Add a provider campsite URL helper with a Recreation.gov override and keep the CLI stay link rewrite. Extend the frontend URL builder to upgrade Recreation.gov campground links and append selected stay dates. Verify CLI, provider, and availability tests.
3. Carry `campsite_id` and `campground_id` through scanner opening metadata, single-opening summaries, and web push routes (percent-encoded). Accept the encoded route in the native push allowlist. Verify notification and web push tests.
4. Show the stale-availability notice only for active scans with complete coverage, matching campsite and campground. Use a 44px dismiss target. Verify found-campsite and scan-detail tests.
5. Update README badges and roadmap checklists.

Provider URLs stay typed and provider-specific. Notification route construction belongs to the web push module, with the frontend parsing query parameters. Stale-notice state stays local to the found-campsites view.
