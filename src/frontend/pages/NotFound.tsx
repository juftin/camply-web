import { Compass, Search } from "lucide-react";
import { Link } from "react-router-dom";
import { ErrorPage } from "@/components/ErrorPage";
import { Button } from "@/components/ui/button";

/**
 * Custom 404 page rendered for unrecognized application routes.
 */
export function NotFound() {
  return (
    <ErrorPage
      variant="lost-trail"
      code="404"
      title="Off the"
      titleAccent="beaten trail"
      description="This trail marker doesn't lead to a campsite or page we recognize. Head back to the trailhead or search for your next trip."
      actions={
        <>
          <Button asChild>
            <Link to="/">
              <Compass className="mr-2 h-4 w-4" aria-hidden="true" />
              Back to Trailhead
            </Link>
          </Button>
          <Button asChild variant="outline">
            <Link to="/search">
              <Search className="mr-2 h-4 w-4" aria-hidden="true" />
              Explore Campgrounds
            </Link>
          </Button>
        </>
      }
    />
  );
}
