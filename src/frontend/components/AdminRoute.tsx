import { type ReactNode } from "react";
import { Link, useLocation } from "react-router-dom";
import { Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { ErrorPage } from "@/components/ErrorPage";
import { useAuth } from "@/hooks/useAuth";
import { ChangePasswordRequired } from "@/components/ChangePasswordRequired";

interface AdminRouteProps {
  children: ReactNode;
}

export function AdminRoute({ children }: AdminRouteProps) {
  const { user, isLoading, isReady, error, autoLogin } = useAuth();
  const location = useLocation();

  if (isLoading || !isReady) {
    return (
      <div className="flex items-center justify-center min-h-[60vh]">
        <Loader2 className="h-8 w-8 animate-spin text-muted-foreground" />
      </div>
    );
  }

  if (error && !user) {
    return (
      <div role="alert" className="p-8 text-center space-y-4">
        <p>{error}</p>
        {!autoLogin && (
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

  if (user?.must_change_password) {
    return <ChangePasswordRequired />;
  }

  if (!user || !user.is_admin) {
    return (
      <ErrorPage
        variant="ranger-gate"
        code="403"
        title="Access Denied"
        description={
          <>
            <span>
              Administrator privileges are required to view this area.
            </span>
            <span className="mt-2 block text-sm">
              Your account ({user?.email ?? "unauthenticated"}) is not
              provisioned as an administrator.
            </span>
          </>
        }
        actions={
          <>
            <Button asChild variant="outline">
              <Link to="/">Return Home</Link>
            </Button>
            <Button asChild>
              <Link to="/dashboard">Go to Dashboard</Link>
            </Button>
          </>
        }
      />
    );
  }

  return <>{children}</>;
}
