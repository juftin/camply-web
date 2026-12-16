import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { AdminPageHeader } from "@/components/admin/AdminShell";
import { AdminPagination } from "@/components/admin/AdminPagination";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { listAdminMessages } from "@/lib/api";

const PAGE_SIZE = 25;

export function AdminMessages() {
  const [page, setPage] = useState(0);
  const { data, isLoading, isError, refetch, isFetching } = useQuery({
    queryKey: ["admin", "messages", page],
    queryFn: () =>
      listAdminMessages({ limit: PAGE_SIZE, offset: page * PAGE_SIZE }),
  });

  return (
    <>
      <AdminPageHeader
        title="Messages"
        description="Messages sent by users from the Contact page."
        actions={
          <Button
            variant="outline"
            disabled={isFetching}
            onClick={() => void refetch()}
          >
            Refresh
          </Button>
        }
      />

      {isLoading && <p role="status">Loading messages…</p>}
      {isError && <p role="alert">Couldn’t load messages. Try refreshing.</p>}
      {data && (
        <div className="space-y-4">
          {data.total === 0 && <p>No messages yet.</p>}
          {data.messages.map((message) => (
            <Card key={message.id} className="break-words">
              <CardHeader>
                <CardTitle className="text-lg">{message.subject}</CardTitle>
                <div className="flex flex-wrap gap-x-3 gap-y-1 text-sm text-muted-foreground">
                  <Link
                    to={`/admin/users/${message.sender_id}`}
                    className="min-w-0 text-primary-ink underline"
                  >
                    {message.sender_email}
                  </Link>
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
          {data.total > 0 && (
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
