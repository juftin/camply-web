import {
  AlertTriangle,
  LineChart as LineChartIcon,
  RefreshCw,
} from "lucide-react";
import { AdminKpiStrip } from "@/components/admin/AdminKpiStrip";
import { AdminProviderHealthTable } from "@/components/admin/AdminProviderHealthTable";
import { AdminSecondaryDiagnostics } from "@/components/admin/AdminSecondaryDiagnostics";
import { AdminChartCard } from "@/components/admin/charts/AdminChartCard";
import { Button } from "@/components/ui/button";
import { useAdminTrends } from "@/hooks/useAdmin";
import { useAdminLocation } from "@/hooks/useAdminLocation";
import { cn } from "@/lib/utils";
import type { TrendMetric } from "@/lib/structs";

interface AdminTrendsPanelProps {
  group: "usage" | "api" | "worker" | "provider";
  title?: string;
  description?: string;
  endpoint?: string;
  task_name?: string;
  provider?: string;
}

/**
 * Reusable embedded trends panel powered by the tiered AdminChartCard
 * primitives. Kept for compatibility while `/admin/metrics` serves as the
 * dedicated full-width observability workspace.
 */
export function AdminTrendsPanel({
  group,
  title,
  description,
  endpoint,
  task_name,
  provider,
}: AdminTrendsPanelProps) {
  const { params, update } = useAdminLocation();
  const rangeParam = params.get(`${group}_range`) ?? params.get("range");
  const range: "24h" | "7d" | "30d" =
    rangeParam === "7d" || rangeParam === "30d" ? rangeParam : "24h";

  const { data, isLoading, error, refetch, isFetching } = useAdminTrends({
    group,
    range,
    endpoint,
    task_name,
    provider,
  });

  const timeZone = Intl.DateTimeFormat().resolvedOptions().timeZone;
  const metrics: TrendMetric[] = data?.metrics ?? [];
  const kpis = data?.kpis ?? [];
  const providerHealth = data?.provider_health ?? [];
  const primaryMetrics = metrics.filter((m) => m.tier !== "secondary");
  const secondaryMetrics = metrics.filter((m) => m.tier === "secondary");

  const defaultTitle = {
    usage: "Usage trends",
    api: "API trends",
    worker: "Worker trends",
    provider: "Booking provider trends",
  }[group];

  return (
    <div className="space-y-5">
      <div className="flex flex-col gap-3 rounded-xl border border-border bg-muted/30 p-3.5 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <div className="flex items-center gap-2 text-sm font-semibold text-foreground">
            <LineChartIcon
              className="h-4 w-4 text-primary"
              aria-hidden="true"
            />
            {title || defaultTitle}
          </div>
          {description && (
            <p className="mt-0.5 text-xs text-muted-foreground">
              {description}
            </p>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <span className="text-xs text-muted-foreground">{timeZone}</span>
          <div
            className="inline-flex rounded-lg border border-border bg-background p-0.5"
            role="group"
            aria-label="Time range"
          >
            {(["24h", "7d", "30d"] as const).map((r) => (
              <button
                key={r}
                type="button"
                onClick={() =>
                  update({ [`${group}_range`]: r === "24h" ? null : r })
                }
                aria-pressed={range === r}
                className={cn(
                  "rounded-md px-2.5 py-1 text-xs font-medium transition-colors",
                  range === r
                    ? "bg-primary text-primary-foreground"
                    : "text-muted-foreground hover:text-foreground",
                )}
              >
                {r}
              </button>
            ))}
          </div>
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => refetch()}
            disabled={isFetching}
            className="h-8 gap-1.5"
          >
            <RefreshCw
              className={cn("h-3.5 w-3.5", isFetching && "animate-spin")}
              aria-hidden="true"
            />
            Refresh
          </Button>
        </div>
      </div>

      {isLoading && !data ? (
        <div className="h-64 animate-pulse rounded-xl border border-border bg-muted/40" />
      ) : error ? (
        <div
          role="alert"
          className="rounded-xl border border-destructive/40 bg-destructive/5 p-4 text-sm text-destructive"
        >
          Failed to load trends:{" "}
          {error instanceof Error ? error.message : String(error)}
        </div>
      ) : (
        <div className="space-y-5">
          {data && !data.available && (
            <div
              role="status"
              className="flex items-start gap-2.5 rounded-xl border border-amber-500/40 bg-amber-500/10 p-4 text-sm"
            >
              <AlertTriangle
                className="mt-0.5 h-4 w-4 shrink-0 text-amber-700 dark:text-amber-300"
                aria-hidden="true"
              />
              <div>
                <p className="font-medium text-foreground">
                  {metrics.length > 0
                    ? "Showing cached trends while monitoring is unavailable"
                    : "Historical trends are unavailable"}
                </p>
                {data.error_message && (
                  <p className="mt-0.5 text-xs text-muted-foreground">
                    {data.error_message}
                  </p>
                )}
              </div>
            </div>
          )}

          {kpis.length > 0 && <AdminKpiStrip kpis={kpis} />}

          {group === "provider" && providerHealth.length > 0 && (
            <AdminProviderHealthTable
              items={providerHealth}
              rangeLabel={range}
            />
          )}

          {primaryMetrics.length > 0 && (
            <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
              {primaryMetrics.map((metric) => (
                <AdminChartCard
                  key={metric.metric_id}
                  metric={metric}
                  domain={group}
                  range={range}
                />
              ))}
            </div>
          )}

          {secondaryMetrics.length > 0 && (
            <AdminSecondaryDiagnostics
              metrics={secondaryMetrics}
              renderMetric={(metric) => (
                <AdminChartCard
                  key={metric.metric_id}
                  metric={metric}
                  domain={group}
                  range={range}
                />
              )}
            />
          )}
        </div>
      )}
    </div>
  );
}
