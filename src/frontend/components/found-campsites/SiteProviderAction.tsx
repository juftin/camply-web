import { ExternalLink } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import {
  providerBookingUrl,
  type AvailableStay,
  type NormalizedFoundSite,
} from "@/lib/availability";

interface SiteProviderActionProps {
  site: NormalizedFoundSite;
  stay?: Pick<AvailableStay, "start" | "end">;
  exampleProviderUrl?: string;
  variant?: "default" | "outline";
  className: string;
}

export const SiteProviderAction = ({
  site,
  stay,
  exampleProviderUrl,
  variant,
  className,
}: SiteProviderActionProps) => {
  const label = `View ${site.displayName} on provider website${site.campgroundName ? ` (${site.campgroundName})` : ""}`;
  const actionText = (
    <>
      View on provider
      <ExternalLink aria-hidden="true" className="h-3.5 w-3.5" />
    </>
  );

  if (exampleProviderUrl) {
    return (
      <Dialog>
        <DialogTrigger asChild>
          <Button
            type="button"
            size="sm"
            variant={variant}
            className={className}
            aria-label={label}
          >
            {actionText}
          </Button>
        </DialogTrigger>
        <DialogContent className="max-w-sm">
          <DialogHeader>
            <DialogTitle>Book with the provider</DialogTitle>
            <DialogDescription>
              In a live scan, this button opens the campsite on the provider’s
              website. Check availability there and complete your reservation.
            </DialogDescription>
          </DialogHeader>
          <p className="text-sm text-muted-foreground">
            {site.displayName} and its dates are sample data. The link below
            opens the campground’s real listing.
          </p>
          <DialogFooter>
            <Button asChild className="min-h-11">
              <a
                href={exampleProviderUrl}
                target="_blank"
                rel="noopener noreferrer"
              >
                Open Recreation.gov
                <ExternalLink aria-hidden="true" className="size-4" />
              </a>
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    );
  }

  if (!site.bookingUrl) return null;

  return (
    <Button asChild size="sm" variant={variant} className={className}>
      <a
        href={providerBookingUrl(site, stay)}
        target="_blank"
        rel="noopener noreferrer"
        aria-label={label}
      >
        {actionText}
      </a>
    </Button>
  );
};
