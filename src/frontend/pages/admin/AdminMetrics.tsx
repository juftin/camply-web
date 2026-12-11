import { Navigate } from "react-router-dom";
import {
  AlertTriangle,
  Clock,
  Cpu,
  Globe,
  RefreshCw,
  Server,
  TrendingUp,
} from "lucide-react";
import { AdminPageHeader } from "@/components/admin/AdminShell";
import { AdminKpiStrip } from "@/components/admin/AdminKpiStrip";
import { AdminProviderHealthTable } from "@/components/admin/AdminProviderHealthTable";
import { AdminSecondaryDiagnostics } from "@/components/admin/AdminSecondaryDiagnostics";
import { AdminChartCard } from "@/components/admin/charts/AdminChartCard";
import { Button } from "@/components/ui/button";
import { useAdminOverview, useAdminTrends } from "@/hooks/useAdmin";
import { useAdminLocation } from "@/hooks/useAdminLocation";
import { cn } from "@/lib/utils";
import type { TrendMetric } from "@/lib/structs";

type MetricsDomain = "usage" | "worker" | "api" | "provider";
type MetricsRange = "24h" | "7d" | "30d";

const DOMAIN_TABS: Array<{
  id: MetricsDomain;
  label: string;
  description: string;
  icon: typeof TrendingUp;
}> = [
  {
    id: "worker",
    label: "Worker & Notifications",
    description:
      "Task outcomes, notification deliveries, check volume, and execution time",
    icon: Cpu,
  },
  {
    id: "provider",
    label: "Booking Providers",
    description:
      "Per-provider availability checks, error percentages, and target health",
    icon: Globe,
  },
  {
    id: "api",
    label: "API Performance",
    description:
      "Route request rates, response latency percentiles, and HTTP status mix",
    icon: Server,
  },
  {
    id: "usage",
    label: "Usage & Growth",
    description:
      "Users, active vs. eligible scans, shared targets, and search demand",
    icon: TrendingUp,
  },
];

const RANGE_OPTIONS: Array<{ value: MetricsRange; label: string }> = [
  { value: "24h", label: "24h" },
  { value: "7d", label: "7d" },
  { value: "30d", label: "30d" },
];

function formatStepResolution(stepSeconds: number | undefined): string {
  if (!stepSeconds || stepSeconds <= 0) return "";
  if (stepSeconds >= 86400) return `${Math.round(stepSeconds / 86400)}d step`;
  if (stepSeconds >= 3600) return `${Math.round(stepSeconds / 3600)}h step`;
  return `${Math.max(1, Math.round(stepSeconds / 60))}m step`;
}

function formatFreshness(iso: string | null | undefined): string | null {
  if (!iso) return null;
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return null;
  return date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

export function AdminMetrics() {
  const { params, update } = useAdminLocation();
  const { data: overview } = useAdminOverview();

  const rawDomain = params.get("domain");
  const domain: MetricsDomain =
    rawDomain === "provider" || rawDomain === "api" || rawDomain === "usage"
      ? rawDomain
      : "worker";

  const rawRange = params.get("range");
  const range: MetricsRange =
    rawRange === "7d" || rawRange === "30d" ? rawRange : "24h";

  const providerFilter =
    domain === "provider" ? params.get("provider") || undefined : undefined;
  const endpointFilter =
    domain === "api" ? params.get("endpoint") || undefined : undefined;
  const taskFilter =
    domain === "worker" ? params.get("task_name") || undefined : undefined;

  const { data, isLoading, error, refetch, isFetching } = useAdminTrends({
    group: domain,
    range,
    provider: providerFilter,
    endpoint: endpointFilter,
    task_name: taskFilter,
  });

  const timeZone = Intl.DateTimeFormat().resolvedOptions().timeZone;
  const activeDomainMeta =
    DOMAIN_TABS.find((t) => t.id === domain) ?? DOMAIN_TABS[0];

  const isStandalone =
    overview?.health?.runtime_mode === "standalone" ||
    overview?.health?.historical_trends_enabled === false ||
    Boolean(
      data &&
      !data.available &&
      data.error_message?.toLowerCase().includes("standalone"),
    );

  if (isStandalone) {
    return <Navigate to="/admin/operations" replace />;
  }

  const metrics: TrendMetric[] = data?.metrics ?? [];
  const kpis = data?.kpis ?? [];
  const providerHealth = data?.provider_health ?? [];
  const primaryMetrics = metrics.filter((m) => m.tier !== "secondary");
  const secondaryMetrics = metrics.filter((m) => m.tier === "secondary");
  const hasCharts = metrics.length > 0;
  const stepText = formatStepResolution(data?.step_seconds);
  const updatedText = formatFreshness(data?.last_successful_at);

  const handleDomainChange = (nextDomain: MetricsDomain) => {
    update({
      domain: nextDomain === "worker" ? null : nextDomain,
      provider: nextDomain === "provider" ? (providerFilter ?? null) : null,
      endpoint: nextDomain === "api" ? (endpointFilter ?? null) : null,
      task_name: nextDomain === "worker" ? (taskFilter ?? null) : null,
    });
  };

  const handleRangeChange = (nextRange: MetricsRange) => {
    update({ range: nextRange === "24h" ? null : nextRange });
  };

  const handleProviderSelect = (providerKey: string | null) => {
    update({ provider: providerKey });
  };

  return (
    <div className="space-y-6">
      <AdminPageHeader
        title="Metrics & Trends"
        description={activeDomainMeta.description}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <div
              className="inline-flex rounded-lg border border-border bg-muted/40 p-0.5"
              role="group"
              aria-label="Time range"
            >
              {RANGE_OPTIONS.map((opt) => (
                <button
                  key={opt.value}
                  type="button"
                  onClick={() => handleRangeChange(opt.value)}
                  aria-pressed={range === opt.value}
                  className={cn(
                    "rounded-md px-2.5 py-1 text-xs font-medium transition-colors",
                    range === opt.value
                      ? "bg-background text-foreground shadow-xs"
                      : "text-muted-foreground hover:text-foreground",
                  )}
                >
                  {opt.label}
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
        }
      />

      {/* Unified domain navigation + freshness metadata bar */}
      <div className="flex flex-col gap-3 border-b border-border pb-3 lg:flex-row lg:items-center lg:justify-between">
        <div
          className="flex flex-wrap items-center gap-1.5"
          role="tablist"
          aria-label="Metrics domain"
        >
          {DOMAIN_TABS.map((tab) => {
            const Icon = tab.icon;
            const active = domain === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                role="tab"
                aria-selected={active}
                onClick={() => handleDomainChange(tab.id)}
                className={cn(
                  "inline-flex items-center gap-1.5 rounded-lg px-3 py-2 text-sm font-medium transition-colors",
                  active
                    ? "bg-primary text-primary-foreground"
                    : "text-muted-foreground hover:bg-muted hover:text-foreground",
                )}
              >
                <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                {tab.label}
              </button>
            );
          })}
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground tabular-nums">
          <Clock className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          <span>{timeZone}</span>
          {stepText && (
            <>
              <span aria-hidden="true">·</span>
              <span>{stepText}</span>
            </>
          )}
          {updatedText && (
            <>
              <span aria-hidden="true">·</span>
              <span>Updated {updatedText}</span>
            </>
          )}
        </div>
      </div>

      {/* Loading skeleton */}
      {isLoading && !data ? (
        <div
          className="space-y-5"
          aria-busy="true"
          aria-label="Loading metrics"
        >
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
            {[0, 1, 2, 3].map((idx) => (
              <div
                key={idx}
                className="h-24 animate-pulse rounded-xl border border-border bg-muted/40"
              />
            ))}
          </div>
          <div className="h-96 animate-pulse rounded-xl border border-border bg-muted/40" />
        </div>
      ) : error ? (
        <div
          role="alert"
          className="flex flex-col items-start justify-between gap-4 rounded-xl border border-destructive/40 bg-destructive/5 p-5 sm:flex-row sm:items-center"
        >
          <div className="flex items-start gap-3">
            <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-destructive" />
            <div>
              <h2 className="text-sm font-semibold text-foreground">
                Unable to load historical metrics
              </h2>
              <p className="mt-1 text-xs text-muted-foreground">
                {error instanceof Error ? error.message : String(error)}
              </p>
            </div>
          </div>
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => refetch()}
          >
            Try again
          </Button>
        </div>
      ) : (
        <div className="space-y-6">
          {/* Stale or outage notice */}
          {data && !data.available && (
            <div
              role="status"
              className="flex flex-col items-start justify-between gap-3 rounded-xl border border-amber-500/40 bg-amber-500/10 p-4 text-sm sm:flex-row sm:items-center"
            >
              <div className="flex items-start gap-2.5">
                <AlertTriangle
                  className="mt-0.5 h-4 w-4 shrink-0 text-amber-700 dark:text-amber-300"
                  aria-hidden="true"
                />
                <div>
                  <p className="font-medium text-foreground">
                    {hasCharts
                      ? "Showing cached metrics while Prometheus is unreachable"
                      : "Metrics monitoring is currently unreachable"}
                  </p>
                  {data.error_message && (
                    <p className="mt-0.5 text-xs text-muted-foreground">
                      {data.error_message}
                    </p>
                  )}
                </div>
              </div>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => refetch()}
                className="shrink-0"
              >
                Retry
              </Button>
            </div>
          )}

          {/* Domain headline KPI summary strip */}
          {kpis.length > 0 && <AdminKpiStrip kpis={kpis} />}

          {/* Provider health overview table on Booking Providers domain */}
          {domain === "provider" && providerHealth.length > 0 && (
            <AdminProviderHealthTable
              items={providerHealth}
              selectedProviderKey={providerFilter ?? null}
              onSelectProvider={handleProviderSelect}
              rangeLabel={range}
            />
          )}

          {/* Tier 1 Primary Charts */}
          {primaryMetrics.length > 0 ? (
            <section
              aria-label={`${activeDomainMeta.label} charts`}
              className="grid grid-cols-1 gap-5 lg:grid-cols-2"
            >
              {primaryMetrics.map((metric) => (
                <AdminChartCard
                  key={metric.metric_id}
                  metric={metric}
                  domain={domain}
                  range={range}
                />
              ))}
            </section>
          ) : (
            data?.available && (
              <div className="rounded-xl border border-dashed border-border bg-card p-10 text-center text-sm text-muted-foreground">
                No metric series returned for {activeDomainMeta.label} in the
                selected {range} range.
              </div>
            )
          )}

          {/* Tier 2 Secondary Diagnostics */}
          {secondaryMetrics.length > 0 && (
            <AdminSecondaryDiagnostics
              metrics={secondaryMetrics}
              renderMetric={(metric) => (
                <AdminChartCard
                  key={metric.metric_id}
                  metric={metric}
                  domain={domain}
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
