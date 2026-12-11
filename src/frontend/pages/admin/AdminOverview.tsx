import { Link } from "react-router-dom";
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Clock,
  LineChart,
  Mail,
  Radio,
  Server,
  Target,
  Users,
  XCircle,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { AdminPageHeader } from "@/components/admin/AdminShell";
import { isOperationsDegraded } from "@/components/admin/adminNavConfig";
import { AdminKpiStrip } from "@/components/admin/AdminKpiStrip";
import { useAdminOverview } from "@/hooks/useAdmin";
import type { TrendDomainKpi } from "@/lib/structs";

function healthPillBadge(
  tone: "healthy" | "degraded" | "offline" | "neutral",
  label: string,
) {
  if (tone === "healthy") {
    return (
      <Badge variant="success" className="gap-1">
        <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
        {label}
      </Badge>
    );
  }
  if (tone === "offline") {
    return (
      <Badge variant="destructive" className="gap-1">
        <XCircle className="h-3 w-3" aria-hidden="true" />
        {label}
      </Badge>
    );
  }
  if (tone === "degraded") {
    return (
      <Badge variant="warning" className="gap-1">
        <AlertTriangle className="h-3 w-3" aria-hidden="true" />
        {label}
      </Badge>
    );
  }
  return <Badge variant="secondary">{label}</Badge>;
}

function AdminOverviewSkeleton() {
  return (
    <div
      className="space-y-6"
      aria-busy="true"
      aria-label="Loading system overview"
    >
      <AdminPageHeader
        title="System Pulse"
        description="Live service health, items needing attention, and core user and polling totals."
        badge={<Skeleton className="h-5 w-32 rounded-full" />}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Button asChild variant="outline" size="sm">
              <Link to="/admin/operations" className="gap-1.5">
                <Activity className="h-4 w-4" aria-hidden="true" />
                Live Operations
              </Link>
            </Button>
            <Button asChild size="sm">
              <Link to="/admin/metrics" className="gap-1.5">
                <LineChart className="h-4 w-4" aria-hidden="true" />
                Explore Metrics
              </Link>
            </Button>
          </div>
        }
      />

      <section
        aria-label="System health and attention queue"
        className="rounded-xl border bg-card divide-y"
      >
        <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <span className="font-semibold text-foreground mr-1">
              Runtime status:
            </span>
            <Skeleton className="h-5 w-28 rounded-full" />
            <Skeleton className="h-5 w-28 rounded-full" />
            <Skeleton className="h-5 w-28 rounded-full" />
          </div>
          <Link
            to="/admin/operations"
            className="inline-flex items-center gap-1 text-xs font-semibold text-primary-ink underline-offset-4 hover:underline"
          >
            Inspect workers & queue
            <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
          </Link>
        </div>
        <div className="px-4 py-3.5">
          <Skeleton className="h-4 w-64" />
        </div>
      </section>

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
        {[
          { title: "User Scans", icon: Radio },
          { title: "Shared Targets", icon: Target },
          { title: "Users", icon: Users },
        ].map(({ title, icon: Icon }) => (
          <section
            key={title}
            className="flex flex-col justify-between rounded-xl border bg-card p-5"
          >
            <div>
              <h2 className="flex items-center gap-2 text-lg font-semibold">
                <Icon className="h-4 w-4 text-primary" aria-hidden="true" />
                {title}
              </h2>
              <div className="mt-3 flex items-baseline gap-2">
                <Skeleton className="h-9 w-16" />
                <Skeleton className="h-3 w-20" />
              </div>
              <div className="mt-4 divide-y border-t">
                {[0, 1, 2].map((row) => (
                  <div
                    key={row}
                    className="flex items-center justify-between py-2"
                  >
                    <Skeleton className="h-4 w-32" />
                    <Skeleton className="h-4 w-10" />
                  </div>
                ))}
              </div>
            </div>
            <Skeleton className="mt-3 h-3 w-48" />
          </section>
        ))}
      </div>

      <section aria-label="24-Hour Activity Highlights" className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="flex items-center gap-2 text-lg font-semibold">
              <LineChart className="h-4 w-4 text-primary" aria-hidden="true" />
              24-Hour Activity Highlights
            </h2>
            <p className="text-xs text-muted-foreground">
              Recent operational pulse across polling, alerts, booking
              providers, and API traffic.
            </p>
          </div>
          <Link
            to="/admin/metrics"
            className="inline-flex items-center gap-1 text-sm font-semibold text-primary-ink underline-offset-4 hover:underline"
          >
            Open Metrics & Trends
            <ArrowRight className="h-4 w-4" aria-hidden="true" />
          </Link>
        </div>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
          {[0, 1, 2, 3].map((idx) => (
            <div key={idx} className="rounded-xl border bg-card p-4 space-y-2">
              <Skeleton className="h-3.5 w-32" />
              <Skeleton className="h-7 w-16" />
              <Skeleton className="h-3 w-40" />
            </div>
          ))}
        </div>
      </section>

      <footer
        aria-label="Availability check timing configuration"
        className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2 rounded-xl border bg-muted/20 px-4 py-3 text-xs text-muted-foreground"
      >
        <div className="flex items-center gap-2 font-medium text-foreground">
          <Clock
            className="h-3.5 w-3.5 text-muted-foreground"
            aria-hidden="true"
          />
          <span>Availability Check Timing</span>
        </div>
        <div className="flex flex-wrap items-center gap-x-5 gap-y-1">
          <Skeleton className="h-4 w-20" />
          <Skeleton className="h-4 w-28" />
          <Skeleton className="h-4 w-32" />
          <Skeleton className="h-4 w-28" />
        </div>
      </footer>
    </div>
  );
}

export function AdminOverview() {
  const { data, isLoading, error, refetch } = useAdminOverview();

  if (isLoading) {
    return <AdminOverviewSkeleton />;
  }

  if (error || !data) {
    return (
      <div>
        <AdminPageHeader
          title="System Pulse"
          description="Live service health, items needing attention, and core user and polling totals."
        />
        <div className="rounded-xl border border-destructive/30 bg-destructive/10 p-6 text-center">
          <p className="font-medium text-destructive">
            Failed to load system overview
          </p>
          <Button
            variant="outline"
            size="sm"
            className="mt-3"
            onClick={() => refetch()}
          >
            Retry
          </Button>
        </div>
      </div>
    );
  }

  const health = data.health ?? {
    overall_status: "healthy" as const,
    runtime_mode: "distributed" as const,
    queue_status: "unknown" as const,
    scheduler_status: null,
    monitoring_available: null,
    responding_workers: null,
    degraded_providers: 0,
    operations_stale: false,
    error_message: null,
  };
  const standalone = health.runtime_mode === "standalone";
  const opsDegraded = isOperationsDegraded(data);

  const queuePill = standalone
    ? health.scheduler_status === "running"
      ? healthPillBadge("healthy", "Scheduler running")
      : health.scheduler_status === "failed"
        ? healthPillBadge("offline", "Scheduler failed")
        : healthPillBadge("degraded", health.scheduler_status ?? "Unknown")
    : health.queue_status === "connected"
      ? healthPillBadge("healthy", "Queue connected")
      : health.queue_status === "disconnected"
        ? healthPillBadge("offline", "Queue disconnected")
        : healthPillBadge("degraded", "Queue unknown");

  const workersPill = standalone
    ? healthPillBadge(
        health.responding_workers === 1 ? "healthy" : "degraded",
        health.responding_workers === 1
          ? "Local process online"
          : "Process unknown",
      )
    : health.responding_workers == null
      ? healthPillBadge("degraded", "Workers unknown")
      : health.responding_workers > 0
        ? healthPillBadge(
            "healthy",
            `${health.responding_workers} worker${health.responding_workers === 1 ? "" : "s"} online`,
          )
        : healthPillBadge("offline", "0 workers online");

  const providersPill =
    health.degraded_providers > 0
      ? healthPillBadge(
          "degraded",
          `${health.degraded_providers} provider${health.degraded_providers === 1 ? "" : "s"} degraded`,
        )
      : health.monitoring_available === false
        ? healthPillBadge("neutral", "Provider health unavailable")
        : healthPillBadge("healthy", "Providers healthy");

  const monitoringPill = standalone
    ? null
    : health.monitoring_available === true
      ? healthPillBadge("healthy", "Trends online")
      : health.monitoring_available === false
        ? healthPillBadge("degraded", "Trends offline")
        : healthPillBadge("neutral", "Trends unknown");

  const attentionItems: {
    id: string;
    severity: "danger" | "warning" | "info";
    title: string;
    detail: string;
    cta: string;
    to: string;
  }[] = [];

  if (opsDegraded) {
    attentionItems.push({
      id: "operations-degraded",
      severity: health.overall_status === "offline" ? "danger" : "warning",
      title:
        health.queue_status === "disconnected"
          ? "Task queue broker is disconnected"
          : health.scheduler_status === "failed"
            ? "Local scheduler is not running"
            : health.responding_workers === 0
              ? "No background workers are responding"
              : "Runtime health snapshot is stale",
      detail:
        health.error_message ||
        "Inspect live queue, worker connectivity, and recent task outcomes.",
      cta: "Open Operations",
      to: "/admin/operations",
    });
  }

  if (data.overdue_targets > 0) {
    attentionItems.push({
      id: "overdue-targets",
      severity: "warning",
      title: `${data.overdue_targets} Target${data.overdue_targets > 1 ? "s" : ""} Overdue for Checking`,
      detail: `Eligible targets have exceeded the ${data.overdue_threshold_seconds}s overdue threshold.`,
      cta: "View overdue scans",
      to: "/admin/scans?target_status=overdue",
    });
  }

  if (data.pending_access_requests > 0) {
    attentionItems.push({
      id: "pending-invites",
      severity: "info",
      title: `${data.pending_access_requests} Pending Invitation Request${data.pending_access_requests === 1 ? "" : "s"}`,
      detail: "Review waiting access requests to approve or reject accounts.",
      cta: "Review pending access requests",
      to: "/admin/invitations?status=pending",
    });
  }

  if (health.degraded_providers > 0) {
    attentionItems.push({
      id: "degraded-providers",
      severity: "warning",
      title: `${health.degraded_providers} Booking Provider${health.degraded_providers === 1 ? "" : "s"} Elevated Error Rate`,
      detail:
        "One or more booking providers exceeded a 5% error rate in the last 24 hours.",
      cta: "Inspect provider metrics",
      to: "/admin/metrics?domain=provider",
    });
  }

  const highlights = data.activity_highlights;
  const highlightKpis: TrendDomainKpi[] = highlights
    ? [
        {
          id: "checks-24h",
          label: "Availability Checks (24h)",
          value: highlights.checks_performed_24h ?? null,
          unit: "count",
          context: "Shared-target checks completed",
          status:
            highlights.checks_performed_24h == null ? "unavailable" : "neutral",
          sparkline: [],
        },
        {
          id: "notifications-24h",
          label: "Notifications Delivered (24h)",
          value: highlights.notifications_sent_24h ?? null,
          unit: "count",
          context:
            highlights.notifications_failed_24h != null &&
            highlights.notifications_failed_24h > 0
              ? `${Math.round(highlights.notifications_failed_24h)} failed ${Math.round(highlights.notifications_failed_24h) === 1 ? "delivery" : "deliveries"}`
              : "No delivery failures recorded",
          status:
            highlights.notifications_failed_24h != null &&
            highlights.notifications_failed_24h > 0
              ? "warning"
              : highlights.notifications_sent_24h == null
                ? "unavailable"
                : "good",
          sparkline: [],
        },
        {
          id: "provider-errors-24h",
          label: "Provider Error Rate (24h)",
          value: highlights.provider_error_rate_pct ?? null,
          unit: "%",
          context:
            highlights.provider_error_rate_pct == null
              ? "No provider check observations"
              : "Errors across provider check attempts",
          status:
            highlights.provider_error_rate_pct == null
              ? "unavailable"
              : highlights.provider_error_rate_pct >= 5
                ? "danger"
                : highlights.provider_error_rate_pct > 1
                  ? "warning"
                  : "good",
          sparkline: [],
        },
        {
          id: "api-errors-24h",
          label: "API 5xx Error Rate (24h)",
          value: highlights.api_error_rate_pct ?? null,
          unit: "%",
          context:
            highlights.api_error_rate_pct == null
              ? "No API request observations"
              : "Server error share of HTTP traffic",
          status:
            highlights.api_error_rate_pct == null
              ? "unavailable"
              : highlights.api_error_rate_pct >= 2
                ? "danger"
                : highlights.api_error_rate_pct > 0
                  ? "warning"
                  : "good",
          sparkline: [],
        },
      ]
    : [];

  return (
    <div className="space-y-6">
      <AdminPageHeader
        title="System Pulse"
        description="Live service health, items needing attention, and core user and polling totals."
        badge={healthPillBadge(
          health.overall_status,
          health.overall_status === "healthy"
            ? "All systems healthy"
            : health.overall_status === "offline"
              ? "Service offline"
              : "Attention needed",
        )}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Button asChild variant="outline" size="sm">
              <Link to="/admin/operations" className="gap-1.5">
                <Activity className="h-4 w-4" aria-hidden="true" />
                Live Operations
              </Link>
            </Button>
            {!standalone && (
              <Button asChild size="sm">
                <Link to="/admin/metrics" className="gap-1.5">
                  <LineChart className="h-4 w-4" aria-hidden="true" />
                  Explore Metrics
                </Link>
              </Button>
            )}
          </div>
        }
      />

      {/* System Pulse Health Strip & Attention Queue */}
      <section
        aria-label="System health and attention queue"
        className="rounded-xl border bg-card divide-y"
      >
        <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <span className="font-semibold text-foreground mr-1">
              Runtime status:
            </span>
            {queuePill}
            {workersPill}
            {providersPill}
            {monitoringPill}
          </div>
          <Link
            to="/admin/operations"
            className="inline-flex items-center gap-1 text-xs font-semibold text-primary-ink underline-offset-4 hover:underline"
          >
            Inspect workers & queue
            <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
          </Link>
        </div>

        {attentionItems.length === 0 ? (
          <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-3.5 text-sm">
            <div className="flex items-center gap-2 text-emerald-700 dark:text-emerald-400">
              <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
              <span className="font-medium">
                All systems healthy — no pending actions.
              </span>
            </div>
            <Link
              to="/admin/invitations?status=pending"
              className="inline-flex items-center gap-1 text-xs font-medium text-muted-foreground hover:text-foreground"
            >
              <Mail className="h-3.5 w-3.5" aria-hidden="true" />
              Review pending access requests
            </Link>
          </div>
        ) : (
          <ul className="divide-y">
            {attentionItems.map((item) => (
              <li
                key={item.id}
                className="flex flex-wrap items-center justify-between gap-3 px-4 py-3.5"
              >
                <div className="flex min-w-0 flex-1 basis-64 items-start gap-2.5">
                  {item.severity === "danger" ? (
                    <XCircle
                      className="mt-0.5 h-4 w-4 shrink-0 text-destructive"
                      aria-hidden="true"
                    />
                  ) : item.severity === "warning" ? (
                    <AlertTriangle
                      className="mt-0.5 h-4 w-4 shrink-0 text-amber-700 dark:text-amber-400"
                      aria-hidden="true"
                    />
                  ) : (
                    <Mail
                      className="mt-0.5 h-4 w-4 shrink-0 text-primary"
                      aria-hidden="true"
                    />
                  )}
                  <div className="min-w-0">
                    <p className="text-sm font-semibold text-foreground">
                      {item.title}
                    </p>
                    <p className="text-xs text-muted-foreground mt-0.5">
                      {item.detail}
                    </p>
                  </div>
                </div>
                <Button
                  asChild
                  variant="outline"
                  size="sm"
                  className="min-h-11 sm:min-h-9 shrink-0"
                >
                  <Link to={item.to}>{item.cta}</Link>
                </Button>
              </li>
            ))}
          </ul>
        )}
      </section>

      {/* Core Fleet Totals: Scans, Shared Targets + Deduplication, Users */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
        <section
          aria-labelledby="admin-scans-summary"
          className="flex flex-col justify-between rounded-xl border bg-card p-5"
        >
          <div>
            <div className="flex items-center justify-between gap-2">
              <h2
                id="admin-scans-summary"
                className="flex items-center gap-2 text-lg font-semibold"
              >
                <Radio className="h-4 w-4 text-primary" aria-hidden="true" />
                User Scans
              </h2>
              <Link
                to="/admin/scans"
                className="inline-flex items-center gap-1 text-xs font-semibold text-primary-ink underline-offset-4 hover:underline"
              >
                Explore scan list
                <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
              </Link>
            </div>
            <div className="mt-3 flex items-baseline gap-2">
              <span className="text-3xl font-bold tabular-nums">
                {data.total_scans}
              </span>
              <span className="text-xs text-muted-foreground">saved scans</span>
            </div>
            <dl className="mt-4 divide-y border-t text-sm [&>div]:flex [&>div]:items-center [&>div]:justify-between [&>div]:py-2 [&_dd]:font-semibold [&_dd]:tabular-nums">
              <div>
                <dt className="text-muted-foreground">Scans Set to Active</dt>
                <dd>{data.saved_active_scans}</dd>
              </div>
              <div>
                <dt className="text-muted-foreground">
                  Scans Eligible for Checks
                </dt>
                <dd>{data.eligible_scans}</dd>
              </div>
              <div>
                <dt className="text-muted-foreground">Paused or Suspended</dt>
                <dd>{Math.max(0, data.total_scans - data.eligible_scans)}</dd>
              </div>
            </dl>
          </div>
          <p className="mt-3 text-xs text-muted-foreground">
            Active scans are eligible when their owner has scanning access.
          </p>
        </section>

        <section
          aria-labelledby="admin-targets-summary"
          className="flex flex-col justify-between rounded-xl border bg-card p-5"
        >
          <div>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2
                id="admin-targets-summary"
                className="flex items-center gap-2 whitespace-nowrap text-lg font-semibold"
              >
                <Target
                  className="h-4 w-4 shrink-0 text-primary"
                  aria-hidden="true"
                />
                Shared Targets
              </h2>
              {data.deduplication_ratio != null && (
                <Badge
                  variant="outline"
                  className="shrink-0 whitespace-nowrap font-mono text-xs tabular-nums"
                >
                  {data.deduplication_ratio.toLocaleString(undefined, {
                    maximumFractionDigits: 2,
                  })}
                  × sharing
                </Badge>
              )}
            </div>
            <div className="mt-3 flex items-baseline gap-2">
              <span className="text-3xl font-bold tabular-nums">
                {data.eligible_targets}
              </span>
              <span className="text-xs text-muted-foreground">
                eligible of {data.total_targets} unique targets
              </span>
            </div>
            <dl className="mt-4 divide-y border-t text-sm [&>div]:flex [&>div]:items-center [&>div]:justify-between [&>div]:py-2 [&_dd]:font-semibold [&_dd]:tabular-nums">
              <div>
                <dt className="text-muted-foreground">Unique Targets</dt>
                <dd>{data.total_targets}</dd>
              </div>
              <div>
                <dt className="text-muted-foreground">Dormant Targets</dt>
                <dd>{data.dormant_targets}</dd>
              </div>
              <div>
                <dt className="text-muted-foreground">Overdue Targets</dt>
                <dd
                  className={
                    data.overdue_targets > 0
                      ? "text-amber-700 dark:text-amber-400"
                      : undefined
                  }
                >
                  {data.overdue_targets}
                </dd>
              </div>
            </dl>
          </div>
          <p className="mt-3 text-xs text-muted-foreground">
            {data.deduplication_ratio != null
              ? `${data.eligible_scans} eligible scans share ${data.eligible_targets} deduplicated availability checks.`
              : "Matching scans share one deduplicated availability check per target."}
          </p>
        </section>

        <section
          aria-labelledby="admin-users-summary"
          className="flex flex-col justify-between rounded-xl border bg-card p-5"
        >
          <div>
            <div className="flex items-center justify-between gap-2">
              <h2
                id="admin-users-summary"
                className="flex items-center gap-2 text-lg font-semibold"
              >
                <Users className="h-4 w-4 text-primary" aria-hidden="true" />
                Users
              </h2>
              <Link
                to="/admin/users"
                className="inline-flex items-center gap-1 text-xs font-semibold text-primary-ink underline-offset-4 hover:underline"
              >
                View all users
                <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
              </Link>
            </div>
            <div className="mt-3 flex items-baseline gap-2">
              <span className="text-3xl font-bold tabular-nums">
                {data.total_users}
              </span>
              <span className="text-xs text-muted-foreground">
                registered accounts
              </span>
            </div>
            <dl className="mt-4 divide-y border-t text-sm [&>div]:flex [&>div]:items-center [&>div]:justify-between [&>div]:py-2 [&_dd]:font-semibold [&_dd]:tabular-nums">
              <div>
                <dt className="text-muted-foreground">Scanning Enabled</dt>
                <dd>{data.scanning_enabled_users}</dd>
              </div>
              <div>
                <dt className="text-muted-foreground">Scanning Suspended</dt>
                <dd>{data.suspended_users}</dd>
              </div>
              <div>
                <dt className="text-muted-foreground">Pending Invitations</dt>
                <dd>{data.pending_access_requests}</dd>
              </div>
            </dl>
          </div>
        </section>
      </div>

      {/* 24-Hour Activity Highlights (only when historical monitoring is exposed) */}
      {!standalone && (
        <section
          aria-labelledby="admin-activity-highlights"
          className="space-y-3"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2
                id="admin-activity-highlights"
                className="flex items-center gap-2 text-lg font-semibold"
              >
                <LineChart
                  className="h-4 w-4 text-primary"
                  aria-hidden="true"
                />
                24-Hour Activity Highlights
              </h2>
              <p className="text-xs text-muted-foreground">
                Recent operational pulse across polling, alerts, booking
                providers, and API traffic.
              </p>
            </div>
            <Link
              to="/admin/metrics"
              className="inline-flex items-center gap-1 text-sm font-semibold text-primary-ink underline-offset-4 hover:underline"
            >
              Open Metrics & Trends
              <ArrowRight className="h-4 w-4" aria-hidden="true" />
            </Link>
          </div>

          {highlightKpis.length > 0 ? (
            <AdminKpiStrip kpis={highlightKpis} />
          ) : (
            <div className="rounded-xl border border-dashed bg-card px-4 py-4 text-xs text-muted-foreground">
              Historical metrics summary is currently unavailable. Check{" "}
              <Link
                to="/admin/metrics"
                className="font-semibold text-primary-ink underline-offset-4 hover:underline"
              >
                Metrics & Trends
              </Link>{" "}
              for monitoring connectivity details.
            </div>
          )}
        </section>
      )}

      {/* Compact Runtime & Check Timing Strip */}
      <footer
        aria-label="Availability check timing configuration"
        className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2 rounded-xl border bg-muted/20 px-4 py-3 text-xs text-muted-foreground"
      >
        <div className="flex items-center gap-2 font-medium text-foreground">
          <Clock
            className="h-3.5 w-3.5 text-muted-foreground"
            aria-hidden="true"
          />
          <span>Availability Check Timing</span>
        </div>
        <div className="flex flex-wrap items-center gap-x-5 gap-y-1 tabular-nums">
          <span>
            Version:{" "}
            <strong className="font-mono text-foreground">
              v{data.version}
            </strong>
          </span>
          {!standalone && (
            <span className="inline-flex items-center gap-1.5">
              <Server className="h-3.5 w-3.5" aria-hidden="true" />
              Mode:{" "}
              <strong className="font-medium capitalize text-foreground">
                {health.runtime_mode}
              </strong>
            </span>
          )}
          <span>
            Scheduler interval:{" "}
            <strong className="font-mono text-foreground">
              {data.heartbeat_interval_seconds}s
            </strong>
          </span>
          <span>
            Target cooldown:{" "}
            <strong className="font-mono text-foreground">
              {data.target_cooldown_seconds}s
            </strong>
          </span>
          <span>
            Overdue threshold:{" "}
            <strong className="font-mono text-foreground">
              {data.overdue_threshold_seconds}s
            </strong>
          </span>
        </div>
      </footer>
    </div>
  );
}
