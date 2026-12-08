import { useTheme } from "@/hooks/use-theme";
import { cn } from "@/lib/utils";

export interface ProviderLogoProps {
  /** Provider display name used for accessible alt text. */
  name: string;
  /** File slug under `public/branding/providers/<slug>[-dark].svg` for emblems, or omitted for wordmarks. */
  slug?: string;
  /** Optional static image path (e.g. Recreation.gov wordmark). */
  wordmarkSrc?: string;
  className?: string;
}

/** Render a provider logo that adapts cleanly to both light and dark themes. */
export function ProviderLogo({
  name,
  slug,
  wordmarkSrc,
  className,
}: ProviderLogoProps) {
  const { userTheme } = useTheme();
  const isDark = userTheme === "dark";

  if (wordmarkSrc) {
    return (
      <div className={cn("mb-2 flex h-11 items-center", className)}>
        <img
          src={wordmarkSrc}
          alt={`${name} logo`}
          width={185}
          height={24}
          className={cn(
            "max-h-9 max-w-full object-contain self-center transition-[filter]",
            isDark && "brightness-0 invert opacity-90",
          )}
        />
      </div>
    );
  }

  if (!slug) {
    return null;
  }

  return (
    <div className={cn("mb-2 flex h-11 items-center", className)}>
      <img
        src={`${import.meta.env.BASE_URL}branding/providers/${slug}${isDark ? "-dark" : ""}.svg`}
        alt={`${name} logo`}
        width={44}
        height={44}
        className="h-11 w-11 rounded-xl shadow-xs"
      />
    </div>
  );
}
