import { useTheme } from "@/hooks/use-theme";
import { cn } from "@/lib/utils";

export type ProviderLogoThemeMode =
  | "adaptive"
  | "dual"
  | "dark-on-transparent"
  | "white-on-transparent"
  | "dark-pill";

export interface ProviderLogoConfig {
  /** Image URL for light mode (and default when `darkSrc` is not provided). */
  src: string;
  /** Optional dedicated dark-mode image URL when `mode` is `"dual"`. */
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

/** Render an official provider logo with clean light and dark mode adaptation. */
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

  const wrapperClass =
    logo.mode === "dark-pill" && isDark
      ? "rounded-lg bg-white/95 px-2.5 py-1.5 shadow-xs"
      : undefined;

  return (
    <div className={cn("mb-2 flex h-12 items-center", className)}>
      <div className={cn("inline-flex max-w-full items-center", wrapperClass)}>
        <img
          src={src}
          alt={`${name} logo`}
          className={cn(
            "max-h-10 max-w-[190px] w-auto object-contain transition-[filter]",
            imgFilterClass,
          )}
        />
      </div>
    </div>
  );
}
