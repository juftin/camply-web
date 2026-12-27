import { Link } from "react-router-dom";
import { Loader2, ArrowRight } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent } from "@/components/ui/card";
import { AdminPageHeader } from "@/components/admin/AdminShell";
import {
  AdminFilterBar,
  type AdminFilterChip,
} from "@/components/admin/AdminFilterBar";
import { AdminPagination } from "@/components/admin/AdminPagination";
import { useCompactAdminList } from "@/hooks/useCompactAdminList";
import { useAdminLocation } from "@/hooks/useAdminLocation";
import { useAdminAudit } from "@/hooks/useAdmin";
import type { AdminAuditEventItem } from "@/lib/structs";

const ACTION_LABELS: Record<string, string> = {
  "user.scanning_enabled": "Scanning access",
  "scan.is_active": "Scan setting",
  "user.is_admin": "Administrator access",
  "user.is_invited": "Invitation access",
  "user.delete": "Account deleted",
  "message.start": "Conversation started",
  "access_request.approve": "Invitation approved",
  "access_request.reject": "Invitation rejected",
};

const ACTION_OPTIONS: Array<{ value: string; label: string }> = [
  { value: "all", label: "All actions" },
  { value: "user.scanning_enabled", label: "Scanning access" },
  { value: "scan.is_active", label: "Scan setting" },
  { value: "user.is_admin", label: "Administrator access" },
  { value: "user.is_invited", label: "Invitation access" },
  { value: "user.delete", label: "Account deleted" },
  { value: "message.start", label: "Conversation started" },
  { value: "access_request.approve", label: "Invitation approved" },
  { value: "access_request.reject", label: "Invitation rejected" },
];

const SUBJECT_TYPE_OPTIONS: Array<{ value: string; label: string }> = [
  { value: "all", label: "All subjects" },
  { value: "user", label: "User" },
  { value: "scan", label: "Scan" },
  { value: "access_request", label: "Access request" },
];

function changeLabel(
  action: string,
  value: boolean | null | undefined,
): string {
  if (value == null) return "Not recorded";
  if (action === "message.start") return "Started";
  if (action === "user.scanning_enabled")
    return value ? "Enabled" : "Suspended";
  if (action === "scan.is_active") return value ? "Active" : "Paused";
  if (action === "user.is_admin") return value ? "Admin" : "User";
  if (action === "user.is_invited") return value ? "Invited" : "Not invited";
  if (action === "access_request.approve" || action === "access_request.reject")
    return value ? "Approved" : "Not approved";
  return String(value);
}

function renderSubjectLink(e: AdminAuditEventItem) {
  if (e.action === "user.delete") {
    return (
      <span className="min-w-0 break-all font-mono text-xs text-muted-foreground">
        {e.subject_id.slice(0, 8)}...
      </span>
    );
  }
  const to =
    e.subject_type === "user"
      ? `/admin/users/${e.subject_id}`
      : e.subject_type === "access_request"
        ? "/admin/invitations"
        : `/admin/scans/${e.subject_id}`;

  return (
    <Link
      to={to}
      className="min-w-0 break-all font-mono text-xs text-primary-ink hover:underline"
    >
      {e.subject_id.slice(0, 8)}...
    </Link>
  );
}

export function AdminAudit() {
  const compact = useCompactAdminList();
  const { params, page, update, setPage } = useAdminLocation();
  const actorFilter = params.get("actor") ?? "";
  const actionFilter = params.get("action") ?? "all";
  const subjectTypeFilter = params.get("subject_type") ?? "all";
  const limit = 50;

  const validSubjectType =
    subjectTypeFilter === "user" ||
    subjectTypeFilter === "scan" ||
    subjectTypeFilter === "access_request"
      ? subjectTypeFilter
      : undefined;

  const { data, isLoading, error, refetch } = useAdminAudit({
    action: actionFilter === "all" ? undefined : actionFilter,
    actor: actorFilter.trim() || undefined,
    subject_type: validSubjectType,
    limit,
    offset: page * limit,
  });

  const activeChips: AdminFilterChip[] = [];
  if (actorFilter.trim()) {
    activeChips.push({
      id: "actor",
      label: `Admin: ${actorFilter.trim()}`,
      onRemove: () => update({ actor: null }),
    });
  }
  if (actionFilter !== "all") {
    activeChips.push({
      id: "action",
      label: `Action: ${ACTION_LABELS[actionFilter] ?? actionFilter}`,
      onRemove: () => update({ action: null }),
    });
  }
  if (validSubjectType) {
    const label =
      SUBJECT_TYPE_OPTIONS.find((opt) => opt.value === validSubjectType)
        ?.label ?? validSubjectType;
    activeChips.push({
      id: "subject_type",
      label: `Subject: ${label}`,
      onRemove: () => update({ subject_type: null }),
    });
  }

  const handleClearFilters = () => {
    update({ actor: null, action: null, subject_type: null });
  };

  const renderItem = (e: AdminAuditEventItem) => {
    const timestamp = new Date(e.created_at).toLocaleString();
    const subjectLabel =
      e.subject_type === "access_request" ? "Access request" : e.subject_type;

    const changeBadges =
      e.action === "user.delete" ? (
        <Badge variant="destructive" className="text-[10px]">
          Deleted
        </Badge>
      ) : (
        <div className="inline-flex items-center gap-1.5 text-xs">
          <Badge
            variant={e.prev_value ? "success" : "secondary"}
            className="text-[10px]"
          >
            {changeLabel(e.action, e.prev_value)}
          </Badge>
          <ArrowRight className="h-3 w-3 text-muted-foreground" />
          <Badge
            variant={e.new_value ? "success" : "secondary"}
            className="text-[10px]"
          >
            {changeLabel(e.action, e.new_value)}
          </Badge>
        </div>
      );

    if (compact) {
      return (
        <li
          key={e.id}
          className="min-w-0 break-words space-y-2 p-4 [&_a]:inline-flex [&_a]:min-h-11 [&_a]:items-center"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <Badge
              variant="outline"
              className="min-w-0 break-words text-xs font-medium"
            >
              {ACTION_LABELS[e.action] ?? e.action}
            </Badge>
            <span className="text-xs text-muted-foreground tabular-nums">
              {timestamp}
            </span>
          </div>
          <div>
            <div className="font-medium text-sm text-foreground">
              {e.actor_email}
            </div>
            {e.actor_id && (
              <div className="font-mono text-[11px] text-muted-foreground break-all">
                {e.actor_id}
              </div>
            )}
          </div>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="text-xs">
              <span className="font-medium capitalize">{subjectLabel}: </span>
              {renderSubjectLink(e)}
            </div>
            {changeBadges}
          </div>
        </li>
      );
    }

    return (
      <tr key={e.id} className="hover:bg-muted/30">
        <td className="py-3 px-4 text-xs text-muted-foreground whitespace-nowrap tabular-nums">
          {timestamp}
        </td>
        <td className="py-3 px-4">
          <span className="font-medium">{e.actor_email}</span>
          {e.actor_id && (
            <span className="block text-[10px] font-mono text-muted-foreground">
              {e.actor_id}
            </span>
          )}
        </td>
        <td className="py-3 px-4">
          <Badge
            variant="outline"
            className="min-w-0 break-words text-xs font-medium"
          >
            {ACTION_LABELS[e.action] ?? e.action}
          </Badge>
        </td>
        <td className="py-3 px-4">
          <span className="font-medium capitalize">{subjectLabel}: </span>
          {renderSubjectLink(e)}
        </td>
        <td className="py-3 px-4">{changeBadges}</td>
      </tr>
    );
  };

  return (
    <div>
      <AdminPageHeader
        title="Admin Audit Log"
        description="History of administrator access changes, scanning suspensions, and scans paused or resumed by an administrator."
      />

      <AdminFilterBar
        search={actorFilter}
        onSearchChange={(val) => update({ actor: val || null })}
        searchPlaceholder="Filter by administrator email..."
        activeChips={activeChips}
        onClearAll={handleClearFilters}
      >
        <select
          aria-label="Filter by action"
          value={actionFilter}
          onChange={(e) =>
            update({ action: e.target.value === "all" ? null : e.target.value })
          }
          className="h-9 rounded-md border border-input bg-background px-2.5 text-xs text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        >
          {ACTION_OPTIONS.map((opt) => (
            <option key={opt.value} value={opt.value}>
              {opt.label}
            </option>
          ))}
        </select>

        <select
          aria-label="Filter by subject type"
          value={subjectTypeFilter}
          onChange={(e) =>
            update({
              subject_type: e.target.value === "all" ? null : e.target.value,
            })
          }
          className="h-9 rounded-md border border-input bg-background px-2.5 text-xs text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        >
          {SUBJECT_TYPE_OPTIONS.map((opt) => (
            <option key={opt.value} value={opt.value}>
              {opt.label}
            </option>
          ))}
        </select>
      </AdminFilterBar>

      {isLoading ? (
        <div className="flex items-center justify-center py-20">
          <Loader2 className="h-8 w-8 animate-spin text-muted-foreground" />
        </div>
      ) : error || !data ? (
        <div className="rounded-md bg-destructive/10 p-6 text-center">
          <p className="text-destructive font-medium">
            Failed to load audit records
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
      ) : data.events.length === 0 ? (
        <Card>
          <CardContent className="py-12 text-center text-muted-foreground">
            {activeChips.length > 0
              ? "No audit events match the active filters."
              : "No audit events recorded yet."}
          </CardContent>
          <AdminPagination
            page={page}
            pageSize={limit}
            total={data.total}
            onPage={setPage}
          />
        </Card>
      ) : (
        <div className="min-w-0 rounded-md border bg-card overflow-hidden">
          {compact ? (
            <ul aria-label="Audit events" className="divide-y md:hidden">
              {data.events.map(renderItem)}
            </ul>
          ) : (
            <div className="hidden overflow-x-auto md:block">
              <table className="w-full text-sm">
                <thead className="bg-muted/50 border-b">
                  <tr>
                    <th className="py-3 px-4 text-left font-medium">
                      Timestamp
                    </th>
                    <th className="py-3 px-4 text-left font-medium">
                      Administrator
                    </th>
                    <th className="py-3 px-4 text-left font-medium">Action</th>
                    <th className="py-3 px-4 text-left font-medium">Subject</th>
                    <th className="py-3 px-4 text-left font-medium">Change</th>
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {data.events.map(renderItem)}
                </tbody>
              </table>
            </div>
          )}
          <AdminPagination
            page={page}
            pageSize={limit}
            total={data.total}
            onPage={setPage}
          />
        </div>
      )}
    </div>
  );
}
