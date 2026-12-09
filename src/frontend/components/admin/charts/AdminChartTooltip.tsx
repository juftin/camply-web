import { formatChartFullTimestamp } from "./chartData";
import { formatMetricWithUnit } from "./chartPalette";

export interface ChartTooltipSeriesMeta {
  dataKey: string;
  label: string;
  color: string;
}

export interface AdminChartTooltipPayloadItem {
  dataKey?: string | number;
  name?: string;
  value?: number | string | null;
  color?: string;
  payload?: Record<string, unknown>;
}

interface AdminChartTooltipProps {
  active?: boolean;
  label?: string | number;
  payload?: AdminChartTooltipPayloadItem[];
  unit?: string;
  seriesMeta: ChartTooltipSeriesMeta[];
  visibleKeys?: Set<string>;
}

/**
 * Theme-aware Recharts tooltip using semantic popover tokens so light and dark
 * surfaces stay readable with localized timestamps and tabular numbers.
 */
export function AdminChartTooltip({
  active,
  label,
  payload,
  unit,
  seriesMeta,
  visibleKeys,
}: AdminChartTooltipProps) {
  if (!active || !payload || payload.length === 0) return null;

  const row = payload[0]?.payload as
    | Record<string, number | string | null | undefined>
    | undefined;
  const activeSeries = visibleKeys
    ? seriesMeta.filter((s) => visibleKeys.has(s.dataKey))
    : seriesMeta;

  if (activeSeries.length === 0) return null;

  return (
    <div
      className="min-w-[200px] max-w-[320px] rounded-md border border-border bg-popover px-3 py-2 text-xs text-popover-foreground shadow-md"
      role="status"
      aria-live="off"
    >
      <div className="mb-1.5 border-b border-border/70 pb-1 font-medium text-popover-foreground tabular-nums">
        {formatChartFullTimestamp(label)}
      </div>
      <div className="space-y-1">
        {activeSeries.map((series) => {
          const raw = row ? row[series.dataKey] : undefined;
          const numeric =
            typeof raw === "number" && Number.isFinite(raw) ? raw : null;
          return (
            <div
              key={series.dataKey}
              className="flex items-center justify-between gap-3"
            >
              <span className="flex min-w-0 items-center gap-1.5">
                <span
                  className="h-2 w-2 shrink-0 rounded-full"
                  style={{ backgroundColor: series.color }}
                  aria-hidden="true"
                />
                <span className="truncate text-popover-foreground/90">
                  {series.label}
                </span>
              </span>
              <span
                className={
                  numeric == null
                    ? "shrink-0 text-muted-foreground"
                    : "shrink-0 font-semibold tabular-nums text-popover-foreground"
                }
              >
                {numeric == null
                  ? "No measurement"
                  : formatMetricWithUnit(numeric, unit)}
              </span>
            </div>
          );
        })}
      </div>
    </div>
  );
}
