import { Link, useLocation } from "react-router-dom";
import { cn } from "@/lib/utils";
import type { AdminOverviewResponse } from "@/lib/structs";
import {
  ADMIN_NAV_GROUPS,
  getAdminNavBadge,
  isAdminNavItemActive,
  isMetricsEnabled,
} from "@/components/admin/adminNavConfig";

interface AdminNavProps {
  collapsed?: boolean;
  overview?: AdminOverviewResponse | null;
  onNavigate?: () => void;
}

export function AdminNav({
  collapsed = false,
  overview,
  onNavigate,
}: AdminNavProps) {
  const location = useLocation();
  const metricsEnabled = isMetricsEnabled(overview);

  return (
    <nav
      aria-label="Admin navigation"
      className="flex flex-1 flex-col gap-5 overflow-y-auto px-2 py-3"
    >
      {ADMIN_NAV_GROUPS.map((group) => {
        const visibleItems = group.items.filter(
          (item) => item.path !== "/admin/metrics" || metricsEnabled,
        );
        if (visibleItems.length === 0) return null;
        return (
          <div key={group.id} className="space-y-1">
            {!collapsed && (
              <div className="px-2.5 pb-1 text-xs font-semibold text-muted-foreground">
                {group.label}
              </div>
            )}
            <ul className="space-y-0.5">
              {visibleItems.map((item) => {
                const Icon = item.icon;
                const active = isAdminNavItemActive(item, location.pathname);
                const badge = getAdminNavBadge(item.path, overview);

                return (
                  <li key={item.path}>
                    <Link
                      to={item.path}
                      onClick={onNavigate}
                      aria-current={active ? "page" : undefined}
                      title={
                        collapsed
                          ? badge
                            ? `${item.label} (${badge.label})`
                            : item.label
                          : undefined
                      }
                      className={cn(
                        "relative flex min-h-11 lg:min-h-9 items-center gap-2.5 rounded-md px-2.5 py-1.5 text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                        collapsed && "justify-center px-2",
                        active
                          ? "bg-brand text-brand-foreground"
                          : "text-muted-foreground hover:bg-muted hover:text-foreground",
                      )}
                    >
                      <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                      {!collapsed ? (
                        <>
                          <span className="min-w-0 flex-1 truncate">
                            {item.label}
                          </span>
                          {badge?.kind === "count" && (
                            <span
                              aria-label={badge.label}
                              className={cn(
                                "inline-flex min-w-5 items-center justify-center rounded-full px-1.5 py-0.5 text-[11px] font-semibold tabular-nums leading-none",
                                active
                                  ? "bg-brand-foreground/15 text-brand-foreground"
                                  : badge.tone === "warning"
                                    ? "bg-amber-500/20 text-amber-800 dark:text-amber-300"
                                    : "bg-brand/20 text-foreground",
                              )}
                            >
                              {badge.count}
                            </span>
                          )}
                          {badge?.kind === "dot" && (
                            <span
                              role="status"
                              aria-label={badge.label}
                              className="h-2 w-2 shrink-0 rounded-full bg-destructive"
                            />
                          )}
                          {badge?.kind === "hint" && (
                            <span
                              aria-label={badge.label}
                              className={cn(
                                "rounded px-1.5 py-0.5 text-[10px] font-medium leading-none",
                                active
                                  ? "bg-brand-foreground/15 text-brand-foreground"
                                  : "bg-muted text-muted-foreground",
                              )}
                            >
                              {badge.text}
                            </span>
                          )}
                        </>
                      ) : (
                        badge &&
                        badge.kind !== "hint" && (
                          <span
                            aria-label={badge.label}
                            className={cn(
                              "absolute right-1.5 top-1.5 h-2 w-2 rounded-full",
                              badge.kind === "dot"
                                ? "bg-destructive"
                                : badge.tone === "warning"
                                  ? "bg-amber-500"
                                  : "bg-brand",
                            )}
                          />
                        )
                      )}
                    </Link>
                  </li>
                );
              })}
            </ul>
          </div>
        );
      })}
    </nav>
  );
}
