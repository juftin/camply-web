# Native push expiry reminder

Camply sends a warning to a registered Android or iOS app during the seven days before its relay registration expires. The warning routes to Notification settings and asks the user to open Camply on that phone to keep receiving campsite alerts.

- Require at least one active, unexpired scan and an account eligible to run scans.
- Send only if phone alerts are enabled and the expiring registration is the last configured, apparently deliverable destination. Check other enabled phones, browser/PWA destinations, ntfy and Pushover.
- Skip expired, renewed, removed, and staged registrations. Check preferences and scan eligibility before claiming the send.
- Attempt delivery at most once per registration, even across concurrent checks and restarts. Both standalone and distributed runtimes check daily.
