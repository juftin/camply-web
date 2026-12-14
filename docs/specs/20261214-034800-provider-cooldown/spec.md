# Shared provider cooldown and pacing

Camply coordinates retries for concurrent requests to the same booking provider within one process. When the provider returns HTTP 429, queued and subsequent requests wait for the shared cooldown before dispatching. Requests already sent can finish. Other providers continue independently.

- Accept numeric and HTTP-date `Retry-After`. Use exponential backoff when the header is missing or unusable, cap the delay at 60 seconds by default, and keep the latest active deadline.
- Limit concurrent requests per provider to four by default. Support an optional minimum interval between request starts. Release capacity during retry and cooldown sleeps.
- Share cooldown across provider instances and sequential event loops. Record at most one circuit breaker outcome per logical request and release transport resources when the client closes.
- Use the same defaults in the CLI, standalone server, and distributed workers. Workers can export cooldown wait metrics through the provider transport observer.
