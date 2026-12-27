import { BookOpen, CheckCircle2, CircleHelp, Mail, X } from "lucide-react";
import { Browser } from "@capacitor/browser";
import * as React from "react";
import { Link, NavLink, useLocation } from "react-router-dom";
import { GitHubIcon } from "@/components/GitHubIcon";
import { Header } from "@/components/Header";
import { NotificationBanner } from "@/components/NotificationBanner";
import { Button } from "@/components/ui/button";
import {
  ACCOUNT_DELETED_EVENT,
  consumeAccountDeletedNotice,
  type AccountDeletedNotice,
} from "@/lib/account-deletion-notice";
import { getMobileServer } from "@/lib/mobile-server";

interface LayoutProps {
  children: React.ReactNode;
}

export function Layout({ children }: LayoutProps) {
  const location = useLocation();
  const [deletedNotice, setDeletedNotice] =
    React.useState<AccountDeletedNotice | null>(() =>
      consumeAccountDeletedNotice(),
    );

  React.useEffect(() => {
    const next = consumeAccountDeletedNotice();
    if (next) {
      setDeletedNotice(next);
    }
  }, [location.key]);

  React.useEffect(() => {
    const handleDeletedEvent = () => {
      const next = consumeAccountDeletedNotice();
      if (next) {
        setDeletedNotice(next);
      }
    };
    window.addEventListener(ACCOUNT_DELETED_EVENT, handleDeletedEvent);
    return () => {
      window.removeEventListener(ACCOUNT_DELETED_EVENT, handleDeletedEvent);
    };
  }, []);

  return (
    <div className="flex min-h-dvh flex-col bg-background">
      <Header />
      <NotificationBanner />

      {deletedNotice && (
        <div
          role="status"
          className="border-b border-emerald-500/30 bg-emerald-500/10"
        >
          <div className="container mx-auto flex items-center justify-between gap-3 px-4 py-3 sm:px-6 text-sm">
            <div className="flex items-start gap-2.5 text-foreground">
              <CheckCircle2
                aria-hidden="true"
                className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600 dark:text-emerald-400"
              />
              <p>
                {deletedNotice.authMode === "auth0" &&
                !deletedNotice.auth0IdentityDeleted
                  ? "Camply deleted your account and data. Your login stays active. Signing in again creates a new empty account."
                  : deletedNotice.authMode === "auth0" &&
                      deletedNotice.auth0IdentityDeleted
                    ? "Camply deleted your account, data, and login."
                    : "Camply deleted your account and data."}
              </p>
            </div>
            <Button
              type="button"
              variant="ghost"
              size="icon"
              className="min-h-11 min-w-11 shrink-0 sm:min-h-0 sm:min-w-0 sm:h-8 sm:w-8"
              aria-label="Dismiss notice"
              onClick={() => setDeletedNotice(null)}
            >
              <X className="h-4 w-4" />
            </Button>
          </div>
        </div>
      )}

      {/* Main Content */}
      <main className="flex-1" tabIndex={-1}>
        {children}
      </main>

      <footer className="border-t">
        <div className="container mx-auto px-4 py-2 sm:px-6">
          <nav
            aria-label="Footer"
            className="text-center text-sm text-muted-foreground md:flex md:flex-wrap md:justify-center md:gap-x-5 [&_a]:inline-flex [&_a]:min-h-11 [&_a]:min-w-11 [&_a]:items-center [&_a]:justify-center [&_a]:gap-1.5 [&_a:hover]:text-foreground [&_svg]:shrink-0"
          >
            <div className="flex justify-center gap-x-3 md:contents">
              <NavLink
                to="/faq"
                className="aria-[current=page]:text-foreground"
              >
                <CircleHelp aria-hidden="true" className="size-3.5" />
                FAQ
              </NavLink>
              <a
                href={`${getMobileServer()?.url ?? import.meta.env.BASE_URL}docs/`}
                onClick={(event) => {
                  if (!getMobileServer()) return;
                  event.preventDefault();
                  const url = event.currentTarget.href;
                  void Browser.open({ url }).catch(() => {
                    window.location.href = url;
                  });
                }}
              >
                <BookOpen aria-hidden="true" className="size-3.5" />
                Docs
              </a>
              <Link to="/contact">
                <Mail aria-hidden="true" className="size-3.5" />
                Contact
              </Link>
            </div>
            <div className="flex justify-center gap-x-3 md:contents">
              <a
                href="https://github.com/juftin/camply-web"
                target="_blank"
                rel="noopener noreferrer"
              >
                <GitHubIcon className="size-3.5" />
                Built in Public
              </a>
              <Link to="/terms">Terms of Service</Link>
              <Link to="/privacy">Privacy Policy</Link>
            </div>
          </nav>
        </div>
      </footer>
    </div>
  );
}
