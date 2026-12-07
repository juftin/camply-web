import { ChevronLeft } from "lucide-react";
import { Link } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { ScanDetailContent } from "@/components/ScanDetailContent";
import { exampleScan, EXAMPLE_PROVIDER_URL } from "@/lib/exampleScan";

export const ExampleScan = () => (
  <div className="container mx-auto max-w-5xl px-4 py-8">
    <Button variant="ghost" size="sm" className="mb-4 -ml-2" asChild>
      <Link to="/how-it-works#example-scan">
        <ChevronLeft aria-hidden="true" className="mr-1 size-4" />
        Back to How It Works
      </Link>
    </Button>
    <ScanDetailContent
      scan={exampleScan}
      example
      exampleProviderUrl={EXAMPLE_PROVIDER_URL}
      notice={
        <p className="mb-4 text-sm text-muted-foreground">
          This scan uses sample openings. Try a date in the calendar or switch
          to Grid to compare sites by night.
        </p>
      }
    />
  </div>
);
