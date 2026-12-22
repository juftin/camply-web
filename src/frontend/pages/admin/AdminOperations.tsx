import { useState } from "react";
import { Link, Navigate } from "react-router-dom";
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Clock,
  Database,
  ExternalLink,
  Layers,
  LineChart,
  Loader2,
  RefreshCw,
  Server,
  Zap,
} from "lucide-react";
import { useAdminLocation } from "@/hooks/useAdminLocation";
import { useCompactAdminList } from "@/hooks/useCompactAdminList";
import { AdminPageHeader } from "@/components/admin/AdminShell";
import { AdminFeedback } from "@/components/admin/AdminFeedback";
import {
  providerFailureLabel,
  taskDescription,
  taskLabel,
} from "@/components/admin/labels";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogBody,
  DialogFooter,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import {
  useAdminOperations,
  useAdminOperationsTasks,
  useSyncAdminProviders,
} from "@/hooks/useAdmin";
import { getApiErrorMessage } from "@/lib/api";
import type { AdminTaskTelemetryItem } from "@/lib/structs";

export function AdminOperations() {
  const { params } = useAdminLocation();
  const tab = params.get("tab");
  const legacyTrendsTab =
    tab === "worker" || tab === "api" || tab === "provider" ? tab : null;

  if (legacyTrendsTab) {
    const nextParams = new URLSearchParams();
    nextParams.set("domain", legacyTrendsTab);
    const legacyRange =
      params.get(`${legacyTrendsTab}_range`) ?? params.get("range");
    if (
      legacyRange === "24h" ||
      legacyRange === "7d" ||
      legacyRange === "30d"
    ) {
      nextParams.set("range", legacyRange);
    }
    return <Navigate to={`/admin/metrics?${nextParams.toString()}`} replace />;
  }

  return <AdminOperationsContent />;
}

function AdminOperationsContent() {
  const compact = useCompactAdminList();
  const { params, page, update, setPage } = useAdminLocation();
  const outcomeFilter = params.get("outcome") ?? "all";
  const taskNameFilter = params.get("task_name") ?? "";
  const providerFilter = params.get("provider") ?? "all";
  const searchQuery = params.get("search") ?? "";
  const [selectedTask, setSelectedTask] =
    useState<AdminTaskTelemetryItem | null>(null);
  const pageSize = 20;

  const {
    data: opsData,
    isLoading: isOpsLoading,
    error: opsError,
    refetch: refetchOps,
    isFetching: isOpsFetching,
  } = useAdminOperations();

  const {
    data: tasksData,
    isLoading: isTasksLoading,
    error: tasksError,
    refetch: refetchTasks,
    isFetching: isTasksFetching,
  } = useAdminOperationsTasks({
    limit: pageSize,
    offset: page * pageSize,
    outcome: outcomeFilter === "all" ? undefined : outcomeFilter,
    task_name: taskNameFilter.trim() || undefined,
    provider: providerFilter === "all" ? undefined : providerFilter,
    search: searchQuery.trim() || undefined,
  });

  const standalone = opsData?.runtime_mode === "standalone";
  const availableProviders = tasksData?.available_providers ?? [];
  const providerNameById = new Map(
    availableProviders
      .filter((p) => p.id != null)
      .map((p) => [p.id as number, p.name]),
  );
  const resolveTaskProviderName = (
    task: AdminTaskTelemetryItem,
  ): string | null => {
    if (task.provider_name) return task.provider_name;
    if (task.provider_id != null) {
      return (
        providerNameById.get(task.provider_id) ?? `Provider ${task.provider_id}`
      );
    }
    return null;
  };

  const [syncFeedback, setSyncFeedback] = useState<string | null>(null);
  const [syncFeedbackError, setSyncFeedbackError] = useState(false);
  const syncMutation = useSyncAdminProviders();

  const handleSyncProviders = async () => {
    setSyncFeedback(null);
    setSyncFeedbackError(false);
    try {
      const res = await syncMutation.mutateAsync();
      setSyncFeedback(
        res.message || "Provider catalog sync initiated successfully.",
      );
      setSyncFeedbackError(false);
      refetchOps();
      refetchTasks();
    } catch (err) {
      setSyncFeedback(getApiErrorMessage(err));
      setSyncFeedbackError(true);
    }
  };

  const handleRefresh = () => {
    refetchOps();
    refetchTasks();
  };

  const formatDuration = (ms: number) => {
    if (ms < 1000) {
      return `${Math.round(ms)} ms`;
    }
    return `${(ms / 1000).toFixed(2)} s`;
  };

  const formatTimestamp = (iso: string) => {
    try {
      return new Date(iso).toLocaleString();
    } catch {
      return iso;
    }
  };

  const getOutcomeBadge = (outcome: string) => {
    const norm = outcome.toLowerCase();
    switch (norm) {
      case "success":
        return <Badge variant="success">Success</Badge>;
      case "error":
      case "failure":
        return <Badge variant="destructive">Error</Badge>;
      case "retrying":
        return <Badge variant="warning">Retrying</Badge>;
      case "skipped":
        return <Badge variant="secondary">Skipped</Badge>;
      default:
        return <Badge variant="outline">{outcome}</Badge>;
    }
  };

  const renderEntityLink = (
    entityType: string | null | undefined,
    entityId: string | null | undefined,
  ) => {
    if (!entityType || !entityId)
      return <span className="text-muted-foreground">-</span>;
    let href = "";
    if (entityType.toLowerCase() === "target")
      href = `/admin/targets/${entityId}`;
    else if (entityType.toLowerCase() === "user")
      href = `/admin/users/${entityId}`;
    else if (entityType.toLowerCase() === "scan")
      href = `/admin/scans/${entityId}`;

    if (href) {
      return (
        <Link
          to={href}
          className="inline-flex items-center gap-1 text-primary-ink hover:underline font-mono text-xs"
        >
          {entityType}: {entityId.slice(0, 8)}…
          <ExternalLink className="h-3 w-3" />
        </Link>
      );
    }
    return (
      <span className="min-w-0 break-all font-mono text-xs">
        {entityType}: {entityId.slice(0, 8)}…
      </span>
    );
  };

  return (
    <div>
      <AdminPageHeader
        title="System Operations"
        description="Worker status, queued tasks, scheduling activity, recent task results, and provider catalog synchronization. Data refreshes every 15 seconds."
        actions={
          <>
            {!standalone && (
              <Button variant="outline" size="sm" asChild className="gap-1.5">
                <Link to="/admin/metrics?domain=worker">
                  <LineChart className="h-4 w-4" aria-hidden="true" />
                  Worker Trends
                </Link>
              </Button>
            )}
            <Button
              size="sm"
              onClick={handleSyncProviders}
              disabled={syncMutation.isPending}
              className="flex items-center gap-2"
              title="Sync metadata from all providers"
            >
              {syncMutation.isPending ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <Database className="h-4 w-4" />
              )}
              {syncMutation.isPending ? "Syncing Providers…" : "Sync Providers"}
            </Button>
            <Button
              variant="outline"
              size="sm"
              onClick={handleRefresh}
              disabled={isOpsFetching || isTasksFetching}
              className="flex items-center gap-2"
            >
              <RefreshCw
                className={`h-4 w-4 ${isOpsFetching || isTasksFetching ? "animate-spin" : ""}`}
              />
              Refresh
            </Button>
          </>
        }
      />

      <AdminFeedback message={syncFeedback} error={syncFeedbackError} />

      {standalone && (
        <p className="mb-4 text-sm text-muted-foreground">
          Recent history keeps up to 1,000 attempts for 24 hours; history clears
          on restart. Pending alerts remain saved.
        </p>
      )}

      {/* Freshness and connection indicator */}
      <div className="flex flex-wrap items-center justify-between gap-2 p-3 bg-muted/40 rounded-lg border text-sm mb-6">
        <div className="flex flex-wrap items-center gap-3">
          <div className="flex items-center gap-1.5">
            <span className="font-medium text-muted-foreground">
              {standalone ? "Scheduler:" : "Task Queue:"}
            </span>
            {!opsData ? (
              <Badge variant="outline">
                {isOpsLoading ? "Checking…" : "Unknown"}
              </Badge>
            ) : standalone ? (
              <Badge
                variant={
                  opsData.scheduler_status === "running"
                    ? "outline"
                    : "destructive"
                }
              >
                {opsData.scheduler_status}
              </Badge>
            ) : opsData.broker_connected ? (
              <Badge variant="success" className="flex items-center gap-1">
                <CheckCircle2 className="h-3 w-3" /> Connected
              </Badge>
            ) : (
              <Badge variant="destructive" className="flex items-center gap-1">
                <AlertTriangle className="h-3 w-3" /> Disconnected
              </Badge>
            )}
          </div>
          {opsData?.snapshot_at && (
            <div className="text-xs text-muted-foreground tabular-nums">
              Checked at: {formatTimestamp(opsData.snapshot_at)}
            </div>
          )}
        </div>
        <div className="text-xs text-muted-foreground">
          Auto-refreshes every 15s • Read-only queue inspection
        </div>
      </div>

      {opsError && (
        <div className="p-4 rounded-md bg-destructive/10 border border-destructive/20 text-destructive text-sm mb-6 flex items-start gap-2">
          <AlertTriangle className="h-5 w-5 mt-0.5 shrink-0" />
          <div>
            <div className="font-semibold">
              Operations inspection unavailable
            </div>
            <div>
              {opsError instanceof Error
                ? opsError.message
                : "Failed to connect to operations endpoint or Celery broker."}
            </div>
          </div>
        </div>
      )}

      {opsData?.stale && (
        <div
          role="alert"
          className="mb-4 rounded-md border border-amber-500/30 bg-amber-500/10 p-3 text-sm"
        >
          {opsData.error_message}. Displaying last known values where available.
          Last complete snapshot:{" "}
          {opsData.last_successful_at
            ? formatTimestamp(opsData.last_successful_at)
            : "None"}
          .{" "}
          <Button variant="outline" size="sm" onClick={handleRefresh}>
            Retry
          </Button>
        </div>
      )}
      {/* Top workload summary cards */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-6">
        <Card className="rounded-xl shadow-none">
          <CardHeader className="flex flex-row items-center justify-between pb-2 space-y-0">
            <CardTitle className="text-sm font-medium text-muted-foreground">
              Queued Tasks
            </CardTitle>
            <Layers className="h-4 w-4 text-muted-foreground" />
          </CardHeader>
          <CardContent>
            {isOpsLoading ? (
              <Loader2 className="h-6 w-6 animate-spin text-muted-foreground" />
            ) : (
              <div className="text-2xl font-bold tabular-nums">
                {(opsData?.telemetry_available === false &&
                  !opsData.last_successful_at) ||
                !opsData
                  ? "Unavailable"
                  : opsData.queue_depth}
              </div>
            )}
            <p className="text-xs text-muted-foreground mt-1">
              Waiting for a worker to pick them up
            </p>
          </CardContent>
        </Card>

        <Card className="rounded-xl shadow-none">
          <CardHeader className="flex flex-row items-center justify-between pb-2 space-y-0">
            <CardTitle className="text-sm font-medium text-muted-foreground">
              Running Tasks
            </CardTitle>
            <Activity className="h-4 w-4 text-muted-foreground" />
          </CardHeader>
          <CardContent>
            {isOpsLoading ? (
              <Loader2 className="h-6 w-6 animate-spin text-muted-foreground" />
            ) : (
              <div className="text-2xl font-bold tabular-nums">
                {!opsData
                  ? "Unavailable"
                  : (opsData.active_tasks_total ?? "Unknown")}
              </div>
            )}
            <p className="text-xs text-muted-foreground mt-1">
              Currently running
            </p>
          </CardContent>
        </Card>

        {!standalone && (
          <Card className="rounded-xl shadow-none">
            <CardHeader className="flex flex-row items-center justify-between pb-2 space-y-0">
              <CardTitle className="text-sm font-medium text-muted-foreground">
                Reserved Tasks
              </CardTitle>
              <Clock className="h-4 w-4 text-muted-foreground" />
            </CardHeader>
            <CardContent>
              {isOpsLoading ? (
                <Loader2 className="h-6 w-6 animate-spin text-muted-foreground" />
              ) : (
                <div className="text-2xl font-bold tabular-nums">
                  {!opsData
                    ? "Unavailable"
                    : (opsData.reserved_tasks_total ?? "Unknown")}
                </div>
              )}
              <p className="text-xs text-muted-foreground mt-1">
                Picked up by workers; waiting to run
              </p>
            </CardContent>
          </Card>
        )}

        <Card className="rounded-xl shadow-none">
          <CardHeader className="flex flex-row items-center justify-between pb-2 space-y-0">
            <CardTitle className="text-sm font-medium text-muted-foreground">
              {standalone ? "Application Process" : "Worker Nodes"}
            </CardTitle>
            <Server className="h-4 w-4 text-muted-foreground" />
          </CardHeader>
          <CardContent>
            {isOpsLoading ? (
              <Loader2 className="h-6 w-6 animate-spin text-muted-foreground" />
            ) : (
              <div className="text-2xl font-bold tabular-nums">
                {opsData?.workers?.length ?? 0}
              </div>
            )}
            <p className="text-xs text-muted-foreground mt-1 tabular-nums">
              {standalone
                ? "One local process"
                : `${opsData?.scheduled_tasks_total ?? "Unknown"} scheduled ${opsData?.scheduled_tasks_total === 1 ? "task" : "tasks"}`}
            </p>
          </CardContent>
        </Card>
      </div>

      {/* Discovery Metadata & Worker Nodes */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 mb-8">
        {/* Latest Scheduling Run Card */}
        <Card className="rounded-xl shadow-none lg:col-span-1">
          <CardHeader>
            <CardTitle className="text-base flex items-center gap-2">
              <Zap className="h-4 w-4 text-primary" />
              Latest Scheduling Run
            </CardTitle>
          </CardHeader>
          <CardContent>
            {opsData?.last_discovery ? (
              <div className="space-y-3">
                <div className="flex justify-between items-center text-sm">
                  <span className="text-muted-foreground">Status:</span>
                  <Badge variant="outline" className="font-semibold capitalize">
                    {opsData.last_discovery.status}
                  </Badge>
                </div>
                <div className="flex justify-between items-center text-sm">
                  <span className="text-muted-foreground">
                    Targets Ready for Checks:
                  </span>
                  <span className="font-bold">
                    {opsData.last_discovery.targets_discovered}
                  </span>
                </div>
                <div className="flex justify-between items-center text-sm">
                  <span className="text-muted-foreground">
                    Checks Added to Queue:
                  </span>
                  <span className="font-bold">
                    {opsData.last_discovery.targets_enqueued}
                  </span>
                </div>
                <div className="flex justify-between items-center text-sm">
                  <span className="text-muted-foreground">Last Executed:</span>
                  <span className="text-xs font-mono">
                    {formatTimestamp(opsData.last_discovery.timestamp)}
                  </span>
                </div>
                <div className="mt-4 pt-3 border-t text-xs text-muted-foreground">
                  The scheduler finds targets ready for checks and queues them.
                  The timestamp shows when the last run completed.
                </div>
              </div>
            ) : (
              <div className="text-sm text-muted-foreground py-4 text-center">
                No scheduling run has been recorded yet.
              </div>
            )}
          </CardContent>
        </Card>

        {/* Worker Nodes Table */}
        <Card className="rounded-xl shadow-none lg:col-span-2">
          <CardHeader>
            <CardTitle className="text-base flex items-center gap-2">
              <Server className="h-4 w-4 text-primary" />
              Workers
            </CardTitle>
          </CardHeader>
          <CardContent>
            {isOpsLoading ? (
              <div className="flex justify-center py-6">
                <Loader2 className="h-6 w-6 animate-spin text-muted-foreground" />
              </div>
            ) : !opsData?.workers || opsData.workers.length === 0 ? (
              <div className="p-4 text-center text-muted-foreground text-sm border rounded-lg bg-muted/20">
                No worker nodes actively responding to inspection. Worker
                processes may be offline.
              </div>
            ) : (
              <div>
                <p className="text-xs text-muted-foreground mb-3">
                  {standalone
                    ? "Background work runs in the application process."
                    : "Running tasks are executing. Reserved tasks wait to run. Scheduled tasks wait for a future start time."}
                </p>
                {compact ? (
                  <ul
                    aria-label="Workers"
                    className="divide-y border-t md:hidden"
                  >
                    {opsData.workers.map((worker) => (
                      <li
                        key={worker.name}
                        className="min-w-0 space-y-2.5 py-3"
                      >
                        <div className="flex items-start justify-between gap-2">
                          <span className="min-w-0 break-all font-mono text-xs font-medium text-foreground">
                            {worker.name}
                          </span>
                          <Badge
                            variant={
                              worker.status === "online" ? "success" : "warning"
                            }
                            className="shrink-0"
                          >
                            {worker.status}
                          </Badge>
                        </div>
                        <dl
                          className={
                            standalone
                              ? "flex items-center justify-between text-xs"
                              : "grid grid-cols-3 gap-2 border-t pt-2 text-xs"
                          }
                        >
                          <div>
                            <dt className="text-muted-foreground">Running</dt>
                            <dd className="font-semibold tabular-nums text-foreground">
                              {worker.active_tasks ?? "Unknown"}
                            </dd>
                          </div>
                          {!standalone && (
                            <div>
                              <dt className="text-muted-foreground">
                                Reserved
                              </dt>
                              <dd className="font-medium tabular-nums text-foreground">
                                {worker.reserved_tasks ?? "Unknown"}
                              </dd>
                            </div>
                          )}
                          {!standalone && (
                            <div>
                              <dt className="text-muted-foreground">
                                Scheduled
                              </dt>
                              <dd className="font-medium tabular-nums text-foreground">
                                {worker.scheduled_tasks ?? "Unknown"}
                              </dd>
                            </div>
                          )}
                        </dl>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <div className="hidden min-w-0 overflow-x-auto md:block">
                    <table className="w-full min-w-[500px] text-sm">
                      <thead>
                        <tr className="border-b text-left text-muted-foreground text-xs font-medium">
                          <th className="pb-2">Worker Node</th>
                          <th className="pb-2">Status</th>
                          <th className="pb-2 text-right">Running</th>
                          {!standalone && (
                            <th className="pb-2 text-right">Reserved</th>
                          )}
                          {!standalone && (
                            <th className="pb-2 text-right">Scheduled</th>
                          )}
                        </tr>
                      </thead>
                      <tbody className="divide-y">
                        {opsData.workers.map((worker) => (
                          <tr key={worker.name} className="hover:bg-muted/30">
                            <td className="py-2.5 font-mono text-xs">
                              {worker.name}
                            </td>
                            <td className="py-2.5">
                              <Badge
                                variant={
                                  worker.status === "online"
                                    ? "success"
                                    : "warning"
                                }
                              >
                                {worker.status}
                              </Badge>
                            </td>
                            <td className="py-2.5 text-right font-medium tabular-nums">
                              {worker.active_tasks ?? "Unknown"}
                            </td>
                            {!standalone && (
                              <td className="py-2.5 text-right text-muted-foreground tabular-nums">
                                {worker.reserved_tasks ?? "Unknown"}
                              </td>
                            )}
                            {!standalone && (
                              <td className="py-2.5 text-right text-muted-foreground tabular-nums">
                                {worker.scheduled_tasks ?? "Unknown"}
                              </td>
                            )}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      {/* Recent Task Executions Section */}
      <Card className="rounded-xl shadow-none">
        <CardHeader>
          <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
            <div>
              <CardTitle className="text-base flex items-center gap-2">
                <Activity className="h-4 w-4 text-primary" />
                Recent Task Results
              </CardTitle>
              <p className="text-xs text-muted-foreground mt-1">
                Up to 1,000 recent task records, retained for up to 24 hours.
                Sensitive task arguments are hidden.
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <Input
                placeholder="Search tasks, campgrounds, IDs..."
                value={searchQuery}
                onChange={(e) => {
                  update({ search: e.target.value || null });
                }}
                className="w-full sm:w-64 h-8 text-xs"
              />
              <select
                aria-label="Filter by provider"
                value={providerFilter}
                onChange={(e) => {
                  const next = e.target.value;
                  update({ provider: next === "all" ? null : next });
                }}
                className="h-8 rounded-md border border-input bg-background px-2.5 text-xs text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              >
                <option value="all">All Providers</option>
                {availableProviders.map((prov) => (
                  <option key={prov.key} value={prov.key}>
                    {prov.name}
                  </option>
                ))}
              </select>
              <div className="flex flex-wrap items-center gap-1">
                {(
                  ["all", "success", "error", "skipped", "retrying"] as const
                ).map((out) => (
                  <Button
                    key={out}
                    size="sm"
                    variant={outcomeFilter === out ? "default" : "outline"}
                    className="h-8 text-xs px-2.5 capitalize"
                    onClick={() => {
                      update({ outcome: out === "all" ? null : out });
                    }}
                  >
                    {out}
                  </Button>
                ))}
              </div>
            </div>
          </div>
        </CardHeader>
        <CardContent>
          {isTasksLoading ? (
            <div className="flex justify-center py-12">
              <Loader2 className="h-8 w-8 animate-spin text-muted-foreground" />
            </div>
          ) : tasksError || tasksData?.available === false ? (
            <div className="p-4 text-center text-sm text-destructive">
              {tasksData?.error_message ||
                "Failed to load recent task results."}{" "}
              <Button
                variant="outline"
                size="sm"
                onClick={() => refetchTasks()}
              >
                Retry
              </Button>
            </div>
          ) : !tasksData?.tasks || tasksData.tasks.length === 0 ? (
            <div className="p-8 text-center text-sm text-muted-foreground">
              No recent task results match these filters.
            </div>
          ) : (
            <div>
              {compact ? (
                <ul
                  aria-label="Recent task results"
                  className="divide-y border-t md:hidden"
                >
                  {tasksData.tasks.map((task) => {
                    const provLabel = resolveTaskProviderName(task);
                    return (
                      <li
                        key={
                          task.event_id ?? `${task.task_id}:${task.finished_at}`
                        }
                        className="min-w-0 break-words space-y-2.5 py-3.5"
                      >
                        <div className="flex items-start justify-between gap-2">
                          <div className="min-w-0">
                            <div className="text-sm font-medium text-foreground">
                              {taskLabel(task.task_name)}
                            </div>
                            <div className="text-[11px] text-muted-foreground font-mono">
                              {task.task_id.slice(0, 8)}…
                              {task.attempt ? ` · Attempt ${task.attempt}` : ""}
                            </div>
                          </div>
                          <div className="shrink-0">
                            {getOutcomeBadge(task.outcome)}
                          </div>
                        </div>

                        {(provLabel ||
                          task.search_name ||
                          (task.entity_type && task.entity_id)) && (
                          <div className="min-w-0 space-y-1">
                            <div className="flex min-w-0 flex-wrap items-center gap-2">
                              {provLabel && (
                                <Badge
                                  variant="outline"
                                  className="shrink-0 text-xs font-medium"
                                >
                                  {provLabel}
                                </Badge>
                              )}
                              {task.search_name && (
                                <span className="min-w-0 max-w-full [overflow-wrap:anywhere] text-xs font-medium text-foreground">
                                  {task.search_name}
                                </span>
                              )}
                            </div>
                            {task.search_dates && (
                              <div className="text-xs text-muted-foreground tabular-nums">
                                {task.search_dates}
                              </div>
                            )}
                            {task.entity_type && task.entity_id && (
                              <div className="[&_a]:min-h-9 [&_a]:inline-flex [&_a]:items-center">
                                {renderEntityLink(
                                  task.entity_type,
                                  task.entity_id,
                                )}
                              </div>
                            )}
                          </div>
                        )}

                        <div className="flex items-center justify-between gap-2 border-t pt-2 text-xs text-muted-foreground">
                          <div className="min-w-0 flex-1 space-y-0.5">
                            <div className="tabular-nums">
                              {formatTimestamp(task.finished_at)} ·{" "}
                              <span className="font-mono text-foreground">
                                {formatDuration(task.duration_ms)}
                              </span>
                            </div>
                            <div className="break-all font-mono text-[11px]">
                              {task.worker}
                            </div>
                          </div>
                          <Button
                            variant="outline"
                            size="sm"
                            className="min-h-11 shrink-0 px-3 text-xs"
                            onClick={() => setSelectedTask(task)}
                          >
                            Details
                          </Button>
                        </div>
                      </li>
                    );
                  })}
                </ul>
              ) : (
                <div className="hidden min-w-0 overflow-x-auto md:block">
                  <table className="w-full min-w-[760px] text-sm">
                    <thead>
                      <tr className="border-b text-left text-muted-foreground text-xs font-medium">
                        <th className="pb-2">Task</th>
                        <th className="pb-2">Provider</th>
                        <th className="pb-2">Search / Target</th>
                        <th className="pb-2">Worker</th>
                        <th className="pb-2">Finished At</th>
                        <th className="pb-2 pr-3 text-right">Duration</th>
                        <th className="pb-2">Outcome</th>
                        <th className="pb-2 text-right">Action</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y">
                      {tasksData.tasks.map((task) => (
                        <tr
                          key={
                            task.event_id ??
                            `${task.task_id}:${task.finished_at}`
                          }
                          className="hover:bg-muted/30"
                        >
                          <td className="py-2.5">
                            <div className="min-w-0 break-words text-xs font-medium text-foreground">
                              {taskLabel(task.task_name)}
                            </div>
                            <div className="text-[11px] text-muted-foreground font-mono">
                              {task.task_id.slice(0, 8)}…
                              {task.attempt ? ` · Attempt ${task.attempt}` : ""}
                            </div>
                          </td>
                          <td className="py-2.5">
                            {(() => {
                              const provLabel = resolveTaskProviderName(task);
                              return provLabel ? (
                                <Badge
                                  variant="outline"
                                  className="text-xs font-medium"
                                >
                                  {provLabel}
                                </Badge>
                              ) : (
                                <span className="text-xs text-muted-foreground">
                                  —
                                </span>
                              );
                            })()}
                          </td>
                          <td className="py-2.5">
                            {task.search_name ? (
                              <div className="space-y-0.5">
                                <div className="font-medium text-xs text-foreground">
                                  {task.search_name}
                                </div>
                                {task.search_dates && (
                                  <div className="text-[11px] text-muted-foreground font-mono">
                                    {task.search_dates}
                                  </div>
                                )}
                                {task.entity_type && task.entity_id && (
                                  <div>
                                    {renderEntityLink(
                                      task.entity_type,
                                      task.entity_id,
                                    )}
                                  </div>
                                )}
                              </div>
                            ) : task.entity_type && task.entity_id ? (
                              renderEntityLink(task.entity_type, task.entity_id)
                            ) : (
                              <span className="text-xs text-muted-foreground">
                                —
                              </span>
                            )}
                          </td>
                          <td className="py-2.5 font-mono text-xs text-muted-foreground">
                            {task.worker}
                          </td>
                          <td className="py-2.5 text-xs text-muted-foreground">
                            {formatTimestamp(task.finished_at)}
                          </td>
                          <td className="py-2.5 pr-3 text-right font-mono text-xs">
                            {formatDuration(task.duration_ms)}
                          </td>
                          <td className="py-2.5">
                            {getOutcomeBadge(task.outcome)}
                          </td>
                          <td className="py-2.5 text-right">
                            <Button
                              variant="ghost"
                              size="sm"
                              className="h-7 text-xs px-2"
                              onClick={() => setSelectedTask(task)}
                            >
                              Details
                            </Button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}

              {/* Pagination */}
              <div className="flex items-center justify-between pt-4 border-t mt-4 text-xs text-muted-foreground">
                <div>
                  Showing {page * pageSize + 1} -{" "}
                  {Math.min((page + 1) * pageSize, tasksData.total)} of{" "}
                  {tasksData.total}
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <Button
                    variant="outline"
                    size="sm"
                    className="h-8 text-xs"
                    disabled={page === 0}
                    onClick={() => setPage(Math.max(0, page - 1))}
                  >
                    Previous
                  </Button>
                  <Button
                    variant="outline"
                    size="sm"
                    className="h-8 text-xs"
                    disabled={(page + 1) * pageSize >= tasksData.total}
                    onClick={() => setPage(page + 1)}
                  >
                    Next
                  </Button>
                </div>
              </div>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Task Details Dialog */}
      <Dialog
        open={Boolean(selectedTask)}
        onOpenChange={(open) => {
          if (!open) setSelectedTask(null);
        }}
      >
        <DialogContent className="flex max-w-md flex-col gap-0 overflow-hidden p-0">
          <DialogHeader className="shrink-0 px-6 pb-4 pt-6 max-sm:pr-12">
            <DialogTitle className="text-base font-semibold">
              Task Execution Details
            </DialogTitle>
            <DialogDescription className="text-xs">
              Recorded result for this task attempt.
            </DialogDescription>
          </DialogHeader>

          <DialogBody className="break-words">
            {selectedTask && (
              <div className="space-y-3 py-2 text-sm [&>div]:gap-3 [&>div>*]:min-w-0">
                <div className="flex justify-between items-start border-b pb-2">
                  <span className="text-muted-foreground text-xs">
                    Attempt:
                  </span>
                  <span>{selectedTask.attempt ?? "Not recorded"}</span>
                </div>
                <div className="flex justify-between items-start border-b pb-2">
                  <span className="text-muted-foreground text-xs">
                    Task ID:
                  </span>
                  <span className="min-w-0 break-all font-mono text-xs break-all text-right max-w-[240px]">
                    {selectedTask.task_id}
                  </span>
                </div>
                <div className="flex justify-between items-start border-b pb-2">
                  <span className="text-muted-foreground text-xs">
                    Task Name:
                  </span>
                  <div className="text-right">
                    <div className="font-medium text-xs">
                      {taskLabel(selectedTask.task_name)}
                    </div>
                    <div className="font-mono text-[11px] text-muted-foreground">
                      {selectedTask.task_name}
                    </div>
                  </div>
                </div>
                {taskDescription(selectedTask.task_name) && (
                  <div className="border-b pb-2">
                    <div className="text-muted-foreground text-xs mb-1">
                      Description:
                    </div>
                    <p className="text-xs text-muted-foreground">
                      {taskDescription(selectedTask.task_name)}
                    </p>
                  </div>
                )}
                <div className="flex justify-between items-center border-b pb-2">
                  <span className="text-muted-foreground text-xs">
                    Provider:
                  </span>
                  <span>
                    {(() => {
                      const provLabel = resolveTaskProviderName(selectedTask);
                      return provLabel ? (
                        <Badge variant="outline">{provLabel}</Badge>
                      ) : (
                        <span className="text-muted-foreground text-xs">—</span>
                      );
                    })()}
                  </span>
                </div>
                {(selectedTask.search_name || selectedTask.search_dates) && (
                  <div className="flex justify-between items-start border-b pb-2">
                    <span className="text-muted-foreground text-xs">
                      Search / Target:
                    </span>
                    <div className="text-right">
                      <div className="font-medium text-xs">
                        {selectedTask.search_name}
                      </div>
                      {selectedTask.search_dates && (
                        <div className="text-xs text-muted-foreground font-mono">
                          {selectedTask.search_dates}
                        </div>
                      )}
                    </div>
                  </div>
                )}
                <div className="flex justify-between items-center border-b pb-2">
                  <span className="text-muted-foreground text-xs">
                    Worker Node:
                  </span>
                  <span className="min-w-0 break-all font-mono text-xs text-right">
                    {selectedTask.worker}
                  </span>
                </div>
                <div className="flex justify-between items-center border-b pb-2">
                  <span className="text-muted-foreground text-xs">
                    Outcome:
                  </span>
                  <span>{getOutcomeBadge(selectedTask.outcome)}</span>
                </div>
                <div className="flex justify-between items-center border-b pb-2">
                  <span className="text-muted-foreground text-xs">
                    Duration:
                  </span>
                  <span className="min-w-0 break-all font-mono text-xs">
                    {formatDuration(selectedTask.duration_ms)}
                  </span>
                </div>
                <div className="flex justify-between items-center border-b pb-2">
                  <span className="text-muted-foreground text-xs">
                    Finished At:
                  </span>
                  <span className="text-xs">
                    {formatTimestamp(selectedTask.finished_at)}
                  </span>
                </div>
                {selectedTask.entity_type && (
                  <div className="flex justify-between items-center border-b pb-2">
                    <span className="text-muted-foreground text-xs">
                      Entity:
                    </span>
                    <span>
                      {renderEntityLink(
                        selectedTask.entity_type,
                        selectedTask.entity_id,
                      )}
                    </span>
                  </div>
                )}
                {selectedTask.reason && (
                  <div className="border-b pb-2">
                    <div className="text-muted-foreground text-xs mb-1">
                      Reason:
                    </div>
                    <div className="break-words rounded border bg-muted p-2 text-xs">
                      {providerFailureLabel(selectedTask.reason)}
                    </div>
                  </div>
                )}
              </div>
            )}
          </DialogBody>
          <DialogFooter className="shrink-0 border-t px-6 py-4">
            <DialogClose asChild>
              <Button variant="outline">Done</Button>
            </DialogClose>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
