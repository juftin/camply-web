# Roadmap Quick Wins

Complete the low-effort unchecked items in [docs/PLAN.md](../../PLAN.md) while keeping the existing v2 design.

Roadmap items that were already built (scan management, Dockerization, per-user notification settings, and scan filter validation) are checked off. Scan creation and updates reject unknown fields and limit submitted filter lists. The area picker caps new selections at 500 campgrounds. Date edits preserve existing selections. Per-user notification settings remain access-controlled.

Recreation.gov scan results supply a direct campsite URL. Found-campsite cards, the grid inspector, and CLI stay links include check-in and check-out dates. A complete calendar selection sets the card’s booking dates. The CLI and frontend upgrade legacy campground URLs to campsite pages.

Single-site Web Push alerts carry the encoded campsite ID and campground ID when known. Browser, Android, and iOS taps preserve these IDs. Multi-site summaries open the general results. The scan page refreshes availability when a campsite notification opens and shows the dismissible notice if that refresh succeeds, the scan is active with complete coverage, and the site is absent. Dismissal is scoped to the campsite and campground.

The README Capacitor badge points at Capacitor’s upstream GitHub repository and sits after the backend and frontend badges. The container badge reads `ghcr` instead of the release version.

Acceptance requires backend and frontend regression tests for URL building, notification routing, and the stale-availability notice.
