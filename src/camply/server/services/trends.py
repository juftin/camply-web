"""
Prometheus Trend Metrics Service.

Proxies fixed, allowlisted PromQL queries to an internal Prometheus server.
Strictly disallows arbitrary PromQL strings from clients.
Caches query results in memory to avoid redundant scraper load.
Gracefully degrades with available=False when Prometheus is unreachable.
"""

from __future__ import annotations

import asyncio
import datetime as dt
import math
import re
import time
from typing import Any, Literal, Optional

import httpx2
import jiter
import structlog

from camply.core.provider_reporting import PROVIDER_FAILURE_REASONS
from camply.server.config import RuntimeMode, backend_config
from camply.server.schemas import (
    AdminActivityHighlights,
    AdminProviderOption,
    AdminTrendsResponse,
    ProviderHealthItem,
    TrendDomainKpi,
    TrendMetric,
    TrendMetricSummary,
    TrendPoint,
    TrendSeries,
    TrendSeriesSummary,
)

logger = structlog.getLogger(__name__)

# Bounded in-memory cache: (cache_key) -> (timestamp, AdminTrendsResponse)
_TRENDS_CACHE: dict[str, tuple[float, AdminTrendsResponse]] = {}
_OVERVIEW_HIGHLIGHTS_CACHE: dict[
    str, tuple[float, Optional[AdminActivityHighlights], Optional[bool], int]
] = {}
CACHE_TTL_SECONDS = 30.0
PROVIDER_DEGRADED_ERROR_RATE_PCT = 5.0
PROM_VALUE_PAIR_LEN = 2
MIN_DELTA_SAMPLES = 2
WORKER_SUCCESS_DANGER_PCT = 90.0
WORKER_SUCCESS_WARNING_PCT = 98.0
API_SUCCESS_GOOD_PCT = 95.0
API_5XX_DANGER_PCT = 2.0

MAX_SERIES_PER_METRIC = 20


def _promql_label_matcher(label: str, value: Optional[str]) -> str:
    """Build a PromQL exact-match selector with escaped string contents."""
    if not value:
        return ""
    escaped = (
        value.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\n", "\\n")
        .replace("\r", "\\r")
    )
    return f'{{{label}="{escaped}"}}'


def _parse_step_and_range(range_param: str) -> tuple[int, int, str]:
    """
    Map range parameter to (duration_seconds, step_seconds, step_string).
    """
    if range_param == "7d":
        return 7 * 86400, 3600, "1h"
    if range_param == "30d":
        return 30 * 86400, 86400, "1d"
    # Default to 24h
    return 86400, 900, "15m"


_CAMPLY_METRIC_SELECTOR_RE = re.compile(
    r"(?<![A-Za-z0-9_\"'])(camply_[a-z0-9_]+)(?:\{([^}]*)\})?"
)


def _resolve_extra_filter(extra_filter: Optional[str] = None) -> Optional[str]:
    """Normalize an optional PromQL label matcher for shared TSDB isolation.

    Parameters
    ----------
    extra_filter : Optional[str]
        Explicit matcher override; defaults to ``backend_config.prometheus_extra_filter``.

    Returns
    -------
    Optional[str]
        Inner label matcher(s) without outer braces (e.g. ``namespace="camply"``)
        or ``None`` when unset.
    """
    raw = (
        extra_filter
        if extra_filter is not None
        else backend_config.prometheus_extra_filter
    )
    if not raw:
        return None
    stripped = raw.strip()
    if stripped.startswith("{") and stripped.endswith("}"):
        stripped = stripped[1:-1].strip()
    return stripped or None


def _apply_extra_filter(query: str, extra_filter: Optional[str] = None) -> str:
    """Inject a PromQL label matcher into every ``camply_*`` metric selector.

    Works identically across Prometheus, VictoriaMetrics, Thanos, and Mimir.
    """
    matcher = _resolve_extra_filter(extra_filter)
    if not matcher:
        return query

    def _inject(match: re.Match[str]) -> str:
        metric = match.group(1)
        existing = (match.group(2) or "").strip()
        if existing:
            return f"{metric}{{{matcher},{existing}}}"
        return f"{metric}{{{matcher}}}"

    return _CAMPLY_METRIC_SELECTOR_RE.sub(_inject, query)


async def _query_prometheus_instant(
    client: httpx2.AsyncClient,
    prometheus_url: str,
    query: str,
) -> list[dict[str, Any]]:
    """Execute an instant PromQL query against the Prometheus / VictoriaMetrics HTTP API."""
    url = f"{prometheus_url.rstrip('/')}/api/v1/query"
    params: dict[str, str] = {"query": _apply_extra_filter(query)}
    response = await client.get(url, params=params, timeout=2.5)
    response.raise_for_status()
    data = jiter.from_json(response.content)
    if data.get("status") != "success":
        raise ValueError(f"Prometheus query failed: {data.get('error')}")
    return data.get("data", {}).get("result", [])


def _extract_instant_scalar(results: list[dict[str, Any]]) -> Optional[float]:
    """Parse the first finite scalar from a Prometheus instant vector result."""
    if not results:
        return None
    raw_value = results[0].get("value")
    if not isinstance(raw_value, (list, tuple)) or len(raw_value) < PROM_VALUE_PAIR_LEN:
        return None
    try:
        parsed = float(raw_value[1])
        return round(parsed, 2) if math.isfinite(parsed) else None
    except (ValueError, TypeError):
        return None


async def _query_provider_failure_counts(
    client: httpx2.AsyncClient, duration_sec: int
) -> dict[str, dict[str, float]]:
    """Read classified failed-attempt counts without changing existing rates."""
    query = f"sum by (provider, reason) (increase(camply_provider_failures_total[{duration_sec}s]))"
    try:
        results = await _query_prometheus_instant(
            client, backend_config.prometheus_url, query
        )
    except (httpx2.HTTPError, ValueError):
        logger.debug("Provider failure counts unavailable")
        return {}

    counts: dict[str, dict[str, float]] = {}
    for row in results:
        labels = row.get("metric", {})
        provider = labels.get("provider")
        reason = labels.get("reason")
        if not provider or reason not in PROVIDER_FAILURE_REASONS:
            continue
        value = _extract_instant_scalar([row])
        if value is None or value < 0:
            continue
        failures = counts.setdefault(provider, {})
        if value > 0:
            failures[reason] = value
    return counts


async def get_overview_activity_highlights() -> tuple[
    Optional[AdminActivityHighlights], Optional[bool], int
]:
    """
    Fetch a bounded cached 24-hour operational pulse from Prometheus for Overview.

    Returns
    -------
    tuple[Optional[AdminActivityHighlights], Optional[bool], int]
        (activity_highlights, monitoring_available, degraded_providers_count).
    """
    if backend_config.runtime_mode == RuntimeMode.STANDALONE:
        return None, None, 0

    now = time.monotonic()
    cached = _OVERVIEW_HIGHLIGHTS_CACHE.get("pulse")
    if cached is not None and now - cached[0] < CACHE_TTL_SECONDS:
        _, cached_hl, cached_avail, cached_degraded = cached
        return cached_hl, cached_avail, cached_degraded

    try:
        async with asyncio.timeout(3.0), httpx2.AsyncClient() as client:
            (
                checks_res,
                notif_ok_res,
                notif_err_res,
                api_err_res,
                prov_err_res,
                prov_by_err_res,
            ) = await asyncio.gather(
                _query_prometheus_instant(
                    client,
                    backend_config.prometheus_url,
                    "sum(increase(camply_targets_checked_total[24h]))",
                ),
                _query_prometheus_instant(
                    client,
                    backend_config.prometheus_url,
                    'sum(increase(camply_notification_outcomes_total{outcome="success"}[24h])) or sum(increase(camply_notifications_sent_total[24h]))',
                ),
                _query_prometheus_instant(
                    client,
                    backend_config.prometheus_url,
                    'sum(increase(camply_notification_outcomes_total{outcome="error"}[24h]))',
                ),
                _query_prometheus_instant(
                    client,
                    backend_config.prometheus_url,
                    'sum(increase(camply_http_requests_total{status=~"5.."}[24h])) / sum(increase(camply_http_requests_total[24h])) * 100',
                ),
                _query_prometheus_instant(
                    client,
                    backend_config.prometheus_url,
                    "(sum(increase(camply_campground_api_errors_total[24h])) or (sum(increase(camply_provider_checks_total[24h])) * 0)) / sum(increase(camply_provider_checks_total[24h])) * 100",
                ),
                _query_prometheus_instant(
                    client,
                    backend_config.prometheus_url,
                    "(sum(increase(camply_campground_api_errors_total[24h])) by (provider) or (sum(increase(camply_provider_checks_total[24h])) by (provider) * 0)) / sum(increase(camply_provider_checks_total[24h])) by (provider) * 100",
                ),
            )

        degraded_providers = 0
        for row in prov_by_err_res:
            val = _extract_instant_scalar([row])
            if val is not None and val >= PROVIDER_DEGRADED_ERROR_RATE_PCT:
                degraded_providers += 1

        highlights = AdminActivityHighlights(
            window="24h",
            checks_performed_24h=_extract_instant_scalar(checks_res),
            notifications_sent_24h=_extract_instant_scalar(notif_ok_res),
            notifications_failed_24h=_extract_instant_scalar(notif_err_res),
            api_error_rate_pct=_extract_instant_scalar(api_err_res),
            provider_error_rate_pct=_extract_instant_scalar(prov_err_res),
        )
        _OVERVIEW_HIGHLIGHTS_CACHE["pulse"] = (
            now,
            highlights,
            True,
            degraded_providers,
        )
        return highlights, True, degraded_providers
    except (
        httpx2.RequestError,
        httpx2.HTTPStatusError,
        ValueError,
        TimeoutError,
    ) as exc:
        logger.debug(
            "Overview activity highlights unavailable from Prometheus",
            error=str(exc),
        )
        stale_cached = _OVERVIEW_HIGHLIGHTS_CACHE.get("pulse")
        if stale_cached is not None:
            _, cached_hl, _, cached_degraded = stale_cached
            return cached_hl, False, cached_degraded
        return None, False, 0


async def _query_prometheus_range(
    client: httpx2.AsyncClient,
    prometheus_url: str,
    query: str,
    start: float,
    end: float,
    step: int,
) -> list[dict[str, Any]]:
    """
    Execute a range query against the Prometheus / VictoriaMetrics HTTP API.
    """
    url = f"{prometheus_url.rstrip('/')}/api/v1/query_range"
    params: dict[str, str] = {
        "query": _apply_extra_filter(query),
        "start": str(start),
        "end": str(end),
        "step": str(step),
    }
    response = await client.get(url, params=params, timeout=5.0)
    response.raise_for_status()
    data = jiter.from_json(response.content)
    if data.get("status") != "success":
        raise ValueError(f"Prometheus query failed: {data.get('error')}")
    return data.get("data", {}).get("result", [])


def _resolve_provider_name(
    provider_key: str,
    provider_names: Optional[dict[str, str]] = None,
) -> str:
    """Resolve a Prometheus provider label into a human-readable provider name."""
    if provider_names and provider_key in provider_names:
        return provider_names[provider_key]
    if provider_key in ("1", "recreation_dot_gov"):
        return "Recreation.gov"
    return f"Provider {provider_key}" if provider_key.isdigit() else provider_key


def _matrix_to_series(
    results: list[dict[str, Any]],
    default_name: str,
    label_key: Optional[str] = None,
    provider_names: Optional[dict[str, str]] = None,
) -> list[TrendSeries]:
    """
    Convert Prometheus matrix results into TrendSeries models.
    """
    series_list: list[TrendSeries] = []
    for item in results[:MAX_SERIES_PER_METRIC]:
        metric_labels = dict(item.get("metric", {}))
        raw_values = item.get("values", [])

        if "provider" in metric_labels:
            prov_key = str(metric_labels["provider"])
            resolved = _resolve_provider_name(prov_key, provider_names)
            metric_labels["provider_name"] = resolved

        if label_key == "provider" and "provider_name" in metric_labels:
            status_val = metric_labels.get("status")
            name = (
                f"{metric_labels['provider_name']} · {status_val}"
                if status_val
                else metric_labels["provider_name"]
            )
        elif label_key and label_key in metric_labels:
            name = metric_labels[label_key]
        elif "provider_name" in metric_labels:
            status_val = metric_labels.get("status")
            name = (
                f"{metric_labels['provider_name']} · {status_val}"
                if status_val
                else metric_labels["provider_name"]
            )
        elif metric_labels:
            name = (
                default_name
                + " ("
                + (
                    ", ".join(
                        f"{k}={v}" for k, v in metric_labels.items() if k != "__name__"
                    )
                    or default_name
                )
                + ")"
            )
        else:
            name = default_name

        points: list[TrendPoint] = []
        for ts_raw, val_raw in raw_values:
            try:
                parsed_value = float(val_raw)
                val = round(parsed_value, 4) if math.isfinite(parsed_value) else None
            except (ValueError, TypeError):
                val = None

            ts = dt.datetime.fromtimestamp(float(ts_raw), tz=dt.timezone.utc)
            points.append(TrendPoint(timestamp=ts, value=val))

        series_list.append(
            TrendSeries(
                name=name,
                labels=metric_labels,
                points=points,
            )
        )
    return series_list


def _compute_series_summary(
    points: list[TrendPoint],
    *,
    unit: str,
    step_seconds: int,
    kind: Literal["gauge", "rate", "bucket_count", "ratio", "quantile"],
) -> TrendSeriesSummary:
    """Compute server-side summary statistics over finite non-null observations."""
    values = [p.value for p in points if p.value is not None and math.isfinite(p.value)]
    if not values:
        return TrendSeriesSummary(sample_count=0)

    latest = round(values[-1], 4)
    average = round(sum(values) / len(values), 4)
    min_val = round(min(values), 4)
    max_val = round(max(values), 4)

    total: Optional[float] = None
    delta: Optional[float] = None
    delta_pct: Optional[float] = None

    if kind == "gauge":
        if len(values) >= MIN_DELTA_SAMPLES:
            delta = round(values[-1] - values[0], 4)
            if values[0] > 0:
                delta_pct = round((delta / values[0]) * 100.0, 2)
    elif kind == "bucket_count":
        total = round(sum(values), 2)
    elif kind == "rate":
        if unit.endswith("/min"):
            total = round(sum(values) * (step_seconds / 60.0), 2)
        elif unit.endswith("/s"):
            total = round(sum(values) * float(step_seconds), 2)

    return TrendSeriesSummary(
        latest=latest,
        average=average,
        min=min_val,
        max=max_val,
        total=total,
        delta=delta,
        delta_pct=delta_pct,
        sample_count=len(values),
    )


def _finalize_metric(
    *,
    metric_id: str,
    title: str,
    description: str,
    unit: str,
    chart_type: str,
    series: list[TrendSeries],
    step_seconds: int,
    range_param: str,
    kind: Literal["gauge", "rate", "bucket_count", "ratio", "quantile"],
    tier: Literal["primary", "secondary"] = "primary",
    layout: Literal["wide", "standard"] = "standard",
    anomaly_threshold: Optional[float] = None,
    anomaly_series_name: Optional[str] = None,
) -> TrendMetric:
    """Attach per-series summaries, metric headline summary, and anomaly flag."""
    for s in series:
        s.summary = _compute_series_summary(
            s.points,
            unit=unit,
            step_seconds=step_seconds,
            kind=kind,
        )

    populated = [s for s in series if s.summary and s.summary.sample_count > 0]
    has_anomaly = False
    if anomaly_threshold is not None:
        anomaly_candidates = (
            [s for s in populated if s.name == anomaly_series_name]
            if anomaly_series_name is not None
            else populated
        )
        has_anomaly = any(
            s.summary is not None
            and s.summary.max is not None
            and (
                s.summary.max >= anomaly_threshold
                if anomaly_threshold > 0
                else s.summary.max > 0
            )
            for s in anomaly_candidates
        )

    if not populated:
        summary = TrendMetricSummary(headline_label="Latest", headline_value=None)
    elif kind == "gauge":
        primary_s = populated[-1]
        assert primary_s.summary is not None
        if len(populated) == 1:
            summary = TrendMetricSummary(
                headline_label="Latest",
                headline_value=primary_s.summary.latest,
                secondary_label=f"Change ({range_param})"
                if primary_s.summary.delta is not None
                else None,
                secondary_value=primary_s.summary.delta,
            )
        else:
            first_s = populated[0]
            assert first_s.summary is not None
            summary = TrendMetricSummary(
                headline_label=primary_s.name,
                headline_value=primary_s.summary.latest,
                secondary_label=first_s.name,
                secondary_value=first_s.summary.latest,
            )
    elif kind == "quantile":
        p95 = next(
            (s for s in populated if "p95" in s.name.lower()),
            populated[-1],
        )
        p50 = next(
            (s for s in populated if "p50" in s.name.lower()),
            populated[0],
        )
        assert p95.summary is not None and p50.summary is not None
        summary = TrendMetricSummary(
            headline_label="Latest p95",
            headline_value=p95.summary.latest,
            secondary_label="Latest p50",
            secondary_value=p50.summary.latest,
        )
    elif kind == "ratio":
        lead = populated[0]
        assert lead.summary is not None
        max_across = max(
            (
                s.summary.max
                for s in populated
                if s.summary and s.summary.max is not None
            ),
            default=None,
        )
        summary = TrendMetricSummary(
            headline_label="Latest",
            headline_value=lead.summary.latest,
            secondary_label="Peak",
            secondary_value=max_across,
        )
    else:
        latest_sum = round(
            sum(
                s.summary.latest
                for s in populated
                if s.summary and s.summary.latest is not None
            ),
            3,
        )
        total_sum = round(
            sum(
                s.summary.total
                for s in populated
                if s.summary and s.summary.total is not None
            ),
            2,
        )
        summary = TrendMetricSummary(
            headline_label="Latest",
            headline_value=latest_sum,
            secondary_label=f"Total ({range_param})",
            secondary_value=total_sum,
        )

    return TrendMetric(
        metric_id=metric_id,
        title=title,
        description=description,
        unit=unit,
        chart_type=chart_type,
        tier=tier,
        layout=layout,
        summary=summary,
        has_anomaly=has_anomaly,
        series=series,
    )


def _downsample_sparkline(
    points: list[TrendPoint], max_points: int = 24
) -> list[float | None]:
    """Downsample a point sequence cleanly for compact KPI sparklines."""
    if not points:
        return []
    if len(points) <= max_points:
        return [p.value for p in points]
    stride = len(points) / max_points
    return [
        points[min(int(i * stride), len(points) - 1)].value for i in range(max_points)
    ]


def _sum_metric_sparkline(metric: Optional[TrendMetric]) -> list[float | None]:
    """Sum aligned series timestamps into a single sparkline sequence."""
    if metric is None or not metric.series:
        return []
    bucket_totals: dict[dt.datetime, list[float]] = {}
    all_timestamps: set[dt.datetime] = set()
    for series in metric.series:
        for pt in series.points:
            all_timestamps.add(pt.timestamp)
            if pt.value is not None:
                bucket_totals.setdefault(pt.timestamp, []).append(pt.value)
    ordered = sorted(all_timestamps)
    pts = [
        TrendPoint(
            timestamp=ts,
            value=round(sum(bucket_totals[ts]), 4) if ts in bucket_totals else None,
        )
        for ts in ordered
    ]
    return _downsample_sparkline(pts)


def _build_provider_health(
    *,
    provider_options: list[AdminProviderOption],
    provider_target_counts: dict[int, tuple[int, int]],
    provider_checks_metric: Optional[TrendMetric],
    provider_errors_metric: Optional[TrendMetric],
    monitoring_available: bool,
    provider_names: Optional[dict[str, str]] = None,
    failure_counts: dict[str, dict[str, float]] | None = None,
) -> list[ProviderHealthItem]:
    """Merge DB provider targets with Prometheus check/error totals."""
    checks_by_key: dict[str, float] = {}
    has_checks_key: set[str] = set()
    if provider_checks_metric is not None:
        for s in provider_checks_metric.series:
            key = s.labels.get("provider")
            if not key or s.summary is None or s.summary.sample_count == 0:
                continue
            has_checks_key.add(key)
            if s.summary.total is not None:
                checks_by_key[key] = round(
                    checks_by_key.get(key, 0.0) + s.summary.total, 2
                )

    errors_by_key: dict[str, float] = {}
    has_errors_key: set[str] = set()
    if provider_errors_metric is not None:
        for s in provider_errors_metric.series:
            key = s.labels.get("provider")
            if not key or s.summary is None or s.summary.sample_count == 0:
                continue
            has_errors_key.add(key)
            if s.summary.total is not None:
                errors_by_key[key] = round(
                    errors_by_key.get(key, 0.0) + s.summary.total, 2
                )

    seen_keys: set[str] = set()
    items: list[ProviderHealthItem] = []

    def _make_item(
        provider_id: Optional[int], key: str, name: str, enabled: bool
    ) -> ProviderHealthItem:
        active_t, overdue_t = (
            provider_target_counts.get(provider_id, (0, 0))
            if provider_id is not None
            else (0, 0)
        )
        if not monitoring_available:
            return ProviderHealthItem(
                provider_id=provider_id,
                provider_key=key,
                provider_name=name,
                enabled=enabled,
                active_targets=active_t,
                overdue_targets=overdue_t,
                checks_total=None,
                errors_total=None,
                error_rate_pct=None,
                status="unavailable",
            )
        checks_total = checks_by_key.get(key, 0.0) if key in has_checks_key else 0.0
        errors_total = errors_by_key.get(key, 0.0) if key in has_errors_key else 0.0
        error_rate_pct = (
            round((errors_total / checks_total) * 100.0, 2)
            if checks_total > 0
            else None
        )
        status: Literal["healthy", "degraded", "idle", "unavailable"]
        if (
            error_rate_pct is not None
            and error_rate_pct >= PROVIDER_DEGRADED_ERROR_RATE_PCT
        ) or overdue_t > 0:
            status = "degraded"
        elif checks_total == 0 and active_t == 0:
            status = "idle"
        else:
            status = "healthy"
        return ProviderHealthItem(
            provider_id=provider_id,
            provider_key=key,
            provider_name=name,
            enabled=enabled,
            active_targets=active_t,
            overdue_targets=overdue_t,
            checks_total=checks_total,
            errors_total=errors_total,
            error_rate_pct=error_rate_pct,
            failure_counts=(failure_counts or {}).get(key),
            status=status,
        )

    for opt in provider_options:
        seen_keys.add(opt.key)
        items.append(_make_item(opt.id, opt.key, opt.name, opt.enabled))

    for observed_key in sorted(
        has_checks_key | has_errors_key | set(failure_counts or {})
    ):
        if observed_key in seen_keys:
            continue
        parsed_id = int(observed_key) if observed_key.isdigit() else None
        items.append(
            _make_item(
                parsed_id,
                observed_key,
                _resolve_provider_name(observed_key, provider_names),
                True,
            )
        )

    return items


def _build_domain_kpis(
    group: str,
    metrics: list[TrendMetric],
    range_param: str,
    provider_health: list[ProviderHealthItem],
) -> list[TrendDomainKpi]:
    """Assemble 3-4 scannable headline KPI cards for a metrics domain."""
    by_id = {m.metric_id: m for m in metrics}

    if group == "usage":
        reg = by_id.get("registered_users")
        reg_s = reg.series[0] if reg and reg.series else None
        reg_sum = reg_s.summary if reg_s else None

        scan_act = by_id.get("scan_activity")
        elig_scan_s = (
            next(
                (s for s in scan_act.series if "eligible" in s.name.lower()),
                scan_act.series[-1],
            )
            if scan_act and scan_act.series
            else None
        )
        active_scan_s = (
            next(
                (s for s in scan_act.series if "active" in s.name.lower()),
                scan_act.series[0],
            )
            if scan_act and scan_act.series
            else None
        )

        demand = by_id.get("polling_demand")
        elig_target_s = (
            next(
                (s for s in demand.series if "eligible" in s.name.lower()),
                demand.series[-1],
            )
            if demand and demand.series
            else None
        )

        search = by_id.get("search_throughput")
        search_s = search.series[0] if search and search.series else None

        dedup_note: Optional[str] = None
        if (
            elig_scan_s
            and elig_scan_s.summary
            and elig_scan_s.summary.latest is not None
            and elig_target_s
            and elig_target_s.summary
            and elig_target_s.summary.latest
        ):
            ratio = round(elig_scan_s.summary.latest / elig_target_s.summary.latest, 2)
            dedup_note = f"{ratio}\u00d7 scan-to-target sharing"

        return [
            TrendDomainKpi(
                id="registered_users",
                label="Registered Users",
                value=reg_sum.latest if reg_sum else None,
                unit="users",
                context=(
                    f"{'+' if reg_sum.delta >= 0 else ''}{round(reg_sum.delta)} in last {range_param}"
                    if reg_sum and reg_sum.delta is not None
                    else f"Latest total ({range_param})"
                ),
                status="unavailable"
                if not reg_sum or reg_sum.latest is None
                else "neutral",
                sparkline=_downsample_sparkline(reg_s.points) if reg_s else [],
            ),
            TrendDomainKpi(
                id="eligible_scans",
                label="Scans Eligible for Checks",
                value=(
                    elig_scan_s.summary.latest
                    if elig_scan_s and elig_scan_s.summary
                    else None
                ),
                unit="scans",
                context=(
                    f"of {round(active_scan_s.summary.latest)} set to active"
                    if active_scan_s
                    and active_scan_s.summary
                    and active_scan_s.summary.latest is not None
                    else "Active with scanning enabled"
                ),
                status=(
                    "unavailable"
                    if not elig_scan_s
                    or not elig_scan_s.summary
                    or elig_scan_s.summary.latest is None
                    else "good"
                ),
                sparkline=_downsample_sparkline(elig_scan_s.points)
                if elig_scan_s
                else [],
            ),
            TrendDomainKpi(
                id="eligible_targets",
                label="Eligible Shared Targets",
                value=(
                    elig_target_s.summary.latest
                    if elig_target_s and elig_target_s.summary
                    else None
                ),
                unit="targets",
                context=dedup_note or "Shared targets eligible for checks",
                status=(
                    "unavailable"
                    if not elig_target_s
                    or not elig_target_s.summary
                    or elig_target_s.summary.latest is None
                    else "neutral"
                ),
                sparkline=_downsample_sparkline(elig_target_s.points)
                if elig_target_s
                else [],
            ),
            TrendDomainKpi(
                id="search_throughput",
                label="Campground Searches",
                value=(
                    search_s.summary.average if search_s and search_s.summary else None
                ),
                unit="req/min",
                context=(
                    f"{round(search_s.summary.total):,} requests in last {range_param}"
                    if search_s
                    and search_s.summary
                    and search_s.summary.total is not None
                    else "Average search request rate"
                ),
                status=(
                    "unavailable"
                    if not search_s
                    or not search_s.summary
                    or search_s.summary.average is None
                    else "neutral"
                ),
                sparkline=_downsample_sparkline(search_s.points) if search_s else [],
            ),
        ]

    if group == "worker":
        checks = by_id.get("targets_checked")
        checks_s = checks.series[0] if checks and checks.series else None

        outcomes = by_id.get("application_outcomes")
        ok_total = 0.0
        err_total = 0.0
        if outcomes:
            for s in outcomes.series:
                if not s.summary or s.summary.total is None:
                    continue
                lbl = (s.labels.get("outcome") or s.name).lower()
                if "success" in lbl:
                    ok_total += s.summary.total
                elif "error" in lbl or "fail" in lbl:
                    err_total += s.summary.total
        denom = ok_total + err_total
        success_rate = round((ok_total / denom) * 100.0, 2) if denom > 0 else None

        duration = by_id.get("task_duration")
        p95_s = (
            next((s for s in duration.series if "p95" in s.name.lower()), None)
            if duration
            else None
        )
        p50_s = (
            next((s for s in duration.series if "p50" in s.name.lower()), None)
            if duration
            else None
        )

        notifs = by_id.get("results_and_notifications")
        notif_ok_s = (
            next(
                (
                    s
                    for s in notifs.series
                    if "notifications delivered" in s.name.lower()
                    or "notifications sent" in s.name.lower()
                ),
                None,
            )
            if notifs
            else None
        )
        notif_fail_s = (
            next(
                (s for s in notifs.series if "notification failures" in s.name.lower()),
                None,
            )
            if notifs
            else None
        )
        notif_fail_total = (
            notif_fail_s.summary.total
            if notif_fail_s
            and notif_fail_s.summary
            and notif_fail_s.summary.total is not None
            else 0.0
        )

        return [
            TrendDomainKpi(
                id="worker_checks_rate",
                label="Availability Checks",
                value=(
                    checks_s.summary.average if checks_s and checks_s.summary else None
                ),
                unit="checks/min",
                context=(
                    f"{round(checks_s.summary.total):,} checks in last {range_param}"
                    if checks_s
                    and checks_s.summary
                    and checks_s.summary.total is not None
                    else "Average shared-target check rate"
                ),
                status=(
                    "unavailable"
                    if not checks_s
                    or not checks_s.summary
                    or checks_s.summary.average is None
                    else "neutral"
                ),
                sparkline=_downsample_sparkline(checks_s.points) if checks_s else [],
            ),
            TrendDomainKpi(
                id="worker_success_rate",
                label="Outcome Success Rate",
                value=success_rate,
                unit="%",
                context=(
                    f"{round(err_total):,} errors across {round(denom):,} work outcomes"
                    if success_rate is not None
                    else "No completed task observations"
                ),
                status=(
                    "unavailable"
                    if success_rate is None
                    else "danger"
                    if success_rate < WORKER_SUCCESS_DANGER_PCT
                    else "warning"
                    if success_rate < WORKER_SUCCESS_WARNING_PCT
                    else "good"
                ),
                sparkline=_sum_metric_sparkline(outcomes),
            ),
            TrendDomainKpi(
                id="worker_p95_duration",
                label="Task Duration (p95)",
                value=p95_s.summary.latest if p95_s and p95_s.summary else None,
                unit="ms",
                context=(
                    f"Median (p50): {round(p50_s.summary.latest, 1)} ms"
                    if p50_s and p50_s.summary and p50_s.summary.latest is not None
                    else "95th percentile execution time"
                ),
                status=(
                    "unavailable"
                    if not p95_s or not p95_s.summary or p95_s.summary.latest is None
                    else "neutral"
                ),
                sparkline=_downsample_sparkline(p95_s.points) if p95_s else [],
            ),
            TrendDomainKpi(
                id="worker_notifications",
                label="Notifications Delivered",
                value=(
                    notif_ok_s.summary.total
                    if notif_ok_s and notif_ok_s.summary
                    else None
                ),
                unit="count",
                context=(
                    f"{round(notif_fail_total):,} failed deliveries in last {range_param}"
                    if notif_fail_total > 0
                    else f"No delivery failures in last {range_param}"
                ),
                status=(
                    "warning"
                    if notif_fail_total > 0
                    else "unavailable"
                    if not notif_ok_s
                    or not notif_ok_s.summary
                    or notif_ok_s.summary.total is None
                    else "good"
                ),
                sparkline=_downsample_sparkline(notif_ok_s.points)
                if notif_ok_s
                else [],
            ),
        ]

    if group == "api":
        reqs = by_id.get("api_requests_by_endpoint")
        status_m = by_id.get("http_status_rates")
        latency = by_id.get("request_latency")

        req_rate = reqs.summary.headline_value if reqs and reqs.summary else None
        req_total = reqs.summary.secondary_value if reqs and reqs.summary else None

        s2xx = (
            next((s for s in status_m.series if "2xx" in s.name.lower()), None)
            if status_m
            else None
        )
        s5xx = (
            next((s for s in status_m.series if "5xx" in s.name.lower()), None)
            if status_m
            else None
        )
        p95_s = (
            next((s for s in latency.series if "p95" in s.name.lower()), None)
            if latency
            else None
        )
        p50_s = (
            next((s for s in latency.series if "p50" in s.name.lower()), None)
            if latency
            else None
        )

        err5xx_avg = s5xx.summary.average if s5xx and s5xx.summary else None
        return [
            TrendDomainKpi(
                id="api_throughput",
                label="API Request Rate",
                value=req_rate,
                unit="req/min",
                context=(
                    f"{round(req_total):,} requests in last {range_param}"
                    if req_total is not None
                    else "Requests across all API routes"
                ),
                status="unavailable" if req_rate is None else "neutral",
                sparkline=_sum_metric_sparkline(reqs),
            ),
            TrendDomainKpi(
                id="api_success_rate",
                label="2xx Success Share",
                value=s2xx.summary.average if s2xx and s2xx.summary else None,
                unit="%",
                context="Average share of successful responses",
                status=(
                    "unavailable"
                    if not s2xx or not s2xx.summary or s2xx.summary.average is None
                    else "good"
                    if s2xx.summary.average >= API_SUCCESS_GOOD_PCT
                    else "warning"
                ),
                sparkline=_downsample_sparkline(s2xx.points) if s2xx else [],
            ),
            TrendDomainKpi(
                id="api_5xx_rate",
                label="5xx Server Error Share",
                value=err5xx_avg,
                unit="%",
                context=(
                    f"Peak: {round(s5xx.summary.max, 2)}%"
                    if s5xx and s5xx.summary and s5xx.summary.max is not None
                    else "No request observations"
                ),
                status=(
                    "unavailable"
                    if err5xx_avg is None
                    else "danger"
                    if err5xx_avg >= API_5XX_DANGER_PCT
                    else "warning"
                    if err5xx_avg > 0
                    else "good"
                ),
                sparkline=_downsample_sparkline(s5xx.points) if s5xx else [],
            ),
            TrendDomainKpi(
                id="api_p95_latency",
                label="API Response Time (p95)",
                value=p95_s.summary.latest if p95_s and p95_s.summary else None,
                unit="ms",
                context=(
                    f"Median (p50): {round(p50_s.summary.latest, 1)} ms"
                    if p50_s and p50_s.summary and p50_s.summary.latest is not None
                    else "95th percentile response time"
                ),
                status=(
                    "unavailable"
                    if not p95_s or not p95_s.summary or p95_s.summary.latest is None
                    else "neutral"
                ),
                sparkline=_downsample_sparkline(p95_s.points) if p95_s else [],
            ),
        ]

    # group == "provider"
    checks_m = by_id.get("provider_checks_volume")
    err_rate_m = by_id.get("provider_error_rate")
    total_checks = sum(
        p.checks_total for p in provider_health if p.checks_total is not None
    )
    total_errors = sum(
        p.errors_total for p in provider_health if p.errors_total is not None
    )
    overall_err_pct = (
        round((total_errors / total_checks) * 100.0, 2) if total_checks > 0 else None
    )
    degraded_count = sum(1 for p in provider_health if p.status == "degraded")
    active_providers = sum(
        1 for p in provider_health if (p.checks_total or 0) > 0 or p.active_targets > 0
    )

    return [
        TrendDomainKpi(
            id="provider_checks_rate",
            label="Provider Checks",
            value=(
                checks_m.summary.headline_value
                if checks_m and checks_m.summary
                else None
            ),
            unit="checks/min",
            context=f"{round(total_checks):,} checks in last {range_param}"
            if total_checks > 0
            else "No provider checks recorded",
            status=(
                "unavailable"
                if not checks_m
                or not checks_m.summary
                or checks_m.summary.headline_value is None
                else "neutral"
            ),
            sparkline=_sum_metric_sparkline(checks_m),
        ),
        TrendDomainKpi(
            id="provider_error_rate",
            label="Overall Provider Error Rate",
            value=overall_err_pct,
            unit="%",
            context=(
                f"{round(total_errors):,} errors across {round(total_checks):,} checks"
                if overall_err_pct is not None
                else "No check observations"
            ),
            status=(
                "unavailable"
                if overall_err_pct is None
                else "danger"
                if overall_err_pct >= PROVIDER_DEGRADED_ERROR_RATE_PCT
                else "warning"
                if overall_err_pct > 1.0
                else "good"
            ),
            sparkline=_sum_metric_sparkline(err_rate_m),
        ),
        TrendDomainKpi(
            id="provider_active_count",
            label="Active Booking Providers",
            value=float(active_providers),
            unit="count",
            context=f"of {len(provider_health)} configured providers",
            status="neutral",
            sparkline=[],
        ),
        TrendDomainKpi(
            id="provider_degraded_count",
            label="Providers Needing Attention",
            value=float(degraded_count),
            unit="count",
            context=(
                "Elevated error rate or overdue targets"
                if degraded_count > 0
                else "All monitored providers healthy"
            ),
            status="warning" if degraded_count > 0 else "good",
            sparkline=[],
        ),
    ]


async def get_admin_trends(
    group: str = "usage",
    range_param: str = "24h",
    endpoint_filter: Optional[str] = None,
    task_name_filter: Optional[str] = None,
    provider_filter: Optional[str] = None,
    *,
    provider_names: Optional[dict[str, str]] = None,
    provider_options: Optional[list[AdminProviderOption]] = None,
    provider_target_counts: Optional[dict[int, tuple[int, int]]] = None,
) -> AdminTrendsResponse:
    """
    Fetch historical trend series, summaries, KPIs, and provider rollups.
    """
    norm_group = (
        group.lower() if group in ("usage", "api", "worker", "provider") else "usage"
    )
    resolved_options = list(provider_options or [])
    resolved_targets = dict(provider_target_counts or {})

    if backend_config.runtime_mode == RuntimeMode.STANDALONE:
        duration, step, _ = _parse_step_and_range(range_param)
        end = dt.datetime.now(tz=dt.timezone.utc)
        standalone_health = (
            _build_provider_health(
                provider_options=resolved_options,
                provider_target_counts=resolved_targets,
                provider_checks_metric=None,
                provider_errors_metric=None,
                monitoring_available=False,
                provider_names=provider_names,
            )
            if norm_group == "provider"
            else []
        )
        return AdminTrendsResponse(
            group=norm_group,
            range=range_param,
            step_seconds=step,
            start_time=end - dt.timedelta(seconds=duration),
            end_time=end,
            available=False,
            metrics=[],
            kpis=[],
            provider_health=standalone_health,
            available_providers=resolved_options,
            error_message="Historical trends are disabled in standalone mode",
        )

    cache_key = f"{norm_group}:{range_param}:{endpoint_filter}:{task_name_filter}:{provider_filter}"
    now = time.monotonic()
    if cache_key in _TRENDS_CACHE:
        cached_time, cached_resp = _TRENDS_CACHE[cache_key]
        if now - cached_time < CACHE_TTL_SECONDS:
            return cached_resp

    duration_sec, step_sec, step_str = _parse_step_and_range(range_param)
    interval_label = {"15m": "15 minutes", "1h": "hour", "1d": "day"}[step_str]
    end_dt = dt.datetime.now(tz=dt.timezone.utc)
    start_dt = end_dt - dt.timedelta(seconds=duration_sec)
    start_ts = start_dt.timestamp()
    end_ts = end_dt.timestamp()

    metrics: list[TrendMetric] = []
    failure_counts: dict[str, dict[str, float]] = {}

    try:
        async with asyncio.timeout(8), httpx2.AsyncClient() as client:
            if norm_group == "usage":
                try:
                    res = await _query_prometheus_range(
                        client,
                        backend_config.prometheus_url,
                        "max(camply_registered_users_total)",
                        start_ts,
                        end_ts,
                        step_sec,
                    )
                    metrics.append(
                        _finalize_metric(
                            metric_id="registered_users",
                            title="Total Registered Users",
                            description="Number of registered users at each point in time.",
                            unit="users",
                            chart_type="line",
                            series=_matrix_to_series(res, "Registered Users"),
                            step_seconds=step_sec,
                            range_param=range_param,
                            kind="gauge",
                            tier="primary",
                            layout="wide",
                        )
                    )
                except (ValueError, KeyError) as e:
                    logger.debug("Failed query for registered_users", error=str(e))

                try:
                    res_active = await _query_prometheus_range(
                        client,
                        backend_config.prometheus_url,
                        "max(camply_active_scans)",
                        start_ts,
                        end_ts,
                        step_sec,
                    )
                    res_eligible = await _query_prometheus_range(
                        client,
                        backend_config.prometheus_url,
                        "max(camply_eligible_scans)",
                        start_ts,
                        end_ts,
                        step_sec,
                    )
                    series = _matrix_to_series(
                        res_active, "Scans Set to Active"
                    ) + _matrix_to_series(res_eligible, "Scans Eligible for Checks")
                    metrics.append(
                        _finalize_metric(
                            metric_id="scan_activity",
                            title="Active Settings and Check Eligibility",
                            description="Active includes suspended owners. Eligible means active with owner scanning access enabled.",
                            unit="scans",
                            chart_type="line",
                            series=series,
                            step_seconds=step_sec,
                            range_param=range_param,
                            kind="gauge",
                            tier="primary",
                            layout="standard",
                        )
                    )
                except (ValueError, KeyError) as e:
                    logger.debug("Failed query for scan_activity", error=str(e))

                try:
                    res_targets = await _query_prometheus_range(
                        client,
                        backend_config.prometheus_url,
                        "max(camply_total_unique_targets)",
                        start_ts,
                        end_ts,
                        step_sec,
                    )
                    res_elig_targets = await _query_prometheus_range(
                        client,
                        backend_config.prometheus_url,
                        "max(camply_eligible_targets)",
                        start_ts,
                        end_ts,
                        step_sec,
                    )
                    series = _matrix_to_series(
                        res_targets, "Total Targets"
                    ) + _matrix_to_series(
                        res_elig_targets, "Targets Eligible for Checks"
                    )
                    metrics.append(
                        _finalize_metric(
                            metric_id="polling_demand",
                            title="Shared Availability Targets",
                            description="All shared targets compared with targets that have at least one scan eligible for checks.",
                            unit="targets",
                            chart_type="line",
                            series=series,
                            step_seconds=step_sec,
                            range_param=range_param,
                            kind="gauge",
                            tier="primary",
                            layout="standard",
                        )
                    )
                except (ValueError, KeyError) as e:
                    logger.debug("Failed query for polling_demand", error=str(e))

                try:
                    res = await _query_prometheus_range(
                        client,
                        backend_config.prometheus_url,
                        f"sum(rate(camply_total_search_requests[{step_str}])) * 60",
                        start_ts,
                        end_ts,
                        step_sec,
                    )
                    metrics.append(
                        _finalize_metric(
                            metric_id="search_throughput",
                            title="Campground Search Requests",
                            description="Campground and recreation area search requests per minute.",
                            unit="req/min",
                            chart_type="line",
                            series=_matrix_to_series(res, "Search Requests"),
                            step_seconds=step_sec,
                            range_param=range_param,
                            kind="rate",
                            tier="primary",
                            layout="wide",
                        )
                    )
                except (ValueError, KeyError) as e:
                    logger.debug("Failed query for search_throughput", error=str(e))

                try:
                    res = await _query_prometheus_range(
                        client,
                        backend_config.prometheus_url,
                        f"sum(increase(camply_users_created_total[{step_str}]))",
                        start_ts,
                        end_ts,
                        step_sec,
                    )
                    metrics.append(
                        _finalize_metric(
                            metric_id="new_users",
                            title="New User Registrations",
                            description=f"Estimated registrations in the preceding {interval_label}.",
                            unit="users",
                            chart_type="bar",
                            series=_matrix_to_series(res, "New Users"),
                            step_seconds=step_sec,
                            range_param=range_param,
                            kind="bucket_count",
                            tier="secondary",
                            layout="standard",
                        )
                    )
                except (ValueError, KeyError) as e:
                    logger.debug("Failed query for new_users", error=str(e))

                try:
                    res = await _query_prometheus_range(
                        client,
                        backend_config.prometheus_url,
                        f"sum(increase(camply_scans_created_total[{step_str}]))",
                        start_ts,
                        end_ts,
                        step_sec,
                    )
                    metrics.append(
                        _finalize_metric(
                            metric_id="scans_created",
                            title="Scans Created",
                            description=f"Estimated saved scans created in the preceding {interval_label}.",
                            unit="scans",
                            chart_type="bar",
                            series=_matrix_to_series(res, "New Scans"),
                            step_seconds=step_sec,
                            range_param=range_param,
                            kind="bucket_count",
                            tier="secondary",
                            layout="standard",
                        )
                    )
                except (ValueError, KeyError) as e:
                    logger.debug("Failed query for scans_created", error=str(e))

            elif norm_group == "api":
                ep_filter = _promql_label_matcher("endpoint", endpoint_filter)
                try:
                    res = await _query_prometheus_range(
                        client,
                        backend_config.prometheus_url,
                        f"sum(rate(camply_http_requests_total{ep_filter}[{step_str}])) by (endpoint) * 60",
                        start_ts,
                        end_ts,
                        step_sec,
                    )
                    metrics.append(
                        _finalize_metric(
                            metric_id="api_requests_by_endpoint",
                            title="API Requests by Route",
                            description="Requests per minute, grouped by API route.",
                            unit="req/min",
                            chart_type="line",
                            series=_matrix_to_series(
                                res, "Endpoint", label_key="endpoint"
                            ),
                            step_seconds=step_sec,
                            range_param=range_param,
                            kind="rate",
                            tier="primary",
                            layout="wide",
                        )
                    )
                except (ValueError, KeyError) as e:
                    logger.debug(
                        "Failed query for api_requests_by_endpoint", error=str(e)
                    )

                try:
                    res_p50 = await _query_prometheus_range(
                        client,
                        backend_config.prometheus_url,
                        f"histogram_quantile(0.50, sum(rate(camply_http_request_duration_seconds_bucket[{step_str}])) by (le)) * 1000",
                        start_ts,
                        end_ts,
                        step_sec,
                    )
                    res_p95 = await _query_prometheus_range(
                        client,
                        backend_config.prometheus_url,
                        f"histogram_quantile(0.95, sum(rate(camply_http_request_duration_seconds_bucket[{step_str}])) by (le)) * 1000",
                        start_ts,
                        end_ts,
                        step_sec,
                    )
                    res_p99 = await _query_prometheus_range(
                        client,
                        backend_config.prometheus_url,
                        f"histogram_quantile(0.99, sum(rate(camply_http_request_duration_seconds_bucket[{step_str}])) by (le)) * 1000",
                        start_ts,
                        end_ts,
                        step_sec,
                    )
                    series = (
                        _matrix_to_series(res_p50, "Median (p50)")
                        + _matrix_to_series(res_p95, "95th Percentile (p95)")
                        + _matrix_to_series(res_p99, "99th Percentile (p99)")
                    )
                    metrics.append(
                        _finalize_metric(
                            metric_id="request_latency",
                            title="API Response Time",
                            description="Estimated response times: 50%, 95%, and 99% of requests finish within the corresponding value.",
                            unit="ms",
                            chart_type="line",
                            series=series,
                            step_seconds=step_sec,
                            range_param=range_param,
                            kind="quantile",
                            tier="primary",
                            layout="standard",
                        )
                    )
                except (ValueError, KeyError) as e:
                    logger.debug("Failed query for request_latency", error=str(e))

                try:
                    res_2xx = await _query_prometheus_range(
                        client,
                        backend_config.prometheus_url,
                        f'sum(rate(camply_http_requests_total{{status=~"2.."}}[{step_str}])) / sum(rate(camply_http_requests_total[{step_str}])) * 100',
                        start_ts,
                        end_ts,
                        step_sec,
                    )
                    res_4xx = await _query_prometheus_range(
                        client,
                        backend_config.prometheus_url,
                        f'sum(rate(camply_http_requests_total{{status=~"4.."}}[{step_str}])) / sum(rate(camply_http_requests_total[{step_str}])) * 100',
                        start_ts,
                        end_ts,
                        step_sec,
                    )
                    res_5xx = await _query_prometheus_range(
                        client,
                        backend_config.prometheus_url,
                        f'sum(rate(camply_http_requests_total{{status=~"5.."}}[{step_str}])) / sum(rate(camply_http_requests_total[{step_str}])) * 100',
                        start_ts,
                        end_ts,
                        step_sec,
                    )
                    series = (
                        _matrix_to_series(res_2xx, "Successful Responses (2xx)")
                        + _matrix_to_series(res_4xx, "Client Errors (4xx)")
                        + _matrix_to_series(res_5xx, "Server Errors (5xx)")
                    )
                    metrics.append(
                        _finalize_metric(
                            metric_id="http_status_rates",
                            title="API Response Status",
                            description="Share of responses: 2xx success, 4xx client errors, and 5xx server errors. Redirects (3xx) are not shown.",
                            unit="%",
                            chart_type="line",
                            series=series,
                            step_seconds=step_sec,
                            range_param=range_param,
                            kind="ratio",
                            tier="primary",
                            layout="standard",
                        )
                    )
                except (ValueError, KeyError) as e:
                    logger.debug("Failed query for http_status_rates", error=str(e))

                try:
                    res = await _query_prometheus_range(
                        client,
                        backend_config.prometheus_url,
                        f'sum(rate(camply_http_requests_total{{status=~"5.."}}[{step_str}])) by (endpoint) * 60',
                        start_ts,
                        end_ts,
                        step_sec,
                    )
                    metrics.append(
                        _finalize_metric(
                            metric_id="server_errors_by_endpoint",
                            title="Server Errors (5xx) by Endpoint",
                            description="HTTP 5xx error rate per minute broken down by route.",
                            unit="errors/min",
                            chart_type="line",
                            series=_matrix_to_series(
                                res, "Endpoint", label_key="endpoint"
                            ),
                            step_seconds=step_sec,
                            range_param=range_param,
                            kind="rate",
                            tier="secondary",
                            layout="wide",
                            anomaly_threshold=0.0,
                        )
                    )
                except (ValueError, KeyError) as e:
                    logger.debug(
                        "Failed query for server_errors_by_endpoint", error=str(e)
                    )

            elif norm_group == "worker":
                task_filter = _promql_label_matcher("task_name", task_name_filter)
                try:
                    res = await _query_prometheus_range(
                        client,
                        backend_config.prometheus_url,
                        f"sum(rate(camply_application_outcomes_total[{step_str}])) by (outcome) * 60",
                        start_ts,
                        end_ts,
                        step_sec,
                    )
                    metrics.append(
                        _finalize_metric(
                            metric_id="application_outcomes",
                            title="Task Results",
                            description="Results per minute: success, error, skipped (no work needed), or retrying (another attempt planned).",
                            unit="outcomes/min",
                            chart_type="line",
                            series=_matrix_to_series(
                                res, "Outcome", label_key="outcome"
                            ),
                            step_seconds=step_sec,
                            range_param=range_param,
                            kind="rate",
                            tier="primary",
                            layout="wide",
                        )
                    )
                except (ValueError, KeyError) as e:
                    logger.debug("Failed query for application_outcomes", error=str(e))

                try:
                    res_stored = await _query_prometheus_range(
                        client,
                        backend_config.prometheus_url,
                        f"sum(rate(camply_scan_results_stored_total[{step_str}])) * 60",
                        start_ts,
                        end_ts,
                        step_sec,
                    )
                    res_notif_ok = await _query_prometheus_range(
                        client,
                        backend_config.prometheus_url,
                        f'sum(rate(camply_notification_outcomes_total{{outcome="success"}}[{step_str}])) * 60',
                        start_ts,
                        end_ts,
                        step_sec,
                    )
                    if not any(item.get("values") for item in res_notif_ok):
                        res_notif_ok = await _query_prometheus_range(
                            client,
                            backend_config.prometheus_url,
                            f"sum(rate(camply_notifications_sent_total[{step_str}])) * 60",
                            start_ts,
                            end_ts,
                            step_sec,
                        )
                    res_notif_err = await _query_prometheus_range(
                        client,
                        backend_config.prometheus_url,
                        f'sum(rate(camply_notification_outcomes_total{{outcome="error"}}[{step_str}])) * 60',
                        start_ts,
                        end_ts,
                        step_sec,
                    )
                    series = (
                        _matrix_to_series(res_stored, "Campsite Results Saved")
                        + _matrix_to_series(res_notif_ok, "Notifications Delivered")
                        + _matrix_to_series(res_notif_err, "Notification Failures")
                    )
                    metrics.append(
                        _finalize_metric(
                            metric_id="results_and_notifications",
                            title="Campsite Results and Notifications",
                            description="Campsite availability records saved, notifications delivered, and delivery failures per minute.",
                            unit="events/min",
                            chart_type="line",
                            series=series,
                            step_seconds=step_sec,
                            range_param=range_param,
                            kind="rate",
                            tier="primary",
                            layout="wide",
                        )
                    )
                except (ValueError, KeyError) as e:
                    logger.debug(
                        "Failed query for results_and_notifications", error=str(e)
                    )

                try:
                    res_p50 = await _query_prometheus_range(
                        client,
                        backend_config.prometheus_url,
                        f"histogram_quantile(0.50, sum(rate(camply_celery_task_duration_seconds_bucket[{step_str}])) by (le)) * 1000",
                        start_ts,
                        end_ts,
                        step_sec,
                    )
                    res_p95 = await _query_prometheus_range(
                        client,
                        backend_config.prometheus_url,
                        f"histogram_quantile(0.95, sum(rate(camply_celery_task_duration_seconds_bucket[{step_str}])) by (le)) * 1000",
                        start_ts,
                        end_ts,
                        step_sec,
                    )
                    res_p99 = await _query_prometheus_range(
                        client,
                        backend_config.prometheus_url,
                        f"histogram_quantile(0.99, sum(rate(camply_celery_task_duration_seconds_bucket[{step_str}])) by (le)) * 1000",
                        start_ts,
                        end_ts,
                        step_sec,
                    )
                    series = (
                        _matrix_to_series(res_p50, "Median (p50)")
                        + _matrix_to_series(res_p95, "95th Percentile (p95)")
                        + _matrix_to_series(res_p99, "99th Percentile (p99)")
                    )
                    metrics.append(
                        _finalize_metric(
                            metric_id="task_duration",
                            title="Task Execution Time",
                            description="Estimated execution times: 50%, 95%, and 99% of tasks finish within the corresponding value.",
                            unit="ms",
                            chart_type="line",
                            series=series,
                            step_seconds=step_sec,
                            range_param=range_param,
                            kind="quantile",
                            tier="primary",
                            layout="standard",
                        )
                    )
                except (ValueError, KeyError) as e:
                    logger.debug("Failed query for task_duration", error=str(e))

                try:
                    res = await _query_prometheus_range(
                        client,
                        backend_config.prometheus_url,
                        f"sum(rate(camply_targets_checked_total[{step_str}])) * 60",
                        start_ts,
                        end_ts,
                        step_sec,
                    )
                    metrics.append(
                        _finalize_metric(
                            metric_id="targets_checked",
                            title="Availability Checks Performed",
                            description="Actual shared-target availability checks performed per minute.",
                            unit="checks/min",
                            chart_type="line",
                            series=_matrix_to_series(res, "Availability Checks"),
                            step_seconds=step_sec,
                            range_param=range_param,
                            kind="rate",
                            tier="primary",
                            layout="standard",
                        )
                    )
                except (ValueError, KeyError) as e:
                    logger.debug("Failed query for targets_checked", error=str(e))

                # Tier 2 Secondary Diagnostics
                try:
                    res = await _query_prometheus_range(
                        client,
                        backend_config.prometheus_url,
                        f"sum(rate(camply_celery_tasks_total{task_filter}[{step_str}])) by (task_name) * 60",
                        start_ts,
                        end_ts,
                        step_sec,
                    )
                    metrics.append(
                        _finalize_metric(
                            metric_id="tasks_executed_per_min",
                            title="Task Executions by Type",
                            description="Tasks executed per minute, grouped by worker task name.",
                            unit="tasks/min",
                            chart_type="line",
                            series=_matrix_to_series(
                                res, "Task", label_key="task_name"
                            ),
                            step_seconds=step_sec,
                            range_param=range_param,
                            kind="rate",
                            tier="secondary",
                            layout="wide",
                        )
                    )
                except (ValueError, KeyError) as e:
                    logger.debug(
                        "Failed query for tasks_executed_per_min", error=str(e)
                    )

                try:
                    res_success = await _query_prometheus_range(
                        client,
                        backend_config.prometheus_url,
                        f'sum(rate(camply_celery_tasks_total{{status="success"}}[{step_str}])) / sum(rate(camply_celery_tasks_total[{step_str}])) * 100',
                        start_ts,
                        end_ts,
                        step_sec,
                    )
                    res_fail = await _query_prometheus_range(
                        client,
                        backend_config.prometheus_url,
                        f'sum(rate(camply_celery_tasks_total{{status="failure"}}[{step_str}])) / sum(rate(camply_celery_tasks_total[{step_str}])) * 100',
                        start_ts,
                        end_ts,
                        step_sec,
                    )
                    res_retry = await _query_prometheus_range(
                        client,
                        backend_config.prometheus_url,
                        f'sum(rate(camply_celery_tasks_total{{status="retry"}}[{step_str}])) / sum(rate(camply_celery_tasks_total[{step_str}])) * 100',
                        start_ts,
                        end_ts,
                        step_sec,
                    )
                    series = (
                        _matrix_to_series(res_success, "Successful")
                        + _matrix_to_series(res_fail, "Failed")
                        + _matrix_to_series(res_retry, "Retrying")
                    )
                    metrics.append(
                        _finalize_metric(
                            metric_id="task_success_failure_rate",
                            title="Task Completion Status",
                            description="Share of task attempts that succeed, fail, or retry. Retries are separate from failures; a successful execution may still skip unnecessary work.",
                            unit="%",
                            chart_type="line",
                            series=series,
                            step_seconds=step_sec,
                            range_param=range_param,
                            kind="ratio",
                            tier="secondary",
                            layout="standard",
                            anomaly_threshold=0.0,
                            anomaly_series_name="Failed",
                        )
                    )
                except (ValueError, KeyError) as e:
                    logger.debug(
                        "Failed query for task_success_failure_rate", error=str(e)
                    )

                try:
                    res_disc = await _query_prometheus_range(
                        client,
                        backend_config.prometheus_url,
                        f"sum(rate(camply_targets_discovered_total[{step_str}])) * 60",
                        start_ts,
                        end_ts,
                        step_sec,
                    )
                    res_enq = await _query_prometheus_range(
                        client,
                        backend_config.prometheus_url,
                        f"sum(rate(camply_targets_enqueued_total[{step_str}])) * 60",
                        start_ts,
                        end_ts,
                        step_sec,
                    )
                    series = _matrix_to_series(
                        res_disc, "Targets Ready for Checks"
                    ) + _matrix_to_series(res_enq, "Checks Added to Queue")
                    metrics.append(
                        _finalize_metric(
                            metric_id="discovery_vs_enqueued",
                            title="Targets Ready and Checks Queued",
                            description="Targets found ready by the scheduler and checks added to the queue per minute.",
                            unit="targets/min",
                            chart_type="line",
                            series=series,
                            step_seconds=step_sec,
                            range_param=range_param,
                            kind="rate",
                            tier="secondary",
                            layout="standard",
                        )
                    )
                except (ValueError, KeyError) as e:
                    logger.debug("Failed query for discovery_vs_enqueued", error=str(e))

                try:
                    res_acq = await _query_prometheus_range(
                        client,
                        backend_config.prometheus_url,
                        f'sum(rate(camply_lock_contention_total{{outcome="acquired"}}[{step_str}])) / sum(rate(camply_lock_contention_total[{step_str}])) * 100',
                        start_ts,
                        end_ts,
                        step_sec,
                    )
                    res_skip = await _query_prometheus_range(
                        client,
                        backend_config.prometheus_url,
                        f'sum(rate(camply_lock_contention_total{{outcome="skipped"}}[{step_str}])) / sum(rate(camply_lock_contention_total[{step_str}])) * 100',
                        start_ts,
                        end_ts,
                        step_sec,
                    )
                    series = _matrix_to_series(
                        res_acq, "Lock Acquired"
                    ) + _matrix_to_series(res_skip, "Lock Unavailable")
                    metrics.append(
                        _finalize_metric(
                            metric_id="lock_contention",
                            title="Duplicate Check Prevention",
                            description="Share of lock attempts acquired or skipped. A lock prevents workers from checking the same target at once.",
                            unit="%",
                            chart_type="line",
                            series=series,
                            step_seconds=step_sec,
                            range_param=range_param,
                            kind="ratio",
                            tier="secondary",
                            layout="standard",
                        )
                    )
                except (ValueError, KeyError) as e:
                    logger.debug("Failed query for lock_contention", error=str(e))

            elif norm_group == "provider":
                p_filter = _promql_label_matcher("provider", provider_filter)
                try:
                    res = await _query_prometheus_range(
                        client,
                        backend_config.prometheus_url,
                        f"sum(rate(camply_provider_checks_total{p_filter}[{step_str}])) by (provider, status) * 60",
                        start_ts,
                        end_ts,
                        step_sec,
                    )
                    metrics.append(
                        _finalize_metric(
                            metric_id="provider_checks_volume",
                            title="Booking Provider Checks",
                            description="Availability checks per minute, grouped by booking provider and result.",
                            unit="checks/min",
                            chart_type="line",
                            series=_matrix_to_series(
                                res,
                                "Provider Checks",
                                label_key="provider",
                                provider_names=provider_names,
                            ),
                            step_seconds=step_sec,
                            range_param=range_param,
                            kind="rate",
                            tier="primary",
                            layout="wide",
                        )
                    )
                except (ValueError, KeyError) as e:
                    logger.debug(
                        "Failed query for provider_checks_volume", error=str(e)
                    )

                try:
                    res = await _query_prometheus_range(
                        client,
                        backend_config.prometheus_url,
                        f"(sum(rate(camply_campground_api_errors_total{p_filter}[{step_str}])) by (provider) or (sum(rate(camply_provider_checks_total{p_filter}[{step_str}])) by (provider) * 0)) / sum(rate(camply_provider_checks_total{p_filter}[{step_str}])) by (provider) * 100",
                        start_ts,
                        end_ts,
                        step_sec,
                    )
                    metrics.append(
                        _finalize_metric(
                            metric_id="provider_error_rate",
                            title="Booking Provider Error Percentage",
                            description="Provider errors divided by provider check attempts, grouped by booking provider.",
                            unit="%",
                            chart_type="line",
                            series=_matrix_to_series(
                                res,
                                "Error Rate (%)",
                                label_key="provider",
                                provider_names=provider_names,
                            ),
                            step_seconds=step_sec,
                            range_param=range_param,
                            kind="ratio",
                            tier="primary",
                            layout="wide",
                            anomaly_threshold=PROVIDER_DEGRADED_ERROR_RATE_PCT,
                        )
                    )
                except (ValueError, KeyError) as e:
                    logger.debug("Failed query for provider_error_rate", error=str(e))

                try:
                    res = await _query_prometheus_range(
                        client,
                        backend_config.prometheus_url,
                        f"(sum(rate(camply_campground_api_errors_total{p_filter}[{step_str}])) by (provider) or (sum(rate(camply_provider_checks_total{p_filter}[{step_str}])) by (provider) * 0)) * 60",
                        start_ts,
                        end_ts,
                        step_sec,
                    )
                    metrics.append(
                        _finalize_metric(
                            metric_id="provider_errors",
                            title="Booking Provider Errors",
                            description="Errors per minute when contacting each booking provider.",
                            unit="errors/min",
                            chart_type="line",
                            series=_matrix_to_series(
                                res,
                                "Provider",
                                label_key="provider",
                                provider_names=provider_names,
                            ),
                            step_seconds=step_sec,
                            range_param=range_param,
                            kind="rate",
                            tier="secondary",
                            layout="wide",
                            anomaly_threshold=0.0,
                        )
                    )
                except (ValueError, KeyError) as e:
                    logger.debug("Failed query for provider_errors", error=str(e))

                failure_counts = await _query_provider_failure_counts(
                    client, duration_sec
                )

        provider_health: list[ProviderHealthItem] = []
        if norm_group == "provider":
            by_id = {m.metric_id: m for m in metrics}
            provider_health = _build_provider_health(
                provider_options=resolved_options,
                provider_target_counts=resolved_targets,
                provider_checks_metric=by_id.get("provider_checks_volume"),
                provider_errors_metric=by_id.get("provider_errors"),
                monitoring_available=True,
                provider_names=provider_names,
                failure_counts=failure_counts,
            )

        kpis = _build_domain_kpis(norm_group, metrics, range_param, provider_health)

        response = AdminTrendsResponse(
            group=norm_group,
            range=range_param,
            step_seconds=step_sec,
            start_time=start_dt,
            end_time=end_dt,
            timezone="UTC",
            last_successful_at=end_dt,
            available=True,
            error_message=None,
            kpis=kpis,
            provider_health=provider_health,
            available_providers=resolved_options,
            metrics=metrics,
        )
        _TRENDS_CACHE[cache_key] = (now, response)
        return response

    except (
        httpx2.RequestError,
        httpx2.HTTPStatusError,
        ValueError,
        TimeoutError,
    ) as exc:
        logger.warning(
            "Prometheus trends service unavailable",
            url=backend_config.prometheus_url,
            error=str(exc),
        )
        previous = _TRENDS_CACHE.get(cache_key)
        last_success = previous[1] if previous else None
        fallback_health = (
            last_success.provider_health
            if last_success and last_success.provider_health
            else _build_provider_health(
                provider_options=resolved_options,
                provider_target_counts=resolved_targets,
                provider_checks_metric=None,
                provider_errors_metric=None,
                monitoring_available=False,
                provider_names=provider_names,
            )
            if norm_group == "provider"
            else []
        )
        return AdminTrendsResponse(
            group=norm_group,
            range=range_param,
            step_seconds=step_sec,
            start_time=start_dt,
            end_time=end_dt,
            timezone="UTC",
            last_successful_at=last_success.last_successful_at
            if last_success
            else None,
            available=False,
            error_message=f"Prometheus service unreachable at {backend_config.prometheus_url}: {exc}",
            kpis=last_success.kpis if last_success else [],
            provider_health=fallback_health,
            available_providers=resolved_options,
            metrics=last_success.metrics if last_success else [],
        )
