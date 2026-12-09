import { useState } from "react";
import { ChevronDown, ChevronUp, Focus } from "lucide-react";
import { cn } from "@/lib/utils";
import { formatMetricValue } from "./chartPalette";

export interface ChartLegendItem {
  dataKey: string;
  label: string;
  color: string;
  latest?: number | null;
  rankScore: number;
}

interface AdminChartLegendProps {
  items: ChartLegendItem[];
  visibleKeys: Set<string>;
  unit?: string;
  onToggleSeries: (dataKey: string) => void;
  onIsolateSeries: (dataKey: string) => void;
  onShowAll: () => void;
  defaultCap?: number;
}

/**
 * External interactive chart legend rendered outside ResponsiveContainer so
 * high-cardinality series never compress the plot canvas. Supports click-toggle,
 * single-series isolation, "Show all" reset, and top-6 capping with "+N more".
 */
export function AdminChartLegend({
  items,
  visibleKeys,
  unit,
  onToggleSeries,
  onIsolateSeries,
  onShowAll,
  defaultCap = 6,
}: AdminChartLegendProps) {
  const [expanded, setExpanded] = useState(false);

  if (items.length === 0) return null;

  const hasOverflow = items.length > defaultCap;
  const shownItems =
    hasOverflow && !expanded ? items.slice(0, defaultCap) : items;
  const hiddenCount = items.length - shownItems.length;
  const isFiltered = visibleKeys.size < items.length;

  return (
    <div className="mt-3 space-y-2 border-t border-border/60 pt-2.5">
      <div
        className="flex flex-wrap items-center gap-1.5"
        role="group"
        aria-label="Chart series legend"
      >
        {shownItems.map((item) => {
          const isVisible = visibleKeys.has(item.dataKey);
          const isIsolated =
            isVisible && visibleKeys.size === 1 && items.length > 1;
          return (
            <div
              key={item.dataKey}
              className={cn(
                "inline-flex items-center rounded-md border text-xs transition-colors",
                isVisible
                  ? "border-border bg-muted/40 text-foreground"
                  : "border-border/50 bg-transparent text-muted-foreground opacity-60",
                isIsolated && "border-primary/60 bg-primary/10",
              )}
            >
              <button
                type="button"
                onClick={() => onToggleSeries(item.dataKey)}
                onDoubleClick={() => onIsolateSeries(item.dataKey)}
                aria-pressed={isVisible}
                title={
                  items.length > 1
                    ? `${item.label} — click to toggle, double-click to isolate`
                    : item.label
                }
                className="inline-flex items-center gap-1.5 px-2 py-1 text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              >
                <span
                  className="h-2.5 w-2.5 shrink-0 rounded-full"
                  style={{
                    backgroundColor: isVisible ? item.color : "transparent",
                    border: `2px solid ${item.color}`,
                  }}
                  aria-hidden="true"
                />
                <span className="max-w-[180px] truncate font-medium">
                  {item.label}
                </span>
                {item.latest != null && (
                  <span className="text-[11px] text-muted-foreground tabular-nums">
                    {formatMetricValue(item.latest, unit)}
                  </span>
                )}
              </button>

              {items.length > 1 && (
                <button
                  type="button"
                  onClick={() => onIsolateSeries(item.dataKey)}
                  aria-label={`Isolate ${item.label}`}
                  title={`Only show ${item.label}`}
                  className="border-l border-border/60 px-1.5 py-1 text-muted-foreground hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                >
                  <Focus className="h-3 w-3" aria-hidden="true" />
                </button>
              )}
            </div>
          );
        })}

        {hasOverflow && (
          <button
            type="button"
            onClick={() => setExpanded((prev) => !prev)}
            className="inline-flex items-center gap-1 rounded-md border border-dashed border-border px-2 py-1 text-xs font-medium text-muted-foreground hover:bg-muted/60 hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            {expanded ? (
              <>
                <ChevronUp className="h-3.5 w-3.5" aria-hidden="true" />
                Show fewer
              </>
            ) : (
              <>
                <ChevronDown className="h-3.5 w-3.5" aria-hidden="true" />+
                {hiddenCount} more
              </>
            )}
          </button>
        )}

        {isFiltered && (
          <button
            type="button"
            onClick={onShowAll}
            className="ml-auto text-xs font-medium text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            Show all ({items.length})
          </button>
        )}
      </div>
    </div>
  );
}
