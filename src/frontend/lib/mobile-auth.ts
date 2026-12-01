import { Browser } from "@capacitor/browser";
import { Capacitor } from "@capacitor/core";

export const mobileAuthCallback = "com.camply.mobile://auth/callback";
const pendingBrowserKey = "camply.mobile.auth-browser";

export function auth0BrowserOptions(flow: "login" | "logout" = "login") {
  if (!Capacitor.isNativePlatform()) return {};
  return {
    openUrl: async (url: string) => {
      const state =
        flow === "login" ? new URL(url).searchParams.get("state") : null;
      if (flow === "login" && !state) {
        throw new Error("The Auth0 sign-in URL is missing OAuth state.");
      }
      const pending = state ? `login:${state}` : "logout";
      sessionStorage.setItem(pendingBrowserKey, pending);
      try {
        await Browser.open({ url });
      } catch (error) {
        if (sessionStorage.getItem(pendingBrowserKey) === pending) {
          sessionStorage.removeItem(pendingBrowserKey);
        }
        throw error;
      }
    },
  };
}

export function consumeMobileAuthCallback({ search, searchParams }: URL) {
  const flow = search ? "login" : "logout";
  const states = searchParams.getAll("state");
  if (flow === "login") {
    const responses = [
      ...searchParams.getAll("code"),
      ...searchParams.getAll("error"),
    ];
    if (
      states.length !== 1 ||
      !states[0] ||
      responses.length !== 1 ||
      !responses[0]
    ) {
      return;
    }
  }
  const received = flow === "login" ? `login:${states[0]}` : "logout";
  if (sessionStorage.getItem(pendingBrowserKey) !== received) return;
  sessionStorage.removeItem(pendingBrowserKey);
  return flow;
}
