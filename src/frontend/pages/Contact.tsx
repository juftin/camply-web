import { Mail } from "lucide-react";
import { Link } from "react-router-dom";
import { GitHubIcon } from "@/components/GitHubIcon";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { communityPagesEnabled } from "@/lib/features";

export function Contact() {
  return (
    <div className="container mx-auto max-w-5xl px-4 py-8 sm:px-6 sm:py-12">
      <h1 className="text-3xl font-bold tracking-tight sm:text-4xl">Contact</h1>
      <p className="mt-3 max-w-2xl text-lg leading-snug text-muted-foreground">
        Get help with camply or tell us what could work better. For changes to a
        campsite reservation, contact the booking provider.
      </p>

      <div className="mt-6 max-w-2xl">
        <ul className="divide-y border-y [&>li]:flex [&>li]:gap-3 [&>li]:py-3">
          <li>
            <Mail
              aria-hidden="true"
              className="mt-1 size-5 shrink-0 text-primary"
            />
            <div>
              <a
                href="mailto:camply@juftin.com"
                className="font-semibold text-primary underline-offset-4 hover:underline"
              >
                camply@juftin.com
              </a>
              <p className="text-muted-foreground">
                Email us for help with your account, saved scans, or
                notifications.
              </p>
            </div>
          </li>
          <li>
            <GitHubIcon className="mt-1 size-5 shrink-0 text-primary" />
            <div>
              <a
                href="https://github.com/juftin/camply-web/issues"
                className="font-semibold text-primary underline-offset-4 hover:underline"
              >
                GitHub Issues
              </a>
              <p className="text-muted-foreground">
                Report a bug or suggest a feature in public. For a bug, include
                what you tried and what happened.
              </p>
            </div>
          </li>
        </ul>

        <section aria-labelledby="contact-message" className="mt-8">
          <h2
            id="contact-message"
            className="text-2xl font-semibold tracking-tight"
          >
            Send a message
          </h2>
          <p id="contact-message-help" className="mt-2 text-muted-foreground">
            If you're asking about a scan, include the campground and dates.
          </p>
          <form
            onSubmit={(event) => event.preventDefault()}
            className="mt-4 space-y-4 [&_label]:block [&_label]:text-sm [&_label]:font-medium"
          >
            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-2">
                <label htmlFor="name">Full name</label>
                <Input id="name" name="name" autoComplete="name" required />
              </div>
              <div className="space-y-2">
                <label htmlFor="email">Email address</label>
                <Input
                  id="email"
                  name="email"
                  type="email"
                  autoComplete="email"
                  required
                />
              </div>
            </div>
            <div className="space-y-2">
              <label htmlFor="subject">Subject</label>
              <Input id="subject" name="subject" required />
            </div>
            <div className="space-y-2">
              <label htmlFor="message">Message</label>
              <textarea
                id="message"
                name="message"
                rows={6}
                aria-describedby="contact-message-help"
                className="block w-full rounded-md border border-input bg-background px-3 py-2 text-base ring-offset-background focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 sm:text-sm"
                required
              />
            </div>
            <Button type="submit" className="min-h-11">
              Send message
            </Button>
          </form>
        </section>

        <section aria-labelledby="contact-resources" className="mt-8 border-t pt-5">
          <h2
            id="contact-resources"
            className="text-xl font-semibold tracking-tight"
          >
            More resources
          </h2>
          <ul className="mt-3 space-y-3 text-muted-foreground [&_a]:font-medium [&_a]:text-primary [&_a]:underline [&_a]:underline-offset-4">
            <li>
              <Link to="/faq">FAQ</Link> answers common questions about scans,
              accounts, and alerts.
            </li>
            <li>
              <Link to="/providers">Providers</Link> lists the reservation
              services that camply supports.
            </li>
            {communityPagesEnabled && (
              <li>
                <Link to="/contribute">Contribute</Link> explains how to help
                with the open-source project.
              </li>
            )}
          </ul>
        </section>
      </div>
    </div>
  );
}
