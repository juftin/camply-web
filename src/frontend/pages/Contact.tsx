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
                For account questions and help with scans.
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
                Report a bug or suggest a feature.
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
                className="block w-full rounded-md border border-input bg-background px-3 py-2 text-base ring-offset-background focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 sm:text-sm"
                required
              />
            </div>
            <Button type="submit" className="min-h-11">
              Send message
            </Button>
          </form>
        </section>

        <div className="mt-6 flex flex-wrap gap-x-5 border-t pt-2 text-sm text-muted-foreground [&>a]:inline-flex [&>a]:min-h-11 [&>a]:items-center [&>a]:underline [&>a]:underline-offset-4 [&>a:hover]:text-foreground">
          <Link to="/faq">FAQ</Link>
          {communityPagesEnabled && <Link to="/contribute">Contribute</Link>}
        </div>
      </div>
    </div>
  );
}
