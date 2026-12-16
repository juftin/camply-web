import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useLocation, useParams } from "react-router-dom";
import { AdminPagination } from "@/components/admin/AdminPagination";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { getMessageThread, sendMessageReply } from "@/lib/api";

const PAGE_SIZE = 25;

export function MessageThread({ isAdmin = false }: { isAdmin?: boolean }) {
  const { messageId } = useParams<"messageId">();
  if (!messageId) return null;
  return (
    <Conversation key={messageId} messageId={messageId} isAdmin={isAdmin} />
  );
}

function Conversation({
  messageId,
  isAdmin,
}: {
  messageId: string;
  isAdmin: boolean;
}) {
  const scope = isAdmin ? "admin" : "me";
  const { search } = useLocation();
  const queryClient = useQueryClient();
  const [page, setPage] = useState(0);
  const [draft, setDraft] = useState("");
  const thread = useQuery({
    queryKey: ["messages", scope, "thread", messageId, page],
    queryFn: () =>
      getMessageThread(scope, messageId, {
        limit: PAGE_SIZE,
        offset: page * PAGE_SIZE,
      }),
  });
  const reply = useMutation({
    mutationFn: (message: string) =>
      sendMessageReply(scope, messageId, message),
    onSuccess: async () => {
      setDraft("");
      setPage(0);
      await queryClient.invalidateQueries({ queryKey: ["messages"] });
    },
  });
  const canSend = !reply.isPending && Boolean(draft.trim());

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (canSend) reply.mutate(draft.trim());
  }

  const original = thread.data?.message;
  const sender = isAdmin ? (original?.sender_email ?? "") : "You";

  return (
    <div
      className={
        isAdmin
          ? "max-w-3xl space-y-4"
          : "container mx-auto max-w-3xl space-y-4 px-4 py-8"
      }
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Button asChild variant="outline">
          <Link
            to={{
              pathname: isAdmin ? "/admin/messages" : "/profile/messages",
              search,
            }}
          >
            Back to messages
          </Link>
        </Button>
        <Button
          variant="outline"
          disabled={thread.isFetching}
          onClick={() => void thread.refetch()}
        >
          Refresh
        </Button>
      </div>

      {thread.isLoading && <p role="status">Loading conversation…</p>}
      {thread.isError && <p role="alert">Couldn’t load this conversation.</p>}
      {!thread.isError && thread.data && original && (
        <>
          <h1 className="break-words text-3xl font-bold">{original.subject}</h1>
          <MessagePost
            author={original.initiated_by_admin ? "Camply admin" : sender}
            highlight={original.initiated_by_admin}
            date={original.created_at}
            message={original.message}
          />

          <section className="space-y-3" aria-label="Replies">
            {[...thread.data.replies].reverse().map((item) => (
              <MessagePost
                key={item.id}
                author={item.author_is_admin ? "Camply admin" : sender}
                date={item.created_at}
                message={item.message}
                highlight={item.author_is_admin}
              />
            ))}
            {(page > 0 || thread.data.total > PAGE_SIZE) && (
              <AdminPagination
                page={page}
                pageSize={PAGE_SIZE}
                total={thread.data.total}
                onPage={setPage}
              />
            )}
          </section>

          <form onSubmit={handleSubmit} className="space-y-3">
            <label htmlFor="message-reply" className="block font-medium">
              Reply
            </label>
            <textarea
              id="message-reply"
              rows={5}
              maxLength={5000}
              disabled={reply.isPending}
              required
              value={draft}
              onChange={(event) => setDraft(event.target.value)}
              className="w-full rounded-md border border-input bg-background px-3 py-2 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            />
            {reply.isError && (
              <p role="alert">Couldn’t send your reply. Please try again.</p>
            )}
            {reply.isSuccess && <p role="status">Reply sent.</p>}
            <Button type="submit" disabled={!canSend} className="min-h-11">
              {reply.isPending ? "Sending…" : "Send reply"}
            </Button>
          </form>
        </>
      )}
    </div>
  );
}

function MessagePost({
  author,
  date,
  message,
  highlight = false,
}: {
  author: string;
  date: string;
  message: string;
  highlight?: boolean;
}) {
  return (
    <Card className={highlight ? "border-l-4 border-l-primary" : undefined}>
      <CardHeader className="flex-row flex-wrap items-baseline justify-between gap-2 space-y-0 break-all">
        <p className="font-semibold">{author}</p>
        <time className="text-sm text-muted-foreground" dateTime={date}>
          {new Date(date).toLocaleString()}
        </time>
      </CardHeader>
      <CardContent>
        <p className="whitespace-pre-wrap break-words">{message}</p>
      </CardContent>
    </Card>
  );
}
