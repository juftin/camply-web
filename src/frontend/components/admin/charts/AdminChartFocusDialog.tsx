import { useMemo, useState } from "react";
import { ArrowUpDown, BarChart2, Table as TableIcon } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Badge } from "@/components/ui/badge";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { cn } from "@/lib/utils";
import type { TrendMetric } from "@/lib/structs";
import { AdminChartLegend } from "./AdminChartLegend";
import { AdminChartTooltip } from "./AdminChartTooltip";
import {
  formatAxisTimestamp,
  formatChartFullTimestamp,
  type ChartDataRow,
  type PreparedChartSeries,
} from "./chartData";
import {
  UNIT_DISPLAY_LABELS,
  formatAxisTick,
  formatMetricValue,
  formatSignedDelta,
} from "./chartPalette";

type SortKey = "label" | "latest" | "average" | "min" | "max" | "totalOrDelta";

interface AdminChartFocusDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  metric: TrendMetric;
  range: "24h" | "7d" | "30d";
  prepared: PreparedChartSeries[];
  rows: ChartDataRow[];
  visibleKeys: Set<string>;
  onToggleSeries: (dataKey: string) => void;
  onIsolateSeries: (dataKey: string) => void;
  onShowAll: () => void;
}

/**
 * Expanded Focus modal for deep inspection of a single admin metric chart:
 * h-[420px] plot canvas, external interactive legend, per-chart Table view,
 * and a sortable per-series summary statistics table.
 */
export function AdminChartFocusDialog({
  open,
  onOpenChange,
  metric,
  range,
  prepared,
  rows,
  visibleKeys,
  onToggleSeries,
  onIsolateSeries,
  onShowAll,
}: AdminChartFocusDialogProps) {
  const [viewMode, setViewMode] = useState<"chart" | "table">("chart");
  const [sortKey, setSortKey] = useState<SortKey>("max");
  const [sortDir, setSortDir] = useState<"asc" | "desc">("desc");

  const legendItems = useMemo(
    () =>
      [...prepared]
        .sort((a, b) => b.rankScore - a.rankScore)
        .map((item) => ({
          dataKey: item.dataKey,
          label: item.label,
          color: item.color,
          latest: item.series.summary?.latest ?? null,
          rankScore: item.rankScore,
        })),
    [prepared],
  );

  const tooltipMeta = useMemo(
    () =>
      prepared.map((item) => ({
        dataKey: item.dataKey,
        label: item.label,
        color: item.color,
      })),
    [prepared],
  );

  const hasDelta = prepared.some((p) => p.series.summary?.delta != null);
  const hasTotal = prepared.some((p) => p.series.summary?.total != null);
  const totalOrDeltaHeader = hasDelta
    ? `Change (${range})`
    : hasTotal
      ? `Total (${range})`
      : "Samples";

  const sortedStats = useMemo(() => {
    const getVal = (item: PreparedChartSeries): number | string => {
      const s = item.series.summary;
      if (sortKey === "label") return item.label.toLowerCase();
      if (sortKey === "latest") return s?.latest ?? Number.NEGATIVE_INFINITY;
      if (sortKey === "average") return s?.average ?? Number.NEGATIVE_INFINITY;
      if (sortKey === "min") return s?.min ?? Number.NEGATIVE_INFINITY;
      if (sortKey === "max") return s?.max ?? Number.NEGATIVE_INFINITY;
      if (hasDelta) return s?.delta ?? Number.NEGATIVE_INFINITY;
      if (hasTotal) return s?.total ?? Number.NEGATIVE_INFINITY;
      return s?.sample_count ?? 0;
    };
    return [...prepared].sort((a, b) => {
      const va = getVal(a);
      const vb = getVal(b);
      if (va === vb) return 0;
      const cmp = va < vb ? -1 : 1;
      return sortDir === "asc" ? cmp : -cmp;
    });
  }, [prepared, sortKey, sortDir, hasDelta, hasTotal]);

  const handleSort = (key: SortKey) => {
    if (sortKey === key) {
      setSortDir((prev) => (prev === "asc" ? "desc" : "asc"));
    } else {
      setSortKey(key);
      setSortDir(key === "label" ? "asc" : "desc");
    }
  };

  const unitLabel = UNIT_DISPLAY_LABELS[metric.unit] ?? metric.unit;
  const xTickInterval = rows.length > 6 ? Math.ceil(rows.length / 6) - 1 : 0;
  const visiblePrepared = prepared.filter((item) =>
    visibleKeys.has(item.dataKey),
  );

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-5xl p-6">
        <DialogHeader>
          <div className="flex flex-wrap items-start justify-between gap-3 pr-8">
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-2">
                <DialogTitle className="text-lg">{metric.title}</DialogTitle>
                <Badge variant="outline" className="font-mono text-[11px]">
                  {unitLabel}
                </Badge>
              </div>
              <DialogDescription className="mt-1">
                {metric.description}
              </DialogDescription>
            </div>

            <div
              className="inline-flex rounded-lg border border-border bg-muted/40 p-0.5"
              role="group"
              aria-label="Focus display mode"
            >
              <button
                type="button"
                onClick={() => setViewMode("chart")}
                aria-pressed={viewMode === "chart"}
                className={cn(
                  "inline-flex items-center gap-1.5 rounded-md px-2.5 py-1 text-xs font-medium transition-colors",
                  viewMode === "chart"
                    ? "bg-background text-foreground shadow-xs"
                    : "text-muted-foreground hover:text-foreground",
                )}
              >
                <BarChart2 className="h-3.5 w-3.5" aria-hidden="true" />
                Chart
              </button>
              <button
                type="button"
                onClick={() => setViewMode("table")}
                aria-pressed={viewMode === "table"}
                className={cn(
                  "inline-flex items-center gap-1.5 rounded-md px-2.5 py-1 text-xs font-medium transition-colors",
                  viewMode === "table"
                    ? "bg-background text-foreground shadow-xs"
                    : "text-muted-foreground hover:text-foreground",
                )}
              >
                <TableIcon className="h-3.5 w-3.5" aria-hidden="true" />
                Table
              </button>
            </div>
          </div>
        </DialogHeader>

        <div className="space-y-5">
          {rows.length === 0 ? (
            <div className="flex h-[320px] items-center justify-center rounded-lg border border-dashed border-border text-sm text-muted-foreground">
              No measurements recorded in this period.
            </div>
          ) : viewMode === "chart" ? (
            <div>
              <div className="h-[420px] w-full">
                <ResponsiveContainer width="100%" height="100%">
                  {metric.chart_type === "bar" ? (
                    <BarChart
                      data={rows}
                      margin={{ top: 8, right: 12, left: 0, bottom: 4 }}
                    >
                      <CartesianGrid
                        strokeDasharray="3 3"
                        stroke="var(--chart-grid)"
                        vertical={false}
                      />
                      <XAxis
                        dataKey="timestamp"
                        tickFormatter={(v) =>
                          formatAxisTimestamp(String(v), range)
                        }
                        tick={{
                          fontSize: 11,
                          fill: "hsl(var(--muted-foreground))",
                        }}
                        axisLine={{ stroke: "hsl(var(--border))" }}
                        tickLine={false}
                        interval={xTickInterval}
                      />
                      <YAxis
                        tickFormatter={(v) =>
                          formatAxisTick(Number(v), metric.unit)
                        }
                        tick={{
                          fontSize: 11,
                          fill: "hsl(var(--muted-foreground))",
                        }}
                        axisLine={false}
                        tickLine={false}
                        width={54}
                      />
                      <Tooltip
                        content={
                          <AdminChartTooltip
                            unit={metric.unit}
                            seriesMeta={tooltipMeta}
                            visibleKeys={visibleKeys}
                          />
                        }
                      />
                      {visiblePrepared.map((item) => (
                        <Bar
                          key={item.dataKey}
                          dataKey={item.dataKey}
                          name={item.label}
                          fill={item.color}
                          radius={[3, 3, 0, 0]}
                          isAnimationActive={false}
                        />
                      ))}
                    </BarChart>
                  ) : (
                    <LineChart
                      data={rows}
                      margin={{ top: 8, right: 12, left: 0, bottom: 4 }}
                    >
                      <CartesianGrid
                        strokeDasharray="3 3"
                        stroke="var(--chart-grid)"
                        vertical={false}
                      />
                      <XAxis
                        dataKey="timestamp"
                        tickFormatter={(v) =>
                          formatAxisTimestamp(String(v), range)
                        }
                        tick={{
                          fontSize: 11,
                          fill: "hsl(var(--muted-foreground))",
                        }}
                        axisLine={{ stroke: "hsl(var(--border))" }}
                        tickLine={false}
                        interval={xTickInterval}
                      />
                      <YAxis
                        tickFormatter={(v) =>
                          formatAxisTick(Number(v), metric.unit)
                        }
                        tick={{
                          fontSize: 11,
                          fill: "hsl(var(--muted-foreground))",
                        }}
                        axisLine={false}
                        tickLine={false}
                        width={54}
                      />
                      <Tooltip
                        content={
                          <AdminChartTooltip
                            unit={metric.unit}
                            seriesMeta={tooltipMeta}
                            visibleKeys={visibleKeys}
                          />
                        }
                      />
                      {visiblePrepared.map((item) => (
                        <Line
                          key={item.dataKey}
                          type="monotone"
                          dataKey={item.dataKey}
                          name={item.label}
                          stroke={item.color}
                          strokeWidth={2}
                          dot={false}
                          activeDot={{ r: 4 }}
                          connectNulls={false}
                          isAnimationActive={false}
                        />
                      ))}
                    </LineChart>
                  )}
                </ResponsiveContainer>
              </div>
              <AdminChartLegend
                items={legendItems}
                visibleKeys={visibleKeys}
                unit={metric.unit}
                onToggleSeries={onToggleSeries}
                onIsolateSeries={onIsolateSeries}
                onShowAll={onShowAll}
                defaultCap={12}
              />
            </div>
          ) : (
            <div className="max-h-[420px] overflow-auto rounded-lg border border-border">
              <table className="w-full text-left text-xs">
                <thead className="sticky top-0 bg-muted/95 backdrop-blur">
                  <tr className="border-b border-border text-muted-foreground">
                    <th className="px-3 py-2 font-medium">Timestamp</th>
                    {visiblePrepared.map((item) => (
                      <th
                        key={item.dataKey}
                        className="px-3 py-2 text-right font-medium"
                      >
                        {item.label}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-border/60">
                  {rows.map((row) => (
                    <tr key={row.timestamp} className="hover:bg-muted/30">
                      <td className="whitespace-nowrap px-3 py-1.5 font-mono text-muted-foreground tabular-nums">
                        {formatChartFullTimestamp(row.timestamp)}
                      </td>
                      {visiblePrepared.map((item) => {
                        const val = row[item.dataKey];
                        const num =
                          typeof val === "number" && Number.isFinite(val)
                            ? val
                            : null;
                        return (
                          <td
                            key={item.dataKey}
                            className={cn(
                              "whitespace-nowrap px-3 py-1.5 text-right tabular-nums",
                              num == null && "text-muted-foreground",
                            )}
                          >
                            {num == null
                              ? "No measurement"
                              : formatMetricValue(num, metric.unit)}
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {/* Sortable per-series summary table */}
          {prepared.length > 0 && (
            <div className="rounded-lg border border-border">
              <div className="border-b border-border bg-muted/30 px-3 py-2 text-xs font-semibold text-foreground">
                Per-series summary ({range})
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-border bg-muted/20 text-muted-foreground">
                      {(
                        [
                          ["label", "Series", "left"],
                          ["latest", "Latest", "right"],
                          ["average", "Average", "right"],
                          ["min", "Min", "right"],
                          ["max", "Max", "right"],
                          ["totalOrDelta", totalOrDeltaHeader, "right"],
                        ] as const
                      ).map(([key, label, align]) => (
                        <th
                          key={key}
                          className={cn(
                            "px-3 py-2 font-medium",
                            align === "right" && "text-right",
                          )}
                        >
                          <button
                            type="button"
                            onClick={() => handleSort(key)}
                            className={cn(
                              "inline-flex items-center gap-1 hover:text-foreground",
                              align === "right" && "ml-auto",
                            )}
                          >
                            {label}
                            <ArrowUpDown className="h-3 w-3 opacity-60" />
                          </button>
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border/60">
                    {sortedStats.map((item) => {
                      const s = item.series.summary;
                      return (
                        <tr key={item.dataKey} className="hover:bg-muted/30">
                          <td className="px-3 py-2 font-medium text-foreground">
                            <span className="inline-flex items-center gap-2">
                              <span
                                className="h-2.5 w-2.5 shrink-0 rounded-full"
                                style={{ backgroundColor: item.color }}
                                aria-hidden="true"
                              />
                              {item.label}
                            </span>
                          </td>
                          <td className="px-3 py-2 text-right tabular-nums">
                            {s?.latest != null
                              ? formatMetricValue(s.latest, metric.unit)
                              : "—"}
                          </td>
                          <td className="px-3 py-2 text-right tabular-nums">
                            {s?.average != null
                              ? formatMetricValue(s.average, metric.unit)
                              : "—"}
                          </td>
                          <td className="px-3 py-2 text-right tabular-nums">
                            {s?.min != null
                              ? formatMetricValue(s.min, metric.unit)
                              : "—"}
                          </td>
                          <td className="px-3 py-2 text-right tabular-nums">
                            {s?.max != null
                              ? formatMetricValue(s.max, metric.unit)
                              : "—"}
                          </td>
                          <td className="px-3 py-2 text-right tabular-nums">
                            {hasDelta
                              ? (formatSignedDelta(s?.delta, metric.unit) ??
                                "—")
                              : hasTotal
                                ? s?.total != null
                                  ? Math.round(s.total).toLocaleString()
                                  : "—"
                                : (s?.sample_count ?? 0).toLocaleString()}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      </DialogContent>
    </Dialog>
  );
}
