import * as React from "react";
import { CamplyLogo } from "@/components/CamplyLogo";
import { AxiosError } from "axios";
import { useQueryClient } from "@tanstack/react-query";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  loginSession,
  createNativeLoginCode,
  approveNativeLogin,
  getApiErrorMessage,
} from "@/lib/api";
import { useAuth0 } from "@auth0/auth0-react";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Link, useSearchParams, useNavigate, Navigate } from "react-router-dom";
import { Header } from "@/components/Header";
import { useAuth, AuthConfigContext } from "@/hooks/useAuth";
import { authReturnTo, needsFreshAuth0SignIn } from "@/lib/authRedirect";
import { hasHostedSignInBridge } from "@/lib/hosted-native";
import {
  auth0BrowserOptions,
  buildNativeLoginCallbackUrl,
  cancelMobileSessionLogin,
  hasPendingMobileAuth,
  parseNativeBrowserLoginParams,
  startMobileSessionLogin,
} from "@/lib/mobile-auth";
import { getMobileServer } from "@/lib/mobile-server";
function Auth0Content() {
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const { loginWithRedirect } = useAuth0();
  const { isReady, isLoading, user, signupEnabled, error } = useAuth();
  const isSignUp = signupEnabled && searchParams.get("mode") === "signup";
  const returnTo = authReturnTo(searchParams.get("returnTo"));
  const [browserError, setBrowserError] = React.useState<string | null>(null);
  const [openingBrowser, setOpeningBrowser] = React.useState(false);
  const autoLaunchedRef = React.useRef(false);

  // Restore the destination from the notification after signing in.
  React.useEffect(() => {
    if (isReady && user && window.location.pathname.endsWith("/auth")) {
      navigate(returnTo, { replace: true });
    }
  }, [isReady, user, navigate, returnTo]);

  const handleLogin = React.useCallback(
    async (differentAccount = false) => {
      setBrowserError(null);
      setOpeningBrowser(true);
      try {
        const base = import.meta.env.BASE_URL.replace(/\/$/, "");
        const postAuthReturnTo = isSignUp
          ? `${base}/onboarding/notifications?from=signup${returnTo !== "/dashboard" ? `&returnTo=${encodeURIComponent(returnTo)}` : ""}`
          : `${base}${returnTo}`;
        await loginWithRedirect({
          ...auth0BrowserOptions(),
          appState: {
            returnTo: postAuthReturnTo,
          },
          authorizationParams: {
            screen_hint: isSignUp ? "signup" : "login",
            ...((differentAccount ||
              (!isSignUp && needsFreshAuth0SignIn())) && { prompt: "login" }),
          },
        });
      } catch {
        setBrowserError("Could not open the sign-in page. Please try again.");
      } finally {
        setOpeningBrowser(false);
      }
    },
    [loginWithRedirect, returnTo, isSignUp],
  );

  const appSignIn = getMobileServer() !== null || hasHostedSignInBridge();
  const canReuseBrowserSession =
    appSignIn && !isSignUp && !needsFreshAuth0SignIn();

  // Immediately redirect to Auth0 Universal Login on web unless recovering from
  // an error. Mobile sign-in waits for the user to choose how to continue.
  React.useEffect(() => {
    if (
      appSignIn ||
      isLoading ||
      user ||
      error ||
      browserError ||
      autoLaunchedRef.current ||
      hasPendingMobileAuth() ||
      !window.location.pathname.endsWith("/auth")
    ) {
      return;
    }
    autoLaunchedRef.current = true;
    void handleLogin();
  }, [appSignIn, isLoading, user, error, browserError, handleLogin]);

  if (!appSignIn && !error && !browserError) {
    return (
      <div className="min-h-dvh bg-background flex flex-col items-center justify-center px-4 gap-3">
        <div className="h-8 w-8 animate-spin rounded-full border-4 border-primary border-t-transparent" />
        <p className="text-sm text-muted-foreground">
          {isSignUp ? "Redirecting to sign up…" : "Redirecting to sign in…"}
        </p>
      </div>
    );
  }

  return (
    <div className="min-h-dvh bg-background flex flex-col">
      <Header />

      <div className="flex-1 flex items-center justify-center px-4 py-6">
        <div className="w-full max-w-md">
          <div className="text-center mb-6">
            <Link to="/" className="inline-flex items-center space-x-2">
              <CamplyLogo variant="stacked" height={128} />
            </Link>
          </div>

          <Card>
            <CardHeader className="text-center pb-4">
              <CardTitle className="text-xl">
                {isSignUp ? "Create account" : "Sign in"}
              </CardTitle>
              <CardDescription className="text-sm">
                {isSignUp
                  ? "Create a camply account to save scans."
                  : appSignIn
                    ? "Continue in your browser, then return to the app."
                    : "Sign in to your camply account"}
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              {(browserError || error) && (
                <p
                  role="alert"
                  className="break-words text-sm text-destructive text-center"
                >
                  {browserError || error}
                </p>
              )}
              {canReuseBrowserSession && (
                <p className="text-sm text-muted-foreground">
                  Your browser may use an account you’re already signed in to.
                </p>
              )}
              <Button
                className="min-h-11 w-full sm:min-h-0"
                onClick={() => void handleLogin()}
                disabled={openingBrowser}
              >
                {isSignUp
                  ? "Create Account"
                  : appSignIn
                    ? "Continue in browser"
                    : "Sign In"}
              </Button>
              {canReuseBrowserSession && (
                <Button
                  variant="outline"
                  className="min-h-11 w-full sm:min-h-0"
                  onClick={() => void handleLogin(true)}
                  disabled={openingBrowser}
                >
                  Use a different account
                </Button>
              )}
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}

function SessionContent() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const returnTo = authReturnTo(searchParams.get("returnTo"));
  const queryClient = useQueryClient();
  const { isReady, user, isLoading } = useAuth();
  const authConfig = React.useContext(AuthConfigContext);
  const mobileServer = getMobileServer();
  const nativeBrowserLogin =
    (mobileServer !== null || hasHostedSignInBridge()) &&
    Boolean(authConfig.native_browser_login);
  const canSignInHere =
    !mobileServer || Boolean(authConfig.native_password_sessions);
  const returningToApp =
    !nativeBrowserLogin && searchParams.has("native_login");
  const browserHandoff = returningToApp
    ? parseNativeBrowserLoginParams(searchParams)
    : null;
  const [loginError, setLoginError] = React.useState<string | null>(null);
  const [submitting, setSubmitting] = React.useState(false);
  const [handoffUrl, setHandoffUrl] = React.useState<string | null>(null);
  const [differentAccount, setDifferentAccount] = React.useState(false);
  const [inAppLogin, setInAppLogin] = React.useState(false);

  // Redirect if already logged in (except when completing a native app browser handoff)
  React.useEffect(() => {
    if (isReady && user && !returningToApp) {
      navigate(returnTo, { replace: true });
    }
  }, [isReady, user, returningToApp, navigate, returnTo]);

  const handleBrowserLaunch = React.useCallback(async () => {
    if (!nativeBrowserLogin) return;
    setLoginError(null);
    setSubmitting(true);
    try {
      await startMobileSessionLogin(
        mobileServer?.url ??
          new URL(import.meta.env.BASE_URL, window.location.origin).href,
        `${import.meta.env.BASE_URL.replace(/\/$/, "")}${returnTo}`,
      );
    } catch {
      setLoginError(
        canSignInHere
          ? "Couldn’t open your browser. Try again or enter your password in the app."
          : "Couldn’t open your browser. Try again.",
      );
    } finally {
      setSubmitting(false);
    }
  }, [canSignInHere, mobileServer, nativeBrowserLogin, returnTo]);

  function finishHandoff(code: string, state: string) {
    const url = buildNativeLoginCallbackUrl(code, state);
    setHandoffUrl(url);
  }

  const handleLogin = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setLoginError(null);
    setSubmitting(true);

    const form = e.currentTarget;
    const username = (form.elements.namedItem("username") as HTMLInputElement)
      .value;
    const password = (form.elements.namedItem("password") as HTMLInputElement)
      .value;

    try {
      if (browserHandoff) {
        const code = await createNativeLoginCode(
          username,
          password,
          browserHandoff.codeChallenge,
        );
        finishHandoff(code, browserHandoff.state);
        return;
      }
      const profile = await loginSession(username, password);
      queryClient.setQueryData(["me"], profile);
      navigate(returnTo, { replace: true });
    } catch (err) {
      const axiosError = err as AxiosError;
      if (axiosError?.response?.status === 401) {
        setLoginError("Invalid username or password.");
      } else {
        setLoginError(getApiErrorMessage(err));
      }
    } finally {
      setSubmitting(false);
    }
  };

  const approveHandoff = async () => {
    if (!browserHandoff || !user) return;
    setSubmitting(true);
    setLoginError(null);
    try {
      const code = await approveNativeLogin(
        browserHandoff.codeChallenge,
        user.id,
      );
      finishHandoff(code, browserHandoff.state);
    } catch (err) {
      const status = (err as AxiosError)?.response?.status;
      setLoginError(
        status === 409
          ? "Your browser account changed. Reload this page to see the current account."
          : "Couldn’t confirm this browser account. Try again or use a different account.",
      );
    } finally {
      setSubmitting(false);
    }
  };

  if (returningToApp && !browserHandoff) {
    return (
      <main className="min-h-dvh grid place-items-center px-4">
        <p role="alert">
          This sign-in link is incomplete. Return to the Camply app and start
          sign-in again.
        </p>
      </main>
    );
  }

  if (browserHandoff && window.top !== window.self) {
    return (
      <p role="alert">Open this page in your browser to continue signing in.</p>
    );
  }

  if ((isLoading && !handoffUrl) || (isReady && user && !returningToApp)) {
    return (
      <div className="flex items-center justify-center min-h-dvh bg-background">
        <div className="h-8 w-8 animate-spin rounded-full border-4 border-primary border-t-transparent" />
      </div>
    );
  }

  if (nativeBrowserLogin && !inAppLogin) {
    return (
      <div className="min-h-dvh bg-background flex flex-col">
        <Header />

        <div className="flex-1 flex items-center justify-center px-4 py-6">
          <div className="w-full max-w-md">
            <div className="text-center mb-6">
              <Link to="/" className="inline-flex items-center space-x-2">
                <CamplyLogo variant="stacked" height={128} />
              </Link>
            </div>

            <Card>
              <CardHeader className="text-center pb-4">
                <CardTitle className="text-xl">Sign In</CardTitle>
                <CardDescription className="text-sm">
                  Open your browser to sign in. If you’re already signed in
                  there, you can choose that account.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                {loginError && (
                  <p
                    role="alert"
                    className="break-words text-sm text-destructive text-center"
                  >
                    {loginError}
                  </p>
                )}
                <Button
                  className="min-h-11 w-full sm:min-h-0"
                  onClick={handleBrowserLaunch}
                  disabled={submitting}
                >
                  {submitting ? "Opening browser…" : "Continue in browser"}
                </Button>
                {canSignInHere && (
                  <Button
                    variant="outline"
                    className="min-h-11 w-full sm:min-h-0"
                    disabled={submitting}
                    onClick={() => {
                      cancelMobileSessionLogin();
                      setLoginError(null);
                      setInAppLogin(true);
                    }}
                  >
                    Enter password in the app
                  </Button>
                )}
              </CardContent>
            </Card>
          </div>
        </div>
      </div>
    );
  }

  // Show login form (if already logged in, the useEffect above redirects)
  return (
    <div className="min-h-dvh bg-background flex flex-col">
      {!browserHandoff && <Header />}

      <div className="flex-1 flex items-center justify-center px-4 py-6">
        <div className="w-full max-w-md">
          <div className="text-center mb-6">
            <Link to="/" className="inline-flex items-center space-x-2">
              <CamplyLogo variant="stacked" height={128} />
            </Link>
          </div>

          <Card>
            <CardHeader className="text-center pb-4">
              <CardTitle className="text-xl">Sign In</CardTitle>
              {browserHandoff && (
                <CardDescription className="text-sm">
                  This sign-in is for the Camply app. It keeps your browser
                  account signed in.
                </CardDescription>
              )}
            </CardHeader>
            <CardContent>
              {handoffUrl ? (
                <div className="space-y-4 text-center">
                  <p className="text-sm text-muted-foreground">
                    Ready to return to Camply.
                  </p>
                  <Button asChild className="min-h-11 w-full sm:min-h-0">
                    <a href={handoffUrl}>Return to the Camply app</a>
                  </Button>
                </div>
              ) : browserHandoff && user && !differentAccount ? (
                <div className="space-y-4 text-center">
                  <p>Continue to Camply as {user.email}?</p>
                  {loginError && <p role="alert">{loginError}</p>}
                  <Button
                    className="min-h-11 w-full sm:min-h-0"
                    onClick={() => void approveHandoff()}
                    disabled={submitting}
                  >
                    Continue
                  </Button>
                  <Button
                    variant="outline"
                    className="min-h-11 w-full sm:min-h-0"
                    onClick={() => {
                      setLoginError(null);
                      setDifferentAccount(true);
                    }}
                    disabled={submitting}
                  >
                    Use a different account
                  </Button>
                </div>
              ) : (
                <form onSubmit={handleLogin} className="space-y-4">
                  <div className="space-y-2">
                    <Label htmlFor="username">Username</Label>
                    <Input
                      id="username"
                      name="username"
                      type="text"
                      autoComplete="username"
                      autoFocus
                      required
                      disabled={submitting}
                    />
                  </div>
                  <div className="space-y-2">
                    <Label htmlFor="password">Password</Label>
                    <Input
                      id="password"
                      name="password"
                      type="password"
                      autoComplete="current-password"
                      required
                      disabled={submitting}
                    />
                  </div>
                  {loginError && (
                    <p className="break-words text-sm text-destructive">
                      {loginError}
                    </p>
                  )}
                  <Button
                    type="submit"
                    className="min-h-11 w-full sm:min-h-0"
                    disabled={submitting}
                  >
                    {submitting ? "Signing in…" : "Sign In"}
                  </Button>
                </form>
              )}
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}

export function Auth() {
  const { authMode, autoLogin } = useAuth();
  const [searchParams] = useSearchParams();

  if (autoLogin)
    return <Navigate to={authReturnTo(searchParams.get("returnTo"))} replace />;

  return authMode === "session" ? <SessionContent /> : <Auth0Content />;
}
