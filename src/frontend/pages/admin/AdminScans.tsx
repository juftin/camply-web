import { useState } from "react";
import { Link } from "react-router-dom";
import { Loader2, Target, ExternalLink } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Switch } from "@/components/ui/switch";
import { Card, CardContent } from "@/components/ui/card";
import { AdminPageHeader } from "@/components/admin/AdminShell";
import {
  AdminFilterBar,
  type AdminFilterChip,
} from "@/components/admin/AdminFilterBar";
import { useCompactAdminList } from "@/hooks/useCompactAdminList";
import { useAdminLocation } from "@/hooks/useAdminLocation";
import { AdminPagination } from "@/components/admin/AdminPagination";
import { AdminFeedback } from "@/components/admin/AdminFeedback";
import { getApiErrorMessage } from "@/lib/api";
import { parseDateTime } from "@/lib/utils";
import { useAdminScans, useUpdateAdminScan } from "@/hooks/useAdmin";
import { useProviders } from "@/hooks/useProviders";

import type { AdminScanItem } from "@/lib/structs";

export function AdminScans() {
  const compact = useCompactAdminList();
  const { params, page, update, setPage } = useAdminLocation();
  const activeFilter = params.get("status") ?? "all";
  const eligibleFilter = params.get("eligibility") ?? "all";
  const targetStatus = params.get("target_status") ?? "all";
  const providerIdParam = params.get("provider_id") ?? "all";
  const search = params.get("search") ?? "";
  const pageSize = 50;
  const [successMessage, setSuccessMessage] = useState<string | null>(null);
  const [updatingScanId, setUpdatingScanId] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const { data: providers = [] } = useProviders();

  const parsedProviderId =
    providerIdParam !== "all" && /^\d+$/.test(providerIdParam)
      ? Number(providerIdParam)
      : undefined;
  const isActiveParam =
    activeFilter === "all" ? undefined : activeFilter === "active";
  const isEligibleParam =
    eligibleFilter === "all" ? undefined : eligibleFilter === "eligible";

  const { data, isLoading, error, refetch } = useAdminScans({
    search: search.trim() || undefined,
    provider_id: parsedProviderId,
    is_active: isActiveParam,
    is_eligible: isEligibleParam,
    limit: pageSize,
    offset: page * pageSize,
    target_status:
      targetStatus === "overdue" ||
      targetStatus === "active" ||
      targetStatus === "dormant"
        ? targetStatus
        : undefined,
  });

  const activeChips: AdminFilterChip[] = [];
  if (search.trim()) {
    activeChips.push({
      id: "search",
      label: `Search: ${search.trim()}`,
      onRemove: () => update({ search: null }),
    });
  }
  if (parsedProviderId !== undefined) {
    const provName =
      providers.find((p) => p.id === parsedProviderId)?.name ??
      `Provider #${parsedProviderId}`;
    activeChips.push({
      id: "provider",
      label: `Provider: ${provName}`,
      onRemove: () => update({ provider_id: null }),
    });
  }
  if (
    targetStatus === "overdue" ||
    targetStatus === "active" ||
    targetStatus === "dormant"
  ) {
    const labelMap = {
      overdue: "Overdue for check",
      active: "Eligible, not overdue",
      dormant: "Dormant",
    };
    activeChips.push({
      id: "target_status",
      label: `Target: ${labelMap[targetStatus]}`,
      onRemove: () => update({ target_status: null }),
    });
  }
  if (activeFilter !== "all") {
    activeChips.push({
      id: "status",
      label: `Setting: ${activeFilter === "active" ? "Active" : "Paused"}`,
      onRemove: () => update({ status: null }),
    });
  }
  if (eligibleFilter !== "all") {
    activeChips.push({
      id: "eligibility",
      label: `Eligibility: ${eligibleFilter === "eligible" ? "Eligible" : "Ineligible"}`,
      onRemove: () => update({ eligibility: null }),
    });
  }

  const handleClearFilters = () => {
    update({
      search: null,
      provider_id: null,
      target_status: null,
      status: null,
      eligibility: null,
    });
  };

  const updateScanMutation = useUpdateAdminScan();

  const handleToggleScan = async (
    scanId: string,
    current: boolean,
    userScanningEnabled: boolean,
  ) => {
    if (!current && !userScanningEnabled) {
      setErrorMessage(
        "Cannot resume this scan while the owner’s scanning access is suspended.",
      );
      return;
    }
    setErrorMessage(null);
    setSuccessMessage(null);
    try {
      setUpdatingScanId(scanId);
      await updateScanMutation.mutateAsync({
        scanId,
        payload: { is_active: !current },
      });
      setSuccessMessage(
        current ? "Scan paused." : "Scan resumed and eligible for checks.",
      );
    } catch (err: unknown) {
      setErrorMessage(getApiErrorMessage(err));
    } finally {
      setUpdatingScanId(null);
    }
  };

  const renderRow = (s: AdminScanItem) => {
    const isUpdating = updatingScanId === s.id;
    const destination =
      s.destination_name || s.campground_name || "Unknown Destination";

    const owner = (
      <>
        <Link
          to={`/admin/users/${s.user_id}`}
          className="font-medium hover:underline text-foreground block"
        >
          {s.user_email}
        </Link>
        {!s.user_scanning_enabled && (
          <Badge variant="warning" className="text-[10px] mt-0.5">
            Scanning suspended
          </Badge>
        )}
      </>
    );
    const place = (
      <>
        <div className="font-medium">{destination}</div>
        <div className="text-xs text-muted-foreground">
          {s.provider_name || `Provider #${s.provider_id}`}
          {s.destination_type === "scheduled_tour" && " · Scheduled tour"}
          {s.destination_type === "wilderness_permit" && " · Wilderness permit"}
          {s.destination_type === "recreation_area" && (
            <>
              {" · "}
              {s.coverage_mode === "all"
                ? "All campgrounds"
                : "Selected campgrounds"}
            </>
          )}
        </div>
      </>
    );
    const dates = `${s.start_date} → ${s.end_date}`;
    const setting = (
      <div className="flex items-center gap-2">
        <Switch
          aria-label={`Saved active scan for ${s.user_email} at ${destination}`}
          checked={s.is_active}
          disabled={isUpdating || updateScanMutation.isPending}
          onCheckedChange={() =>
            handleToggleScan(s.id, s.is_active, s.user_scanning_enabled)
          }
        />
        <span className="text-xs">{s.is_active ? "Active" : "Paused"}</span>
      </div>
    );
    const eligibility =
      s.status === "expired" ? (
        <Badge variant="secondary" className="whitespace-nowrap text-xs">
          Expired
        </Badge>
      ) : s.is_eligible ? (
        <Badge variant="success" className="whitespace-nowrap text-xs">
          Eligible
        </Badge>
      ) : (
        <Badge variant="secondary" className="whitespace-nowrap text-xs">
          {s.user_scanning_enabled ? "Scan paused" : "Owner scanning suspended"}
        </Badge>
      );
    const lastChecked = s.last_checked_at
      ? (() => {
          const parsed = parseDateTime(s.last_checked_at);
          const secondsAgo = Math.max(
            0,
            Math.floor((Date.now() - parsed.getTime()) / 1000),
          );
          return (
            <time
              dateTime={s.last_checked_at}
              className="block leading-tight tabular-nums"
            >
              <span className="block whitespace-nowrap">
                {parsed.toLocaleDateString()}
              </span>
              <span className="block whitespace-nowrap text-muted-foreground">
                {parsed.toLocaleTimeString()} · {secondsAgo}s ago
              </span>
            </time>
          );
        })()
      : "Never";
    const target = (
      <Button asChild variant="ghost" size="sm" className="h-7 px-2 text-xs">
        <Link
          to={
            s.target_id
              ? `/admin/targets/${s.target_id}`
              : `/admin/scans/${s.id}`
          }
          className="gap-1"
        >
          <Target className="h-3 w-3 text-primary" /> Target
        </Link>
      </Button>
    );
    const actions = (
      <Button asChild variant="ghost" size="sm" className="h-7 px-2 text-xs">
        <Link
          to={`/admin/scans/${s.id}`}
          className="inline-flex items-center gap-1"
        >
          Details <ExternalLink className="h-3 w-3" />
        </Link>
      </Button>
    );
    if (compact) {
      return (
        <li
          key={s.id}
          className="min-w-0 break-words space-y-2 p-4 [&_a]:min-h-11 [&_button:not([role=switch])]:min-h-11 [&_button[role=switch]]:relative [&_button[role=switch]]:before:absolute [&_button[role=switch]]:before:-inset-y-3 [&_button[role=switch]]:before:inset-x-0"
        >
          {place}
          {owner}
          <p className="text-sm">{dates}</p>
          <div className="flex flex-wrap items-center justify-between gap-3">
            {setting}
            {eligibility}
          </div>
          <div className="text-xs text-muted-foreground">
            Last checked {lastChecked}
          </div>
          <div className="flex items-center gap-2">
            {target}
            {actions}
          </div>
        </li>
      );
    }
    return (
      <tr key={s.id} className="hover:bg-muted/30 transition-colors">
        <td className="py-3 pl-4 pr-2.5">{owner}</td>
        <td className="py-3 px-2.5">{place}</td>
        <td className="py-3 px-2.5 text-xs tabular-nums leading-tight">
          <span className="block whitespace-nowrap">{s.start_date}</span>
          <span className="block whitespace-nowrap text-muted-foreground">
            → {s.end_date}
          </span>
        </td>
        <td className="py-3 px-2.5">{setting}</td>
        <td className="py-3 px-2.5">{eligibility}</td>
        <td className="py-3 px-2.5 text-xs">{lastChecked}</td>
        <td className="py-3 px-2.5">{target}</td>
        <td className="py-3 pl-2.5 pr-4 text-right">{actions}</td>
      </tr>
    );
  };

  return (
    <div>
      <AdminPageHeader
        title="Scan Management"
        description="Review all users’ scans, pause or resume them, and inspect shared targets."
      />
      <AdminFeedback message={successMessage} />
      <p className="text-sm text-muted-foreground mb-4">
        Active is the saved scan setting. A scan is eligible for checks only
        when it is active and its owner has scanning access. Matching scans
        share a target.
      </p>

      {errorMessage && (
        <div
          role="alert"
          className="mb-4 rounded-md bg-destructive/10 border border-destructive/30 p-3 text-destructive text-sm flex items-center justify-between"
        >
          <span>{errorMessage}</span>
          <Button
            variant="ghost"
            size="sm"
            onClick={() => setErrorMessage(null)}
          >
            Dismiss
          </Button>
        </div>
      )}

      <AdminFilterBar
        search={search}
        onSearchChange={(val) => update({ search: val || null })}
        searchPlaceholder="Search by email, campground, area, or scan ID..."
        activeChips={activeChips}
        onClearAll={handleClearFilters}
      >
        <select
          aria-label="Filter by provider"
          value={providerIdParam}
          onChange={(e) =>
            update({
              provider_id: e.target.value === "all" ? null : e.target.value,
            })
          }
          className="h-9 rounded-md border border-input bg-background px-2.5 text-xs text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        >
          <option value="all">All providers</option>
          {providers.map((p) => (
            <option key={p.id} value={String(p.id)}>
              {p.name}
            </option>
          ))}
        </select>

        <select
          aria-label="Filter by target status"
          value={targetStatus}
          onChange={(e) =>
            update({
              target_status: e.target.value === "all" ? null : e.target.value,
            })
          }
          className="h-9 rounded-md border border-input bg-background px-2.5 text-xs text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        >
          <option value="all">All targets</option>
          <option value="overdue">Overdue for check</option>
          <option value="active">Eligible, not overdue</option>
          <option value="dormant">Dormant (no eligible scans)</option>
        </select>

        <select
          aria-label="Filter by scan setting"
          value={activeFilter}
          onChange={(e) =>
            update({ status: e.target.value === "all" ? null : e.target.value })
          }
          className="h-9 rounded-md border border-input bg-background px-2.5 text-xs text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        >
          <option value="all">All settings</option>
          <option value="active">Active</option>
          <option value="paused">Paused</option>
        </select>

        <select
          aria-label="Filter by check eligibility"
          value={eligibleFilter}
          onChange={(e) =>
            update({
              eligibility: e.target.value === "all" ? null : e.target.value,
            })
          }
          className="h-9 rounded-md border border-input bg-background px-2.5 text-xs text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        >
          <option value="all">All eligibility</option>
          <option value="eligible">Eligible</option>
          <option value="ineligible">Ineligible</option>
        </select>
      </AdminFilterBar>

      {isLoading ? (
        <div className="flex items-center justify-center py-20">
          <Loader2 className="h-8 w-8 animate-spin text-muted-foreground" />
        </div>
      ) : error || !data ? (
        <div className="rounded-md bg-destructive/10 p-6 text-center">
          <p className="text-destructive font-medium">Failed to load scans</p>
          <Button
            variant="outline"
            size="sm"
            className="mt-2"
            onClick={() => refetch()}
          >
            Retry
          </Button>
        </div>
      ) : data.scans.length === 0 ? (
        <Card>
          <CardContent className="py-12 text-center text-muted-foreground">
            No scans found matching current filters.
          </CardContent>
          <AdminPagination
            page={page}
            pageSize={pageSize}
            total={data.total}
            onPage={setPage}
          />
        </Card>
      ) : (
        <div className="min-w-0 rounded-md border bg-card overflow-hidden">
          {compact ? (
            <ul aria-label="Scans" className="divide-y md:hidden">
              {data.scans.map(renderRow)}
            </ul>
          ) : (
            <div className="hidden overflow-x-auto md:block">
              <table className="w-full text-sm">
                <thead className="bg-muted/50 border-b">
                  <tr>
                    <th className="py-3 pl-4 pr-2.5 text-left font-medium whitespace-nowrap">
                      Owner
                    </th>
                    <th className="py-3 px-2.5 text-left font-medium whitespace-nowrap">
                      Campground
                    </th>
                    <th className="py-3 px-2.5 text-left font-medium whitespace-nowrap">
                      Dates
                    </th>
                    <th className="py-3 px-2.5 text-left font-medium whitespace-nowrap">
                      Scan setting
                    </th>
                    <th className="py-3 px-2.5 text-left font-medium whitespace-nowrap">
                      Eligibility
                    </th>
                    <th className="py-3 px-2.5 text-left font-medium whitespace-nowrap">
                      Last Checked
                    </th>
                    <th className="py-3 px-2.5 text-left font-medium whitespace-nowrap">
                      Target
                    </th>
                    <th className="py-3 pl-2.5 pr-4 text-right font-medium whitespace-nowrap">
                      Actions
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y">{data.scans.map(renderRow)}</tbody>
              </table>
            </div>
          )}
          <AdminPagination
            page={page}
            pageSize={pageSize}
            total={data.total}
            onPage={setPage}
          />
        </div>
      )}
    </div>
  );
}
