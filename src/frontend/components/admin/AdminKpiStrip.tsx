import { Area, AreaChart, ResponsiveContainer } from "recharts";
import { cn } from "@/lib/utils";
import {
  formatMetricValue,
  UNIT_DISPLAY_LABELS,
} from "@/components/admin/charts/chartPalette";
import type { TrendDomainKpi } from "@/lib/structs";

const STATUS_DOT_CLASSES: Record<TrendDomainKpi["status"], string> = {
  neutral: "bg-muted-foreground/50",
  good: "bg-emerald-600 dark:bg-emerald-400",
  warning: "bg-amber-600 dark:bg-amber-400",
  danger: "bg-destructive",
  unavailable: "bg-muted-foreground/30",
};

const SPARKLINE_STROKE: Record<TrendDomainKpi["status"], string> = {
  neutral: "var(--chart-1)",
  good: "var(--chart-success)",
  warning: "var(--chart-warning)",
  danger: "var(--chart-danger)",
  unavailable: "var(--chart-8)",
};

interface AdminKpiStripProps {
  kpis: TrendDomainKpi[];
  className?: string;
}

/**
 * Responsive 2–4 column KPI summary strip displaying pre-computed headline
 * metrics with tabular numerals, semantic status dots, honest Unavailable states,
 * and optional compact sparklines when real time-series data exists.
 */
export function AdminKpiStrip({ kpis, className }: AdminKpiStripProps) {
  if (kpis.length === 0) return null;

  const gridCols =
    kpis.length === 2
      ? "sm:grid-cols-2"
      : kpis.length === 3
        ? "sm:grid-cols-3"
        : "sm:grid-cols-2 xl:grid-cols-4";

  return (
    <div
      className={cn("grid grid-cols-1 gap-4", gridCols, className)}
      role="region"
      aria-label="Key metrics summary"
    >
      {kpis.map((kpi) => {
        const points = (kpi.sparkline ?? [])
          .map((value, idx) => ({ idx, value }))
          .filter((pt) => pt.value !== null && Number.isFinite(pt.value));
        const hasSparkline = points.length >= 2 && kpi.value !== null;
        const unavailable = kpi.value == null || kpi.status === "unavailable";
        const strokeColor = SPARKLINE_STROKE[kpi.status];

        return (
          <div
            key={kpi.id}
            className="flex flex-col justify-between gap-2 rounded-xl border bg-card p-4"
          >
            <div className="flex items-center justify-between gap-2">
              <span className="text-xs font-medium text-muted-foreground">
                {kpi.label}
              </span>
              <span
                className={cn(
                  "h-2 w-2 shrink-0 rounded-full",
                  STATUS_DOT_CLASSES[kpi.status],
                )}
                aria-hidden="true"
              />
            </div>

            <div className="flex items-end justify-between gap-2">
              <div className="min-w-0 flex-1">
                {unavailable ? (
                  <div className="text-base font-semibold text-muted-foreground tabular-nums">
                    Unavailable
                  </div>
                ) : (
                  <div className="flex flex-wrap items-baseline gap-x-1.5 gap-y-0.5 tabular-nums">
                    <span className="text-2xl font-bold tracking-tight whitespace-nowrap">
                      {formatMetricValue(kpi.value, kpi.unit)}
                    </span>
                    {kpi.unit &&
                      kpi.unit !== "ms" &&
                      kpi.unit !== "%" &&
                      kpi.unit !== "ratio" &&
                      kpi.unit !== "count" && (
                        <span className="text-xs font-medium text-muted-foreground whitespace-nowrap">
                          {UNIT_DISPLAY_LABELS[kpi.unit] ?? kpi.unit}
                        </span>
                      )}
                  </div>
                )}
              </div>

              {hasSparkline && (
                <div className="h-9 w-20 shrink-0" aria-hidden="true">
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart
                      data={(kpi.sparkline ?? []).map((value, idx) => ({
                        idx,
                        value,
                      }))}
                      margin={{ top: 2, right: 0, left: 0, bottom: 2 }}
                    >
                      <Area
                        type="monotone"
                        dataKey="value"
                        stroke={strokeColor}
                        strokeWidth={1.75}
                        fill={strokeColor}
                        fillOpacity={0.14}
                        connectNulls={false}
                        isAnimationActive={false}
                        dot={false}
                      />
                    </AreaChart>
                  </ResponsiveContainer>
                </div>
              )}
            </div>

            {kpi.context && (
              <p className="text-xs text-muted-foreground">{kpi.context}</p>
            )}
          </div>
        );
      })}
    </div>
  );
}
