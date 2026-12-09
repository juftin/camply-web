import { useState, type ReactNode } from "react";
import { AlertTriangle, ChevronDown, ChevronRight } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import type { TrendMetric } from "@/lib/structs";

interface AdminSecondaryDiagnosticsProps {
  metrics: TrendMetric[];
  renderMetric: (metric: TrendMetric) => ReactNode;
  defaultOpen?: boolean;
}

/**
 * Collapsible Tier 2 secondary diagnostics container. Keeps the disclosure bar
 * separate from the expanded chart grid so secondary cards never nest inside
 * another bordered container.
 */
export function AdminSecondaryDiagnostics({
  metrics,
  renderMetric,
  defaultOpen = false,
}: AdminSecondaryDiagnosticsProps) {
  const [open, setOpen] = useState(defaultOpen);

  if (metrics.length === 0) return null;

  const anomalyCount = metrics.filter((m) => m.has_anomaly).length;

  return (
    <section aria-label="Secondary diagnostics" className="space-y-4">
      <button
        type="button"
        onClick={() => setOpen((prev) => !prev)}
        aria-expanded={open}
        className="flex w-full items-center justify-between gap-3 rounded-xl border border-border bg-muted/20 px-4 py-3.5 text-left transition-colors hover:bg-muted/40 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
      >
        <div className="flex min-w-0 items-center gap-2.5">
          {open ? (
            <ChevronDown className="h-4 w-4 shrink-0 text-muted-foreground" />
          ) : (
            <ChevronRight className="h-4 w-4 shrink-0 text-muted-foreground" />
          )}
          <span className="text-sm font-semibold text-foreground">
            Secondary diagnostics
          </span>
          <Badge
            variant="secondary"
            className="whitespace-nowrap tabular-nums text-[11px]"
          >
            {metrics.length} {metrics.length === 1 ? "chart" : "charts"}
          </Badge>
          {anomalyCount > 0 && (
            <Badge
              variant="outline"
              className="gap-1 whitespace-nowrap border-amber-500/40 bg-amber-500/10 text-amber-800 dark:text-amber-300 text-[11px]"
            >
              <AlertTriangle className="h-3 w-3 shrink-0" aria-hidden="true" />
              Attention ({anomalyCount})
            </Badge>
          )}
        </div>
        <span className="shrink-0 text-xs text-muted-foreground">
          {open ? "Hide" : "Show"}
        </span>
      </button>

      {open && (
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
          {metrics.map((metric) => renderMetric(metric))}
        </div>
      )}
    </section>
  );
}
