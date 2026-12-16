import { useEffect, useState, type ReactNode } from "react";
import { Link, Outlet, useLocation } from "react-router-dom";
import {
  ArrowLeft,
  ChevronRight,
  Menu,
  PanelLeftClose,
  PanelLeftOpen,
  Shield,
} from "lucide-react";
import { AdminNav } from "@/components/AdminNav";
import { CamplyLogo } from "@/components/CamplyLogo";
import { Header } from "@/components/Header";
import { ThemeToggle } from "@/components/theme-toggle";
import { Button } from "@/components/ui/button";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
  SheetTrigger,
} from "@/components/ui/sheet";
import { useAdminOverview } from "@/hooks/useAdmin";
import { useAuth } from "@/hooks/useAuth";
import { cn } from "@/lib/utils";

export const ADMIN_SIDEBAR_STORAGE_KEY = "camply.admin.sidebarCollapsed";

export interface AdminBreadcrumbItem {
  label: string;
  to?: string;
}

interface AdminPageHeaderProps {
  title: ReactNode;
  description?: ReactNode;
  breadcrumbs?: AdminBreadcrumbItem[];
  actions?: ReactNode;
  badge?: ReactNode;
}

/**
 * Consistent Operate-mode header for every Admin view, rendering clickable
 * breadcrumbs on detail views and anchoring title + actions cleanly.
 */
export function AdminPageHeader({
  title,
  description,
  breadcrumbs,
  actions,
  badge,
}: AdminPageHeaderProps) {
  return (
    <header className="mb-6 space-y-2 border-b pb-5">
      {breadcrumbs && breadcrumbs.length > 0 && (
        <nav
          aria-label="Breadcrumb"
          className="flex flex-wrap items-center gap-1 text-sm text-muted-foreground"
        >
          {breadcrumbs.map((crumb, index) => {
            const isLast = index === breadcrumbs.length - 1;
            return (
              <span
                key={`${crumb.label}-${index}`}
                className="inline-flex min-w-0 items-center gap-1"
              >
                {index > 0 && (
                  <ChevronRight
                    className="h-3.5 w-3.5 shrink-0 text-muted-foreground/70"
                    aria-hidden="true"
                  />
                )}
                {crumb.to && !isLast ? (
                  <Link
                    to={crumb.to}
                    className="inline-flex min-h-11 items-center sm:min-h-0 hover:text-foreground hover:underline underline-offset-4"
                  >
                    {crumb.label}
                  </Link>
                ) : (
                  <span
                    aria-current={isLast ? "page" : undefined}
                    className="truncate font-medium text-foreground"
                  >
                    {crumb.label}
                  </span>
                )}
              </span>
            );
          })}
        </nav>
      )}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div className="min-w-0 space-y-1">
          <div className="flex flex-wrap items-center gap-2.5">
            <h1 className="min-w-0 break-words text-2xl font-bold tracking-tight sm:text-3xl">
              {title}
            </h1>
            {badge}
          </div>
          {description && (
            <p className="max-w-[75ch] text-sm text-muted-foreground">
              {description}
            </p>
          )}
        </div>
        {actions && (
          <div className="flex shrink-0 flex-wrap items-center gap-2">
            {actions}
          </div>
        )}
      </div>
    </header>
  );
}

function readInitialSidebarCollapsed(): boolean {
  try {
    return window.localStorage.getItem(ADMIN_SIDEBAR_STORAGE_KEY) === "true";
  } catch {
    return false;
  }
}

interface AdminShellProps {
  children?: ReactNode;
}

export function AdminShell({ children }: AdminShellProps) {
  const location = useLocation();
  const { user } = useAuth();
  const { data: overview } = useAdminOverview();
  const [collapsed, setCollapsed] = useState<boolean>(
    readInitialSidebarCollapsed,
  );
  const [mobileOpen, setMobileOpen] = useState(false);

  useEffect(() => {
    setMobileOpen(false);
  }, [location.pathname]);

  useEffect(() => {
    const desktop = window.matchMedia?.("(min-width: 1024px)");
    const closeOnDesktop = (event: MediaQueryListEvent) => {
      if (event.matches) setMobileOpen(false);
    };
    desktop?.addEventListener("change", closeOnDesktop);
    return () => desktop?.removeEventListener("change", closeOnDesktop);
  }, []);

  const toggleCollapsed = () => {
    setCollapsed((prev) => {
      const next = !prev;
      try {
        window.localStorage.setItem(ADMIN_SIDEBAR_STORAGE_KEY, String(next));
      } catch {
        // Ignore storage quota or private-mode restrictions.
      }
      return next;
    });
  };

  return (
    <div className="flex min-h-dvh flex-col bg-background text-foreground">
      <div className="sticky top-0 z-50">
        <Header scrollOnNavigation={false} />
        {/* Mobile & Tablet Top Bar */}
        <div className="flex h-14 items-center justify-between gap-3 border-b bg-background/95 px-4 backdrop-blur lg:hidden">
          <div className="flex min-w-0 items-center gap-2">
            <Sheet open={mobileOpen} onOpenChange={setMobileOpen}>
              <SheetTrigger asChild>
                <Button
                  type="button"
                  variant="ghost"
                  size="icon"
                  aria-label="Open admin navigation"
                  className="h-11 w-11 shrink-0"
                >
                  <Menu className="h-5 w-5" aria-hidden="true" />
                </Button>
              </SheetTrigger>
              <SheetContent
                side="left"
                className="flex flex-col p-0 bg-background"
              >
                <SheetHeader className="border-b px-4 py-3">
                  <SheetTitle className="flex items-center gap-2 text-base">
                    <CamplyLogo className="h-7 w-auto" />
                    <span className="inline-flex items-center gap-1 rounded-md border bg-card px-1.5 py-0.5 text-[11px] font-semibold">
                      <Shield
                        className="h-3 w-3 text-brand"
                        aria-hidden="true"
                      />
                      Admin
                    </span>
                  </SheetTitle>
                  <SheetDescription className="sr-only">
                    Camply administration workspace navigation
                  </SheetDescription>
                </SheetHeader>

                <AdminNav
                  overview={overview}
                  onNavigate={() => setMobileOpen(false)}
                />

                <div className="border-t p-3 space-y-2">
                  <div className="flex items-center justify-between gap-2">
                    <Link
                      to="/dashboard"
                      onClick={() => setMobileOpen(false)}
                      className="inline-flex min-h-11 items-center gap-2 rounded-md px-2.5 text-sm font-medium text-muted-foreground hover:bg-muted hover:text-foreground"
                    >
                      <ArrowLeft className="h-4 w-4" aria-hidden="true" />
                      Back to Camply
                    </Link>
                    <ThemeToggle />
                  </div>
                  {user?.email && (
                    <div className="truncate rounded-md bg-muted/60 px-2.5 py-1.5 text-xs text-muted-foreground">
                      {user.email}
                    </div>
                  )}
                  {overview?.version && (
                    <div className="px-2.5 text-[11px] font-mono text-muted-foreground">
                      camply v{overview.version}
                    </div>
                  )}
                </div>
              </SheetContent>
            </Sheet>
            <Link
              to="/admin"
              aria-label="Camply Admin home"
              className="flex min-w-0 items-center gap-2"
            >
              <CamplyLogo className="h-6 w-auto" />
              <span className="text-sm font-semibold">Admin</span>
            </Link>
          </div>
        </div>
      </div>

      <div className="flex flex-1">
        {/* Persistent Desktop Sidebar */}
        <aside
          aria-label="Admin sidebar"
          data-collapsed={collapsed ? "true" : "false"}
          className={cn(
            "hidden lg:flex lg:flex-col shrink-0 border-r bg-muted/30 transition-[width] duration-200",
            collapsed ? "w-16" : "w-60",
          )}
        >
          <div
            className={cn(
              "flex h-14 items-center border-b px-3",
              collapsed ? "justify-center" : "justify-between gap-2",
            )}
          >
            {!collapsed && (
              <Link
                to="/admin"
                aria-label="Camply Admin home"
                className="flex min-w-0 items-center gap-2 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring rounded-md"
              >
                <CamplyLogo className="h-7 w-auto" />
                <span className="inline-flex items-center gap-1 rounded-md border bg-card px-1.5 py-0.5 text-[11px] font-semibold text-foreground">
                  <Shield className="h-3 w-3 text-brand" aria-hidden="true" />
                  Admin
                </span>
              </Link>
            )}
            <Button
              type="button"
              variant="ghost"
              size="icon"
              onClick={toggleCollapsed}
              aria-expanded={!collapsed}
              aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
              title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
              className="h-9 w-9 shrink-0"
            >
              {collapsed ? (
                <PanelLeftOpen className="h-4 w-4" aria-hidden="true" />
              ) : (
                <PanelLeftClose className="h-4 w-4" aria-hidden="true" />
              )}
            </Button>
          </div>

          <AdminNav collapsed={collapsed} overview={overview} />

          <div className="border-t p-2 space-y-2">
            <div
              className={cn(
                "flex items-center",
                collapsed ? "flex-col gap-2" : "justify-between gap-2 px-1",
              )}
            >
              <Link
                to="/dashboard"
                title={collapsed ? "Back to Camply" : undefined}
                className={cn(
                  "inline-flex min-h-9 items-center gap-2 rounded-md px-2 text-sm font-medium text-muted-foreground transition-colors hover:bg-muted hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                  collapsed && "w-9 justify-center px-0",
                )}
              >
                <ArrowLeft className="h-4 w-4 shrink-0" aria-hidden="true" />
                {!collapsed && <span className="truncate">Back to Camply</span>}
              </Link>
              <ThemeToggle />
            </div>
            {!collapsed && user?.email && (
              <div className="truncate rounded-md bg-muted/60 px-2.5 py-1.5 text-xs text-muted-foreground">
                {user.email}
              </div>
            )}
            {!collapsed && overview?.version && (
              <div className="px-2.5 text-[11px] font-mono text-muted-foreground">
                camply v{overview.version}
              </div>
            )}
          </div>
        </aside>

        {/* Main Workspace Column */}
        <div className="flex min-w-0 flex-1 flex-col">
          <main className="flex-1 w-full max-w-[1520px] mx-auto px-4 py-6 sm:px-6 lg:px-8">
            {children ?? <Outlet />}
          </main>
        </div>
      </div>
    </div>
  );
}
