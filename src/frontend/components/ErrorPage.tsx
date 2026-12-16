import { useState, type ReactNode } from "react";
import { ChevronDown, ChevronUp } from "lucide-react";
import { Card, CardContent } from "@/components/ui/card";
import { cn } from "@/lib/utils";

export type ErrorPageVariant =
  | "lost-trail"
  | "ranger-gate"
  | "campfire-out"
  | "signal-lost"
  | "empty-clearing";

export interface ErrorPageProps {
  /** Visual scene to render above the heading. */
  variant?: ErrorPageVariant;
  /** Optional HTTP or error code displayed on the trail marker. */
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

function ErrorIllustration({
  variant,
  code,
}: {
  variant: ErrorPageVariant;
  code?: string;
}) {
  return (
    <div className="mx-auto mb-6 flex justify-center">
      <svg
        viewBox="0 0 240 156"
        className="h-36 w-56 sm:h-40 sm:w-64"
        fill="none"
        aria-hidden="true"
      >
        {/* Warm ground horizon */}
        <path
          d="M20 132 H220"
          stroke="hsl(var(--border))"
          strokeWidth="2"
          strokeLinecap="round"
        />
        <path
          d="M42 138 H198"
          stroke="hsl(var(--border))"
          strokeWidth="1.5"
          strokeLinecap="round"
          strokeDasharray="4 6"
        />

        {variant === "lost-trail" && (
          <>
            {/* Distant pine */}
            <path
              d="M48 132 V106 M48 80 L35 104 H61 Z M48 68 L38 88 H58 Z"
              stroke="hsl(var(--foreground))"
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
              fill="hsl(var(--accent))"
            />
            {/* Cozy A-frame tent */}
            <path
              d="M72 132 L106 72 L140 132 Z"
              fill="hsl(var(--secondary))"
              stroke="hsl(var(--foreground))"
              strokeWidth="2"
              strokeLinejoin="round"
            />
            <path
              d="M95 132 L106 102 L117 132 Z"
              fill="var(--brand)"
              stroke="hsl(var(--foreground))"
              strokeWidth="2"
              strokeLinejoin="round"
            />
            {/* Tent guy line */}
            <path
              d="M72 132 L60 132"
              stroke="hsl(var(--muted-foreground))"
              strokeWidth="1.5"
              strokeLinecap="round"
            />
            {/* Trail signpost with 404 */}
            <rect
              x="167"
              y="72"
              width="6"
              height="60"
              rx="2"
              fill="hsl(var(--muted))"
              stroke="hsl(var(--foreground))"
              strokeWidth="2"
            />
            <path
              d="M144 76 H196 L204 86 L196 96 H144 Z"
              fill="var(--brand)"
              stroke="hsl(var(--foreground))"
              strokeWidth="2"
              strokeLinejoin="round"
            />
            <text
              x="170"
              y="90"
              textAnchor="middle"
              fill="var(--brand-foreground)"
              fontSize="12"
              fontWeight="700"
              fontFamily="Bitter, Georgia, serif"
            >
              {code ?? "404"}
            </text>
            {/* Second tilted sign pointing off-trail */}
            <path
              d="M196 102 H148 L140 111 L148 120 H196 Z"
              fill="hsl(var(--card))"
              stroke="hsl(var(--foreground))"
              strokeWidth="2"
              strokeLinejoin="round"
            />
            <circle
              cx="170"
              cy="111"
              r="2"
              fill="hsl(var(--muted-foreground))"
            />
            <circle
              cx="160"
              cy="111"
              r="2"
              fill="hsl(var(--muted-foreground))"
            />
            <circle
              cx="180"
              cy="111"
              r="2"
              fill="hsl(var(--muted-foreground))"
            />
            {/* Winding dashed trail */}
            <path
              d="M122 132 C132 126, 142 128, 152 132"
              stroke="var(--brand)"
              strokeWidth="2"
              strokeLinecap="round"
              strokeDasharray="3 4"
            />
            {/* Little stars */}
            <circle cx="84" cy="48" r="2" fill="var(--brand)" />
            <circle
              cx="156"
              cy="44"
              r="1.5"
              fill="hsl(var(--muted-foreground))"
            />
          </>
        )}

        {variant === "ranger-gate" && (
          <>
            {/* Pine trees */}
            <path
              d="M46 132 V108 M46 82 L34 106 H58 Z M46 70 L37 90 H55 Z"
              stroke="hsl(var(--foreground))"
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
              fill="hsl(var(--accent))"
            />
            <path
              d="M194 132 V108 M194 82 L182 106 H206 Z M194 70 L185 90 H203 Z"
              stroke="hsl(var(--foreground))"
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
              fill="hsl(var(--accent))"
            />
            {/* Gate posts */}
            <rect
              x="76"
              y="78"
              width="10"
              height="54"
              rx="2"
              fill="hsl(var(--secondary))"
              stroke="hsl(var(--foreground))"
              strokeWidth="2"
            />
            <rect
              x="154"
              y="78"
              width="10"
              height="54"
              rx="2"
              fill="hsl(var(--secondary))"
              stroke="hsl(var(--foreground))"
              strokeWidth="2"
            />
            {/* Gate crossbar */}
            <rect
              x="68"
              y="92"
              width="104"
              height="12"
              rx="4"
              fill="hsl(var(--card))"
              stroke="hsl(var(--foreground))"
              strokeWidth="2"
            />
            {/* Amber hazard stripes on gate */}
            <path
              d="M84 92 L92 104 M102 92 L110 104 M130 92 L138 104 M148 92 L156 104"
              stroke="var(--brand)"
              strokeWidth="3"
              strokeLinecap="round"
            />
            {/* Ranger badge */}
            <path
              d="M120 56 L142 66 V84 C142 98 132 108 120 114 C108 108 98 98 98 84 V66 Z"
              fill="var(--brand)"
              stroke="hsl(var(--foreground))"
              strokeWidth="2"
              strokeLinejoin="round"
            />
            <text
              x="120"
              y="91"
              textAnchor="middle"
              fill="var(--brand-foreground)"
              fontSize="13"
              fontWeight="700"
              fontFamily="Bitter, Georgia, serif"
            >
              {code ?? "403"}
            </text>
          </>
        )}

        {variant === "campfire-out" && (
          <>
            {/* Pine silhouette */}
            <path
              d="M50 132 V108 M50 84 L38 106 H62 Z"
              stroke="hsl(var(--foreground))"
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
              fill="hsl(var(--accent))"
            />
            {/* Gentle smoke wisps */}
            <path
              d="M110 80 C104 68, 118 60, 112 46"
              stroke="hsl(var(--muted-foreground))"
              strokeWidth="2"
              strokeLinecap="round"
              strokeDasharray="4 4"
            />
            <path
              d="M130 78 C136 66, 122 56, 128 42"
              stroke="hsl(var(--muted-foreground))"
              strokeWidth="2"
              strokeLinecap="round"
              strokeDasharray="4 4"
            />
            {/* Crossed logs */}
            <rect
              x="86"
              y="108"
              width="68"
              height="11"
              rx="5"
              transform="rotate(-14 120 113)"
              fill="hsl(var(--secondary))"
              stroke="hsl(var(--foreground))"
              strokeWidth="2"
            />
            <rect
              x="86"
              y="108"
              width="68"
              height="11"
              rx="5"
              transform="rotate(14 120 113)"
              fill="hsl(var(--secondary))"
              stroke="hsl(var(--foreground))"
              strokeWidth="2"
            />
            {/* Tiny amber ember */}
            <path
              d="M120 88 C126 96, 128 103, 120 107 C112 103, 114 96, 120 88 Z"
              fill="var(--brand)"
              stroke="hsl(var(--foreground))"
              strokeWidth="2"
              strokeLinejoin="round"
            />
            {/* Stone ring */}
            <ellipse
              cx="88"
              cy="128"
              rx="9"
              ry="5"
              fill="hsl(var(--muted))"
              stroke="hsl(var(--foreground))"
              strokeWidth="2"
            />
            <ellipse
              cx="110"
              cy="130"
              rx="10"
              ry="5"
              fill="hsl(var(--muted))"
              stroke="hsl(var(--foreground))"
              strokeWidth="2"
            />
            <ellipse
              cx="132"
              cy="130"
              rx="10"
              ry="5"
              fill="hsl(var(--muted))"
              stroke="hsl(var(--foreground))"
              strokeWidth="2"
            />
            <ellipse
              cx="152"
              cy="128"
              rx="9"
              ry="5"
              fill="hsl(var(--muted))"
              stroke="hsl(var(--foreground))"
              strokeWidth="2"
            />
            {/* Trail tag */}
            {code && (
              <>
                <rect
                  x="166"
                  y="74"
                  width="44"
                  height="24"
                  rx="6"
                  fill="hsl(var(--card))"
                  stroke="hsl(var(--foreground))"
                  strokeWidth="2"
                />
                <text
                  x="188"
                  y="90"
                  textAnchor="middle"
                  fill="hsl(var(--foreground))"
                  fontSize="12"
                  fontWeight="700"
                  fontFamily="Bitter, Georgia, serif"
                >
                  {code}
                </text>
              </>
            )}
          </>
        )}

        {variant === "signal-lost" && (
          <>
            {/* Mountain peaks */}
            <path
              d="M36 132 L84 68 L118 110 L146 78 L196 132 Z"
              fill="hsl(var(--accent))"
              stroke="hsl(var(--foreground))"
              strokeWidth="2"
              strokeLinejoin="round"
            />
            {/* Snow/ridge line */}
            <path
              d="M72 84 L84 68 L96 84"
              stroke="hsl(var(--foreground))"
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
            {/* Radio / lantern beacon */}
            <path
              d="M146 78 V52"
              stroke="hsl(var(--foreground))"
              strokeWidth="2"
              strokeLinecap="round"
            />
            <circle
              cx="146"
              cy="48"
              r="5"
              fill="var(--brand)"
              stroke="hsl(var(--foreground))"
              strokeWidth="2"
            />
            {/* Broken signal arcs */}
            <path
              d="M132 38 C136 34, 141 32, 146 32"
              stroke="var(--brand)"
              strokeWidth="2"
              strokeLinecap="round"
            />
            <path
              d="M160 38 C156 34, 151 32, 146 32"
              stroke="hsl(var(--muted-foreground))"
              strokeWidth="2"
              strokeLinecap="round"
              strokeDasharray="2 4"
            />
            <path
              d="M124 30 C130 24, 138 22, 146 22"
              stroke="hsl(var(--muted-foreground))"
              strokeWidth="2"
              strokeLinecap="round"
              strokeDasharray="3 4"
            />
            {/* Tiny tent at base */}
            <path
              d="M60 132 L76 106 L92 132 Z"
              fill="var(--brand)"
              stroke="hsl(var(--foreground))"
              strokeWidth="2"
              strokeLinejoin="round"
            />
          </>
        )}

        {variant === "empty-clearing" && (
          <>
            {/* Pine trees framing an empty clearing */}
            <path
              d="M52 132 V102 M52 72 L36 100 H68 Z M52 58 L40 80 H64 Z"
              stroke="hsl(var(--foreground))"
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
              fill="hsl(var(--accent))"
            />
            <path
              d="M188 132 V104 M188 76 L174 102 H202 Z M188 64 L178 84 H198 Z"
              stroke="hsl(var(--foreground))"
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
              fill="hsl(var(--accent))"
            />
            {/* Compass / magnifying marker in center */}
            <circle
              cx="116"
              cy="88"
              r="24"
              fill="hsl(var(--card))"
              stroke="hsl(var(--foreground))"
              strokeWidth="2"
            />
            <circle
              cx="116"
              cy="88"
              r="16"
              fill="hsl(var(--secondary))"
              stroke="var(--brand)"
              strokeWidth="2"
              strokeDasharray="4 3"
            />
            {/* Compass needle */}
            <path
              d="M116 74 L121 88 L116 102 L111 88 Z"
              fill="var(--brand)"
              stroke="hsl(var(--foreground))"
              strokeWidth="1.5"
              strokeLinejoin="round"
            />
            <path
              d="M134 106 L150 122"
              stroke="hsl(var(--foreground))"
              strokeWidth="4"
              strokeLinecap="round"
            />
          </>
        )}
      </svg>
    </div>
  );
}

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

  return (
    <div
      className={cn(
        "container mx-auto flex min-h-[60vh] items-center justify-center px-4 py-12 sm:py-16",
        className,
      )}
    >
      <Card className="w-full max-w-lg border-border bg-card text-center shadow-sm">
        <CardContent className="px-6 py-8 sm:px-10 sm:py-10">
          <ErrorIllustration variant={variant} code={code} />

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
