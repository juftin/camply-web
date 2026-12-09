import { useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  BarChart2,
  Maximize2,
  Table as TableIcon,
} from "lucide-react";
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
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import type { TrendMetric } from "@/lib/structs";
import { AdminChartFocusDialog } from "./AdminChartFocusDialog";
import { AdminChartLegend } from "./AdminChartLegend";
import { AdminChartTooltip } from "./AdminChartTooltip";
import {
  formatAxisTimestamp,
  formatChartFullTimestamp,
  prepareMetricSeries,
} from "./chartData";
import {
  UNIT_DISPLAY_LABELS,
  formatAxisTick,
  formatMetricValue,
  formatMetricWithUnit,
  formatSignedDelta,
} from "./chartPalette";

interface AdminChartCardProps {
  metric: TrendMetric;
  domain: "usage" | "api" | "worker" | "provider";
  range: "24h" | "7d" | "30d";
  className?: string;
}

function formatSecondarySummary(
  label: string,
  value: number,
  unit: string,
): string {
  const lower = label.toLowerCase();
  if (lower.startsWith("change")) {
    return formatSignedDelta(value, unit) ?? formatMetricValue(value, unit);
  }
  if (lower.startsWith("total")) {
    return Math.round(value).toLocaleString();
  }
  return formatMetricWithUnit(value, unit);
}

/**
 * Spacious Tier 1 / Tier 2 admin observability chart card with inline headline
 * summary stats, synchronized cross-chart hover (`syncId`), external interactive
 * legend, per-chart accessible Table toggle, and Focus modal expansion.
 */
export function AdminChartCard({
  metric,
  domain,
  range,
  className,
}: AdminChartCardProps) {
  const [viewMode, setViewMode] = useState<"chart" | "table">("chart");
  const [focusOpen, setFocusOpen] = useState(false);

  const { prepared, legendItems, tooltipMeta, rows, defaultVisibleKeys } =
    useMemo(() => prepareMetricSeries(metric), [metric]);

  const seriesSignature = useMemo(
    () => prepared.map((item) => `${item.dataKey}:${item.label}`).join("|"),
    [prepared],
  );

  const [visibleKeys, setVisibleKeys] = useState<Set<string>>(
    () => new Set(defaultVisibleKeys),
  );

  useEffect(() => {
    setVisibleKeys(new Set(defaultVisibleKeys));
  }, [seriesSignature, defaultVisibleKeys]);

  const handleToggleSeries = (dataKey: string) => {
    setVisibleKeys((prev) => {
      const next = new Set(prev);
      if (next.has(dataKey)) {
        if (next.size > 1) {
          next.delete(dataKey);
        }
      } else {
        next.add(dataKey);
      }
      return next;
    });
  };

  const handleIsolateSeries = (dataKey: string) => {
    setVisibleKeys((prev) => {
      if (prev.size === 1 && prev.has(dataKey)) {
        return new Set(prepared.map((item) => item.dataKey));
      }
      return new Set([dataKey]);
    });
  };

  const handleShowAll = () => {
    setVisibleKeys(new Set(prepared.map((item) => item.dataKey)));
  };

  const isWide = metric.layout === "wide";
  const xTickInterval = rows.length > 6 ? Math.ceil(rows.length / 6) - 1 : 0;
  const unitLabel = UNIT_DISPLAY_LABELS[metric.unit] ?? metric.unit;
  const visiblePrepared = prepared.filter((item) =>
    visibleKeys.has(item.dataKey),
  );
  const syncId = `admin-trends-${domain}`;
  const hasNumericPoints = useMemo(
    () =>
      rows.some((row) =>
        visiblePrepared.some((item) => {
          const val = row[item.dataKey];
          return typeof val === "number" && Number.isFinite(val);
        }),
      ),
    [rows, visiblePrepared],
  );

  const hasHeadline =
    metric.summary != null && metric.summary.headline_value != null;
  const hasSecondary =
    metric.summary != null &&
    metric.summary.secondary_label != null &&
    metric.summary.secondary_value != null;

  return (
    <article
      className={cn(
        "flex flex-col rounded-xl border border-border bg-card p-5",
        isWide && "lg:col-span-2",
        className,
      )}
      aria-label={metric.title}
    >
      {/* Header row */}
      <div className="space-y-1.5">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div className="flex min-w-0 flex-1 flex-wrap items-center gap-2">
            <h3 className="text-base font-semibold tracking-tight text-foreground">
              {metric.title}
            </h3>
            <Badge
              variant="outline"
              className="font-mono text-[11px] font-normal"
            >
              {unitLabel}
            </Badge>
            {metric.has_anomaly && (
              <Badge
                variant="outline"
                className="gap-1 border-amber-500/40 bg-amber-500/10 text-amber-800 dark:text-amber-300 text-[11px]"
              >
                <AlertTriangle className="h-3 w-3" aria-hidden="true" />
                Attention
              </Badge>
            )}
          </div>

          {/* Per-chart controls: Chart/Table toggle + Focus expand */}
          <div className="flex shrink-0 items-center gap-1.5">
            <div
              className="inline-flex rounded-lg border border-border bg-muted/40 p-0.5"
              role="group"
              aria-label={`${metric.title} display mode`}
            >
              <button
                type="button"
                onClick={() => setViewMode("chart")}
                aria-pressed={viewMode === "chart"}
                className={cn(
                  "inline-flex items-center gap-1 rounded-md px-2 py-1 text-xs font-medium transition-colors",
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
                  "inline-flex items-center gap-1 rounded-md px-2 py-1 text-xs font-medium transition-colors",
                  viewMode === "table"
                    ? "bg-background text-foreground shadow-xs"
                    : "text-muted-foreground hover:text-foreground",
                )}
              >
                <TableIcon className="h-3.5 w-3.5" aria-hidden="true" />
                Table
              </button>
            </div>

            <Button
              type="button"
              variant="ghost"
              size="icon"
              className="h-8 w-8 text-muted-foreground hover:text-foreground"
              onClick={() => setFocusOpen(true)}
              aria-label={`Expand ${metric.title}`}
              title="Inspect in focus view"
            >
              <Maximize2 className="h-4 w-4" aria-hidden="true" />
            </Button>
          </div>
        </div>
        <p className="text-xs text-muted-foreground">{metric.description}</p>
      </div>

      {/* Inline headline summary strip */}
      <div className="mt-3 mb-4 flex flex-wrap items-baseline gap-x-5 gap-y-1 border-b border-border/60 pb-3">
        <div className="flex items-baseline gap-2">
          <span className="text-xs text-muted-foreground">
            {metric.summary?.headline_label ?? "Latest"}
          </span>
          <span
            className={cn(
              "text-xl font-bold tracking-tight tabular-nums",
              !hasHeadline && "text-sm font-medium text-muted-foreground",
            )}
          >
            {hasHeadline && metric.summary
              ? formatMetricWithUnit(metric.summary.headline_value, metric.unit)
              : "No data"}
          </span>
        </div>

        {hasSecondary &&
          metric.summary?.secondary_label &&
          metric.summary.secondary_value != null && (
            <div className="flex items-baseline gap-1.5 text-xs">
              <span className="text-muted-foreground">
                {metric.summary.secondary_label}:
              </span>
              <span className="font-semibold text-foreground tabular-nums">
                {formatSecondarySummary(
                  metric.summary.secondary_label,
                  metric.summary.secondary_value,
                  metric.unit,
                )}
              </span>
            </div>
          )}
      </div>

      {/* Plot canvas or accessible per-chart Table */}
      {rows.length === 0 ? (
        <div
          className={cn(
            "flex items-center justify-center rounded-lg border border-dashed border-border text-sm text-muted-foreground",
            isWide ? "h-80" : "h-72",
          )}
        >
          No measurements recorded in this period.
        </div>
      ) : viewMode === "chart" ? (
        !hasNumericPoints ? (
          <div
            className={cn(
              "flex items-center justify-center rounded-lg border border-dashed border-border text-sm text-muted-foreground",
              isWide ? "h-80" : "h-72",
            )}
          >
            No measurements recorded in this period.
          </div>
        ) : (
          <>
            <div className={cn("w-full", isWide ? "h-80" : "h-72")}>
              <ResponsiveContainer width="100%" height="100%">
                {metric.chart_type === "bar" ? (
                  <BarChart
                    data={rows}
                    syncId={syncId}
                    margin={{ top: 6, right: 12, left: 0, bottom: 2 }}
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
                      width={52}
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
                    syncId={syncId}
                    margin={{ top: 6, right: 12, left: 0, bottom: 2 }}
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
                      width={52}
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
              onToggleSeries={handleToggleSeries}
              onIsolateSeries={handleIsolateSeries}
              onShowAll={handleShowAll}
            />
          </>
        )
      ) : (
        <div
          className={cn(
            "overflow-auto rounded-lg border border-border",
            isWide ? "max-h-80" : "max-h-72",
          )}
        >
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

      <AdminChartFocusDialog
        open={focusOpen}
        onOpenChange={setFocusOpen}
        metric={metric}
        range={range}
        prepared={prepared}
        rows={rows}
        visibleKeys={visibleKeys}
        onToggleSeries={handleToggleSeries}
        onIsolateSeries={handleIsolateSeries}
        onShowAll={handleShowAll}
      />
    </article>
  );
}
