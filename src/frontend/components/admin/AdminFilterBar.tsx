import type { ReactNode } from "react";
import { Search, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { cn } from "@/lib/utils";

export interface AdminFilterChip {
  id: string;
  label: string;
  onRemove: () => void;
}

interface AdminFilterBarProps {
  search?: string;
  onSearchChange?: (value: string) => void;
  searchPlaceholder?: string;
  searchAriaLabel?: string;
  children?: ReactNode;
  activeChips?: AdminFilterChip[];
  onClearAll?: () => void;
  className?: string;
}

/**
 * Unified admin filter toolbar with optional free-text search, structured
 * filter controls, removable active filter chips, and one-click reset.
 */
export function AdminFilterBar({
  search,
  onSearchChange,
  searchPlaceholder = "Search…",
  searchAriaLabel,
  children,
  activeChips = [],
  onClearAll,
  className,
}: AdminFilterBarProps) {
  const hasActiveFilters = activeChips.length > 0;

  return (
    <div
      className={cn(
        "mb-6 space-y-3 rounded-xl border border-border bg-card p-3.5",
        className,
      )}
    >
      <div className="flex flex-col gap-2.5 lg:flex-row lg:flex-wrap lg:items-center">
        {onSearchChange && (
          <div className="relative min-w-0 flex-1 lg:min-w-[240px]">
            <Search
              className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground"
              aria-hidden="true"
            />
            <Input
              value={search ?? ""}
              onChange={(e) => onSearchChange(e.target.value)}
              placeholder={searchPlaceholder}
              aria-label={searchAriaLabel ?? searchPlaceholder}
              className="h-9 pl-9 pr-8"
            />
            {search && (
              <button
                type="button"
                onClick={() => onSearchChange("")}
                aria-label="Clear search"
                className="absolute right-2 top-1/2 -translate-y-1/2 rounded p-1 text-muted-foreground hover:text-foreground"
              >
                <X className="h-3.5 w-3.5" aria-hidden="true" />
              </button>
            )}
          </div>
        )}

        {children && (
          <div className="flex flex-wrap items-center gap-2">{children}</div>
        )}
      </div>

      {hasActiveFilters && (
        <div
          className="flex flex-wrap items-center gap-1.5 border-t border-border/60 pt-2.5"
          aria-label="Active filters"
        >
          {activeChips.map((chip) => (
            <span
              key={chip.id}
              className="inline-flex items-center gap-1 rounded-md border border-border bg-muted/50 px-2 py-0.5 text-xs text-foreground"
            >
              <span>{chip.label}</span>
              <button
                type="button"
                onClick={chip.onRemove}
                aria-label={`Remove ${chip.label}`}
                className="rounded p-0.5 text-muted-foreground hover:text-foreground"
              >
                <X className="h-3 w-3" aria-hidden="true" />
              </button>
            </span>
          ))}

          {onClearAll && (
            <Button
              type="button"
              variant="ghost"
              size="sm"
              onClick={onClearAll}
              className="ml-auto h-7 px-2 text-xs text-muted-foreground hover:text-foreground"
            >
              Clear filters
            </Button>
          )}
        </div>
      )}
    </div>
  );
}
