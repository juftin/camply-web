import { useState } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import {
  ArrowLeft,
  Bell,
  LayoutDashboard,
  Loader2,
  LogOut,
  Mail,
  MessageSquare,
} from "lucide-react";
import { ActiveSessions } from "@/components/ActiveSessions";
import { DeleteAccountSection } from "@/components/DeleteAccountSection";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAuth } from "@/hooks/useAuth";
import { getApiErrorMessage } from "@/lib/api";
import { getNotificationStatusSummary } from "@/lib/notifications";
import { isCapacitorNative } from "@/lib/web-push";

export function Profile() {
  const {
    user,
    isLoading,
    signOut,
    authMode,
    autoLogin,
    inviteOnly,
    isInvited,
  } = useAuth();
  const navigate = useNavigate();
  const { hash } = useLocation();
  const [signingOut, setSigningOut] = useState(false);
  const [signOutError, setSignOutError] = useState<string | null>(null);

  if (hash === "#notifications") {
    return <Navigate to="/notifications" replace />;
  }

  if (isLoading) {
    return (
      <div className="flex items-center justify-center min-h-[60vh]">
        <Loader2 className="h-8 w-8 animate-spin text-muted-foreground" />
      </div>
    );
  }

  if (!user) {
    return (
      <div className="flex items-center justify-center min-h-[60vh]">
        <p className="text-muted-foreground">Not signed in</p>
      </div>
    );
  }

  const notificationSummary = getNotificationStatusSummary(
    user,
    isCapacitorNative(),
  );

  const handleSignOut = async () => {
    setSignOutError(null);
    setSigningOut(true);
    try {
      await signOut();
      navigate("/", { replace: true });
    } catch (error) {
      setSignOutError(getApiErrorMessage(error));
    } finally {
      setSigningOut(false);
    }
  };

  return (
    <div className="container mx-auto px-4 py-8 max-w-2xl">
      <div className="flex items-center gap-2 mb-6">
        <Button variant="ghost" size="sm" asChild>
          <Link to="/">
            <ArrowLeft className="h-4 w-4 mr-1" />
            Home
          </Link>
        </Button>
        {(!inviteOnly || isInvited) && (
          <Button
            variant="outline"
            asChild
            className="ml-auto min-h-11 sm:min-h-0"
          >
            <Link to="/profile/messages">
              <MessageSquare className="mr-2 h-4 w-4" />
              My messages
            </Link>
          </Button>
        )}
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="text-xl">Profile</CardTitle>
          <CardDescription>
            Manage your account, sessions, and privacy settings
          </CardDescription>
        </CardHeader>
        <CardContent className="min-w-0 break-words space-y-6">
          {/* Email */}
          <div className="space-y-2">
            <Label className="flex items-center gap-2">
              <Mail className="h-4 w-4 text-muted-foreground" />
              Email
            </Label>
            <Input value={user.email} disabled />
            <p className="text-xs text-muted-foreground">
              Your email is managed through your authentication provider.
            </p>
          </div>

          {/* Notifications summary */}
          <section className="space-y-3 border-t pt-4">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div className="min-w-0 space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  <h2 className="flex items-center gap-2 text-base font-semibold">
                    <Bell className="h-4 w-4 text-muted-foreground" />
                    Notifications
                  </h2>
                  <Badge
                    variant={
                      notificationSummary.configured ? "success" : "warning"
                    }
                  >
                    {notificationSummary.badgeLabel}
                  </Badge>
                </div>
                <p className="text-xs text-muted-foreground break-words">
                  {notificationSummary.detail}
                </p>
              </div>
              <Button
                variant="outline"
                size="sm"
                asChild
                className="min-h-11 shrink-0 sm:min-h-0"
              >
                <Link to="/notifications">
                  {notificationSummary.configured
                    ? "Manage notifications"
                    : "Set up notifications"}
                </Link>
              </Button>
            </div>
          </section>

          {authMode === "session" &&
            !autoLogin &&
            !user.must_change_password && <ActiveSessions />}

          {/* Actions */}
          <div className="pt-4 border-t space-y-3">
            <Button
              variant="outline"
              className="min-h-11 w-full sm:min-h-0"
              asChild
            >
              <Link to="/dashboard">
                <LayoutDashboard className="h-4 w-4 mr-2" />
                Go to Dashboard
              </Link>
            </Button>

            {!autoLogin && (
              <Button
                variant="destructive"
                className="min-h-11 w-full sm:min-h-0"
                onClick={handleSignOut}
                disabled={signingOut}
              >
                <LogOut className="h-4 w-4 mr-2" />
                Sign Out
              </Button>
            )}
            {signOutError && (
              <p role="alert" className="text-sm text-destructive">
                {signOutError}
              </p>
            )}
          </div>

          <DeleteAccountSection />
        </CardContent>
      </Card>
    </div>
  );
}
