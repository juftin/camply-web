import * as React from "react";
import {
  Bell,
  LayoutDashboard,
  LogOut,
  Menu,
  Server,
  Shield,
  User,
} from "lucide-react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Sheet,
  SheetContent,
  SheetHeader,
  SheetTitle,
  SheetTrigger,
} from "@/components/ui/sheet";
import { ThemeToggle } from "@/components/theme-toggle";
import { useAuth } from "@/hooks/useAuth";
import { useSignOut } from "@/hooks/useSignOut";
import { communityPagesEnabled } from "@/lib/features";
import { shouldShowUnconfiguredBanner } from "@/lib/notifications";
import { CamplyLogo } from "@/components/CamplyLogo";
import { MobileServerSettings } from "@/components/MobileServerSettings";
import {
  hasHostedNativeShell,
  openHostedServerSettings,
} from "@/lib/hosted-native";
import { getMobileServer } from "@/lib/mobile-server";

interface HeaderProps {
  showLogo?: boolean;
  scrollOnNavigation?: boolean;
  compactAdminNavigation?: React.ReactNode;
}

export function Header({
  showLogo = true,
  scrollOnNavigation = true,
  compactAdminNavigation,
}: HeaderProps) {
  const location = useLocation();
  const navigate = useNavigate();
  const {
    user,
    signupEnabled,
    autoLogin,
    authMode,
    login,
    inviteOnly,
    isInvited,
  } = useAuth();
  const [isMobileMenuOpen, setIsMobileMenuOpen] = React.useState(false);
  const { handleSignOut, signingOut, signOutError } = useSignOut(() => {
    setIsMobileMenuOpen(false);
    navigate("/", { replace: true });
  });
  const mobileServer = getMobileServer();
  const hostedServerSettings = !mobileServer && hasHostedNativeShell();

  const isAuthenticated = user !== null;
  const needsNotificationSetup = shouldShowUnconfiguredBanner(user, {
    inviteOnly,
    isInvited,
  });
  const isEthos = location.pathname === "/ethos";
  const isHowItWorks = location.pathname.startsWith("/how-it-works");

  const handleAuthNavigation = (mode?: "signup") => {
    if (
      authMode === "auth0" &&
      (mode === "signup" || (!mobileServer && !hostedServerSettings))
    ) {
      login(mode === "signup" ? "signup" : "login");
      return;
    }
    if (location.pathname === "/auth") {
      const searchParams = new URLSearchParams(location.search);
      if (mode === "signup") {
        searchParams.set("mode", "signup");
      } else {
        searchParams.delete("mode");
      }
      const queryString = searchParams.toString();
      navigate(`/auth${queryString ? `?${queryString}` : ""}`, {
        replace: true,
      });
    } else {
      navigate(mode === "signup" ? "/auth?mode=signup" : "/auth");
    }
  };

  React.useEffect(() => {
    if (!scrollOnNavigation) return;

    const behavior = window.matchMedia?.("(prefers-reduced-motion: reduce)")
      ?.matches
      ? "instant"
      : "smooth";
    if (location.hash) {
      const element = document.getElementById(location.hash.substring(1));
      if (element) {
        setTimeout(() => {
          element.scrollIntoView({ behavior });
        }, 100);
      }
    } else {
      window.scrollTo({ top: 0, behavior });
    }
  }, [location, scrollOnNavigation]);

  React.useEffect(() => {
    setIsMobileMenuOpen(false);
  }, [location.pathname]);

  React.useEffect(() => {
    const desktop = window.matchMedia?.("(min-width: 768px)");
    const closeOnDesktop = (event: MediaQueryListEvent) => {
      if (event.matches) setIsMobileMenuOpen(false);
    };
    desktop?.addEventListener("change", closeOnDesktop);
    return () => desktop?.removeEventListener("change", closeOnDesktop);
  }, []);

  return (
    <Sheet open={isMobileMenuOpen} onOpenChange={setIsMobileMenuOpen}>
      <header className="sticky top-0 z-50 border-b bg-background/95 backdrop-blur supports-[backdrop-filter]:bg-background/60">
        <div
          className={`container mx-auto px-4 flex items-center ${compactAdminNavigation ? "py-2.5 md:py-4" : "py-4"} ${showLogo ? "justify-between" : "justify-center relative"}`}
        >
          <div className="flex shrink-0 items-center h-10">
            {showLogo && (
              <Link to="/" aria-label="camply home">
                <CamplyLogo className="md:max-lg:w-28" />
              </Link>
            )}
          </div>
          <nav className="hidden md:flex whitespace-nowrap gap-2 text-sm lg:gap-7 lg:text-lg">
            <Link
              to="/search"
              className={`text-muted-foreground hover:text-foreground ${
                location.pathname === "/search" ? "text-foreground" : ""
              }`}
            >
              Explore
            </Link>
            <Link
              to="/providers"
              className={`text-muted-foreground hover:text-foreground ${
                location.pathname === "/providers" ? "text-foreground" : ""
              }`}
            >
              Providers
            </Link>
            <Link
              to="/how-it-works"
              className={`text-muted-foreground hover:text-foreground ${
                isHowItWorks ? "text-foreground" : ""
              }`}
            >
              How It Works
            </Link>
            <Link
              to="/ethos"
              className={`text-muted-foreground hover:text-foreground ${isEthos ? "text-foreground" : ""}`}
              aria-current={isEthos ? "page" : undefined}
            >
              Ethos
            </Link>
            {communityPagesEnabled && (
              <Link
                to="/contribute"
                className={`text-muted-foreground hover:text-foreground ${
                  location.pathname === "/contribute" ? "text-foreground" : ""
                }`}
              >
                Contribute
              </Link>
            )}
          </nav>

          <div
            className={`flex shrink-0 items-center gap-1 ${!showLogo ? "absolute right-4" : ""}`}
          >
            {compactAdminNavigation}
            <SheetTrigger
              className="md:hidden grid min-h-11 min-w-11 place-items-center"
              aria-label="Toggle mobile menu"
            >
              <Menu className="h-6 w-6" />
            </SheetTrigger>
            <div className="hidden md:flex items-center space-x-1 lg:space-x-2 md:max-lg:[&_button:not([aria-label])]:px-2 md:max-lg:[&_button[aria-label]]:w-9">
              <ThemeToggle />
              {mobileServer && (
                <MobileServerSettings server={mobileServer} compact />
              )}
              {!mobileServer && hostedServerSettings && (
                <Button
                  type="button"
                  variant="ghost"
                  size="icon"
                  aria-label="Server settings"
                  title="Server settings"
                  onClick={() => void openHostedServerSettings()}
                >
                  <Server className="h-4 w-4" aria-hidden="true" />
                </Button>
              )}
              {isAuthenticated ? (
                <>
                  {user?.is_admin && (
                    <Button
                      variant="outline"
                      onClick={() => navigate("/admin")}
                      className={`border-primary/50 text-primary-ink hover:bg-primary/10 ${compactAdminNavigation ? "hidden lg:inline-flex" : ""}`}
                    >
                      <Shield className="hidden h-4 w-4 mr-1 lg:block" />
                      Admin
                    </Button>
                  )}
                  <Button
                    variant="outline"
                    onClick={() => navigate("/dashboard")}
                  >
                    <LayoutDashboard className="hidden h-4 w-4 mr-1 lg:block" />
                    My Scans
                  </Button>
                  <Button
                    variant="ghost"
                    size="icon"
                    onClick={() => navigate("/notifications")}
                    aria-label="Notifications"
                    className="relative"
                  >
                    <Bell className="h-4 w-4" />
                    {needsNotificationSetup && (
                      <span
                        aria-hidden="true"
                        className="absolute right-2 top-2 h-2 w-2 rounded-full bg-brand ring-2 ring-background"
                      />
                    )}
                  </Button>
                  <Button
                    variant="ghost"
                    size="icon"
                    onClick={() => navigate("/profile")}
                    aria-label="Profile"
                  >
                    <User className="h-4 w-4" />
                  </Button>
                  {!autoLogin && (
                    <Button
                      type="button"
                      variant="ghost"
                      size="icon"
                      onClick={() => void handleSignOut()}
                      disabled={signingOut}
                      aria-label="Sign out"
                      title="Sign out"
                    >
                      <LogOut className="h-4 w-4" aria-hidden="true" />
                    </Button>
                  )}
                </>
              ) : !autoLogin ? (
                <>
                  <Button
                    variant="outline"
                    onClick={() => handleAuthNavigation()}
                  >
                    Sign In
                  </Button>
                  {signupEnabled && (
                    <Button onClick={() => handleAuthNavigation("signup")}>
                      Sign Up
                    </Button>
                  )}
                </>
              ) : null}
            </div>
          </div>
        </div>
        {signOutError && (
          <p
            role="alert"
            className="hidden md:block border-t px-4 py-2 text-center text-sm text-destructive"
          >
            {signOutError}
          </p>
        )}
      </header>

      <SheetContent aria-describedby={undefined}>
        <SheetHeader>
          <SheetTitle className="text-lg font-semibold">Navigation</SheetTitle>
        </SheetHeader>
        <nav
          aria-label="Mobile navigation"
          className="mt-4 space-y-1 [&_button]:min-h-11"
        >
          <Link
            to="/search"
            className={`flex min-h-11 items-center rounded-md px-2 text-muted-foreground hover:text-foreground ${
              location.pathname === "/search" ? "text-foreground" : ""
            }`}
            onClick={() => setIsMobileMenuOpen(false)}
          >
            Explore
          </Link>
          <Link
            to="/providers"
            className={`flex min-h-11 items-center rounded-md px-2 text-muted-foreground hover:text-foreground ${
              location.pathname === "/providers" ? "text-foreground" : ""
            }`}
            onClick={() => setIsMobileMenuOpen(false)}
          >
            Providers
          </Link>
          <Link
            to="/how-it-works"
            className={`flex min-h-11 items-center rounded-md px-2 text-muted-foreground hover:text-foreground ${
              isHowItWorks ? "text-foreground" : ""
            }`}
            onClick={() => setIsMobileMenuOpen(false)}
          >
            How It Works
          </Link>
          <Link
            to="/ethos"
            className={`flex min-h-11 items-center rounded-md px-2 text-muted-foreground hover:text-foreground ${isEthos ? "text-foreground" : ""}`}
            aria-current={isEthos ? "page" : undefined}
            onClick={() => setIsMobileMenuOpen(false)}
          >
            Ethos
          </Link>
          {communityPagesEnabled && (
            <Link
              to="/contribute"
              className={`flex min-h-11 items-center rounded-md px-2 text-muted-foreground hover:text-foreground ${
                location.pathname === "/contribute" ? "text-foreground" : ""
              }`}
              onClick={() => setIsMobileMenuOpen(false)}
            >
              Contribute
            </Link>
          )}
          <div className="pt-4 border-t space-y-3">
            <div className="flex items-center justify-between">
              <ThemeToggle />
              {mobileServer && <MobileServerSettings server={mobileServer} />}
              {!mobileServer && hostedServerSettings && (
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  className="min-h-11 gap-2"
                  onClick={() => {
                    setIsMobileMenuOpen(false);
                    void openHostedServerSettings();
                  }}
                >
                  <Server className="h-4 w-4" aria-hidden="true" />
                  Server settings
                </Button>
              )}
            </div>
            <div className="flex flex-col space-y-2">
              {isAuthenticated ? (
                <>
                  {user?.is_admin && (
                    <Button
                      variant="outline"
                      className="border-primary/50 text-primary-ink hover:bg-primary/10"
                      onClick={() => {
                        setIsMobileMenuOpen(false);
                        navigate("/admin");
                      }}
                    >
                      <Shield className="h-4 w-4 mr-1" />
                      Admin
                    </Button>
                  )}
                  <Button
                    onClick={() => {
                      setIsMobileMenuOpen(false);
                      navigate("/dashboard");
                    }}
                  >
                    <LayoutDashboard className="h-4 w-4 mr-1" />
                    My Scans
                  </Button>
                  <Button
                    variant="outline"
                    onClick={() => {
                      setIsMobileMenuOpen(false);
                      navigate("/notifications");
                    }}
                  >
                    <Bell className="h-4 w-4 mr-1" />
                    Notifications
                    {needsNotificationSetup && (
                      <Badge variant="warning" className="ml-2">
                        Set up
                      </Badge>
                    )}
                  </Button>
                  <Button
                    variant="outline"
                    onClick={() => {
                      setIsMobileMenuOpen(false);
                      navigate("/profile");
                    }}
                  >
                    <User className="h-4 w-4 mr-1" />
                    Profile
                  </Button>
                  {!autoLogin && (
                    <Button
                      type="button"
                      variant="outline"
                      disabled={signingOut}
                      onClick={() => void handleSignOut()}
                    >
                      <LogOut className="h-4 w-4 mr-1" aria-hidden="true" />
                      {signingOut ? "Signing out…" : "Sign out"}
                    </Button>
                  )}
                  {signOutError && (
                    <p
                      role="alert"
                      className="text-center text-sm text-destructive"
                    >
                      {signOutError}
                    </p>
                  )}
                </>
              ) : !autoLogin ? (
                <>
                  <Button
                    variant="outline"
                    onClick={() => {
                      setIsMobileMenuOpen(false);
                      handleAuthNavigation();
                    }}
                  >
                    Sign In
                  </Button>
                  {signupEnabled && (
                    <Button
                      onClick={() => {
                        setIsMobileMenuOpen(false);
                        handleAuthNavigation("signup");
                      }}
                    >
                      Sign Up
                    </Button>
                  )}
                </>
              ) : null}
            </div>
          </div>
        </nav>
      </SheetContent>
    </Sheet>
  );
}
