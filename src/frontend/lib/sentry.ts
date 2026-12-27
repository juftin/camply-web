import * as Sentry from "@sentry/react";

export interface SentryRuntimeConfig {
  dsn?: string | null;
  environment?: string | null;
  tracesSampleRate?: number;
}

let initialized = false;

/**
 * Initialize browser error reporting from runtime backend config.
 * No-ops when no DSN is configured or when already initialized.
 */
export function initSentry(config: SentryRuntimeConfig): void {
  const dsn = config.dsn?.trim();
  if (!dsn || initialized) {
    return;
  }

  Sentry.init({
    dsn,
    environment: config.environment || undefined,
    tracesSampleRate: config.tracesSampleRate ?? 0,
  });
  initialized = true;
}

/**
 * Forward an unexpected error to Sentry when reporting is active.
 */
export function captureException(
  error: unknown,
  context?: { componentStack?: string | null },
): void {
  if (!initialized) {
    return;
  }

  Sentry.captureException(
    error,
    context?.componentStack
      ? { contexts: { react: { componentStack: context.componentStack } } }
      : undefined,
  );
}

/** Reset module state between unit tests. */
export function resetSentryForTests(): void {
  initialized = false;
}
