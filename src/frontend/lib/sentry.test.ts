import { beforeEach, describe, expect, it, vi } from "vitest";
import * as Sentry from "@sentry/react";
import {
  captureException,
  initSentry,
  resetSentryForTests,
} from "@/lib/sentry";

vi.mock("@sentry/react", () => ({
  init: vi.fn(),
  captureException: vi.fn(),
}));

describe("sentry runtime helper", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    resetSentryForTests();
  });

  it("does not initialize or capture when no DSN is configured", () => {
    initSentry({ dsn: null, environment: "production" });
    initSentry({ dsn: "   ", environment: "production" });
    captureException(new Error("boom"));

    expect(Sentry.init).not.toHaveBeenCalled();
    expect(Sentry.captureException).not.toHaveBeenCalled();
  });

  it("initializes once and forwards errors with React component stack", () => {
    initSentry({
      dsn: "https://synthetic@example.invalid/1",
      environment: "production",
      tracesSampleRate: 0,
    });
    initSentry({
      dsn: "https://other@example.invalid/2",
      environment: "staging",
    });

    expect(Sentry.init).toHaveBeenCalledTimes(1);
    expect(Sentry.init).toHaveBeenCalledWith({
      dsn: "https://synthetic@example.invalid/1",
      environment: "production",
      tracesSampleRate: 0,
    });

    const error = new Error("render failed");
    captureException(error, { componentStack: "\n    at Broken" });

    expect(Sentry.captureException).toHaveBeenCalledWith(error, {
      contexts: { react: { componentStack: "\n    at Broken" } },
    });
  });
});
