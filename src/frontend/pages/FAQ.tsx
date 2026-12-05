import * as React from "react";
import { ChevronDown, ChevronUp, HelpCircle } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Link } from "react-router-dom";
import { communityPagesEnabled } from "@/lib/features";

interface FAQItem {
  id: string;
  question: string;
  answer: string | React.ReactNode;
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

export function FAQ() {
  const [openItems, setOpenItems] = React.useState<Set<string>>(new Set());

  const toggleItem = (id: string) => {
    const newOpenItems = new Set(openItems);
    if (newOpenItems.has(id)) {
      newOpenItems.delete(id);
    } else {
      newOpenItems.add(id);
    }
    setOpenItems(newOpenItems);
  };

  const toggleAll = () => {
    if (openItems.size === faqs.length) {
      setOpenItems(new Set());
    } else {
      setOpenItems(new Set(faqs.map((faq) => faq.id)));
    }
  };

  return (
    <div className="container mx-auto py-12 px-4 max-w-4xl">
      <div className="mb-6">
        <h1 className="text-3xl font-bold mb-4 sm:text-4xl">
          Frequently Asked Questions
        </h1>
      </div>

      <div className="mb-8 flex justify-center">
        <Button
          variant="outline"
          onClick={toggleAll}
          className="min-h-11 gap-2 sm:min-h-0"
        >
          <HelpCircle className="h-4 w-4" />
          {openItems.size === faqs.length ? "Collapse All" : "Expand All"}
        </Button>
      </div>

      <div className="space-y-4">
        {faqs.map((faq) => {
          const isOpen = openItems.has(faq.id);
          return (
            <Card key={faq.id} className="transition-all duration-200">
              <CardHeader className="p-0">
                <CardTitle>
                  <button
                    type="button"
                    aria-expanded={isOpen}
                    className="flex min-h-11 w-full items-center justify-between gap-3 rounded-lg p-4 text-left hover:bg-muted/50 transition-colors sm:p-6"
                    onClick={() => toggleItem(faq.id)}
                  >
                    <span className="text-lg font-medium">{faq.question}</span>
                    {isOpen ? (
                      <ChevronUp className="h-5 w-5 shrink-0 text-muted-foreground" />
                    ) : (
                      <ChevronDown className="h-5 w-5 shrink-0 text-muted-foreground" />
                    )}
                  </button>
                </CardTitle>
              </CardHeader>
              {isOpen && (
                <CardContent className="pt-0">
                  <div className="text-muted-foreground leading-relaxed">
                    {faq.answer}
                  </div>
                </CardContent>
              )}
            </Card>
          );
        })}
      </div>

      {/* Still have questions section */}
      <section className="mt-16">
        <Card className="bg-primary/5 border-primary/20">
          <CardHeader className="text-center">
            <CardTitle className="text-2xl">Support</CardTitle>
          </CardHeader>
          <CardContent className="text-center space-y-4">
            <div className="flex flex-col sm:flex-row gap-4 justify-center">
              <Button variant="outline" asChild>
                <a
                  href="https://github.com/juftin/camply-web/issues"
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  View GitHub Issues
                </a>
              </Button>
              <Button asChild>
                <Link to="/contact">Contact Us</Link>
              </Button>
            </div>
          </CardContent>
        </Card>
      </section>
    </div>
  );
}
