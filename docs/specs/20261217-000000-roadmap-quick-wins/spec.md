# Roadmap Quick Wins

Complete the low-effort unchecked items in [docs/PLAN.md](../../PLAN.md) while keeping the existing v2 design.

Roadmap items that were already built (scan management, Dockerization, per-user notification settings, and scan filter validation) are checked off. Scan creation and updates reject unknown fields and bound filter list sizes, and per-user notification settings remain access-controlled.

Recreation.gov campsites link directly to their campsite pages with the selected start and end dates across found-campsite cards, the grid inspector, CLI stay links, and scan API results. The CLI rewrites legacy campground URLs to campsite pages, matching the frontend.

Web push notifications link to the scan page with the notified campsite (and its campground when known) once a single opening is notified in either summary or direct notification mode. The scan page shows a dismissible "Dang, that site isn’t available anymore." notice only after the scan is active with complete coverage and the notified campsite is absent from current results. The notice can be dismissed for that campsite and campground.

The README Capacitor badge points at Capacitor’s upstream GitHub repository and sits after the backend and frontend badges. The container badge reads `ghcr` instead of the release version.

Acceptance requires backend and frontend regression tests for URL building, notification routing, and the stale-availability notice.

Notification taps preserve encoded campground and campsite IDs in the browser and both native shells. A single-site area summary targets that site; a multi-site summary opens general results. The notice waits for a successful refresh when opening a notification. Selecting check-in and check-out in the calendar sets the card’s booking dates. New campground selections are limited to 500, and date edits preserve existing selections.
