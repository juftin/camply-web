import { useTheme } from "@/hooks/use-theme";
import { cn } from "@/lib/utils";

export type ProviderLogoThemeMode =
  | "dual"
  | "dark-on-transparent"
  | "white-on-transparent";

export type ProviderLogoSize = "badge" | "default" | "wide";

export interface ProviderLogoConfig {
  /** Image URL for light mode (and default when `darkSrc` is not provided). */
  src: string;
  /** Optional dedicated transparent dark-mode image URL when `mode` is `"dual"`. */
  darkSrc?: string;
  /** How the logo adapts between light and dark themes. */
  mode: ProviderLogoThemeMode;
  /** Optical sizing tier so square/tall badges and ultra-wide wordmarks feel balanced. */
  size?: ProviderLogoSize;
}

export interface ProviderLogoProps {
  /** Provider display name used for accessible alt text. */
  name: string;
  logo?: ProviderLogoConfig;
  className?: string;
}

const SIZE_CLASSES: Record<ProviderLogoSize, { wrapper: string; img: string }> =
  {
    badge: {
      wrapper: "max-w-[120px]",
      img: "max-h-14",
    },
    default: {
      wrapper: "max-w-[180px]",
      img: "max-h-11",
    },
    wide: {
      wrapper: "max-w-[220px]",
      img: "max-h-10",
    },
  };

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

  const sizing = SIZE_CLASSES[logo.size ?? "default"];

  return (
    <div
      className={cn(
        "ml-auto inline-flex min-w-0 shrink items-center justify-end",
        sizing.wrapper,
        className,
      )}
    >
      <img
        src={src}
        alt={`${name} logo`}
        className={cn(
          "max-w-full w-auto object-contain object-right transition-[filter]",
          sizing.img,
          imgFilterClass,
        )}
      />
    </div>
  );
}
