import type { ReactNode } from "react";
import { Link, Navigate, useLocation } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/hooks/useAuth";
import { InviteOnly } from "@/pages/InviteOnly";
import { ChangePasswordRequired } from "@/components/ChangePasswordRequired";
import { shouldPromptNotificationOnboarding } from "@/lib/notifications";

export function ProtectedRoute({
  children,
  requireInvite = false,
  skipOnboarding = false,
}: {
  children: ReactNode;
  requireInvite?: boolean;
  skipOnboarding?: boolean;
}) {
  const { user, isReady, isLoading, error, inviteOnly, isInvited, autoLogin } =
    useAuth();
  const location = useLocation();
  if (isLoading || !isReady) {
    return (
      <div role="status" className="p-8 text-center">
        Loading your account…
      </div>
    );
  }
  if (error) {
    return (
      <div role="alert" className="p-8 text-center space-y-4">
        <p>{error}</p>
        {!user && !autoLogin && (
          <Button asChild variant="outline">
            <Link
              to={`/auth?returnTo=${encodeURIComponent(location.pathname + location.search + location.hash)}`}
            >
              Sign In
            </Link>
          </Button>
        )}
      </div>
    );
  }
  if (!user)
    return (
      <Navigate
        to={`/auth?returnTo=${encodeURIComponent(location.pathname + location.search + location.hash)}`}
        replace
      />
    );
  if (user.must_change_password) return <ChangePasswordRequired />;
  if (requireInvite && inviteOnly && !isInvited) return <InviteOnly />;
  if (
    requireInvite &&
    !skipOnboarding &&
    shouldPromptNotificationOnboarding(user, { autoLogin })
  ) {
    const next = location.pathname + location.search + location.hash;
    const onboardingPath =
      next === "/dashboard"
        ? "/onboarding/notifications"
        : `/onboarding/notifications?returnTo=${encodeURIComponent(next)}`;
    return <Navigate to={onboardingPath} replace />;
  }
  return <>{children}</>;
}
