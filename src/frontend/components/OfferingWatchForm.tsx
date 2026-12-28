import { useState, type FormEvent } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAuth } from "@/hooks/useAuth";
import { useCreateScan, useUpdateScan } from "@/hooks/useScans";
import { authReturnTo } from "@/lib/authRedirect";
import { getScanWriteErrorMessage } from "@/lib/api";
import type { OfferingItem, ScanResponse } from "@/lib/structs";

export const OfferingWatchForm = ({
  offering,
  scan,
  onSaved,
}: {
  offering: Pick<OfferingItem, "offering_id" | "kind" | "party_limit">;
  scan?: ScanResponse;
  onSaved?: () => void;
}) => {
  const { user, authMode, isLoading } = useAuth();
  const { pathname, search } = useLocation();
  const navigate = useNavigate();
  const create = useCreateScan();
  const update = useUpdateScan();
  const [start, setStart] = useState(scan?.start_date ?? "");
  const [end, setEnd] = useState(scan?.end_date ?? "");
  const [error, setError] = useState<string | null>(null);
  const pending = create.isPending || update.isPending;
  const prefix = `offering-${offering.offering_id}`;
  const requiresSignIn =
    !user && (authMode === "auth0" || authMode === "session");

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const duration = (Date.parse(end) - Date.parse(start)) / 86_400_000 + 1;
    if (!(duration >= 1 && duration <= 7)) {
      setError("Choose one to seven dates, including the first and last day.");
      return;
    }
    const payload = {
      destination_type: offering.kind,
      offering_id: offering.offering_id,
      party_size: Number(data.get("party")),
      start_date: start,
      end_date: end,
    };
    setError(null);
    try {
      if (scan) {
        await update.mutateAsync({
          scanId: scan.id,
          payload: { ...payload, row_version: scan.row_version },
        });
        onSaved?.();
      } else {
        const saved = await create.mutateAsync(payload);
        navigate(`/dashboard/scans/${saved.id}`);
      }
    } catch (err) {
      setError(getScanWriteErrorMessage(err));
    }
  }

  if (requiresSignIn) {
    const returnTo = authReturnTo(`${pathname}${search}`);
    return (
      <div className="space-y-3 border-t pt-4">
        <p className="text-sm text-muted-foreground">
          Sign in and return here to choose your dates and party size.
        </p>
        <Button asChild className="min-h-11">
          <Link to={`/auth?returnTo=${encodeURIComponent(returnTo)}`}>
            Sign in
          </Link>
        </Button>
      </div>
    );
  }

  return (
    <form onSubmit={save} className="space-y-4 border-t pt-4">
      <div className="grid gap-3 sm:grid-cols-3">
        <div className="space-y-1.5">
          <Label htmlFor={`${prefix}-start`}>First date</Label>
          <Input
            className="min-h-11 text-base"
            id={`${prefix}-start`}
            type="date"
            required
            value={start}
            onChange={(event) => {
              setStart(event.target.value);
              if (!end || end < event.target.value) setEnd(event.target.value);
            }}
          />
        </div>
        <div className="space-y-1.5">
          <Label htmlFor={`${prefix}-end`}>Last date</Label>
          <Input
            className="min-h-11 text-base"
            id={`${prefix}-end`}
            type="date"
            required
            min={start || undefined}
            value={end}
            onChange={(event) => setEnd(event.target.value)}
          />
        </div>
        <div className="space-y-1.5">
          <Label htmlFor={`${prefix}-party`}>Party size</Label>
          <Input
            className="min-h-11 text-base"
            id={`${prefix}-party`}
            name="party"
            type="number"
            required
            min={1}
            max={offering.party_limit ?? undefined}
            defaultValue={scan?.party_size ?? 1}
          />
        </div>
      </div>
      <p className="text-sm text-muted-foreground">
        Choose up to seven dates. Both dates are included.
      </p>
      {error && (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      )}
      <Button
        type="submit"
        className="min-h-11"
        disabled={pending || isLoading}
      >
        {pending ? "Saving…" : scan ? "Save changes" : "Save scan"}
      </Button>
    </form>
  );
};
