"""Verify booking-provider telemetry contains only bounded operational details."""

import os
import subprocess
import sys

import httpx2
import pytest

from camply.core.provider_reporting import (
    filter_outbound_breadcrumb,
    filter_outbound_span,
    filter_provider_error,
    mark_provider_failure,
)
from camply.providers.errors import CircuitBreakerOpenError, ProviderRateLimitedError


def _http_error(status: int) -> httpx2.HTTPStatusError:
    """Build a response with synthetic request details for error classification."""
    request = httpx2.Request("GET", "https://example.test/path-secret")
    return httpx2.HTTPStatusError(
        "synthetic-secret", request=request, response=httpx2.Response(status)
    )


@pytest.mark.parametrize(
    ("error", "reason", "status"),
    [
        (_http_error(503), "upstream_5xx", "503"),
        (_http_error(403), "unexpected_status", "403"),
        (_http_error(429), None, None),
        (httpx2.ConnectError("synthetic-secret"), "connection_error", None),
        (TimeoutError("synthetic-secret"), "timeout", None),
        (httpx2.DecodingError("synthetic-secret"), "invalid_response", None),
        (ProviderRateLimitedError("synthetic-secret"), None, None),
        (CircuitBreakerOpenError("synthetic-secret"), None, None),
    ],
)
def test_provider_event_payload(
    error: Exception, reason: str | None, status: str | None
) -> None:
    """Group provider failures and discard raw exception and request context."""
    assert mark_provider_failure(error, provider_id=1, operation="catalog_sync")
    raw = {
        "event_id": "synthetic-id",
        "message": "synthetic-secret",
        "extra": {"args": "synthetic-secret"},
    }
    result = filter_provider_error(raw, {"exc_info": (type(error), error, None)})
    if reason is None:
        assert result is None
        return
    assert result is not None
    assert result["fingerprint"] == ["booking_provider", "1", "catalog_sync", reason]
    assert result["tags"].get("http.status_code") == status
    assert "synthetic-secret" not in repr(result)


def test_http_telemetry_keeps_hostname_and_status() -> None:
    """Remove user info, raw paths, query strings and fragments from outbound data."""
    url = "https://user:secret@provider.example.test/path-secret?key=query-secret#fragment-secret"
    span = filter_outbound_span(
        {
            "name": f"GET {url}",
            "attributes": {
                "sentry.op": "http.client",
                "url.full": url,
                "http.request.method": "GET",
                "http.response.status_code": 503,
            },
        },
        {},
    )
    assert span["name"] == "GET provider.example.test"
    assert span["attributes"]["http.response.status_code"] == 503
    assert "secret" not in repr(span)
    breadcrumb = filter_outbound_breadcrumb(
        {"type": "http", "data": {"url": url, "http.status_code": 503}}, {}
    )
    assert breadcrumb["data"]["url"] == "https://provider.example.test"
    assert "secret" not in repr(breadcrumb)


@pytest.mark.parametrize("sample_rate", ["0.0", "1.0"])
def test_celery_reports_only_terminal_provider_failure(sample_rate: str) -> None:
    """Exercise the real SDK and retry hooks with an in-memory transport."""
    script = """
import json
import logging
from unittest.mock import patch

import httpx2
import sentry_sdk
from sentry_sdk.transport import Transport

captured = []

class MemoryTransport(Transport):
    def capture_envelope(self, envelope):
        captured.extend((item.type, json.loads(item.get_bytes())) for item in envelope.items)

initialize = sentry_sdk.init
with patch("sentry_sdk.init", side_effect=lambda **kwargs: initialize(transport=MemoryTransport, **kwargs)):
    from camply.worker.tasks import ingestion

from camply.providers.base import BaseProvider
logging.getLogger("httpx2").setLevel(logging.INFO)
logging.getLogger("celery.app.trace").setLevel(logging.INFO)
ingestion.celery_app.conf.update(
    broker_url="memory://", result_backend="cache+memory://", task_store_errors_even_if_ignored=False
)

def run(statuses):
    responses = iter(statuses)

    def handle(request):
        assert "sentry-trace" not in request.headers and "baggage" not in request.headers
        return httpx2.Response(next(responses), json={"response": "synthetic-secret"})

    class Provider:
        enrich_metadata = BaseProvider.enrich_metadata

        def __init__(self):
            self.async_client = httpx2.AsyncClient(transport=httpx2.MockTransport(handle))

        async def populate_database(self):
            response = await self.async_client.get("https://provider.example.test/synthetic-secret?q=synthetic-secret")
            response.raise_for_status()

    captured.clear()
    with (
        patch.dict(ingestion.PROVIDERS, {1: Provider}),
        patch("camply.worker.telemetry.record_task_execution") as history,
    ):
        result = ingestion.populate_provider_database.apply(args=(1,))
    expected = "rate_limited" if statuses[0] == 429 else "upstream_5xx"
    causes = [record.kwargs["failure"] for record in history.call_args_list]
    assert [cause.reason if cause else None for cause in causes] == [
        None if status == 200 else expected for status in statuses
    ]
    sentry_sdk.flush()
    assert "synthetic-secret" not in repr(captured)
    return result, [payload for kind, payload in captured if kind == "event"]

result, events = run([503, 200])
assert result.successful() and not events, (result.result, events)
result, events = run([503] * 4)
assert result.failed() and len(events) == 1, (result.result, events)
assert events[0]["tags"]["http.status_code"] == "503"
assert events[0]["fingerprint"] == ["booking_provider", "1", "catalog_sync", "upstream_5xx"]
if sentry_sdk.get_client().options["traces_sample_rate"]:
    assert any(
        span.get("attributes", {}).get("http.response.status_code", {}).get("value") == 503
        and span.get("attributes", {}).get("server.address", {}).get("value") == "provider.example.test"
        for kind, payload in captured
        if kind == "span"
        for span in payload["items"]
    )
result, events = run([429] * 4)
assert result.failed() and not events, (result.result, events)
"""
    env = {
        key: value for key, value in os.environ.items() if not key.startswith("CAMPLY_")
    }
    env.update(
        CAMPLY_SENTRY_DSN="https://synthetic@example.test/1",
        CAMPLY_SENTRY_TRACES_SAMPLE_RATE=sample_rate,
    )
    result = subprocess.run(
        [sys.executable, "-c", script],
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=20,
    )
    assert result.returncode == 0, result.stdout + result.stderr
