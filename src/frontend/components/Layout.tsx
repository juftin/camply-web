import { BookOpen, CircleHelp, Mail } from "lucide-react";
import * as React from "react";
import { Link, NavLink } from "react-router-dom";
import { GitHubIcon } from "@/components/GitHubIcon";
import { Header } from "@/components/Header";
import { getMobileServer } from "@/lib/mobile-server";

interface LayoutProps {
  children: React.ReactNode;
}

export function Layout({ children }: LayoutProps) {
  return (
    <div className="flex min-h-screen min-h-dvh flex-col bg-background">
      <Header />

      {/* Main Content */}
      <main className="flex-1">{children}</main>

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
