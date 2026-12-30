# Native push renewal plan

Use the subscription creation timestamp already returned by the account API to start renewal 30 days before the 180-day relay limit. The native shell verifies the owned endpoint and subscription ID before preparing a silent replacement. Native plugins check permission without a prompt. The hosted page reuses the existing staged replacement and confirmation endpoints to preserve account preferences and recover interrupted work.

Run reconciliation from the signed-in native app on launch and when the document becomes visible. Share concurrent reconciliation requests within the same page and refresh account queries after a replacement.

Expose staged replacement state on subscription responses so the shell can recover an interrupted replacement and renew a previously activated registration that later expired. Verify eligibility, removal races, permission handling, staged recovery, and foreground retry through regression tests and the project checks.
