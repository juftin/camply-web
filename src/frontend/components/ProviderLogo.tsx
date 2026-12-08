import { useTheme } from "@/hooks/use-theme";
import { cn } from "@/lib/utils";

export type ProviderLogoThemeMode =
  | "dual"
  | "dark-on-transparent"
  | "white-on-transparent";

export interface ProviderLogoConfig {
  /** Image URL for light mode (and default when `darkSrc` is not provided). */
  src: string;
  /** Optional dedicated transparent dark-mode image URL when `mode` is `"dual"`. */
  darkSrc?: string;
  /** How the logo adapts between light and dark themes. */
  mode: ProviderLogoThemeMode;
}

export interface ProviderLogoProps {
  /** Provider display name used for accessible alt text. */
  name: string;
  logo?: ProviderLogoConfig;
  className?: string;
}

/** Render an official provider logo with native transparent light and dark mode adaptation. */
export function ProviderLogo({ name, logo, className }: ProviderLogoProps) {
  const { userTheme } = useTheme();
  const isDark = userTheme === "dark";

  if (!logo) {
    return null;
  }

  const src =
    logo.mode === "dual" && isDark && logo.darkSrc ? logo.darkSrc : logo.src;

  const imgFilterClass =
    logo.mode === "dark-on-transparent" && isDark
      ? "brightness-0 invert opacity-90"
      : logo.mode === "white-on-transparent" && !isDark
        ? "brightness-0 opacity-85"
        : undefined;

  return (
    <div
      className={cn(
        "ml-auto inline-flex max-w-[150px] shrink-0 items-center justify-end",
        className,
      )}
    >
      <img
        src={src}
        alt={`${name} logo`}
        className={cn(
          "max-h-9 max-w-full w-auto object-contain object-right transition-[filter]",
          imgFilterClass,
        )}
      />
    </div>
  );
}
