"""
Unit tests for the Admin Trends & Prometheus Proxy API.
"""

from __future__ import annotations

import uuid
from typing import Any, Generator
from unittest.mock import AsyncMock, patch

import httpx2
import pytest
from fastapi.testclient import TestClient

from camply.server.app import app
from camply.server.auth import CurrentUser, resolve_current_user
from camply.server.services.trends import _TRENDS_CACHE, get_admin_trends


@pytest.fixture(autouse=True)
def clear_trends_cache() -> None:
    """Ensure in-memory trends cache is cleared between tests."""
    _TRENDS_CACHE.clear()


@pytest.fixture
def admin_user() -> Generator[CurrentUser, None, None]:
    """Provide an authenticated admin user dependency override."""
    curr = CurrentUser(
        id=uuid.uuid4(),
        email="trends_admin@camply.local",
        is_invited=True,
        is_admin=True,
        scanning_enabled=True,
    )
    app.dependency_overrides[resolve_current_user] = lambda: curr
    yield curr
    app.dependency_overrides.pop(resolve_current_user, None)


@pytest.fixture
def non_admin_user() -> Generator[CurrentUser, None, None]:
    """Provide an authenticated non-admin user dependency override."""
    curr = CurrentUser(
        id=uuid.uuid4(),
        email="trends_user@camply.local",
        is_invited=True,
        is_admin=False,
        scanning_enabled=True,
    )
    app.dependency_overrides[resolve_current_user] = lambda: curr
    yield curr
    app.dependency_overrides.pop(resolve_current_user, None)


def test_trends_authorization_required(
    test_client: TestClient, non_admin_user: CurrentUser
) -> None:
    """Non-admin user cannot access trends endpoint."""
    resp = test_client.get("/api/admin/trends")
    assert resp.status_code == 403


def test_trends_usage_group_success(
    test_client: TestClient, admin_user: CurrentUser
) -> None:
    """Admin user can query usage trends with mocked Prometheus."""
    fake_prometheus_data = {
        "status": "success",
        "data": {
            "resultType": "matrix",
            "result": [
                {
                    "metric": {},
                    "values": [
                        [1760000000.0, "10"],
                        [1760000900.0, "15"],
                    ],
                }
            ],
        },
    }

    mock_resp = httpx2.Response(
        status_code=200,
        json=fake_prometheus_data,
        request=httpx2.Request("GET", "http://localhost:9090"),
    )

    with patch("httpx2.AsyncClient.get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = mock_resp
        resp = test_client.get("/api/admin/trends?group=usage&range=24h")

    assert resp.status_code == 200
    data = resp.json()
    assert data["group"] == "usage"
    assert data["range"] == "24h"
    assert data["step_seconds"] == 900
    assert data["available"] is True
    assert data["error_message"] is None
    assert len(data["metrics"]) > 0

    # Check registered_users metric
    reg_users_m = next(
        (m for m in data["metrics"] if m["metric_id"] == "registered_users"),
        None,
    )
    assert reg_users_m is not None
    assert reg_users_m["unit"] == "users"
    assert len(reg_users_m["series"]) == 1
    assert reg_users_m["series"][0]["points"][0]["value"] == 10.0
    assert reg_users_m["series"][0]["points"][1]["value"] == 15.0


def test_trends_api_group_and_range_params(
    test_client: TestClient, admin_user: CurrentUser
) -> None:
    """Admin user can query api group trends over 7d."""
    fake_prometheus_data = {
        "status": "success",
        "data": {
            "resultType": "matrix",
            "result": [
                {
                    "metric": {"endpoint": "/api/scans"},
                    "values": [[1760000000.0, "2.5"]],
                }
            ],
        },
    }

    mock_resp = httpx2.Response(
        status_code=200,
        json=fake_prometheus_data,
        request=httpx2.Request("GET", "http://localhost:9090"),
    )

    with patch("httpx2.AsyncClient.get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = mock_resp
        resp = test_client.get("/api/admin/trends?group=api&range=7d")

    assert resp.status_code == 200
    data = resp.json()
    assert data["group"] == "api"
    assert data["range"] == "7d"
    assert data["step_seconds"] == 3600
    assert data["available"] is True


def test_trends_worker_and_provider_groups(
    test_client: TestClient, admin_user: CurrentUser
) -> None:
    """Worker and provider groups execute their allowlisted queries."""
    fake_prometheus_data = {
        "status": "success",
        "data": {"resultType": "matrix", "result": []},
    }

    mock_resp = httpx2.Response(
        status_code=200,
        json=fake_prometheus_data,
        request=httpx2.Request("GET", "http://localhost:9090"),
    )

    with patch("httpx2.AsyncClient.get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = mock_resp
        resp_worker = test_client.get("/api/admin/trends?group=worker&range=24h")
        assert resp_worker.status_code == 200
        assert resp_worker.json()["group"] == "worker"

        resp_provider = test_client.get("/api/admin/trends?group=provider&range=24h")
        assert resp_provider.status_code == 200
        assert resp_provider.json()["group"] == "provider"


def test_trends_prometheus_outage_handling(
    test_client: TestClient, admin_user: CurrentUser
) -> None:
    """When Prometheus is unreachable, returns 200 with available=False."""
    with patch(
        "httpx2.AsyncClient.get",
        side_effect=httpx2.ConnectError("Connection refused to Prometheus"),
    ):
        resp = test_client.get("/api/admin/trends?group=usage&range=24h")

    assert resp.status_code == 200
    data = resp.json()
    assert data["available"] is False
    assert data["metrics"] == []
    assert "Prometheus service unreachable" in data["error_message"]


@pytest.mark.asyncio
async def test_trends_caching() -> None:
    """Repeated calls within TTL use cached response."""
    with patch(
        "camply.server.services.trends._query_prometheus_range",
        new_callable=AsyncMock,
    ) as mock_query:
        mock_query.return_value = [{"metric": {}, "values": [[1760000000.0, "5.0"]]}]

        resp1 = await get_admin_trends(group="usage", range_param="24h")
        assert resp1.available is True

        # Second call should not invoke query again
        resp2 = await get_admin_trends(group="usage", range_param="24h")
        assert resp2.available is True
        assert resp1.metrics[0].title == resp2.metrics[0].title

        # Query should have been called only during the first pass
        call_count_1 = mock_query.call_count
        await get_admin_trends(group="usage", range_param="24h")
        assert mock_query.call_count == call_count_1


def test_trends_invalid_parameters(
    test_client: TestClient, admin_user: CurrentUser
) -> None:
    """Invalid group or range parameters are rejected with 422."""
    resp_bad_group = test_client.get("/api/admin/trends?group=arbitrary_promql")
    assert resp_bad_group.status_code == 422

    resp_bad_range = test_client.get("/api/admin/trends?range=100y")
    assert resp_bad_range.status_code == 422


def test_chart_series_preserve_metric_identity() -> None:
    """Scrape labels must not merge active and eligible chart series."""
    from camply.server.services.trends import _matrix_to_series

    result = [
        {
            "metric": {"job": "backend", "instance": "backend:8000"},
            "values": [[1760000000, "2"]],
        }
    ]
    active = _matrix_to_series(result, "Scans Set to Active")
    eligible = _matrix_to_series(result, "Scans Eligible for Checks")
    assert active[0].name != eligible[0].name


def test_undefined_measurements_preserve_gaps_and_real_zero() -> None:
    """Undefined ratios retain timestamps without inventing zero measurements."""
    from camply.server.services.trends import _matrix_to_series

    series = _matrix_to_series(
        [
            {
                "metric": {},
                "values": [
                    [1760000000 + i, value]
                    for i, value in enumerate(["0", "NaN", "+Inf", "-Inf", "invalid"])
                ],
            }
        ],
        default_name="Error percentage",
    )
    assert [point.value for point in series[0].points] == [0.0, None, None, None, None]
    assert len(series[0].points) == 5


@pytest.mark.asyncio
async def test_outage_retains_last_successful_trends() -> None:
    """An expired cache remains visible as stale history when Prometheus is unavailable."""
    import time

    with patch(
        "camply.server.services.trends._query_prometheus_range", new_callable=AsyncMock
    ) as query:
        query.return_value = [{"metric": {}, "values": [[1760000000, "5"]]}]
        healthy = await get_admin_trends()
    key = "usage:24h:None:None:None"
    _TRENDS_CACHE[key] = (time.monotonic() - 60, healthy)
    with patch(
        "camply.server.services.trends._query_prometheus_range",
        side_effect=httpx2.ConnectError("synthetic outage"),
    ):
        stale = await get_admin_trends()
    assert not stale.available
    assert stale.metrics == healthy.metrics
    assert stale.last_successful_at == healthy.last_successful_at


@pytest.mark.asyncio
async def test_trends_promql_aggregates_across_workers() -> None:
    """
    Verify PromQL queries for global gauges and worker rates use aggregation.

    Guarantees that multi-process workers (Gunicorn/Celery) do not produce
    duplicate series in charts and legends.
    """

    executed_queries: list[str] = []

    async def fake_query(
        client: httpx2.AsyncClient,
        prometheus_url: str,
        query: str,
        start: float,
        end: float,
        step: int,
    ) -> list[dict[str, Any]]:
        executed_queries.append(query)
        return [{"metric": {}, "values": []}]

    with patch(
        "camply.server.services.trends._query_prometheus_range",
        side_effect=fake_query,
    ):
        await get_admin_trends(group="usage", range_param="24h")
        await get_admin_trends(group="worker", range_param="24h")

    assert "max(camply_registered_users_total)" in executed_queries
    assert "max(camply_active_scans)" in executed_queries
    assert "max(camply_eligible_scans)" in executed_queries
    assert "max(camply_total_unique_targets)" in executed_queries
    assert "max(camply_eligible_targets)" in executed_queries
    assert "sum(rate(camply_targets_discovered_total[15m])) * 60" in executed_queries
    assert "sum(rate(camply_targets_enqueued_total[15m])) * 60" in executed_queries
    assert "sum(rate(camply_scan_results_stored_total[15m])) * 60" in executed_queries
    assert "sum(rate(camply_notifications_sent_total[15m])) * 60" in executed_queries
    assert "sum(rate(camply_targets_checked_total[15m])) * 60" in executed_queries

    executed_queries.clear()
    with patch(
        "camply.server.services.trends._query_prometheus_range",
        side_effect=fake_query,
    ):
        await get_admin_trends(group="worker", range_param="7d")
        await get_admin_trends(group="api", range_param="30d")
        await get_admin_trends(
            group="provider", range_param="24h", provider_filter='1"} or vector(1) #'
        )

    assert "sum(rate(camply_targets_discovered_total[1h])) * 60" in executed_queries
    assert (
        "sum(rate(camply_http_requests_total[1d])) by (endpoint) * 60"
        in executed_queries
    )
    assert any(
        "or (sum(rate(camply_provider_checks_total" in query
        and r'provider="1\"} or vector(1) #"' in query
        for query in executed_queries
    )


@pytest.mark.asyncio
async def test_prometheus_queries_inject_extra_label_filter(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Configured prometheus_extra_filter is injected into PromQL camply_* selectors."""
    from camply.server.config import backend_config
    from camply.server.services.trends import (
        _apply_extra_filter,
        _query_prometheus_instant,
        _query_prometheus_range,
        _resolve_extra_filter,
    )

    assert _resolve_extra_filter('namespace="camply"') == 'namespace="camply"'
    assert _resolve_extra_filter('{namespace="camply"}') == 'namespace="camply"'
    assert _resolve_extra_filter("   ") is None
    assert _resolve_extra_filter("{}") is None

    assert (
        _apply_extra_filter(
            "sum(increase(camply_targets_checked_total[24h]))",
            '{namespace="camply"}',
        )
        == 'sum(increase(camply_targets_checked_total{namespace="camply"}[24h]))'
    )
    assert (
        _apply_extra_filter(
            'sum(rate(camply_http_requests_total{status=~"5.."}[15m]))',
            'namespace="camply"',
        )
        == 'sum(rate(camply_http_requests_total{namespace="camply",status=~"5.."}[15m]))'
    )
    assert (
        _apply_extra_filter(
            "sum(rate(camply_http_requests_total{}[15m]))",
            'namespace="camply"',
        )
        == 'sum(rate(camply_http_requests_total{namespace="camply"}[15m]))'
    )

    monkeypatch.setattr(backend_config, "prometheus_extra_filter", 'namespace="camply"')
    ok_resp = httpx2.Response(
        status_code=200,
        json={"status": "success", "data": {"result": []}},
        request=httpx2.Request("GET", "http://vmsingle:8428"),
    )
    with patch("httpx2.AsyncClient.get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = ok_resp
        async with httpx2.AsyncClient() as client:
            await _query_prometheus_instant(
                client,
                "http://vmsingle:8428",
                "max(camply_registered_users_total)",
            )
            await _query_prometheus_range(
                client,
                "http://vmsingle:8428",
                'sum(rate(camply_http_requests_total{status=~"2.."}[15m]))',
                0.0,
                60.0,
                15,
            )
    assert (
        mock_get.call_args_list[0].kwargs["params"]["query"]
        == 'max(camply_registered_users_total{namespace="camply"})'
    )
    assert (
        mock_get.call_args_list[1].kwargs["params"]["query"]
        == 'sum(rate(camply_http_requests_total{namespace="camply",status=~"2.."}[15m]))'
    )
    assert "extra_filters[]" not in mock_get.call_args_list[0].kwargs["params"]


@pytest.mark.asyncio
async def test_trends_handles_prometheus_error_status_and_partial_metric_failures() -> (
    None
):
    """Non-success Prometheus responses raise ValueError, and individual metric failures degrade gracefully."""
    from camply.server.services.trends import _query_prometheus_range

    error_resp = httpx2.Response(
        status_code=200,
        json={"status": "error", "error": "bad_data: parse error"},
        request=httpx2.Request("GET", "http://localhost:9090"),
    )
    with patch("httpx2.AsyncClient.get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = error_resp
        async with httpx2.AsyncClient() as client:
            with pytest.raises(ValueError, match="parse error"):
                await _query_prometheus_range(
                    client, "http://localhost:9090", "up", 0.0, 60.0, 15
                )

    # When every individual PromQL query returns status="error", each group stays
    # available (no transport outage) and returns an empty metric list instead of 500ing.
    for group in ("usage", "worker", "provider", "api"):
        _TRENDS_CACHE.clear()
        with patch("httpx2.AsyncClient.get", new_callable=AsyncMock) as mock_get:
            mock_get.return_value = error_resp
            result = await get_admin_trends(group=group, range_param="24h")
        assert result.available is True
        assert result.group == group
        assert result.metrics == []


def test_series_summary_handles_null_gaps_and_rates() -> None:
    """Per-series summaries ignore null gaps and compute gauge deltas or rate totals."""
    import datetime as dt

    from camply.server.schemas import TrendPoint
    from camply.server.services.trends import _compute_series_summary

    base = dt.datetime(2026, 10, 1, 0, 0, tzinfo=dt.timezone.utc)
    points = [
        TrendPoint(timestamp=base, value=10.0),
        TrendPoint(timestamp=base + dt.timedelta(minutes=15), value=None),
        TrendPoint(timestamp=base + dt.timedelta(minutes=30), value=20.0),
    ]
    gauge_sum = _compute_series_summary(
        points, unit="users", step_seconds=900, kind="gauge"
    )
    assert gauge_sum.latest == 20.0
    assert gauge_sum.average == 15.0
    assert gauge_sum.min == 10.0
    assert gauge_sum.max == 20.0
    assert gauge_sum.delta == 10.0
    assert gauge_sum.delta_pct == 100.0
    assert gauge_sum.sample_count == 2

    rate_sum = _compute_series_summary(
        points, unit="req/min", step_seconds=900, kind="rate"
    )
    # 10 + 20 = 30 req/min * (900 / 60) = 450 estimated requests
    assert rate_sum.total == 450.0
    assert rate_sum.delta is None

    empty_sum = _compute_series_summary(
        [TrendPoint(timestamp=base, value=None)],
        unit="users",
        step_seconds=900,
        kind="gauge",
    )
    assert empty_sum.sample_count == 0
    assert empty_sum.latest is None


@pytest.mark.asyncio
async def test_trends_tier_classification_summaries_and_anomalies() -> None:
    """All four domains return tiered metrics, KPIs, summaries, and anomaly flags."""

    async def fake_query(
        client: httpx2.AsyncClient,
        prometheus_url: str,
        query: str,
        start: float,
        end: float,
        step: int,
    ) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = [
            {"metric": {}, "values": [[1760000000.0, "5.0"], [1760000900.0, "8.0"]]}
        ]
        if 'status=~"5.."' in query and "by (endpoint)" in query:
            result = [
                {
                    "metric": {"endpoint": "/api/scans"},
                    "values": [[1760000000.0, "0.5"], [1760000900.0, "1.2"]],
                }
            ]
        elif 'status="failure"' in query:
            result = [{"metric": {}, "values": [[1760000000.0, "2.5"]]}]
        elif "camply_http_requests_total" in query and "by (endpoint)" in query:
            result = [
                {
                    "metric": {"endpoint": "/api/scans"},
                    "values": [[1760000000.0, "12.0"], [1760000900.0, "18.0"]],
                }
            ]
        elif "camply_notification_outcomes_total" in query:
            val = "4.0" if 'outcome="success"' in query else "0.5"
            result = [{"metric": {}, "values": [[1760000000.0, val]]}]
        elif "camply_application_outcomes_total" in query:
            result = [
                {
                    "metric": {"outcome": "success"},
                    "values": [[1760000000.0, "10.0"]],
                },
                {
                    "metric": {"outcome": "error"},
                    "values": [[1760000000.0, "0.0"]],
                },
            ]
        return result

    with patch(
        "camply.server.services.trends._query_prometheus_range",
        side_effect=fake_query,
    ):
        usage = await get_admin_trends(group="usage", range_param="24h")
        api = await get_admin_trends(group="api", range_param="24h")
        worker = await get_admin_trends(group="worker", range_param="24h")

    # Usage tiers & KPIs
    usage_by_id = {m.metric_id: m for m in usage.metrics}
    assert usage_by_id["registered_users"].tier == "primary"
    assert usage_by_id["registered_users"].layout == "wide"
    assert usage_by_id["registered_users"].summary is not None
    assert usage_by_id["registered_users"].summary.headline_value == 8.0
    assert usage_by_id["new_users"].tier == "secondary"
    assert usage_by_id["scans_created"].tier == "secondary"
    assert len(usage.kpis) == 4

    # API tiers, per-minute unit & 5xx anomaly flag
    api_by_id = {m.metric_id: m for m in api.metrics}
    assert api_by_id["api_requests_by_endpoint"].tier == "primary"
    assert api_by_id["api_requests_by_endpoint"].unit == "req/min"
    assert api_by_id["server_errors_by_endpoint"].tier == "secondary"
    assert api_by_id["server_errors_by_endpoint"].unit == "errors/min"
    assert api_by_id["server_errors_by_endpoint"].has_anomaly is True
    assert len(api.kpis) == 4

    # Worker tiers, notification outcomes & task failure anomaly
    worker_by_id = {m.metric_id: m for m in worker.metrics}
    assert worker_by_id["application_outcomes"].tier == "primary"
    assert worker_by_id["results_and_notifications"].tier == "primary"
    notif_names = [s.name for s in worker_by_id["results_and_notifications"].series]
    assert "Notifications Delivered" in notif_names
    assert "Notification Failures" in notif_names
    assert worker_by_id["tasks_executed_per_min"].tier == "secondary"
    assert worker_by_id["task_success_failure_rate"].tier == "secondary"
    assert worker_by_id["task_success_failure_rate"].has_anomaly is True
    assert len(worker.kpis) == 4


@pytest.mark.asyncio
async def test_trends_zero_denominator_kpis_mark_unavailable() -> None:
    """When Prometheus returns no samples, rate/ratio KPIs report status='unavailable'."""
    with patch(
        "camply.server.services.trends._query_prometheus_range",
        new_callable=AsyncMock,
        return_value=[],
    ):
        worker = await get_admin_trends(group="worker", range_param="24h")
        api = await get_admin_trends(group="api", range_param="24h")

    worker_kpis = {k.id: k for k in worker.kpis}
    assert worker_kpis["worker_success_rate"].value is None
    assert worker_kpis["worker_success_rate"].status == "unavailable"

    api_kpis = {k.id: k for k in api.kpis}
    assert api_kpis["api_5xx_rate"].value is None
    assert api_kpis["api_5xx_rate"].status == "unavailable"


@pytest.mark.asyncio
async def test_trends_provider_health_db_names_and_degraded_rules() -> None:
    """Provider group resolves DB provider names, computes per-provider error rates, and marks degraded providers."""

    from camply.server.schemas import AdminProviderOption

    options = [
        AdminProviderOption(id=1, key="1", name="Recreation.gov", enabled=True),
        AdminProviderOption(id=2, key="2", name="ReserveCalifornia", enabled=True),
        AdminProviderOption(id=3, key="3", name="Yellowstone", enabled=True),
        AdminProviderOption(id=4, key="4", name="IdlePark", enabled=True),
    ]
    provider_names = {opt.key: opt.name for opt in options}
    # Provider 1: 10 active, 0 overdue (healthy);
    # Provider 2: 5 active, 0 overdue but 10% error rate (degraded);
    # Provider 3: 4 active, 2 overdue with 0% error rate (degraded);
    # Provider 4: 0 active, 0 checks (idle)
    target_counts = {1: (10, 0), 2: (5, 0), 3: (4, 2), 4: (0, 0)}

    async def fake_query(
        client: httpx2.AsyncClient,
        prometheus_url: str,
        query: str,
        start: float,
        end: float,
        step: int,
    ) -> list[dict[str, Any]]:
        if "by (provider, status)" in query:
            return [
                {
                    "metric": {"provider": "1", "status": "success"},
                    "values": [[1760000000.0, "20.0"]],
                },
                {
                    "metric": {"provider": "2", "status": "success"},
                    "values": [[1760000000.0, "10.0"]],
                },
                {
                    "metric": {"provider": "3", "status": "success"},
                    "values": [[1760000000.0, "8.0"]],
                },
            ]
        if "/ sum(rate(camply_provider_checks_total" in query:
            return [
                {"metric": {"provider": "1"}, "values": [[1760000000.0, "0.5"]]},
                {"metric": {"provider": "2"}, "values": [[1760000000.0, "10.0"]]},
                {"metric": {"provider": "3"}, "values": [[1760000000.0, "0.0"]]},
            ]
        # provider_errors
        return [
            {"metric": {"provider": "1"}, "values": [[1760000000.0, "0.1"]]},
            {"metric": {"provider": "2"}, "values": [[1760000000.0, "1.0"]]},
            {"metric": {"provider": "3"}, "values": [[1760000000.0, "0.0"]]},
        ]

    with patch(
        "camply.server.services.trends._query_prometheus_range",
        side_effect=fake_query,
    ):
        resp = await get_admin_trends(
            group="provider",
            range_param="24h",
            provider_names=provider_names,
            provider_options=options,
            provider_target_counts=target_counts,
        )

    assert resp.available is True
    by_id = {m.metric_id: m for m in resp.metrics}
    err_rate = by_id["provider_error_rate"]
    assert err_rate.tier == "primary"
    assert err_rate.has_anomaly is True
    assert {s.name for s in err_rate.series} == {
        "Recreation.gov",
        "ReserveCalifornia",
        "Yellowstone",
    }
    assert by_id["provider_errors"].tier == "secondary"
    assert by_id["provider_errors"].has_anomaly is True

    health_by_key = {p.provider_key: p for p in resp.provider_health}
    assert health_by_key["1"].status == "healthy"
    assert health_by_key["1"].provider_name == "Recreation.gov"
    assert health_by_key["1"].active_targets == 10
    assert health_by_key["2"].status == "degraded"
    assert health_by_key["2"].error_rate_pct == 10.0
    assert health_by_key["3"].status == "degraded"
    assert health_by_key["3"].overdue_targets == 2
    assert health_by_key["4"].status == "idle"


@pytest.mark.asyncio
async def test_trends_standalone_provider_health_returns_db_counts() -> None:
    """In standalone mode, provider group still returns DB target counts with status='unavailable'."""
    from camply.server.config import RuntimeMode
    from camply.server.schemas import AdminProviderOption

    options = [
        AdminProviderOption(id=1, key="1", name="Recreation.gov", enabled=True),
    ]
    with patch(
        "camply.server.services.trends.backend_config.runtime_mode",
        RuntimeMode.STANDALONE,
    ):
        resp = await get_admin_trends(
            group="provider",
            range_param="24h",
            provider_options=options,
            provider_target_counts={1: (7, 1)},
        )

    assert resp.available is False
    assert resp.metrics == []
    assert len(resp.provider_health) == 1
    item = resp.provider_health[0]
    assert item.provider_name == "Recreation.gov"
    assert item.active_targets == 7
    assert item.overdue_targets == 1
    assert item.checks_total is None
    assert item.error_rate_pct is None
    assert item.status == "unavailable"


def test_trends_api_group_includes_rate_limit_rejections_by_scope(
    test_client: TestClient, admin_user: CurrentUser
) -> None:
    """API trends query camply_api_rate_limit_rejections_total grouped by scope."""
    queries: list[str] = []

    async def fake_query(
        client: httpx2.AsyncClient,
        base_url: str,
        query: str,
        start_ts: float,
        end_ts: float,
        step_sec: int,
    ) -> list[dict[str, Any]]:
        queries.append(query)
        if "camply_api_rate_limit_rejections_total" in query:
            return [
                {
                    "metric": {"scope": "discovery"},
                    "values": [[1760000000.0, "4.0"]],
                }
            ]
        return []

    with patch(
        "camply.server.services.trends._query_prometheus_range",
        side_effect=fake_query,
    ):
        resp = test_client.get("/api/admin/trends?group=api&range=24h")

    assert resp.status_code == 200
    assert any("camply_api_rate_limit_rejections_total" in q for q in queries)
    by_id = {m["metric_id"]: m for m in resp.json()["metrics"]}
    rate_limit_metric = by_id["rate_limit_rejections_by_scope"]
    assert rate_limit_metric["tier"] == "secondary"
    assert rate_limit_metric["series"][0]["name"] == "discovery"
    assert rate_limit_metric["series"][0]["points"][0]["value"] == 4.0
