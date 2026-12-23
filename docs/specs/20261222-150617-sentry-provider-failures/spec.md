# Booking provider failure reporting

## User Scenarios & Testing

- An operator investigating a failed availability scan or catalog sync can find an Issue grouped by provider, operation, and failure cause.
- An operator investigating a retry can see sampled outbound HTTP status and duration without exposing request details.
- A self-hoster can run the standalone or distributed app with reporting disabled.
- An administrator can identify the cause of a failed provider attempt in Operations and see a per-provider breakdown over the selected time window in Booking Providers.

## Requirements

- Report a terminal upstream HTTP error, connection failure, timeout, or recognized invalid response after the job's existing retry budget. Report one Issue event per failed job attempt that exhausts the budget.
- Recovered retries, rate limits, and open circuit breakers must produce no provider Issue events. Local application failures retain their existing error reporting.
- Retain safe provider identifiers, operation, failure classification, and HTTP status where known. Outbound spans may include HTTP method, destination hostname, and duration. Omit raw URLs, credentials, bodies, and task arguments from provider Issue events, and avoid propagating trace headers to third parties.
- Scope the initial coverage to booking-provider availability polls and catalog synchronization in both runtime modes.
- Admin failure details use Camply's own task history and metrics. Distinguish unavailable metrics from a measured window with no classified failures.

## Success Criteria

- Synthetic terminal server failures produce one sanitized event with error tracing sampling at zero. A recovered retry and expected throttling each produce zero events.
- A sampled outbound span retains destination and status with synthetic secret values absent from telemetry and trace headers absent from the outbound request.
- Both runtimes keep their existing job outcomes and retry schedules with or without reporting.
- Synthetic failed attempts appear in Operations in both runtimes, and distributed metrics show grouped counts at the selected range with Sentry disabled.
