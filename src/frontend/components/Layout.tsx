import * as React from "react";
import { Link, NavLink } from "react-router-dom";
import { GitHubIcon } from "@/components/GitHubIcon";
import { Header } from "@/components/Header";
import { CamplyLogo } from "@/components/CamplyLogo";

interface LayoutProps {
  children: React.ReactNode;
}

export function Layout({ children }: LayoutProps) {
  return (
    <div className="min-h-screen bg-background">
      <Header />

      {/* Main Content */}
      <main>{children}</main>

      <footer className="border-t">
        <div className="container mx-auto px-4 py-2 sm:px-6 md:flex md:items-center md:justify-between md:gap-6">
          <Link
            to="/"
            aria-label="camply home"
            className="hidden min-h-11 shrink-0 items-center md:inline-flex"
          >
            <CamplyLogo height={28} />
          </Link>
          <nav
            aria-label="Footer"
            className="grid grid-cols-3 gap-x-2 text-center text-sm text-muted-foreground sm:flex sm:flex-wrap sm:justify-center sm:gap-x-5 md:justify-end [&>a]:flex [&>a]:min-h-11 [&>a]:min-w-11 [&>a]:items-center [&>a]:justify-center [&>a:hover]:text-foreground"
          >
            <NavLink to="/faq" className="aria-[current=page]:text-foreground">
              FAQ
            </NavLink>
            <a href={`${import.meta.env.BASE_URL}docs/`}>Docs</a>
            <Link to="/contact">Contact</Link>
            <Link to="/privacy">Privacy Policy</Link>
            <Link to="/terms">Terms of Service</Link>
            <a
              href="https://github.com/juftin/camply-web"
              target="_blank"
              rel="noopener noreferrer"
              className="gap-1"
            >
              <GitHubIcon className="hidden size-4 sm:block" />
              Built in Public
            </a>
          </nav>
        </div>
      </footer>
    </div>
  );
}
