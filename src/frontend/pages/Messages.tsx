import { useState, type FormEvent } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { AdminPageHeader } from "@/components/admin/AdminShell";
import { AdminPagination } from "@/components/admin/AdminPagination";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useAdminLocation } from "@/hooks/useAdminLocation";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { listAdminMessages, listMyMessages } from "@/lib/api";
import type { MessageInboxParams } from "@/lib/structs";

const PAGE_SIZE = 25;

export function AdminMessages() {
  return <MessageInbox isAdmin />;
}

export function MyMessages() {
  return (
    <div className="container mx-auto max-w-3xl px-4 py-8">
      <MessageInbox />
    </div>
  );
}

function MessageInbox({ isAdmin = false }: { isAdmin?: boolean }) {
  const { params, page, update, setPage } = useAdminLocation();
  const search = (params.get("search") ?? "").slice(0, 200).trim();
  const [draft, setDraft] = useState(search);
  const initiatorParam = params.get("initiator");
  const initiator =
    initiatorParam === "admin" || initiatorParam === "user"
      ? initiatorParam
      : undefined;
  const sortParam = params.get("sort");
  const sort =
    sortParam === "newest" || sortParam === "oldest" ? sortParam : undefined;
  const inboxParams: MessageInboxParams = {
    limit: PAGE_SIZE,
    offset: page * PAGE_SIZE,
    ...(search && { search }),
    ...(initiator && { initiator }),
    ...(sort && { sort }),
  };
  const { data, isLoading, isError, refetch, isFetching } = useQuery({
    queryKey: ["messages", isAdmin ? "admin" : "me", "inbox", inboxParams],
    queryFn: () => (isAdmin ? listAdminMessages : listMyMessages)(inboxParams),
  });

  const inboxPath = isAdmin ? "/admin/messages" : "/profile/messages";
  const query = params.toString();

  function searchInbox(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    update({ search: draft.trim() });
  }

  function clearControls() {
    setDraft("");
    update({ search: null, initiator: null, sort: null });
  }

  const refresh = (
    <Button
      variant="outline"
      disabled={isFetching}
      onClick={() => void refetch()}
    >
      Refresh
    </Button>
  );

  return (
    <>
      {isAdmin ? (
        <AdminPageHeader
          title="Messages"
          actions={
            <>
              {refresh}
              <Button asChild>
                <Link to="/admin/messages/new">New message</Link>
              </Button>
            </>
          }
        />
      ) : (
        <header className="mb-6 flex flex-wrap items-center gap-3">
          <Link
            to="/profile"
            className="w-full text-sm text-primary-ink hover:underline"
          >
            Back to profile
          </Link>
          <h1 className="mr-auto text-3xl font-bold">My messages</h1>
          {refresh}
          <Button asChild>
            <Link to="/contact">New message</Link>
          </Button>
        </header>
      )}

      <div className="mb-6 space-y-3 rounded-lg border bg-card p-4">
        <form
          onSubmit={searchInbox}
          role="search"
          aria-label="Messages"
          className="flex items-end gap-2"
        >
          <label className="min-w-0 flex-1 space-y-1 text-sm font-medium">
            <span>Search messages</span>
            <Input
              type="search"
              value={draft}
              maxLength={200}
              onChange={(event) => setDraft(event.target.value)}
              placeholder={
                isAdmin ? "Subject, message, or email" : "Subject or message"
              }
            />
          </label>
          <Button type="submit" variant="outline" className="h-11 sm:h-10">
            Search
          </Button>
        </form>
        <div className="flex flex-wrap items-end gap-3">
          <label className="space-y-1 text-sm font-medium">
            <span className="block">Started by</span>
            <select
              value={initiator ?? ""}
              onChange={(event) => update({ initiator: event.target.value })}
              className="min-h-11 rounded-md border border-input bg-background px-2 sm:min-h-10"
            >
              <option value="">Anyone</option>
              <option value="user">{isAdmin ? "User" : "Me"}</option>
              <option value="admin">Admin</option>
            </select>
          </label>
          <label className="space-y-1 text-sm font-medium">
            <span className="block">Sort by</span>
            <select
              value={sort ?? ""}
              onChange={(event) => update({ sort: event.target.value })}
              className="min-h-11 rounded-md border border-input bg-background px-2 sm:min-h-10"
            >
              <option value="">Recent activity</option>
              <option value="newest">Newest conversations</option>
              <option value="oldest">Oldest conversations</option>
            </select>
          </label>
          {(search || initiator || sort) && (
            <Button type="button" variant="ghost" onClick={clearControls}>
              Clear filters
            </Button>
          )}
        </div>
      </div>

      {isLoading && <p role="status">Loading messages…</p>}
      {isError && <p role="alert">Couldn’t load messages. Try refreshing.</p>}
      {data && (
        <div className="space-y-4">
          {data.total === 0 && (
            <p>
              {search || initiator
                ? "No matching messages."
                : "No messages yet."}
            </p>
          )}
          {data.messages.map((message) => (
            <Card key={message.id} className="break-words">
              <CardHeader>
                <CardTitle className="text-lg">
                  <Link
                    to={{
                      pathname: `${inboxPath}/${message.id}`,
                      search: query,
                    }}
                    className="text-primary-ink hover:underline"
                  >
                    {message.subject}
                  </Link>
                </CardTitle>
                <div className="flex flex-wrap gap-x-3 gap-y-1 text-sm text-muted-foreground">
                  {isAdmin && (
                    <Link
                      to={`/admin/users/${message.sender_id}`}
                      className="min-w-0 text-primary-ink underline"
                    >
                      {message.sender_email}
                    </Link>
                  )}
                  <span>
                    Started by{" "}
                    {message.initiated_by_admin
                      ? "admin"
                      : isAdmin
                        ? "user"
                        : "you"}
                  </span>
                  <time dateTime={message.last_activity_at}>
                    Last activity{" "}
                    {new Date(message.last_activity_at).toLocaleString(
                      undefined,
                      {
                        dateStyle: "medium",
                        timeStyle: "short",
                      },
                    )}
                  </time>
                </div>
              </CardHeader>
              <CardContent>
                <p className="whitespace-pre-wrap">{message.message}</p>
              </CardContent>
            </Card>
          ))}
          {(page > 0 || data.total > PAGE_SIZE) && (
            <AdminPagination
              page={page}
              pageSize={PAGE_SIZE}
              total={data.total}
              onPage={setPage}
            />
          )}
        </div>
      )}
    </>
  );
}
