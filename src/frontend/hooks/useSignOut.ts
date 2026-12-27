import { useState } from "react";
import { useAuth } from "@/hooks/useAuth";

/** Keep logout failures local so the current page stays available for a retry. */
export function useSignOut(onSuccess?: () => void) {
  const { signOut } = useAuth();
  const [signingOut, setSigningOut] = useState(false);
  const [signOutError, setSignOutError] = useState<string | null>(null);

  async function handleSignOut() {
    setSignOutError(null);
    setSigningOut(true);
    try {
      await signOut();
      onSuccess?.();
    } catch {
      setSignOutError("Couldn’t sign out. Try again.");
    } finally {
      setSigningOut(false);
    }
  }

  return { handleSignOut, signingOut, signOutError };
}
