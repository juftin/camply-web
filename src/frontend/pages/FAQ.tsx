import { ChevronDown } from "lucide-react";
import { useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { communityPagesEnabled } from "@/lib/features";

interface FAQItem {
  id: string;
  question: string;
  answer: ReactNode;
}

const faqs: FAQItem[] = [
  {
    id: "how-it-works",
    question: "How does camply work?",
    answer:
      "Save a scan with your campground, dates, and site preferences. Camply checks for openings that match.",
  },
  {
    id: "is-free",
    question: "Is camply free to use?",
    answer: "Yes. Camply is free and open source.",
  },
  {
    id: "make-reservations",
    question: "Do you make reservations for me?",
    answer:
      "You reserve the campsite on the booking provider's website. Camply checks for openings and links to the provider.",
  },
  {
    id: "which-campgrounds",
    question: "Which campgrounds do you monitor?",
    answer: (
      <>
        Find campgrounds in{" "}
        <Link to="/search" className="text-primary-ink underline">
          Explore
        </Link>{" "}
        or see the list of{" "}
        <Link
          to="/providers"
          className="text-primary-ink hover:text-primary-ink/80 underline"
        >
          supported providers
        </Link>
        .
      </>
    ),
  },
  {
    id: "how-to-contribute",
    question: "How can I contribute to camply?",
    answer: (
      <>
        Report bugs, suggest changes, or submit code through the{" "}
        <a
          href="https://github.com/juftin/camply-web"
          target="_blank"
          rel="noopener noreferrer"
          className="text-primary-ink hover:text-primary-ink/80 underline"
        >
          GitHub repository
        </a>
        .
        {communityPagesEnabled && (
          <>
            {" "}
            See the{" "}
            <Link
              to="/contribute"
              className="text-primary-ink hover:text-primary-ink/80 underline"
            >
              Contribute page
            </Link>{" "}
            for other ways to help.
          </>
        )}
      </>
    ),
  },
  {
    id: "notification-types",
    question: "What types of notifications do you send?",
    answer: (
      <>
        Open{" "}
        <Link
          to="/notifications"
          className="text-primary-ink hover:text-primary-ink/80 underline"
        >
          Notification Settings
        </Link>{" "}
        to choose browser and phone notifications, ntfy, or Pushover. You can
        also check for matches in My Scans.
      </>
    ),
  },
  {
    id: "how-often-check",
    question: "How often do you check for availability?",
    answer:
      "Scans run on this instance's configured schedule. Open a scan to see when it last checked.",
  },
  {
    id: "account-required",
    question: "Do I need to create an account?",
    answer:
      "You can search for campgrounds before signing in. Account requirements for saving scans depend on how Camply is hosted.",
  },
  {
    id: "data-privacy",
    question: "How do you handle my personal data?",
    answer: (
      <>
        See the{" "}
        <Link
          to="/privacy"
          className="text-primary-ink hover:text-primary-ink/80 underline"
        >
          Privacy Policy
        </Link>{" "}
        for details about the data Camply collects and how it is used.
      </>
    ),
  },
  {
    id: "delete-account",
    question: "How do I delete my account and data?",
    answer: (
      <>
        Open{" "}
        <Link
          to="/profile"
          className="text-primary-ink hover:text-primary-ink/80 underline"
        >
          Profile
        </Link>{" "}
        and select <strong>Delete account</strong> to immediately and
        permanently delete your Camply data. See{" "}
        <Link
          to="/privacy#account-deletion"
          className="text-primary-ink hover:text-primary-ink/80 underline"
        >
          Account and Data Deletion
        </Link>{" "}
        for details on what Camply deletes, how sign-in accounts work, and how
        to request manual removal.
      </>
    ),
  },
  {
    id: "supported-platforms",
    question: "Which booking platforms do you support?",
    answer: (
      <>
        Camply supports Recreation.gov, Reserve California, and other platforms.
        See the{" "}
        <Link
          to="/providers"
          className="text-primary-ink hover:text-primary-ink/80 underline"
        >
          Providers page
        </Link>{" "}
        for the full list.
      </>
    ),
  },
  {
    id: "false-positives",
    question: "What if I get notified but the site isn't actually available?",
    answer:
      "A site can be booked after Camply checks it. If results for a campground are consistently wrong, report the issue on GitHub.",
  },
  {
    id: "open-source",
    question: "What does it mean that camply is open-source?",
    answer:
      "The source code is public on GitHub. You can read it, contribute changes, or run your own instance.",
  },
  {
    id: "license",
    question: "How is camply licensed?",
    answer: (
      <>
        camply is licensed under the{" "}
        <a
          href="https://www.gnu.org/licenses/agpl-3.0.html"
          target="_blank"
          rel="noopener noreferrer"
          className="text-primary-ink hover:text-primary-ink/80 underline"
        >
          GNU Affero General Public License v3.0 (AGPL-3.0)
        </a>
        .
      </>
    ),
  },
];

export function FAQ() {
  const [openItems, setOpenItems] = useState<Set<string>>(() => new Set());
  const allOpen = openItems.size === faqs.length;

  function toggleItem(id: string) {
    setOpenItems((current) => {
      const next = new Set(current);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  return (
    <section
      aria-labelledby="faq-heading"
      className="container mx-auto max-w-5xl px-4 py-8 sm:px-6 sm:py-12"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1
          id="faq-heading"
          className="text-3xl font-bold tracking-tight sm:text-4xl"
        >
          Frequently Asked <span className="text-brand-heading">Questions</span>
        </h1>
        <Button
          type="button"
          variant="outline"
          className="min-h-11"
          onClick={() =>
            setOpenItems(new Set(allOpen ? [] : faqs.map(({ id }) => id)))
          }
        >
          {allOpen ? "Collapse all" : "Expand all"}
        </Button>
      </div>
      <div className="mt-5 divide-y border-y">
        {faqs.map(({ id, question, answer }) => {
          const expanded = openItems.has(id);
          return (
            <div key={id} id={id} className="scroll-mt-24">
              <h2 className="text-lg font-semibold">
                <button
                  type="button"
                  className="group flex min-h-11 w-full items-center justify-between gap-4 py-3 text-left hover:text-primary-ink"
                  aria-expanded={expanded}
                  aria-controls={`faq-answer-${id}`}
                  onClick={() => toggleItem(id)}
                >
                  {question}
                  <ChevronDown
                    aria-hidden="true"
                    className="size-4 shrink-0 text-muted-foreground group-aria-expanded:rotate-180"
                  />
                </button>
              </h2>
              <p
                id={`faq-answer-${id}`}
                hidden={!expanded}
                className="max-w-[62ch] pb-4 text-muted-foreground"
              >
                {answer}
              </p>
            </div>
          );
        })}
      </div>
    </section>
  );
}
