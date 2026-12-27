import { Link, useLocation } from "react-router-dom";
import { Button } from "@/components/ui/button";
import {
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { authReturnTo } from "@/lib/authRedirect";
import { SCAN_INTENT_PARAM } from "@/lib/scanIntent";

export function ScanSignInNotice({ intent }: { intent: string }) {
  const { pathname, search, hash } = useLocation();
  const params = new URLSearchParams(search);
  params.set(SCAN_INTENT_PARAM, intent);
  const returnTo = authReturnTo(`${pathname}?${params}${hash}`);

  return (
    <DialogContent className="sm:max-w-sm">
      <DialogHeader className="text-left sm:pr-6">
        <DialogTitle>Sign in to create a scan</DialogTitle>
        <DialogDescription>
          After signing in, you’ll come right back to finish setting up your
          scan.
        </DialogDescription>
      </DialogHeader>
      <DialogFooter>
        <DialogClose asChild>
          <Button variant="outline">Cancel</Button>
        </DialogClose>
        <Button asChild className="min-h-11 sm:min-h-0">
          <Link to={`/auth?returnTo=${encodeURIComponent(returnTo)}`}>
            Sign in
          </Link>
        </Button>
      </DialogFooter>
    </DialogContent>
  );
}
