import { Capacitor } from "@capacitor/core";
import { Preferences } from "@capacitor/preferences";

export const defaultMobileServerUrl = normalizeServerUrl(
  import.meta.env.VITE_CAMPLY_DEFAULT_SERVER_URL || "https://camply.rocks/",
);
const storageKey = "camply-mobile-server";

export function normalizeServerUrl(value: string): string {
  const input = value.trim();
  const invalid =
    "Enter an HTTPS server URL without credentials, a query, or a fragment.";
  if (!/^https:\/\//i.test(input)) throw new Error(invalid);

  let url: URL;
  try {
    url = new URL(input);
  } catch {
    throw new Error(invalid);
  }
  if (
    url.hostname.includes("*") ||
    url.username ||
    url.password ||
    /[?#]/.test(url.href)
  ) {
    throw new Error(invalid);
  }

  url.pathname = `${url.pathname.replace(/\/+$/, "")}/`;
  return url.href;
}

function readMobileServer(value: string | null): string | null {
  try {
    const saved = JSON.parse(value ?? "null");
    if (typeof saved?.url === "string") return normalizeServerUrl(saved.url);
  } catch {
    // Ignore invalid serialized preferences from previous builds.
  }
  return null;
}

export async function loadMobileServer(): Promise<string | null> {
  if (!Capacitor.isNativePlatform()) {
    return null;
  }

  const { value } = await Preferences.get({ key: storageKey });
  let server = readMobileServer(value);
  if (value === null) {
    const legacy = readMobileServer(localStorage.getItem(storageKey));
    if (legacy) {
      server = await saveMobileServer(legacy);
      localStorage.removeItem(storageKey);
    }
  }
  return server ?? defaultMobileServerUrl;
}

export async function saveMobileServer(value: string): Promise<string> {
  const url = normalizeServerUrl(value);
  await Preferences.set({ key: storageKey, value: JSON.stringify({ url }) });
  return url;
}
