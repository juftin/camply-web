import { AlertTriangle, CheckCircle2, MinusCircle, X } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { providerFailureLabel } from "@/components/admin/labels";
import { cn } from "@/lib/utils";
import type { ProviderHealthItem } from "@/lib/structs";

interface AdminProviderHealthTableProps {
  items: ProviderHealthItem[];
  selectedProviderKey?: string | null;
  onSelectProvider?: (providerKey: string | null) => void;
  rangeLabel?: string;
}

function StatusBadge({ status }: { status: ProviderHealthItem["status"] }) {
  if (status === "healthy") {
    return (
      <Badge
        variant="outline"
        className="gap-1 border-emerald-500/35 bg-emerald-500/10 text-emerald-800 dark:text-emerald-300"
      >
        <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
        Healthy
      </Badge>
    );
  }
  if (status === "degraded") {
    return (
      <Badge
        variant="outline"
        className="gap-1 border-amber-500/40 bg-amber-500/10 text-amber-800 dark:text-amber-300"
      >
        <AlertTriangle className="h-3 w-3" aria-hidden="true" />
        Degraded
      </Badge>
    );
  }
  if (status === "idle") {
    return (
      <Badge variant="secondary" className="gap-1 text-muted-foreground">
        <MinusCircle className="h-3 w-3" aria-hidden="true" />
        Idle
      </Badge>
    );
  }
  return (
    <Badge variant="outline" className="text-muted-foreground">
      Unavailable
    </Badge>
  );
}

function FailureCounts({
  counts,
}: {
  counts: ProviderHealthItem["failure_counts"];
}) {
  if (counts == null)
    return <span className="text-muted-foreground">Unavailable</span>;
  const failures = Object.entries(counts).sort(([, a], [, b]) => b - a);
  if (failures.length === 0)
    return <span className="text-muted-foreground">None recorded</span>;
  return (
    <ul className="space-y-1 text-xs">
      {failures.map(([reason, count]) => (
        <li key={reason} className="flex justify-between gap-3">
          <span>{providerFailureLabel(reason)}</span>
          <span className="tabular-nums">
            {Math.round(count).toLocaleString()}
          </span>
        </li>
      ))}
    </ul>
  );
}

/**
 * Per-provider health summary table for the Booking Providers metrics domain.
 * Clicking a provider row filters the domain charts to that provider.
 */
export function AdminProviderHealthTable({
  items,
  selectedProviderKey,
  onSelectProvider,
  rangeLabel = "24h",
}: AdminProviderHealthTableProps) {
  if (items.length === 0) return null;

  const selectedItem = selectedProviderKey
    ? items.find((item) => item.provider_key === selectedProviderKey)
    : null;

  return (
    <section
      aria-label="Booking provider health"
      className="rounded-xl border border-border bg-card"
    >
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border px-4 py-3">
        <div>
          <h2 className="text-sm font-semibold text-foreground">
            Provider health overview
          </h2>
          <p className="text-xs text-muted-foreground">
            Select a provider to filter charts below. Failure causes cover scan
            and catalog attempts in the {rangeLabel} window.
          </p>
        </div>

        {selectedProviderKey && onSelectProvider && (
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => onSelectProvider(null)}
            className="h-8 gap-1.5 text-xs"
          >
            Filtered: {selectedItem?.provider_name ?? selectedProviderKey}
            <X className="h-3.5 w-3.5" aria-hidden="true" />
          </Button>
        )}
      </div>

      <div className="overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead>
            <tr className="border-b border-border bg-muted/30 text-xs font-medium text-muted-foreground">
              <th className="px-4 py-2.5">Provider</th>
              <th className="px-4 py-2.5">Status</th>
              <th className="px-4 py-2.5 text-right">Active targets</th>
              <th className="px-4 py-2.5 text-right">Overdue</th>
              <th className="px-4 py-2.5 text-right">Checks ({rangeLabel})</th>
              <th className="px-4 py-2.5 text-right">Errors</th>
              <th className="px-4 py-2.5 text-right">Error rate</th>
              <th scope="col" className="px-4 py-2.5">
                Failure causes
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border/70">
            {items.map((item) => {
              const isSelected = selectedProviderKey === item.provider_key;
              return (
                <tr
                  key={item.provider_key}
                  onClick={
                    onSelectProvider
                      ? () =>
                          onSelectProvider(
                            isSelected ? null : item.provider_key,
                          )
                      : undefined
                  }
                  className={cn(
                    "transition-colors",
                    onSelectProvider && "cursor-pointer hover:bg-muted/40",
                    isSelected && "bg-primary/10",
                  )}
                >
                  <td className="px-4 py-2.5 font-medium text-foreground">
                    {onSelectProvider ? (
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          onSelectProvider(
                            isSelected ? null : item.provider_key,
                          );
                        }}
                        className="text-left font-medium hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                        aria-pressed={isSelected}
                      >
                        {item.provider_name}
                      </button>
                    ) : (
                      item.provider_name
                    )}
                    {!item.enabled && (
                      <span className="ml-2 text-xs font-normal text-muted-foreground">
                        (disabled)
                      </span>
                    )}
                  </td>
                  <td className="px-4 py-2.5">
                    <StatusBadge status={item.status} />
                  </td>
                  <td className="px-4 py-2.5 text-right tabular-nums">
                    {item.active_targets.toLocaleString()}
                  </td>
                  <td
                    className={cn(
                      "px-4 py-2.5 text-right tabular-nums",
                      item.overdue_targets > 0
                        ? "font-semibold text-amber-700 dark:text-amber-300"
                        : "text-muted-foreground",
                    )}
                  >
                    {item.overdue_targets.toLocaleString()}
                  </td>
                  <td className="px-4 py-2.5 text-right tabular-nums">
                    {item.checks_total == null
                      ? "Unavailable"
                      : Math.round(item.checks_total).toLocaleString()}
                  </td>
                  <td
                    className={cn(
                      "px-4 py-2.5 text-right tabular-nums",
                      (item.errors_total ?? 0) > 0 &&
                        "font-semibold text-destructive",
                    )}
                  >
                    {item.errors_total == null
                      ? "Unavailable"
                      : Math.round(item.errors_total).toLocaleString()}
                  </td>
                  <td
                    className={cn(
                      "px-4 py-2.5 text-right tabular-nums",
                      item.error_rate_pct != null && item.error_rate_pct >= 5
                        ? "font-semibold text-destructive"
                        : item.error_rate_pct != null && item.error_rate_pct > 0
                          ? "text-amber-700 dark:text-amber-300"
                          : "text-muted-foreground",
                    )}
                  >
                    {item.error_rate_pct == null
                      ? item.status === "unavailable"
                        ? "Unavailable"
                        : "—"
                      : `${item.error_rate_pct.toFixed(2)}%`}
                  </td>
                  <td className="min-w-40 px-4 py-2.5 align-top">
                    <FailureCounts counts={item.failure_counts} />
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}
