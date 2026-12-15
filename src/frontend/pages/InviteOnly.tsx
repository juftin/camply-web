import { useState, type FormEvent } from "react";
import {
  Mail,
  CheckCircle,
  Clock,
  XCircle,
  ArrowLeft,
  Loader2,
  RefreshCw,
} from "lucide-react";
import { CamplyLogo } from "@/components/CamplyLogo";
import { Link } from "react-router-dom";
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
import { getApiErrorMessage, submitAccessRequest } from "@/lib/api";

export function InviteOnly() {
  const { user, refresh, autoLogin } = useAuth();
  const signedInEmail = user?.email.includes("@") ? user.email : null;
  const [email, setEmail] = useState("");
  const effectiveEmail = signedInEmail ?? email;

  const [name, setName] = useState("");
  const [submitted, setSubmitted] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const isApproved = Boolean(user?.is_invited);
  const isPending =
    !isApproved && (user?.invitation_status === "pending" || submitted);
  const isRejected =
    !isApproved && !isPending && user?.invitation_status === "rejected";

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await submitAccessRequest({
        email: effectiveEmail,
        name: name.trim() || null,
      });
      setSubmitted(true);
      if (user) {
        await refresh();
      }
    } catch (err) {
      setError(getApiErrorMessage(err));
    } finally {
      setSubmitting(false);
    }
  };

  const handleRefresh = async () => {
    setError(null);
    setRefreshing(true);
    try {
      await refresh();
    } catch (err) {
      setError(getApiErrorMessage(err));
    } finally {
      setRefreshing(false);
    }
  };

  const renderHeaderIcon = () => {
    if (isApproved) {
      return (
        <CheckCircle className="h-12 w-12 text-emerald-600 dark:text-emerald-400" />
      );
    }
    if (isPending) {
      return <Clock className="h-12 w-12 text-amber-500" />;
    }
    if (isRejected) {
      return <XCircle className="h-12 w-12 text-destructive" />;
    }
    return <Mail className="h-12 w-12 text-primary" />;
  };

  const renderTitle = () => {
    if (isApproved) return "Invitation Approved";
    if (isPending) return "Pending Review";
    if (isRejected) return "Request Declined";
    return "Invitation Required";
  };

  const renderDescription = () => {
    if (isApproved) {
      return "Your invitation is active. Continue to your dashboard to manage campsite scans.";
    }
    if (isPending) {
      return submitted
        ? `Thanks, ${name.trim() || effectiveEmail}! Your invitation request has been received.`
        : "Your invitation request has been received and is awaiting review.";
    }
    if (isRejected) {
      return "Your invitation request was declined by an administrator.";
    }
    return "This camply instance is invite-only. Request an invitation to start monitoring campsites.";
  };

  return (
    <div className="min-h-dvh bg-background flex flex-col items-center justify-center px-4">
      <div className="w-full max-w-md text-center">
        <div className="mb-6">
          <div className="inline-flex items-center space-x-2">
            <CamplyLogo variant="stacked" height={128} />
          </div>
        </div>

        <Card className="text-left">
          <CardHeader className="text-center">
            <div className="mx-auto mb-2">{renderHeaderIcon()}</div>
            <CardTitle className="text-xl">{renderTitle()}</CardTitle>
            <CardDescription className="text-sm mt-2">
              {renderDescription()}
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {isApproved ? (
              <div className="space-y-3">
                <div className="rounded-md bg-emerald-50 dark:bg-emerald-950/50 p-4 border border-emerald-200 dark:border-emerald-800">
                  <p className="text-sm text-emerald-800 dark:text-emerald-200">
                    You have access to campsite monitoring on this instance.
                  </p>
                </div>
                <Button className="min-h-11 w-full sm:min-h-0" asChild>
                  <Link to="/dashboard">Continue to Dashboard</Link>
                </Button>
              </div>
            ) : isPending ? (
              <div className="space-y-3">
                <div className="rounded-md bg-amber-50 dark:bg-amber-950/40 p-4 border border-amber-200 dark:border-amber-800">
                  <p className="text-sm text-amber-900 dark:text-amber-200">
                    Requests are reviewed manually, without email notifications.
                    Check back here to see when your access is ready.
                  </p>
                </div>
                {user && (
                  <Button
                    type="button"
                    variant="outline"
                    className="min-h-11 w-full sm:min-h-0"
                    disabled={refreshing}
                    onClick={handleRefresh}
                  >
                    {refreshing ? (
                      <Loader2 className="h-4 w-4 animate-spin mr-2" />
                    ) : (
                      <RefreshCw className="h-4 w-4 mr-2" />
                    )}
                    Refresh Status
                  </Button>
                )}
              </div>
            ) : isRejected ? (
              <div className="space-y-3">
                <div className="rounded-md bg-destructive/10 p-4 border border-destructive/30">
                  <p className="break-words text-sm text-destructive">
                    Your request was not approved. If an administrator later
                    approves your access, refresh your status below.
                  </p>
                </div>
                <Button
                  type="button"
                  variant="outline"
                  className="min-h-11 w-full sm:min-h-0"
                  disabled={refreshing}
                  onClick={handleRefresh}
                >
                  {refreshing ? (
                    <Loader2 className="h-4 w-4 animate-spin mr-2" />
                  ) : (
                    <RefreshCw className="h-4 w-4 mr-2" />
                  )}
                  Refresh Status
                </Button>
              </div>
            ) : (
              <form onSubmit={handleSubmit} className="space-y-3">
                <div className="space-y-1">
                  <Label htmlFor="invite-email">Email</Label>
                  <Input
                    id="invite-email"
                    type="email"
                    value={effectiveEmail}
                    onChange={(event) => setEmail(event.target.value)}
                    disabled={signedInEmail !== null}
                    required
                  />
                </div>
                <div className="space-y-1">
                  <Label htmlFor="invite-name">Name (optional)</Label>
                  <Input
                    id="invite-name"
                    placeholder="Your name"
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                  />
                </div>
                <Button
                  type="submit"
                  className="min-h-11 w-full sm:min-h-0"
                  disabled={submitting}
                >
                  {submitting ? (
                    <Loader2 className="h-4 w-4 animate-spin mr-2" />
                  ) : null}
                  Request Access
                </Button>
                <p className="text-xs text-muted-foreground text-center">
                  By requesting access, you agree to our{" "}
                  <Link
                    to="/terms"
                    className="text-primary-ink hover:text-primary-ink/80 font-medium"
                  >
                    Terms of Service
                  </Link>{" "}
                  and{" "}
                  <Link
                    to="/privacy"
                    className="text-primary-ink hover:text-primary-ink/80 font-medium"
                  >
                    Privacy Policy
                  </Link>
                  .
                </p>
              </form>
            )}

            {error && (
              <p role="alert" className="break-words text-sm text-destructive">
                {error}
              </p>
            )}

            <p className="text-xs text-muted-foreground text-center">
              In the meantime, feel free to{" "}
              <Link
                to="/"
                className="text-primary-ink hover:text-primary-ink/80 font-medium"
              >
                explore what campgrounds are available
              </Link>
              .
            </p>
            {user && !autoLogin && (
              <p className="text-xs text-muted-foreground text-center">
                Need to manage notifications or delete your account?{" "}
                <Link
                  to="/profile"
                  className="text-primary-ink hover:text-primary-ink/80 font-medium"
                >
                  Visit your Profile
                </Link>
                .
              </p>
            )}
            <Button
              variant="outline"
              className="min-h-11 w-full sm:min-h-0"
              asChild
            >
              <Link to="/">
                <ArrowLeft className="h-4 w-4 mr-2" />
                Back to Home
              </Link>
            </Button>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
