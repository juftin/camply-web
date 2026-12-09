# Expire saved scans

A campground or recreation-area scan is expired when its checkout date is
today or earlier in the campground's local IANA timezone (derived from
campground coordinates, using the westernmost timezone for multi-timezone
recreation areas, and falling back to Anywhere-on-Earth UTC-12 when
coordinates are unavailable). Checkout is exclusive, so no searchable nights
remain.

- Existing and new saved scans expose `active`, `paused` or `expired` in list
  and detail responses. Expiration takes precedence over the pause preference.
- Both worker modes skip expired targets during discovery and before contacting
  providers for queued checks. Windows with nights remaining are still eligible.
- The dashboard and scan detail show Expired. Users can still view, edit and
  delete the scan. Editing the dates restores the saved active or paused preference.
- Users can page through saved scans beyond the first 50. The dashboard labels
  its counts as page-specific when there are multiple pages.
- Expired recreation-area coverage reports that checking has ended, including
  when a round was still open at checkout.
