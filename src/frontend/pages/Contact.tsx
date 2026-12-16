import { useState, type FormEvent } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { useAuth } from "@/hooks/useAuth";
import { sendAdminMessage } from "@/lib/api";
import {
  Mail,
  MessageSquare,
  MessageCircleHeart,
  Bug,
  Lightbulb,
  Send,
} from "lucide-react";
import { GitHubIcon } from "@/components/GitHubIcon";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";

const SUBJECT_OPTIONS = [
  "Account or sign-in",
  "Scans or alerts",
  "Bug report",
  "Feature request",
  "Other",
];

export function Contact() {
  const { user, isLoading, isReady, error, inviteOnly, isInvited } = useAuth();
  const queryClient = useQueryClient();
  const [selectedSubject, setSelectedSubject] = useState("");
  const [customSubject, setCustomSubject] = useState("");
  const [message, setMessage] = useState("");
  const send = useMutation({
    mutationFn: sendAdminMessage,
    onSuccess: () => {
      setSelectedSubject("");
      setCustomSubject("");
      setMessage("");
      void queryClient.invalidateQueries({ queryKey: ["messages"] });
    },
  });

  const subject =
    selectedSubject === "Other" ? customSubject.trim() : selectedSubject;
  const canSend = !send.isPending && Boolean(subject && message.trim());

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!canSend) return;
    send.mutate({ subject, message: message.trim() });
  }

  return (
    <div className="container mx-auto py-12 px-4 max-w-6xl">
      <div className="text-center mb-12">
        <div className="mb-6">
          <MessageCircleHeart className="h-16 w-16 text-primary mx-auto mb-4" />
        </div>
        <h1 className="text-3xl font-bold sm:text-4xl mb-4">
          Get in <span className="text-brand-heading">Touch</span>
        </h1>
      </div>

      {/* Contact Form */}
      <section className="mb-16">
        <Card className="max-w-2xl mx-auto">
          <CardHeader className="text-center">
            <CardTitle className="flex items-center justify-center gap-2 text-2xl">
              <MessageSquare className="h-6 w-6" />
              Message the admins
            </CardTitle>
          </CardHeader>
          <CardContent className="text-center">
            {error ? (
              <p role="alert">
                Couldn’t load your account. Refresh the page to try again.
              </p>
            ) : isLoading || !isReady ? (
              <p role="status">Loading your account…</p>
            ) : !user ? (
              <Button asChild>
                <Link to="/auth?returnTo=%2Fcontact">
                  Sign in to send a message
                </Link>
              </Button>
            ) : user.must_change_password ? (
              <Button asChild>
                <Link to="/profile">
                  Update your password to send a message
                </Link>
              </Button>
            ) : inviteOnly && !isInvited ? (
              <p>You need an invitation to message the admins.</p>
            ) : (
              <form onSubmit={handleSubmit} className="space-y-4 text-left">
                <div className="space-y-2">
                  <label
                    htmlFor="subject"
                    className="block text-sm font-medium"
                  >
                    Subject
                  </label>
                  <select
                    id="subject"
                    value={selectedSubject}
                    onChange={(event) => setSelectedSubject(event.target.value)}
                    className="min-h-11 w-full rounded-md border border-input bg-background px-3 text-base text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 disabled:opacity-50 sm:min-h-10 sm:text-sm"
                    disabled={send.isPending}
                    required
                  >
                    <option value="" disabled>
                      Choose a subject
                    </option>
                    {SUBJECT_OPTIONS.map((option) => (
                      <option key={option} value={option}>
                        {option}
                      </option>
                    ))}
                  </select>
                </div>

                {selectedSubject === "Other" && (
                  <div className="space-y-2">
                    <label
                      htmlFor="custom-subject"
                      className="block text-sm font-medium"
                    >
                      Custom subject
                    </label>
                    <Input
                      id="custom-subject"
                      value={customSubject}
                      onChange={(event) => setCustomSubject(event.target.value)}
                      maxLength={120}
                      disabled={send.isPending}
                      required
                    />
                  </div>
                )}

                <div className="space-y-2">
                  <label
                    htmlFor="message"
                    className="block text-sm font-medium"
                  >
                    Message
                  </label>
                  {selectedSubject === "Scans or alerts" && (
                    <p
                      id="scan-message-help"
                      className="text-sm text-muted-foreground"
                    >
                      Include the campground and dates.
                    </p>
                  )}
                  <textarea
                    id="message"
                    aria-describedby={
                      selectedSubject === "Scans or alerts"
                        ? "scan-message-help"
                        : undefined
                    }
                    rows={6}
                    value={message}
                    onChange={(event) => setMessage(event.target.value)}
                    className="flex w-full rounded-md border border-input bg-background px-3 py-2 text-base sm:text-sm ring-offset-background placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50"
                    maxLength={5000}
                    disabled={send.isPending}
                    required
                  />
                </div>

                {send.isSuccess && (
                  <p role="status">
                    Message sent.{" "}
                    {send.data && (
                      <Link
                        to={`/profile/messages/${send.data.id}`}
                        className="text-primary-ink underline"
                      >
                        View conversation
                      </Link>
                    )}
                  </p>
                )}
                {send.isError && (
                  <p role="alert" className="text-destructive">
                    Couldn’t send your message. Try again.
                  </p>
                )}

                <Button
                  type="submit"
                  className="min-h-11 w-full sm:min-h-0"
                  size="lg"
                  disabled={!canSend}
                >
                  <Send className="h-4 w-4 mr-2" />
                  {send.isPending ? "Sending…" : "Send message"}
                </Button>
                <Button
                  variant="outline"
                  className="min-h-11 w-full sm:min-h-0"
                  asChild
                >
                  <Link to="/profile/messages">My messages</Link>
                </Button>
              </form>
            )}
          </CardContent>
        </Card>
      </section>

      {/* Contact Methods */}
      <section aria-labelledby="other-contact-methods">
        <h2
          id="other-contact-methods"
          className="text-3xl font-bold text-center mb-8"
        >
          Other Ways to Get In Touch
        </h2>
        <div className="grid md:grid-cols-2 lg:grid-cols-4 gap-6">
          {/* Email */}
          <Card className="flex flex-col">
            <CardHeader className="text-center">
              <Mail className="h-12 w-12 text-primary mx-auto mb-4" />
              <CardTitle className="text-lg">Email</CardTitle>
              <CardDescription>
                Get help with your account, even if you can’t sign in.
              </CardDescription>
            </CardHeader>
            <CardContent className="mt-auto text-center">
              <Button
                variant="outline"
                className="h-auto min-h-11 w-full whitespace-normal py-2"
                asChild
              >
                <a href="mailto:camply@juftin.com">Send email</a>
              </Button>
            </CardContent>
          </Card>

          {/* GitHub Issues */}
          <Card className="flex flex-col">
            <CardHeader className="text-center">
              <GitHubIcon className="h-12 w-12 text-primary-ink mx-auto mb-4" />
              <CardTitle className="text-lg">GitHub Issues</CardTitle>
              <CardDescription>
                Browse open reports and feature requests.
              </CardDescription>
            </CardHeader>
            <CardContent className="mt-auto text-center">
              <Button
                variant="outline"
                className="h-auto min-h-11 w-full whitespace-normal py-2"
                asChild
              >
                <a
                  href="https://github.com/juftin/camply-web/issues"
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  View issues
                </a>
              </Button>
            </CardContent>
          </Card>

          {/* Report Bug */}
          <Card className="flex flex-col">
            <CardHeader className="text-center">
              <Bug className="h-12 w-12 text-primary mx-auto mb-4" />
              <CardTitle className="text-lg">Report a bug</CardTitle>
              <CardDescription>
                Tell us what you tried and what happened.
              </CardDescription>
            </CardHeader>
            <CardContent className="mt-auto text-center">
              <Button
                variant="outline"
                className="h-auto min-h-11 w-full whitespace-normal py-2"
                asChild
              >
                <a
                  href="https://github.com/juftin/camply-web/issues/new?template=bug_report.md"
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  Report a bug on GitHub
                </a>
              </Button>
            </CardContent>
          </Card>

          {/* Feature Request */}
          <Card className="flex flex-col">
            <CardHeader className="text-center">
              <Lightbulb className="h-12 w-12 text-primary mx-auto mb-4" />
              <CardTitle className="text-lg">Feature request</CardTitle>
              <CardDescription>
                Tell us what you'd like camply to do.
              </CardDescription>
            </CardHeader>
            <CardContent className="mt-auto text-center">
              <Button
                variant="outline"
                className="h-auto min-h-11 w-full whitespace-normal py-2"
                asChild
              >
                <a
                  href="https://github.com/juftin/camply-web/issues/new?template=feature_request.md"
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  Suggest a feature on GitHub
                </a>
              </Button>
            </CardContent>
          </Card>
        </div>
      </section>
    </div>
  );
}
