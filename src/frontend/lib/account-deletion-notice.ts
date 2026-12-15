export const ACCOUNT_DELETED_STORAGE_KEY = "camply:account_deleted";
export const ACCOUNT_DELETED_EVENT = "camply:account-deleted";

export interface AccountDeletedNotice {
  authMode: "none" | "session" | "auth0";
  auth0IdentityDeleted: boolean;
}

export function storeAccountDeletedNotice(notice: AccountDeletedNotice): void {
  try {
    sessionStorage.setItem(ACCOUNT_DELETED_STORAGE_KEY, JSON.stringify(notice));
    window.dispatchEvent(new Event(ACCOUNT_DELETED_EVENT));
  } catch {
    // Ignore storage unavailability in restricted browser contexts.
  }
}

export function consumeAccountDeletedNotice(): AccountDeletedNotice | null {
  try {
    const raw = sessionStorage.getItem(ACCOUNT_DELETED_STORAGE_KEY);
    if (!raw) return null;
    sessionStorage.removeItem(ACCOUNT_DELETED_STORAGE_KEY);
    const parsed = JSON.parse(raw) as Partial<AccountDeletedNotice>;
    if (
      parsed.authMode === "none" ||
      parsed.authMode === "session" ||
      parsed.authMode === "auth0"
    ) {
      return {
        authMode: parsed.authMode,
        auth0IdentityDeleted: Boolean(parsed.auth0IdentityDeleted),
      };
    }
    return { authMode: "session", auth0IdentityDeleted: false };
  } catch {
    return null;
  }
}
