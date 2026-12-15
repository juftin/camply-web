import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { AlertTriangle, Loader2, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAuth } from "@/hooks/useAuth";
import { getApiErrorMessage } from "@/lib/api";

export function DeleteAccountSection() {
  const {
    user,
    authMode,
    autoLogin,
    accountDeletionEnabled,
    auth0IdentityDeletionEnabled,
    deleteAccount,
  } = useAuth();
  const navigate = useNavigate();

  const [open, setOpen] = useState(false);
  const [confirmEmail, setConfirmEmail] = useState("");
  const [currentPassword, setCurrentPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (autoLogin || !accountDeletionEnabled || !user) {
    return null;
  }

  const handleOpenChange = (nextOpen: boolean) => {
    if (!nextOpen && submitting) return;
    setOpen(nextOpen);
    if (!nextOpen) {
      setConfirmEmail("");
      setCurrentPassword("");
      setError(null);
    }
  };

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setError(null);

    if (confirmEmail.trim().toLowerCase() !== user.email.trim().toLowerCase()) {
      setError("Entered email does not match your account email.");
      return;
    }

    if (authMode === "session" && !currentPassword) {
      setError("Enter your current password to confirm account deletion.");
      return;
    }

    setSubmitting(true);
    try {
      await deleteAccount({
        confirm_email: confirmEmail.trim(),
        ...(authMode === "session"
          ? { current_password: currentPassword }
          : {}),
      });
      setOpen(false);
      setConfirmEmail("");
      setCurrentPassword("");
      if (authMode !== "auth0") {
        navigate("/", { replace: true });
      }
    } catch (err) {
      setError(getApiErrorMessage(err));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="pt-4 border-t border-destructive/30 space-y-3">
      <div className="space-y-1">
        <h3 className="text-sm font-semibold text-foreground flex items-center gap-2">
          <AlertTriangle
            aria-hidden="true"
            className="h-4 w-4 text-destructive shrink-0"
          />
          Delete Account
        </h3>
        <p className="text-xs text-muted-foreground">
          Permanently erase your Camply account, saved scans, notification
          settings, device push registrations, active sessions, and invitation
          requests immediately.{" "}
          {authMode === "auth0"
            ? auth0IdentityDeletionEnabled
              ? "Your associated Auth0 login will also be permanently deleted."
              : "Your external Auth0 login remains managed by your identity provider."
            : null}
        </p>
      </div>

      <Button
        type="button"
        variant="outline"
        className="min-h-11 w-full sm:min-h-0 border-destructive/50 text-destructive hover:bg-destructive/10 hover:text-destructive dark:border-red-500/40 dark:text-red-400 dark:hover:bg-red-950/40 dark:hover:text-red-300"
        onClick={() => handleOpenChange(true)}
      >
        <Trash2 aria-hidden="true" className="h-4 w-4 mr-2" />
        Delete Account
      </Button>

      <Dialog open={open} onOpenChange={handleOpenChange}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Permanently delete your account?</DialogTitle>
            <DialogDescription>
              This action takes effect immediately and cannot be undone.
            </DialogDescription>
          </DialogHeader>

          <form onSubmit={handleSubmit} noValidate className="space-y-4">
            <div className="rounded-md border border-destructive/30 bg-destructive/5 p-3 text-xs text-muted-foreground space-y-1.5">
              <p className="font-medium text-foreground">
                The following personal data will be erased immediately:
              </p>
              <ul className="list-disc pl-4 space-y-1">
                <li>Your account profile and authentication sessions</li>
                <li>Saved campground scans and alert preferences</li>
                <li>Browser/mobile push registrations and pending alerts</li>
                <li>Any invitation request associated with your email</li>
              </ul>
              <p>
                Shared campground availability data and alerts already delivered
                to third-party services remain unchanged.
              </p>
              {authMode === "auth0" && (
                <p>
                  {auth0IdentityDeletionEnabled
                    ? "Your associated Auth0 login will also be deleted."
                    : "Your external Auth0 login remains managed by your identity provider."}
                </p>
              )}
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="delete-confirm-email">
                Type <span className="font-mono">{user.email}</span> to confirm
              </Label>
              <Input
                id="delete-confirm-email"
                type="email"
                autoComplete="email"
                className="text-base sm:text-sm"
                placeholder={user.email}
                value={confirmEmail}
                onChange={(e) => setConfirmEmail(e.target.value)}
                disabled={submitting}
                required
              />
            </div>

            {authMode === "session" && (
              <div className="space-y-1.5">
                <Label htmlFor="delete-current-password">
                  Current password
                </Label>
                <Input
                  id="delete-current-password"
                  type="password"
                  autoComplete="current-password"
                  className="text-base sm:text-sm"
                  value={currentPassword}
                  onChange={(e) => setCurrentPassword(e.target.value)}
                  disabled={submitting}
                  required
                />
              </div>
            )}

            {error && (
              <p role="alert" className="text-sm text-destructive break-words">
                {error}
              </p>
            )}

            <DialogFooter>
              <Button
                type="button"
                variant="outline"
                className="min-h-11 sm:min-h-0"
                onClick={() => handleOpenChange(false)}
                disabled={submitting}
              >
                Cancel
              </Button>
              <Button
                type="submit"
                variant="destructive"
                className="min-h-11 sm:min-h-0"
                disabled={submitting}
              >
                {submitting && (
                  <Loader2
                    aria-hidden="true"
                    className="h-4 w-4 animate-spin mr-2"
                  />
                )}
                Permanently delete account
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}
