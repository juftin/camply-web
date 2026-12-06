import { Link } from "react-router-dom";
import { Button } from "@/components/ui/button";

export function Contribute() {
  return (
    <div className="container mx-auto max-w-3xl px-4 py-8 sm:py-12">
      <h1 className="text-3xl font-bold tracking-tight sm:text-4xl">
        Contribute to camply
      </h1>

      <div className="mt-6 divide-y border-y">
        <section className="py-5">
          <h2 className="text-xl font-semibold">
            Report a bug or suggest a change
          </h2>
          <p className="mt-1 text-muted-foreground">
            Open an issue on GitHub. Include the campground or provider and the
            steps to reproduce a bug.
          </p>
          <Button asChild variant="outline" className="mt-3">
            <a href="https://github.com/juftin/camply-web/issues">
              GitHub issues
            </a>
          </Button>
        </section>
        <section className="py-5">
          <h2 className="text-xl font-semibold">
            Contribute code or documentation
          </h2>
          <p className="mt-1 text-muted-foreground">
            Read the contributing guide for setup and pull request instructions.
          </p>
          <Button asChild variant="outline" className="mt-3">
            <a href={`${import.meta.env.BASE_URL}docs/CONTRIBUTING.html`}>
              Contributing guide
            </a>
          </Button>
        </section>
        <section className="py-5">
          <h2 className="text-xl font-semibold">Help cover costs</h2>
          <p className="mt-1 text-muted-foreground">
            Donations help pay for camply's hosting and notification delivery.
          </p>
          <Button asChild variant="outline" className="mt-3">
            <a href="https://buymeacoffee.com/juftin">Buy Me a Coffee</a>
          </Button>
        </section>
      </div>
      <Link
        to="/how-it-works#faq"
        className="mt-4 inline-flex min-h-11 items-center text-primary underline underline-offset-4"
      >
        FAQ
      </Link>
    </div>
  );
}
