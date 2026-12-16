import { useState, type ReactNode } from "react";
import {
  ChevronDown,
  ChevronUp,
  Compass,
  Flame,
  MapPinOff,
  ShieldAlert,
  WifiOff,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent } from "@/components/ui/card";
import { cn } from "@/lib/utils";

export type ErrorPageVariant =
  | "lost-trail"
  | "ranger-gate"
  | "campfire-out"
  | "signal-lost"
  | "empty-clearing";

export interface ErrorPageProps {
  /** Visual icon preset to render above the heading. */
  variant?: ErrorPageVariant;
  /** Optional HTTP or error code displayed in the card footer/metadata. */
  code?: string;
  /** Primary heading text. */
  title: string;
  /** Optional trailing phrase highlighted in Campfire Amber. */
  titleAccent?: string;
  /** Friendly explanation of what happened and how to recover. */
  description: ReactNode;
  /** Optional technical error details behind a toggle. */
  details?: string;
  /** Recovery action buttons or links. */
  actions?: ReactNode;
  /** ARIA role for error announcements. */
  role?: "alert" | "status";
  /** Heading element level. */
  headingLevel?: "h1" | "h2";
  /** Optional additional classes on the outer container. */
  className?: string;
}

const variantConfig: Record<
  ErrorPageVariant,
  {
    icon: typeof Compass;
    ringClass: string;
    iconClass: string;
  }
> = {
  "lost-trail": {
    icon: Compass,
    ringClass: "border-brand/30 bg-brand/15",
    iconClass: "text-brand",
  },
  "ranger-gate": {
    icon: ShieldAlert,
    ringClass: "border-destructive/30 bg-destructive/10",
    iconClass: "text-destructive",
  },
  "campfire-out": {
    icon: Flame,
    ringClass: "border-destructive/30 bg-destructive/10",
    iconClass: "text-destructive",
  },
  "signal-lost": {
    icon: WifiOff,
    ringClass: "border-border bg-secondary",
    iconClass: "text-foreground",
  },
  "empty-clearing": {
    icon: MapPinOff,
    ringClass: "border-brand/30 bg-brand/15",
    iconClass: "text-brand",
  },
};

/**
 * Trailhead Field Guide error card used across 404, 403, 500, and offline states.
 */
export function ErrorPage({
  variant = "lost-trail",
  code,
  title,
  titleAccent,
  description,
  details,
  actions,
  role,
  headingLevel = "h1",
  className,
}: ErrorPageProps) {
  const [showDetails, setShowDetails] = useState(false);
  const Heading = headingLevel;
  const { icon: Icon, ringClass, iconClass } = variantConfig[variant];

  return (
    <div
      className={cn(
        "container mx-auto flex min-h-[60vh] items-center justify-center px-4 py-12 sm:py-16",
        className,
      )}
    >
      <Card className="w-full max-w-lg border-border bg-card text-center shadow-sm">
        <CardContent className="px-6 py-8 sm:px-10 sm:py-10">
          <div className="mx-auto mb-6 flex justify-center">
            <div
              className={cn(
                "flex h-16 w-16 items-center justify-center rounded-full border",
                ringClass,
              )}
            >
              <Icon
                className={cn("h-8 w-8", iconClass)}
                strokeWidth={1.75}
                aria-hidden="true"
              />
            </div>
          </div>

          <div role={role} className="space-y-3">
            <Heading className="text-2xl font-bold tracking-tight text-foreground sm:text-3xl text-balance">
              {title}
              {titleAccent ? (
                <>
                  {" "}
                  <span className="text-brand-heading">{titleAccent}</span>
                </>
              ) : null}
            </Heading>

            <div className="mx-auto max-w-md text-base text-muted-foreground leading-relaxed">
              {description}
            </div>

            {code && (
              <div className="pt-1">
                <Badge variant="secondary" className="font-mono text-xs">
                  Error {code}
                </Badge>
              </div>
            )}
          </div>

          {actions && (
            <div className="mt-7 flex flex-col items-stretch justify-center gap-3 sm:flex-row sm:flex-wrap sm:items-center [&_a]:min-h-11 [&_button]:min-h-11 sm:[&_a]:min-h-10 sm:[&_button]:min-h-10">
              {actions}
            </div>
          )}

          {details && (
            <div className="mt-6 border-t border-border pt-4 text-left">
              <button
                type="button"
                onClick={() => setShowDetails((prev) => !prev)}
                className="inline-flex min-h-11 items-center gap-1.5 text-xs font-semibold text-muted-foreground hover:text-foreground sm:min-h-0"
                aria-expanded={showDetails}
              >
                {showDetails ? (
                  <ChevronUp className="h-3.5 w-3.5" aria-hidden="true" />
                ) : (
                  <ChevronDown className="h-3.5 w-3.5" aria-hidden="true" />
                )}
                {showDetails ? "Hide trail log" : "Show trail log"}
              </button>
              {showDetails && (
                <pre className="mt-2 max-h-40 overflow-auto rounded-md border border-border bg-muted/60 p-3 font-mono text-xs text-foreground whitespace-pre-wrap break-words">
                  {details}
                </pre>
              )}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
