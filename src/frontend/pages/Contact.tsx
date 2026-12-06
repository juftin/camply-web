import * as React from "react";
import { Link } from "react-router-dom";
import { communityPagesEnabled } from "@/lib/features";
import {
  Mail,
  MessageSquare,
  MessageCircleHeart,
  Bug,
  Lightbulb,
  Send,
  HelpCircle,
  Server,
  Heart,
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

export function Contact() {
  const [formData, setFormData] = React.useState({
    name: "",
    email: "",
    subject: "",
    message: "",
  });

  const handleInputChange = (
    e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>,
  ) => {
    setFormData({
      ...formData,
      [e.target.name]: e.target.value,
    });
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
  };

  return (
    <div className="container mx-auto py-12 px-4 max-w-6xl">
      <div className="text-center mb-12">
        <div className="mb-6">
          <MessageCircleHeart className="h-16 w-16 text-primary mx-auto mb-4" />
        </div>
        <h1 className="text-3xl font-bold sm:text-4xl mb-4">Get in Touch</h1>
        <p className="text-xl text-muted-foreground max-w-3xl mx-auto">
          Get help with camply, report a bug, or suggest a feature.
        </p>
      </div>

      {/* Contact Form */}
      <section className="mb-16">
        <Card className="max-w-2xl mx-auto">
          <CardHeader className="text-center">
            <CardTitle className="flex items-center justify-center gap-2 text-2xl">
              <MessageSquare className="h-6 w-6" />
              Send a message
            </CardTitle>
            <CardDescription>
              If you're asking about a scan, include the campground and dates.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleSubmit} className="space-y-4">
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div className="space-y-2">
                  <label htmlFor="name" className="block text-sm font-medium">
                    Full name
                  </label>
                  <Input
                    id="name"
                    name="name"
                    type="text"
                    value={formData.name}
                    onChange={handleInputChange}
                    required
                  />
                </div>
                <div className="space-y-2">
                  <label htmlFor="email" className="block text-sm font-medium">
                    Email address
                  </label>
                  <Input
                    id="email"
                    name="email"
                    type="email"
                    value={formData.email}
                    onChange={handleInputChange}
                    required
                  />
                </div>
              </div>

              <div className="space-y-2">
                <label htmlFor="subject" className="block text-sm font-medium">
                  Subject
                </label>
                <Input
                  id="subject"
                  name="subject"
                  type="text"
                  value={formData.subject}
                  onChange={handleInputChange}
                  required
                />
              </div>

              <div className="space-y-2">
                <label htmlFor="message" className="block text-sm font-medium">
                  Message
                </label>
                <textarea
                  id="message"
                  name="message"
                  rows={6}
                  value={formData.message}
                  onChange={handleInputChange}
                  className="flex w-full rounded-md border border-input bg-background px-3 py-2 text-base sm:text-sm ring-offset-background placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50 resize-none"
                  required
                />
              </div>

              <Button
                type="submit"
                className="min-h-11 w-full sm:min-h-0"
                size="lg"
              >
                <Send className="h-4 w-4 mr-2" />
                Send message
              </Button>
            </form>
          </CardContent>
        </Card>
      </section>

      {/* Contact Methods */}
      <section className="mb-16">
        <h2 className="text-3xl font-bold text-center mb-8">
          Ways to Reach Us
        </h2>
        <div className="grid md:grid-cols-2 lg:grid-cols-4 gap-6">
          {/* GitHub Issues */}
          <Card>
            <CardHeader className="text-center">
              <GitHubIcon className="h-12 w-12 text-primary mx-auto mb-4" />
              <CardTitle className="text-lg">GitHub Issues</CardTitle>
              <CardDescription>
                Browse open reports and feature requests.
              </CardDescription>
            </CardHeader>
            <CardContent className="text-center">
              <Button
                variant="outline"
                className="min-h-11 w-full sm:min-h-0"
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

          {/* Email */}
          <Card>
            <CardHeader className="text-center">
              <Mail className="h-12 w-12 text-primary mx-auto mb-4" />
              <CardTitle className="text-lg">Email</CardTitle>
              <CardDescription>
                Ask about your account, scans, or alerts.
              </CardDescription>
            </CardHeader>
            <CardContent className="text-center">
              <Button
                variant="outline"
                className="min-h-11 w-full sm:min-h-0"
                asChild
              >
                <a href="mailto:camply@juftin.com">Send email</a>
              </Button>
            </CardContent>
          </Card>

          {/* Report Bug */}
          <Card>
            <CardHeader className="text-center">
              <Bug className="h-12 w-12 text-primary mx-auto mb-4" />
              <CardTitle className="text-lg">Report a bug</CardTitle>
              <CardDescription>
                Tell us what you tried and what happened.
              </CardDescription>
            </CardHeader>
            <CardContent className="text-center">
              <Button
                variant="outline"
                className="min-h-11 w-full sm:min-h-0"
                asChild
              >
                <a
                  href="https://github.com/juftin/camply-web/issues/new?template=bug_report.md"
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  Report a bug
                </a>
              </Button>
            </CardContent>
          </Card>

          {/* Feature Request */}
          <Card>
            <CardHeader className="text-center">
              <Lightbulb className="h-12 w-12 text-primary mx-auto mb-4" />
              <CardTitle className="text-lg">Feature request</CardTitle>
              <CardDescription>
                Tell us what you'd like camply to do.
              </CardDescription>
            </CardHeader>
            <CardContent className="text-center">
              <Button
                variant="outline"
                className="min-h-11 w-full sm:min-h-0"
                asChild
              >
                <a
                  href="https://github.com/juftin/camply-web/issues/new?template=feature_request.md"
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  Suggest a feature
                </a>
              </Button>
            </CardContent>
          </Card>
        </div>
      </section>

      {/* Quick Links */}
      <section>
        <h2 className="text-3xl font-bold text-center mb-8">Quick Links</h2>
        <div
          className={`grid ${communityPagesEnabled ? "md:grid-cols-3" : "md:grid-cols-2"} gap-6 max-w-4xl mx-auto`}
        >
          <Card>
            <CardHeader className="text-center">
              <HelpCircle className="h-12 w-12 text-primary mx-auto mb-4" />
              <CardTitle className="text-lg">FAQ</CardTitle>
              <CardDescription>
                Find answers to common questions
              </CardDescription>
            </CardHeader>
            <CardContent className="text-center">
              <Button
                variant="outline"
                className="min-h-11 w-full sm:min-h-0"
                asChild
              >
                <Link to="/faq">View FAQ</Link>
              </Button>
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="text-center">
              <Server className="h-12 w-12 text-primary mx-auto mb-4" />
              <CardTitle className="text-lg">Providers</CardTitle>
              <CardDescription>See which booking services camply supports.</CardDescription>
            </CardHeader>
            <CardContent className="text-center">
              <Button
                variant="outline"
                className="min-h-11 w-full sm:min-h-0"
                asChild
              >
                <Link to="/providers">View Providers</Link>
              </Button>
            </CardContent>
          </Card>

          {communityPagesEnabled && (
            <Card>
              <CardHeader className="text-center">
                <Heart className="h-12 w-12 text-primary mx-auto mb-4" />
                <CardTitle className="text-lg">Contribute</CardTitle>
                <CardDescription>Support the camply project</CardDescription>
              </CardHeader>
              <CardContent className="text-center">
                <Button
                  variant="outline"
                  className="min-h-11 w-full sm:min-h-0"
                  asChild
                >
                  <Link to="/contribute">Contribute</Link>
                </Button>
              </CardContent>
            </Card>
          )}
        </div>
      </section>
    </div>
  );
}
