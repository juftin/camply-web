import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate } from "react-router-dom";
import { AdminPageHeader } from "@/components/admin/AdminShell";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { useAuth } from "@/hooks/useAuth";
import {
  getApiErrorMessage,
  listAdminUsers,
  startAdminMessage,
} from "@/lib/api";

export function AdminMessageCompose() {
  const { inviteOnly } = useAuth();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [email, setEmail] = useState("");
  const [lookup, setLookup] = useState("");
  const [recipient, setRecipient] = useState("");
  const [subject, setSubject] = useState("");
  const [message, setMessage] = useState("");
  const recipients = useQuery({
    queryKey: ["messages", "admin", "recipients", lookup, inviteOnly],
    queryFn: () =>
      listAdminUsers({
        search: lookup,
        is_invited: inviteOnly ? true : undefined,
        limit: 10,
      }),
    enabled: Boolean(lookup),
  });
  const send = useMutation({
    mutationFn: startAdminMessage,
    onSuccess: ({ id }) => {
      void queryClient.invalidateQueries({ queryKey: ["messages"] });
      navigate(`/admin/messages/${id}`, { replace: true });
    },
  });
  const canSend =
    Boolean(recipient && subject.trim() && message.trim()) && !send.isPending;

  function searchRecipients(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setRecipient("");
    const term = email.trim();
    if (term === lookup) {
      void recipients.refetch();
    } else {
      setLookup(term);
    }
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (canSend) {
      send.mutate({
        participant_id: recipient,
        subject: subject.trim(),
        message: message.trim(),
      });
    }
  }

  return (
    <>
      <AdminPageHeader
        title="New message"
        breadcrumbs={[
          { label: "Messages", to: "/admin/messages" },
          { label: "New message" },
        ]}
      />
      <Card className="max-w-2xl">
        <CardContent className="space-y-5 p-5">
          <form onSubmit={searchRecipients} className="flex items-end gap-2">
            <label className="min-w-0 flex-1 space-y-1 text-sm font-medium">
              <span>Find a recipient</span>
              <Input
                type="search"
                placeholder="Search by email"
                value={email}
                maxLength={255}
                onChange={(event) => setEmail(event.target.value)}
                disabled={send.isPending}
                required
              />
            </label>
            <Button
              type="submit"
              variant="outline"
              className="h-11 sm:h-10"
              disabled={!email.trim() || send.isPending}
            >
              Search
            </Button>
          </form>
          {lookup && recipients.isFetching && (
            <p role="status">Looking up users…</p>
          )}
          {recipients.isError && (
            <p role="alert">Couldn’t find recipients. Try searching again.</p>
          )}
          {recipients.data?.total === 0 && <p>No matching users.</p>}
          {recipients.data && recipients.data.total > 10 && (
            <p className="text-sm text-muted-foreground">
              Showing the first 10 matches. Enter more of the email to narrow
              the results.
            </p>
          )}
          <form onSubmit={handleSubmit} className="space-y-4">
            {recipients.data && recipients.data.users.length > 0 && (
              <label className="block space-y-1 text-sm font-medium">
                <span>Recipient</span>
                <select
                  className="min-h-11 w-full rounded-md border border-input bg-background px-3 sm:min-h-10"
                  value={recipient}
                  onChange={(event) => setRecipient(event.target.value)}
                  disabled={send.isPending}
                  required
                >
                  <option value="" disabled>
                    Choose an account
                  </option>
                  {recipients.data.users.map((user) => (
                    <option key={user.id} value={user.id}>
                      {user.email}
                    </option>
                  ))}
                </select>
              </label>
            )}
            <label className="block space-y-1 text-sm font-medium">
              <span>Subject</span>
              <Input
                value={subject}
                onChange={(event) => setSubject(event.target.value)}
                maxLength={120}
                required
                disabled={send.isPending}
              />
            </label>
            <label className="block space-y-1 text-sm font-medium">
              <span>Message</span>
              <textarea
                rows={6}
                className="w-full rounded-md border border-input bg-background px-3 py-2 text-base focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring sm:text-sm"
                value={message}
                onChange={(event) => setMessage(event.target.value)}
                maxLength={5000}
                required
                disabled={send.isPending}
              />
            </label>
            {send.isError && (
              <p role="alert" className="text-destructive">
                {getApiErrorMessage(send.error)}
              </p>
            )}
            <div className="flex flex-wrap gap-2">
              <Button type="submit" className="min-h-11" disabled={!canSend}>
                {send.isPending ? "Sending…" : "Send message"}
              </Button>
              <Button asChild variant="outline" className="min-h-11">
                <Link to="/admin/messages">Cancel</Link>
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>
    </>
  );
}
