# Permit and Tour Monitoring Contract

## Discovery

Add public `GET /api/offerings` with bounded `q`, inventory `kind`, and pagination. Search active verified offerings by name or facility. Return `offering_id`, `kind`, `name`, `facility_name`, `provider_id`, an IANA `timezone`, a verified `booking_url`, and `party_limit` when known. The discovery page offers separate Campgrounds, Wilderness Permits, and Tickets and Tours selections. Permit and tour queries use this catalog and search by offering or facility name. Campgrounds retains its existing search, map, filters, and response shape. Results identify their type, provider, and parent destination.

## Scan lifecycle

Use existing `/api/scans` list, create, detail, update, and delete routes. Add request and response variants with `destination_type=wilderness_permit|scheduled_tour`, `offering_id`, `party_size`, `start_date`, `end_date`, and the existing lifecycle fields. Start and end are inclusive ISO local dates, with a 1–7 day pilot window. Missing or malformed criteria and mixed campsite fields return existing validation errors. An unsupported or retired offering is rejected with an actionable message. Use existing owner, invitation, active-limit, and concurrency rules. An edit may change the offering within its kind, dates, or party size. A retired scan keeps its historical label and can be edited to an active offering or deleted.

Detail returns `check_status` (`pending`, `success`, `failed`, `paused`, or `retired`), the last successful check time in `last_checked_at`, and a list of `openings`. An empty success is distinct from pending or failed. Paused and retired status take precedence over check outcomes. When shown after failure, prior matches are marked stale and expired dates or departures are omitted. Each opening has its offering, provider-local date, stable identity, remaining count and unit, and booking URL. Tour departures also carry the aware start timestamp and provider time zone.

## UI and delivery

The scan form displays dates and party size for the selected offering; its limits and errors are visible at the field. One dashboard lists saved watches across all inventory types. Permit detail presents entry dates, and tour detail lists individual departures with local times. Both show status and link to the provider for booking. Preserve access prompts and the booking handoff after login. Summary notifications open scan detail, while direct notifications open the provider handoff and include the relevant date or departure. Both use the user's existing channels. A new or materially edited watch starts a new alert baseline. Resume preserves the previous baseline and does not restore work invalidated by pause. Authorized admin scan lists and details label permits and tours using their typed offering data.
