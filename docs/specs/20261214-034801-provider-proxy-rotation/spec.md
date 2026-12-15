# Opt-in provider proxy rotation

An operator can configure Camply to route provider traffic through their own proxy endpoints. Direct provider traffic is the default. A configured proxy pool must fail closed if no endpoint can be used.

- Validate comma-separated HTTP and HTTPS proxy URLs, and SOCKS URLs when `socksio` is installed. Accept authenticated URLs and deduplicate entries. Report invalid configuration at startup without exposing credentials.
- Choose healthy endpoints in round-robin order. Quarantine endpoints for the affected provider on HTTP 429 or 403, and for all providers on proxy transport errors. Preserve standard retries for upstream 5xx. Queued requests must observe quarantine before dispatch.
- When every endpoint is quarantined, wait within the configured cap or fail immediately according to the exhaustion policy. Local pool exhaustion must not count against the provider circuit breaker.
- Release proxy transports and discarded response streams. Use credential-free logs and metrics for routing, quarantine, and exhaustion. Keep the base wheel free of worker and monitoring dependencies.
