import type { TrendSeries } from "@/lib/structs";
import { taskLabel } from "@/components/admin/labels";

export const CHART_SERIES_COLORS = [
  "var(--chart-1)",
  "var(--chart-2)",
  "var(--chart-3)",
  "var(--chart-4)",
  "var(--chart-5)",
  "var(--chart-6)",
  "var(--chart-7)",
  "var(--chart-8)",
] as const;

export const UNIT_DISPLAY_LABELS: Record<string, string> = {
  "req/s": "req / sec",
  "req/min": "req / min",
  "errors/s": "errors / sec",
  "errors/min": "errors / min",
  "tasks/min": "tasks / min",
  "outcomes/min": "outcomes / min",
  "targets/min": "targets / min",
  "events/min": "events / min",
  "checks/min": "checks / min",
  ms: "ms",
  "%": "%",
  users: "users",
  scans: "scans",
  targets: "targets",
  count: "count",
  ratio: "ratio",
};

/**
 * Resolve a theme-aware series color, prioritizing semantic colors for
 * outcome/status series so success, warning, and failure read consistently.
 */
export function resolveSeriesColor(
  series: TrendSeries,
  displayLabel: string,
  index: number,
): string {
  const lower = `${displayLabel} ${series.name}`.toLowerCase();
  const statusLabel = (
    series.labels?.outcome ??
    series.labels?.status ??
    ""
  ).toLowerCase();

  if (
    statusLabel === "error" ||
    statusLabel === "failure" ||
    lower.includes("5xx") ||
    lower.includes("failed") ||
    lower.includes("failure") ||
    lower.includes("error")
  ) {
    return "var(--chart-danger)";
  }
  if (
    statusLabel === "retrying" ||
    lower.includes("retrying") ||
    lower.includes("4xx") ||
    lower.includes("unavailable") ||
    lower.includes("overdue")
  ) {
    return "var(--chart-warning)";
  }
  if (
    statusLabel === "success" ||
    lower.includes("2xx") ||
    lower.includes("successful") ||
    lower.includes("delivered") ||
    lower.includes("lock acquired") ||
    lower.includes("eligible")
  ) {
    return "var(--chart-success)";
  }
  if (statusLabel === "skipped" || lower.includes("skipped")) {
    return "var(--chart-8)";
  }

  return CHART_SERIES_COLORS[index % CHART_SERIES_COLORS.length];
}

/**
 * Build a readable display label for a Prometheus trend series using
 * database-resolved provider names and friendly task labels.
 */
export function resolveSeriesLabel(series: TrendSeries): string {
  const labels = series.labels ?? {};
  if (labels.task_name) return taskLabel(labels.task_name);
  if (labels.provider_name) {
    return labels.status
      ? `${labels.provider_name} · ${labels.status}`
      : labels.provider_name;
  }
  if (labels.provider) {
    const provider =
      labels.provider === "recreation_dot_gov" || labels.provider === "1"
        ? "Recreation.gov"
        : labels.provider;
    return labels.status ? `${provider} · ${labels.status}` : provider;
  }
  const suffix = Object.entries(labels)
    .filter(([key]) => key !== "__name__")
    .map(([key, value]) => `${key}=${value}`)
    .join(", ");
  return suffix && series.name.endsWith(` (${suffix})`)
    ? series.name.slice(0, -suffix.length - 3)
    : series.name;
}

/** Disambiguate duplicate display labels across multi-instance series. */
export function buildSeriesDisplayLabels(seriesList: TrendSeries[]): string[] {
  const labels = seriesList.map(resolveSeriesLabel);
  return labels.map((label, index) => {
    const matchingIndices = labels
      .map((l, i) => (l === label ? i : -1))
      .filter((i) => i !== -1);
    if (matchingIndices.length <= 1) return label;

    const currentSeries = seriesList[index];
    const instances = matchingIndices.map(
      (i) => seriesList[i].labels?.instance,
    );
    const uniqueInstances = new Set(instances.filter(Boolean));
    const currentInstance = currentSeries.labels?.instance;
    if (uniqueInstances.size === matchingIndices.length && currentInstance) {
      return `${label} · ${currentInstance}`;
    }

    const workerOrPid =
      currentSeries.labels?.worker ?? currentSeries.labels?.pid;
    if (workerOrPid) {
      return `${label} · worker ${workerOrPid}`;
    }

    const rank = matchingIndices.indexOf(index) + 1;
    return `${label} · source ${rank}`;
  });
}

/** Format a human-scale metric number with unit awareness. */
export function formatMetricValue(
  value: number | null | undefined,
  unit?: string,
): string {
  if (value == null || !Number.isFinite(value)) return "Unavailable";

  if (unit === "ms") {
    if (Math.abs(value) >= 1000) {
      return `${(value / 1000).toLocaleString(undefined, {
        maximumFractionDigits: 2,
      })} s`;
    }
    return `${value.toLocaleString(undefined, {
      maximumFractionDigits: value < 10 ? 1 : 0,
    })} ms`;
  }

  if (unit === "%") {
    return `${value.toLocaleString(undefined, {
      maximumFractionDigits: value < 10 ? 2 : 1,
    })}%`;
  }

  if (unit === "ratio") {
    return `${value.toLocaleString(undefined, {
      maximumFractionDigits: 2,
    })}×`;
  }

  const abs = Math.abs(value);
  if (abs >= 100_000) {
    return value.toLocaleString(undefined, {
      notation: "compact",
      maximumFractionDigits: 1,
    });
  }
  if (Number.isInteger(value)) {
    return value.toLocaleString();
  }
  if (abs >= 100) {
    return value.toLocaleString(undefined, { maximumFractionDigits: 1 });
  }
  if (abs >= 1) {
    return value.toLocaleString(undefined, { maximumFractionDigits: 2 });
  }
  return value.toLocaleString(undefined, { maximumFractionDigits: 3 });
}

/** Format a value paired with its short display unit when not already embedded. */
export function formatMetricWithUnit(
  value: number | null | undefined,
  unit?: string,
): string {
  if (value == null || !Number.isFinite(value)) return "Unavailable";
  const formatted = formatMetricValue(value, unit);
  if (
    !unit ||
    unit === "ms" ||
    unit === "%" ||
    unit === "ratio" ||
    unit === "count"
  ) {
    return formatted;
  }
  const shortUnit = UNIT_DISPLAY_LABELS[unit] ?? unit;
  return `${formatted} ${shortUnit}`;
}

/** Format compact Y-axis ticks without losing readability. */
export function formatAxisTick(value: number, unit?: string): string {
  if (!Number.isFinite(value)) return "";
  if (unit === "ms" && Math.abs(value) >= 1000) {
    return `${(value / 1000).toLocaleString(undefined, {
      maximumFractionDigits: 1,
    })}s`;
  }
  if (unit === "%") {
    return `${value.toLocaleString(undefined, { maximumFractionDigits: 1 })}%`;
  }
  return value.toLocaleString(undefined, {
    notation: "compact",
    maximumFractionDigits: 1,
  });
}

/** Format a signed delta value for gauge change badges. */
export function formatSignedDelta(
  delta: number | null | undefined,
  unit?: string,
): string | null {
  if (delta == null || !Number.isFinite(delta)) return null;
  const sign = delta > 0 ? "+" : "";
  return `${sign}${formatMetricValue(delta, unit)}`;
}
