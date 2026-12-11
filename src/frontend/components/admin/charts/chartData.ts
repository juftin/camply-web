import type { TrendMetric, TrendSeries } from "@/lib/structs";
import { buildSeriesDisplayLabels, resolveSeriesColor } from "./chartPalette";
import type { ChartLegendItem } from "./AdminChartLegend";
import type { ChartTooltipSeriesMeta } from "./AdminChartTooltip";

export interface PreparedChartSeries {
  dataKey: string;
  label: string;
  color: string;
  series: TrendSeries;
  rankScore: number;
}

export interface ChartDataRow {
  timestamp: string;
  [key: string]: string | number | null;
}

export function formatChartFullTimestamp(
  iso: string | number | undefined,
): string {
  if (iso == null) return "";
  const date = new Date(String(iso));
  if (Number.isNaN(date.getTime())) return String(iso);
  return date.toLocaleString([], {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    timeZoneName: "short",
  });
}

export function formatAxisTimestamp(
  iso: string,
  range: "24h" | "7d" | "30d",
): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  if (range === "24h") {
    return date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  }
  return date.toLocaleDateString([], { month: "short", day: "numeric" });
}

export function prepareMetricSeries(metric: TrendMetric): {
  prepared: PreparedChartSeries[];
  legendItems: ChartLegendItem[];
  tooltipMeta: ChartTooltipSeriesMeta[];
  rows: ChartDataRow[];
  defaultVisibleKeys: Set<string>;
} {
  const rawSeries = metric.series ?? [];
  const labels = buildSeriesDisplayLabels(rawSeries);

  const prepared: PreparedChartSeries[] = rawSeries.map((series, index) => {
    const label = labels[index] ?? series.name;
    const color = resolveSeriesColor(series, label, index);
    const rankScore =
      series.summary?.max ??
      series.summary?.average ??
      series.summary?.latest ??
      0;
    return {
      dataKey: `series_${index}`,
      label,
      color,
      series,
      rankScore,
    };
  });

  // Sort legend items descending by rankScore for high-cardinality capping
  const sortedForLegend = [...prepared].sort(
    (a, b) => b.rankScore - a.rankScore,
  );
  const defaultVisibleKeys = new Set(
    (sortedForLegend.length > 6
      ? sortedForLegend.slice(0, 6)
      : sortedForLegend
    ).map((item) => item.dataKey),
  );

  const legendItems: ChartLegendItem[] = sortedForLegend.map((item) => ({
    dataKey: item.dataKey,
    label: item.label,
    color: item.color,
    latest: item.series.summary?.latest ?? null,
    rankScore: item.rankScore,
  }));

  const tooltipMeta: ChartTooltipSeriesMeta[] = prepared.map((item) => ({
    dataKey: item.dataKey,
    label: item.label,
    color: item.color,
  }));

  const rowMap = new Map<string, ChartDataRow>();
  prepared.forEach((item) => {
    (item.series.points ?? []).forEach((pt) => {
      let row = rowMap.get(pt.timestamp);
      if (!row) {
        row = { timestamp: pt.timestamp };
        rowMap.set(pt.timestamp, row);
      }
      row[item.dataKey] = pt.value;
    });
  });

  const rows = Array.from(rowMap.values()).sort(
    (a, b) => new Date(a.timestamp).getTime() - new Date(b.timestamp).getTime(),
  );

  return {
    prepared,
    legendItems,
    tooltipMeta,
    rows,
    defaultVisibleKeys,
  };
}
