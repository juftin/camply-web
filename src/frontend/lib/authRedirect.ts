/** Accept only same-origin app paths for post-login navigation. */
export function authReturnTo(value: string | null): string {
  if (
    !value?.startsWith("/") ||
    value.startsWith("//") ||
    value.startsWith("/\\")
  )
    return "/dashboard";
  try {
    const destination = new URL(value, window.location.origin);
    return destination.origin === window.location.origin &&
      !destination.pathname.startsWith("//")
      ? destination.pathname + destination.search + destination.hash
      : "/dashboard";
  } catch {
    return "/dashboard";
  }
}

// Keep the sign-out intent across the redirect to Auth0 and back.
const freshSignInKey = `camply.auth0.fresh-sign-in:${import.meta.env.BASE_URL}`;

export function requireFreshAuth0SignIn(): void {
  sessionStorage.setItem(freshSignInKey, "1");
}

export function needsFreshAuth0SignIn(): boolean {
  return sessionStorage.getItem(freshSignInKey) === "1";
}

export function clearFreshAuth0SignIn(): void {
  sessionStorage.removeItem(freshSignInKey);
}
