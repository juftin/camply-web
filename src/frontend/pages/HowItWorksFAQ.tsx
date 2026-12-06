import type { ReactNode } from "react";
import { Link } from "react-router-dom";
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
        <Link to="/search" className="text-primary underline">
          Explore
        </Link>{" "}
        or see the list of{" "}
        <Link
          to="/providers"
          className="text-primary hover:text-primary/80 underline"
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
          className="text-primary hover:text-primary/80 underline"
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
              className="text-primary hover:text-primary/80 underline"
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
    answer:
      "Open Notification Settings in your profile to see the available options. You can also check for matches in My Scans.",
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
          className="text-primary hover:text-primary/80 underline"
        >
          Privacy Policy
        </Link>{" "}
        for details about the data Camply collects and how it is used.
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
          className="text-primary hover:text-primary/80 underline"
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
          className="text-primary hover:text-primary/80 underline"
        >
          GNU Affero General Public License v3.0 (AGPL-3.0)
        </a>
        .
      </>
    ),
  },
];

export function HowItWorksFAQ() {
  return (
    <section
      id="faq"
      aria-labelledby="faq-heading"
      className="scroll-mt-24 border-t pt-8 sm:pt-10"
    >
      <h2
        id="faq-heading"
        className="text-2xl font-bold tracking-tight sm:text-3xl"
      >
        Frequently Asked Questions
      </h2>
      <div className="mt-5 grid gap-x-10 gap-y-5 md:grid-cols-2">
        {faqs.map(({ id, question, answer }) => (
          <div key={id} id={id} className="scroll-mt-24 border-t pt-3">
            <h3 className="text-lg font-semibold">{question}</h3>
            <p className="mt-1 max-w-[62ch] text-muted-foreground">{answer}</p>
          </div>
        ))}
      </div>

      <div className="mt-6 flex flex-wrap gap-x-5 gap-y-2 text-sm font-semibold text-primary">
        <a
          href="https://github.com/juftin/camply-web/issues"
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex min-h-11 items-center underline underline-offset-4"
        >
          Report an issue
        </a>
        <Link
          to="/contact"
          className="inline-flex min-h-11 items-center underline underline-offset-4"
        >
          Contact us
        </Link>
      </div>
    </section>
  );
}
