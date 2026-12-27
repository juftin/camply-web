import {
  Activity,
  History,
  LayoutDashboard,
  LineChart,
  Mail,
  MessageSquare,
  Radio,
  Users,
  type LucideIcon,
} from "lucide-react";
import type { AdminOverviewResponse } from "@/lib/structs";

export interface AdminNavItem {
  label: string;
  path: string;
  icon: LucideIcon;
  exact: boolean;
  matchPrefixes?: string[];
}

export interface AdminNavGroup {
  id: "monitor" | "manage" | "governance";
  label: string;
  items: AdminNavItem[];
}

export const ADMIN_NAV_GROUPS: AdminNavGroup[] = [
  {
    id: "monitor",
    label: "Monitor",
    items: [
      { label: "Overview", path: "/admin", icon: LayoutDashboard, exact: true },
      {
        label: "Operations",
        path: "/admin/operations",
        icon: Activity,
        exact: false,
      },
      {
        label: "Metrics & Trends",
        path: "/admin/metrics",
        icon: LineChart,
        exact: false,
      },
    ],
  },
  {
    id: "manage",
    label: "Manage",
    items: [
      { label: "Users", path: "/admin/users", icon: Users, exact: false },
      {
        label: "Messages",
        path: "/admin/messages",
        icon: MessageSquare,
        exact: false,
      },
      {
        label: "Invitations",
        path: "/admin/invitations",
        icon: Mail,
        exact: false,
      },
      {
        label: "Scans",
        path: "/admin/scans",
        icon: Radio,
        exact: false,
        matchPrefixes: ["/admin/scans", "/admin/targets"],
      },
    ],
  },
  {
    id: "governance",
    label: "Governance",
    items: [
      { label: "Audit Log", path: "/admin/audit", icon: History, exact: false },
    ],
  },
];

export type AdminNavBadge =
  | { kind: "count"; count: number; tone: "brand" | "warning"; label: string }
  | { kind: "dot"; tone: "danger"; label: string }
  | { kind: "hint"; text: string; label: string };

/**
 * Determine whether live runtime operations (queue, workers, or scheduler) are
 * degraded so Operations only displays a warning dot for runtime health issues.
 */
export function isOperationsDegraded(
  overview?: AdminOverviewResponse | null,
): boolean {
  const health = overview?.health;
  if (!health) return false;
  return (
    health.queue_status === "disconnected" ||
    health.scheduler_status === "failed" ||
    health.operations_stale ||
    (health.runtime_mode === "distributed" && health.responding_workers === 0)
  );
}

/** Check whether historical metrics/trends are exposed by this server. */
export function isMetricsEnabled(
  overview?: AdminOverviewResponse | null,
): boolean {
  if (!overview?.health) return true;
  return (
    overview.health.runtime_mode !== "standalone" &&
    overview.health.historical_trends_enabled !== false
  );
}

/** Resolve live attention badges or runtime hints for a sidebar route. */
export function getAdminNavBadge(
  path: string,
  overview?: AdminOverviewResponse | null,
): AdminNavBadge | null {
  if (!overview) return null;
  if (path === "/admin/invitations" && overview.pending_access_requests > 0) {
    return {
      kind: "count",
      count: overview.pending_access_requests,
      tone: "brand",
      label: `${overview.pending_access_requests} pending invitation${overview.pending_access_requests === 1 ? "" : "s"}`,
    };
  }
  if (path === "/admin/scans" && overview.overdue_targets > 0) {
    return {
      kind: "count",
      count: overview.overdue_targets,
      tone: "warning",
      label: `${overview.overdue_targets} overdue target${overview.overdue_targets === 1 ? "" : "s"}`,
    };
  }
  if (path === "/admin/operations" && isOperationsDegraded(overview)) {
    return {
      kind: "dot",
      tone: "danger",
      label: "Operations degraded",
    };
  }
  return null;
}

/** Check whether a navigation item matches the current admin pathname. */
export function isAdminNavItemActive(
  item: AdminNavItem,
  pathname: string,
): boolean {
  if (item.exact) return pathname === item.path;
  if (item.matchPrefixes) {
    return item.matchPrefixes.some(
      (prefix) => pathname === prefix || pathname.startsWith(`${prefix}/`),
    );
  }
  return pathname === item.path || pathname.startsWith(`${item.path}/`);
}
