import { Link } from "react-router-dom";
import {
  Users,
  Radio,
  Target,
  AlertTriangle,
  Loader2,
  Clock,
  ArrowRight,
} from "lucide-react";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  CardDescription,
} from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { AdminNav } from "@/components/AdminNav";
import { AdminTrendsPanel } from "@/components/admin/AdminTrendsPanel";
import { useAdminOverview, useAdminOperations } from "@/hooks/useAdmin";

export function AdminOverview() {
  const { data, isLoading, error, refetch } = useAdminOverview();
  const { data: operations } = useAdminOperations();

  if (isLoading) {
    return (
      <div className="container mx-auto px-4 py-8 max-w-6xl">
        <h1 className="text-3xl font-bold mb-2">Administration</h1>
        <AdminNav />
        <div className="flex items-center justify-center py-20">
          <Loader2 className="h-8 w-8 animate-spin text-muted-foreground" />
        </div>
      </div>
    );
  }

  if (error || !data) {
    return (
      <div className="container mx-auto px-4 py-8 max-w-6xl">
        <h1 className="text-3xl font-bold mb-2">Administration</h1>
        <AdminNav />
        <div className="rounded-md bg-destructive/10 p-6 text-center">
          <p className="text-destructive font-medium">
            Failed to load system overview
          </p>
          <Button
            variant="outline"
            size="sm"
            className="mt-2"
            onClick={() => refetch()}
          >
            Retry
          </Button>
        </div>
      </div>
    );
  }

  return (
    <div className="container mx-auto px-4 py-8 max-w-6xl">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 mb-2">
        <div>
          <h1 className="text-3xl font-bold">Administration</h1>
          <p className="text-muted-foreground mt-1">
            Manage scanning access and review scan activity and system health.
          </p>
        </div>
      </div>

      <AdminNav />

      <section
        aria-label="Administration actions"
        className="mb-7 divide-y rounded-lg border bg-card"
      >
        {data.overdue_targets > 0 && (
          <div className="flex flex-wrap items-center gap-x-4 gap-y-2 p-4">
            <div className="flex min-w-0 flex-1 basis-60 items-start gap-2">
              <AlertTriangle
                aria-hidden="true"
                className="mt-0.5 size-5 shrink-0 text-amber-700 dark:text-amber-400"
              />
              <div>
                <p className="text-sm font-semibold">
                  {data.overdue_targets} Target
                  {data.overdue_targets > 1 ? "s" : ""} Overdue for Checking
                </p>
                <p className="mt-1 text-xs text-muted-foreground">
                  These targets are eligible for checks and exceed the overdue
                  threshold of {data.overdue_threshold_seconds}s.
                </p>
              </div>
            </div>
            <Button
              asChild
              variant="outline"
              size="sm"
              className="min-h-11 sm:min-h-9"
            >
              <Link to="/admin/scans?target_status=overdue">
                View scans with overdue targets
              </Link>
            </Button>
          </div>
        )}
        <div className="flex px-4">
          <Link
            to="/admin/invitations?status=pending"
            className="inline-flex min-h-11 items-center gap-2 text-sm font-semibold text-primary-ink underline-offset-4 hover:underline"
          >
            Review pending access requests{" "}
            <ArrowRight aria-hidden="true" className="size-4" />
          </Link>
        </div>
      </section>

      <div className="mb-7 grid gap-5 lg:grid-cols-2">
        <section aria-labelledby="admin-users-summary">
          <div className="flex flex-wrap items-center justify-between gap-x-3">
            <h2
              id="admin-users-summary"
              className="flex items-center gap-2 text-xl font-semibold"
            >
              <Users aria-hidden="true" className="size-5 text-primary" /> Users
            </h2>
            <Link
              to="/admin/users"
              className="inline-flex min-h-11 items-center gap-1 text-sm font-semibold text-primary-ink underline-offset-4 hover:underline"
            >
              View all users{" "}
              <ArrowRight aria-hidden="true" className="size-4" />
            </Link>
          </div>
          <dl className="divide-y rounded-lg border bg-card text-sm [&>div]:grid [&>div]:grid-cols-[minmax(0,1fr)_auto] [&>div]:items-center [&>div]:gap-x-3 [&>div]:px-4 [&>div]:py-2.5 [&_dd]:font-semibold [&_dd]:tabular-nums">
            <div>
              <dt>Total Users</dt>
              <dd>{data.total_users}</dd>
            </div>
            <div>
              <dt>Scanning Enabled</dt>
              <dd>{data.scanning_enabled_users}</dd>
            </div>
            <div>
              <dt>Scanning Suspended</dt>
              <dd>{data.suspended_users}</dd>
            </div>
          </dl>
        </section>

        <section aria-labelledby="admin-scans-summary">
          <div className="flex flex-wrap items-center justify-between gap-x-3">
            <h2
              id="admin-scans-summary"
              className="flex items-center gap-2 text-xl font-semibold"
            >
              <Radio aria-hidden="true" className="size-5 text-primary" /> User
              Scans
            </h2>
            <Link
              to="/admin/scans"
              className="inline-flex min-h-11 items-center gap-1 text-sm font-semibold text-primary-ink underline-offset-4 hover:underline"
            >
              Explore scan list{" "}
              <ArrowRight aria-hidden="true" className="size-4" />
            </Link>
          </div>
          <dl className="divide-y rounded-lg border bg-card text-sm [&>div]:grid [&>div]:grid-cols-[minmax(0,1fr)_auto] [&>div]:items-center [&>div]:gap-x-3 [&>div]:px-4 [&>div]:py-2.5 [&_dd]:font-semibold [&_dd]:tabular-nums">
            <div>
              <dt>Total Saved Scans</dt>
              <dd>{data.total_scans}</dd>
            </div>
            <div>
              <dt>Scans Set to Active</dt>
              <dd>{data.saved_active_scans}</dd>
            </div>
            <div>
              <dt>Scans Eligible for Checks</dt>
              <dd>{data.eligible_scans}</dd>
            </div>
          </dl>
          <p className="mt-2 text-xs text-muted-foreground">
            Active scans are eligible for checks when their owners have scanning
            access.
          </p>
        </section>
      </div>

      <section aria-labelledby="admin-targets-summary" className="mb-7">
        <h2
          id="admin-targets-summary"
          className="flex items-center gap-2 text-xl font-semibold"
        >
          <Target aria-hidden="true" className="size-5 text-primary" /> Shared
          Targets
        </h2>
        <p className="mt-1 mb-3 max-w-[70ch] text-sm text-muted-foreground">
          A target is one provider, campground, and date range shared by
          matching scans. Eligible targets have an active scan whose owner has
          scanning access. Dormant targets have none.
        </p>
        <dl className="grid grid-cols-2 gap-x-5 gap-y-3 rounded-lg border bg-card p-4 sm:grid-cols-4 [&_dt]:text-sm [&_dt]:text-muted-foreground [&_dd]:mt-1 [&_dd]:font-semibold [&_dd]:tabular-nums">
          <div>
            <dt>Unique Targets</dt>
            <dd>{data.total_targets}</dd>
          </div>
          <div>
            <dt>Eligible for checks</dt>
            <dd>{data.eligible_targets}</dd>
          </div>
          <div>
            <dt>Dormant Targets</dt>
            <dd>{data.dormant_targets}</dd>
          </div>
          <div>
            <dt>Overdue Targets</dt>
            <dd>{data.overdue_targets}</dd>
          </div>
        </dl>
      </section>

      {/* Historical Trend Graphs */}
      {operations?.capabilities?.historical_trends === false ? (
        <p className="mb-6 text-sm text-muted-foreground">
          Historical trends are disabled in standalone mode.
        </p>
      ) : operations ? (
        <AdminTrendsPanel
          group="usage"
          title="User and Scan Trends"
          description="User registrations, saved scans, shared availability checks, and campground searches over time."
        />
      ) : null}

      {/* Configuration & Worker Timing */}
      <Card>
        <CardHeader>
          <CardTitle className="text-lg flex items-center gap-2">
            <Clock className="h-5 w-5 text-muted-foreground" /> Availability
            Check Timing
          </CardTitle>
          <CardDescription>
            The scheduler finds targets ready for a check. Each target waits at
            least the cooldown period between checks.
          </CardDescription>
        </CardHeader>
        <CardContent className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-sm">
          <div className="flex justify-between items-center p-3 rounded-lg border bg-muted/30">
            <span className="text-muted-foreground">Scheduler Interval</span>
            <Badge variant="outline">{data.heartbeat_interval_seconds}s</Badge>
          </div>
          <div className="flex justify-between items-center p-3 rounded-lg border bg-muted/30">
            <span className="text-muted-foreground">
              Minimum Time Between Checks
            </span>
            <Badge variant="outline">{data.target_cooldown_seconds}s</Badge>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
