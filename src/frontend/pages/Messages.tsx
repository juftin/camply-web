import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { AdminPageHeader } from "@/components/admin/AdminShell";
import { AdminPagination } from "@/components/admin/AdminPagination";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { listAdminMessages, listMyMessages } from "@/lib/api";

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
  const [page, setPage] = useState(0);
  const { data, isLoading, isError, refetch, isFetching } = useQuery({
    queryKey: ["messages", isAdmin ? "admin" : "me", "inbox", page],
    queryFn: () =>
      (isAdmin ? listAdminMessages : listMyMessages)({
        limit: PAGE_SIZE,
        offset: page * PAGE_SIZE,
      }),
  });

  const inboxPath = isAdmin ? "/admin/messages" : "/messages";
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
          description="Conversations with users."
          actions={refresh}
        />
      ) : (
        <header className="mb-6 flex flex-wrap items-center gap-3">
          <h1 className="mr-auto text-3xl font-bold">My messages</h1>
          {refresh}
          <Button asChild>
            <Link to="/contact">New message</Link>
          </Button>
        </header>
      )}

      {isLoading && <p role="status">Loading messages…</p>}
      {isError && <p role="alert">Couldn’t load messages. Try refreshing.</p>}
      {data && (
        <div className="space-y-4">
          {data.total === 0 && <p>No messages yet.</p>}
          {data.messages.map((message) => (
            <Card key={message.id} className="break-words">
              <CardHeader>
                <CardTitle className="text-lg">
                  <Link
                    to={`${inboxPath}/${message.id}`}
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
                  <time dateTime={message.created_at}>
                    {new Date(message.created_at).toLocaleString()}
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
