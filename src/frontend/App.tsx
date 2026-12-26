import { MobileNotificationPrompt } from "@/components/MobileNotificationPrompt";
import { NativePushNavigation } from "@/components/NativePushNavigation";
import { initSentry } from "@/lib/sentry";
import { useState, useEffect } from "react";
import {
  BrowserRouter as Router,
  Routes,
  Route,
  Navigate,
} from "react-router-dom";
import { Auth0Provider, type AppState } from "@auth0/auth0-react";
import { ResumeScan } from "@/components/ResumeScan";
import { ProtectedRoute } from "@/components/ProtectedRoute";
import { Layout } from "@/components/Layout";
import { Home } from "@/pages/Home";
import { SearchPage } from "@/pages/SearchPage";
import { Providers } from "@/pages/Providers";
import { Auth } from "@/pages/Auth";
import { Dashboard } from "@/pages/Dashboard";
import { Notifications } from "@/pages/Notifications";
import { NotificationOnboarding } from "@/pages/NotificationOnboarding";
import { Profile } from "@/pages/Profile";
import { PrivacyPolicy } from "@/pages/PrivacyPolicy";
import { TermsOfService } from "@/pages/TermsOfService";
import { Contact } from "@/pages/Contact";
import { Contribute } from "@/pages/Contribute";
import { FAQ } from "@/pages/FAQ";
import { Ethos } from "@/pages/Ethos";
import { HowItWorks } from "@/pages/HowItWorks";
import { ExampleScan } from "@/pages/ExampleScan";
import { Campground } from "@/pages/Campground";
import { RecreationArea } from "@/pages/RecreationArea";
import { ScanDetail } from "@/pages/ScanDetail";
import { DevPreview } from "@/pages/DevPreview";
import { InviteOnly } from "@/pages/InviteOnly";
import { NotFound } from "@/pages/NotFound";
import { ErrorBoundary } from "@/components/ErrorBoundary";
import { ErrorPage } from "@/components/ErrorPage";
import { AdminRoute } from "@/components/AdminRoute";
import { AdminShell } from "@/components/admin/AdminShell";
import { AdminOverview } from "@/pages/admin/AdminOverview";
import { AdminMetrics } from "@/pages/admin/AdminMetrics";
import { AdminUsers } from "@/pages/admin/AdminUsers";
import { AdminUserDetail } from "@/pages/admin/AdminUserDetail";
import { AdminInvites } from "@/pages/admin/AdminInvites";
import { AdminScans } from "@/pages/admin/AdminScans";
import { AdminScanDetail } from "@/pages/admin/AdminScanDetail";
import { AdminTargetDetail } from "@/pages/admin/AdminTargetDetail";
import { AdminOperations } from "@/pages/admin/AdminOperations";
import { AdminMessageCompose } from "@/pages/admin/AdminMessageCompose";
import { AdminMessages, MyMessages } from "@/pages/Messages";
import { MessageThread } from "@/pages/MessageThread";
import { AdminAudit } from "@/pages/admin/AdminAudit";
import { AuthProvider, AuthConfigContext } from "@/hooks/useAuth";
import { fetchAuthConfig, type AuthConfig } from "@/lib/api";
import { communityPagesEnabled } from "@/lib/features";
import { authReturnTo, clearFreshAuth0SignIn } from "@/lib/authRedirect";
import { EXAMPLE_SCAN_PATH } from "@/lib/exampleScan";
import {
  hasHostedSignInBridge,
  hasHostedNativeShell,
  openHostedBrowserSignIn,
  openHostedServerSettings,
} from "@/lib/hosted-native";
import {
  mobileAuthCallback,
  resolveAppAuthCallback,
  resolveHostedAuthCallback,
} from "@/lib/mobile-auth";
import { MobileAuthCallback } from "@/components/MobileAuthCallback";
import { MobileSessionCallback } from "@/components/MobileSessionCallback";
import { MobileServerSettings } from "@/components/MobileServerSettings";
import { Button } from "@/components/ui/button";
import { defaultMobileServerUrl, getMobileServer } from "@/lib/mobile-server";

const basename = import.meta.env.BASE_URL.replace(/\/$/, "");

function restoreAuthDestination(appState?: AppState) {
  const destination = authReturnTo(appState?.returnTo ?? null);
  window.history.replaceState(
    {},
    document.title,
    destination.startsWith(`${basename}/`)
      ? destination
      : `${basename}/dashboard`,
  );
  window.dispatchEvent(new PopStateEvent("popstate"));
}

function completeAuth0SignIn(appState?: AppState) {
  clearFreshAuth0SignIn();
  restoreAuthDestination(appState);
}

function AppRoutes() {
  return (
    <Router basename={basename}>
      <NativePushNavigation />
      <MobileNotificationPrompt />
      <Routes>
        <Route path="/auth" element={<Auth />} />

        {/* Dedicated Admin Workspace */}
        <Route
          path="/admin"
          element={
            <AdminRoute>
              <AdminShell />
            </AdminRoute>
          }
        >
          <Route index element={<AdminOverview />} />
          <Route path="metrics" element={<AdminMetrics />} />
          <Route path="users" element={<AdminUsers />} />
          <Route path="users/:userId" element={<AdminUserDetail />} />
          <Route path="invitations" element={<AdminInvites />} />
          <Route path="scans" element={<AdminScans />} />
          <Route path="scans/:scanId" element={<AdminScanDetail />} />
          <Route path="targets/:targetId" element={<AdminTargetDetail />} />
          <Route path="operations" element={<AdminOperations />} />
          <Route path="messages" element={<AdminMessages />} />
          <Route path="messages/new" element={<AdminMessageCompose />} />
          <Route
            path="messages/:messageId"
            element={<MessageThread isAdmin />}
          />
          <Route path="audit" element={<AdminAudit />} />
          <Route path="*" element={<NotFound />} />
        </Route>

        <Route
          path="/*"
          element={
            <Layout>
              <Routes>
                <Route path="/" element={<Home />} />
                <Route
                  path="/search"
                  element={
                    <ResumeScan>
                      <SearchPage />
                    </ResumeScan>
                  }
                />
                <Route path="/providers" element={<Providers />} />
                <Route path="/ethos" element={<Ethos />} />
                <Route path="/how-it-works" element={<HowItWorks />} />
                <Route path={EXAMPLE_SCAN_PATH} element={<ExampleScan />} />
                <Route
                  path="/contribute"
                  element={
                    communityPagesEnabled ? (
                      <Contribute />
                    ) : (
                      <Navigate to="/" replace />
                    )
                  }
                />
                <Route path="/faq" element={<FAQ />} />
                <Route path="/privacy" element={<PrivacyPolicy />} />
                <Route path="/terms" element={<TermsOfService />} />
                <Route path="/contact" element={<Contact />} />
                <Route
                  path="/profile/messages"
                  element={
                    <ProtectedRoute requireInvite skipOnboarding>
                      <MyMessages />
                    </ProtectedRoute>
                  }
                />
                <Route
                  path="/messages"
                  element={<Navigate to="/profile/messages" replace />}
                />
                <Route
                  path="/profile/messages/:messageId"
                  element={
                    <ProtectedRoute requireInvite skipOnboarding>
                      <MessageThread />
                    </ProtectedRoute>
                  }
                />
                <Route
                  path="/messages/:messageId"
                  element={
                    <ProtectedRoute requireInvite skipOnboarding>
                      <MessageThread />
                    </ProtectedRoute>
                  }
                />
                <Route
                  path="/dashboard"
                  element={
                    <ProtectedRoute requireInvite>
                      <ResumeScan>
                        <Dashboard />
                      </ResumeScan>
                    </ProtectedRoute>
                  }
                />
                <Route
                  path="/notifications"
                  element={
                    <ProtectedRoute skipOnboarding>
                      <Notifications />
                    </ProtectedRoute>
                  }
                />
                <Route
                  path="/onboarding/notifications"
                  element={
                    <ProtectedRoute requireInvite skipOnboarding>
                      <NotificationOnboarding />
                    </ProtectedRoute>
                  }
                />
                <Route
                  path="/profile"
                  element={
                    <ProtectedRoute>
                      <Profile />
                    </ProtectedRoute>
                  }
                />
                <Route
                  path="/dashboard/scans/:scanId"
                  element={
                    <ProtectedRoute requireInvite>
                      <ScanDetail />
                    </ProtectedRoute>
                  }
                />
                <Route
                  path="/campground/:providerId/:campgroundId"
                  element={
                    <ResumeScan>
                      <Campground />
                    </ResumeScan>
                  }
                />
                <Route
                  path="/rec-area/:providerId/:recreationAreaId"
                  element={
                    <ResumeScan>
                      <RecreationArea />
                    </ResumeScan>
                  }
                />
                <Route path="/dev/preview" element={<DevPreview />} />
                <Route path="/invite-only" element={<InviteOnly />} />
                <Route path="*" element={<NotFound />} />
              </Routes>
            </Layout>
          }
        />
      </Routes>
    </Router>
  );
}

function App() {
  const [config, setConfig] = useState<AuthConfig | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [connectionAttempt, setConnectionAttempt] = useState(0);
  const [mobileServer] = useState(getMobileServer);
  const [hostedAuth] = useState(hasHostedSignInBridge);
  const [openingBrowser, setOpeningBrowser] = useState(false);
  const [browserError, setBrowserError] = useState(false);

  useEffect(() => {
    fetchAuthConfig()
      .then((loaded) => {
        if (!["none", "session", "auth0"].includes(loaded.auth_mode)) {
          throw new Error("Unsupported authentication configuration.");
        }
        if (
          !loaded.auto_login &&
          loaded.auth_mode === "auth0" &&
          (!loaded.auth0_domain ||
            !loaded.auth0_client_id ||
            !loaded.auth0_audience)
        ) {
          throw new Error("Auth0 configuration is incomplete.");
        }
        initSentry({
          dsn: loaded.sentry_dsn,
          environment: loaded.sentry_environment,
          tracesSampleRate: loaded.sentry_traces_sample_rate,
        });
        setConfig(loaded);
      })
      .catch(() =>
        setError(
          "Unable to load authentication configuration. Please reload to try again.",
        ),
      );
  }, [connectionAttempt]);

  const isAuth0 = config?.auth_mode === "auth0" && !config.auto_login;
  if (
    hostedAuth &&
    isAuth0 &&
    (!config.auth0_mobile_client_id ||
      !resolveHostedAuthCallback(config.auth0_mobile_callback_url))
  ) {
    return (
      <main className="min-h-dvh bg-background flex items-center justify-center">
        <ErrorPage
          variant="ranger-gate"
          title="Continue in your browser"
          description={
            <>
              Sign in to this deployment from your browser.
              {browserError && (
                <span role="alert" className="mt-2 block text-destructive">
                  Could not open the browser. Please try again.
                </span>
              )}
            </>
          }
          actions={
            <>
              <Button
                className="min-h-11"
                disabled={openingBrowser}
                onClick={() => {
                  setOpeningBrowser(true);
                  setBrowserError(false);
                  void openHostedBrowserSignIn()
                    .catch(() => setBrowserError(true))
                    .finally(() => setOpeningBrowser(false));
                }}
              >
                {openingBrowser
                  ? "Opening browser…"
                  : "Open browser to sign in"}
              </Button>
              <Button
                type="button"
                variant="outline"
                className="min-h-11"
                onClick={() => void openHostedServerSettings()}
              >
                Server settings
              </Button>
            </>
          }
        />
      </main>
    );
  }
  const clientId = mobileServer
    ? mobileServer.auth0ClientId ||
      config?.auth0_mobile_client_id ||
      (mobileServer.url === defaultMobileServerUrl
        ? import.meta.env.VITE_MOBILE_AUTH0_CLIENT_ID
        : undefined)
    : hostedAuth
      ? config?.auth0_mobile_client_id
      : config?.auth0_client_id;
  let message = error;
  if (mobileServer) {
    if (error) {
      message = `Could not connect to ${new URL(mobileServer.url).host}.`;
    } else if (
      config?.auth_mode === "session" &&
      !config.native_password_sessions
    ) {
      message =
        "Open Camply in your browser to use this deployment’s password sign-in.";
    } else if (isAuth0 && !clientId) {
      message =
        "Enter the deployment’s native Auth0 client ID in Server settings.";
    }
  }

  if (message) {
    return (
      <main className="min-h-dvh bg-background flex items-center justify-center">
        <ErrorPage
          variant="signal-lost"
          code="503"
          role="alert"
          title="Basecamp"
          titleAccent="unreachable"
          description={message}
          actions={
            <>
              {error && (
                <Button
                  onClick={() => {
                    setError(null);
                    setConnectionAttempt((attempt) => attempt + 1);
                  }}
                >
                  Try again
                </Button>
              )}
              {!mobileServer && hasHostedNativeShell() && (
                <Button
                  type="button"
                  variant="outline"
                  onClick={() => void openHostedServerSettings()}
                >
                  Server settings
                </Button>
              )}
              {mobileServer && (
                <>
                  <Button asChild variant="outline">
                    <a href={mobileServer.url}>Open Camply in browser</a>
                  </Button>
                  <MobileServerSettings server={mobileServer} />
                </>
              )}
            </>
          }
        />
      </main>
    );
  }

  if (!config) {
    return (
      <div className="flex items-center justify-center min-h-dvh bg-background">
        <div className="h-8 w-8 animate-spin rounded-full border-4 border-primary border-t-transparent" />
      </div>
    );
  }

  if (isAuth0 && clientId) {
    const native = mobileServer !== null || hostedAuth;
    const redirectUri = native
      ? resolveAppAuthCallback(config.auth0_mobile_callback_url)
      : new URL(import.meta.env.BASE_URL, window.location.origin).href;

    return (
      <Auth0Provider
        domain={config.auth0_domain!}
        clientId={clientId}
        authorizationParams={{
          redirect_uri: redirectUri,
          audience: config.auth0_audience!,
        }}
        cacheLocation="memory"
        useRefreshTokens={true}
        useRefreshTokensFallback={!native}
        skipRedirectCallback={native}
        onRedirectCallback={completeAuth0SignIn}
      >
        {native && (
          <MobileAuthCallback
            redirectUri={redirectUri}
            onRedirect={completeAuth0SignIn}
          />
        )}
        <AuthConfigContext.Provider value={config}>
          <AuthProvider>
            <ErrorBoundary>
              <ErrorBoundary>
                <AppRoutes />
              </ErrorBoundary>
            </ErrorBoundary>
          </AuthProvider>
        </AuthConfigContext.Provider>
      </Auth0Provider>
    );
  }

  const nativeSessionBrowser =
    (mobileServer !== null || hostedAuth) &&
    config.auth_mode === "session" &&
    Boolean(config.native_browser_login);

  return (
    <AuthConfigContext.Provider value={config}>
      <AuthProvider>
        {nativeSessionBrowser && (
          <MobileSessionCallback
            redirectUri={mobileAuthCallback}
            onRedirect={restoreAuthDestination}
          />
        )}
        <ErrorBoundary>
          <AppRoutes />
        </ErrorBoundary>
      </AuthProvider>
    </AuthConfigContext.Provider>
  );
}

export default App;
