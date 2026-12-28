# Implementation plan

1. Page through public permit, tour, and ticket-facility records using the existing provider transport. Preserve public listings when optional metadata or availability checks fail. Validate each search entry independently and advance through pages using the raw record count. Treat missing permit divisions as unknown unless the response is known complete. Retire explicit withdrawals and retain existing watch IDs.
2. Read permit divisions and resolve tour parents from validated direct metadata. Enable scheduled tours with the standard public-capacity booking model and permits with finite public member quota. Keep Desolation's seasonal rules scoped to Desolation. Leave facility-level and unsupported items browsable through their provider links.
3. Group availability by facility and local date. Isolate invalid tour or permit data to the affected offering where the response identifies it. Exercise one representative facility outside the pilot for each supported payload shape.
4. Expose monitoring eligibility in Explore and at scan creation. If the catalog probe is inconclusive for a public permit division, verify the user’s requested dates before enrolling the watch. For standard tours, verify public departure capacity on requested dates before enabling monitoring. A verified sold-out departure qualifies with zero matches. Keep browse-only listings out of scan replacement choices. Verify paging, booking links, incomplete upstream responses, and unchanged existing watches.

## Verification

A read-only catalog pass paged through all 493 search records. Representative tests cover a second scheduled-tour facility, a non-Desolation member-quota permit, mixed outcomes in a shared facility response, browse-only results, and scan eligibility. The PostgreSQL upgrade passed against a disposable local database.
