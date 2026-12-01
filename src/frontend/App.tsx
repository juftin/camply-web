import { useState, useEffect } from "react";
import {
  BrowserRouter as Router,
  Routes,
  Route,
  Navigate,
} from "react-router-dom";
import { Auth0Provider, type AppState } from "@auth0/auth0-react";
import { ProtectedRoute } from "@/components/ProtectedRoute";
import { Layout } from "@/components/Layout";
import { Home } from "@/pages/Home";
import { SearchPage } from "@/pages/SearchPage";
import { Providers } from "@/pages/Providers";
import { Auth } from "@/pages/Auth";
import { Dashboard } from "@/pages/Dashboard";
import { Profile } from "@/pages/Profile";
import { PrivacyPolicy } from "@/pages/PrivacyPolicy";
import { TermsOfService } from "@/pages/TermsOfService";
import { Contact } from "@/pages/Contact";
import { Contribute } from "@/pages/Contribute";
import { FAQ } from "@/pages/FAQ";
import { Ethos } from "@/pages/Ethos";
import { HowItWorks } from "@/pages/HowItWorks";
import { Campground } from "@/pages/Campground";
import { RecreationArea } from "@/pages/RecreationArea";
import { ScanDetail } from "@/pages/ScanDetail";
import { DevPreview } from "@/pages/DevPreview";
import { InviteOnly } from "@/pages/InviteOnly";
import { AdminRoute } from "@/components/AdminRoute";
import { AdminOverview } from "@/pages/admin/AdminOverview";
import { AdminUsers } from "@/pages/admin/AdminUsers";
import { AdminUserDetail } from "@/pages/admin/AdminUserDetail";
import { AdminInvites } from "@/pages/admin/AdminInvites";
import { AdminScans } from "@/pages/admin/AdminScans";
import { AdminScanDetail } from "@/pages/admin/AdminScanDetail";
import { AdminTargetDetail } from "@/pages/admin/AdminTargetDetail";
import { AdminOperations } from "@/pages/admin/AdminOperations";
import { AdminAudit } from "@/pages/admin/AdminAudit";
import { AuthProvider, AuthConfigContext } from "@/hooks/useAuth";
import { fetchAuthConfig, type AuthConfig } from "@/lib/api";
import { communityPagesEnabled } from "@/lib/features";
import { authReturnTo } from "@/lib/authRedirect";
import { mobileAuthCallback } from "@/lib/mobile-auth";
import { MobileAuthCallback } from "@/components/MobileAuthCallback";
import { MobilePushManager } from "@/components/MobilePushManager";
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

function AppRoutes() {
  return (
    <Router basename={basename}>
      <MobilePushManager />
      <Routes>
        <Route path="/auth" element={<Auth />} />

        <Route
          path="/*"
          element={
            <Layout>
              <Routes>
                <Route path="/" element={<Home />} />
                <Route path="/search" element={<SearchPage />} />
                <Route path="/providers" element={<Providers />} />
                <Route
                  path="/ethos"
                  element={
                    communityPagesEnabled ? (
                      <Ethos />
                    ) : (
                      <Navigate to="/" replace />
                    )
                  }
                />
                <Route path="/how-it-works" element={<HowItWorks />} />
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
                  path="/dashboard"
                  element={
                    <ProtectedRoute requireInvite>
                      <Dashboard />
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
                  element={<Campground />}
                />
                <Route
                  path="/rec-area/:providerId/:recreationAreaId"
                  element={<RecreationArea />}
                />
                <Route path="/dev/preview" element={<DevPreview />} />
                <Route path="/invite-only" element={<InviteOnly />} />

                {/* Admin routes */}
                <Route
                  path="/admin"
                  element={
                    <AdminRoute>
                      <AdminOverview />
                    </AdminRoute>
                  }
                />
                <Route
                  path="/admin/users"
                  element={
                    <AdminRoute>
                      <AdminUsers />
                    </AdminRoute>
                  }
                />
                <Route
                  path="/admin/users/:userId"
                  element={
                    <AdminRoute>
                      <AdminUserDetail />
                    </AdminRoute>
                  }
                />
                <Route
                  path="/admin/invitations"
                  element={
                    <AdminRoute>
                      <AdminInvites />
                    </AdminRoute>
                  }
                />
                <Route
                  path="/admin/scans"
                  element={
                    <AdminRoute>
                      <AdminScans />
                    </AdminRoute>
                  }
                />
                <Route
                  path="/admin/scans/:scanId"
                  element={
                    <AdminRoute>
                      <AdminScanDetail />
                    </AdminRoute>
                  }
                />
                <Route
                  path="/admin/targets/:targetId"
                  element={
                    <AdminRoute>
                      <AdminTargetDetail />
                    </AdminRoute>
                  }
                />
                <Route
                  path="/admin/operations"
                  element={
                    <AdminRoute>
                      <AdminOperations />
                    </AdminRoute>
                  }
                />
                <Route
                  path="/admin/audit"
                  element={
                    <AdminRoute>
                      <AdminAudit />
                    </AdminRoute>
                  }
                />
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
        setConfig(loaded);
      })
      .catch(() =>
        setError(
          "Unable to load authentication configuration. Please reload to try again.",
        ),
      );
  }, [connectionAttempt]);

  const isAuth0 = config?.auth_mode === "auth0" && !config.auto_login;
  const clientId = mobileServer
    ? mobileServer.auth0ClientId ||
      (mobileServer.url === defaultMobileServerUrl
        ? import.meta.env.VITE_MOBILE_AUTH0_CLIENT_ID
        : undefined)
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
      <div className="space-y-3 p-8 text-center">
        <p role="alert">{message}</p>
        {mobileServer && (
          <div className="flex flex-wrap items-center justify-center gap-4">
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
            <a href={mobileServer.url} className="text-primary underline">
              Open Camply in browser
            </a>
            <MobileServerSettings server={mobileServer} />
          </div>
        )}
      </div>
    );
  }

  if (!config) {
    return (
      <div className="flex items-center justify-center min-h-screen bg-background">
        <div className="h-8 w-8 animate-spin rounded-full border-4 border-primary border-t-transparent" />
      </div>
    );
  }

  if (isAuth0 && clientId) {
    const native = mobileServer !== null;
    const redirectUri = native
      ? mobileAuthCallback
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
        onRedirectCallback={restoreAuthDestination}
      >
        {native && (
          <MobileAuthCallback
            redirectUri={redirectUri}
            onRedirect={restoreAuthDestination}
          />
        )}
        <AuthConfigContext.Provider value={config}>
          <AuthProvider>
            <AppRoutes />
          </AuthProvider>
        </AuthConfigContext.Provider>
      </Auth0Provider>
    );
  }

  return (
    <AuthConfigContext.Provider value={config}>
      <AuthProvider>
        <AppRoutes />
      </AuthProvider>
    </AuthConfigContext.Provider>
  );
}

export default App;
