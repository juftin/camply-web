import { Component, type ErrorInfo, type ReactNode } from "react";
import { Home, RotateCcw } from "lucide-react";
import { ErrorPage } from "@/components/ErrorPage";
import { Button } from "@/components/ui/button";
import { captureException } from "@/lib/sentry";

interface ErrorBoundaryProps {
  children: ReactNode;
  /** Optional callback when the user clicks Try Again. */
  onReset?: () => void;
}

interface ErrorBoundaryState {
  hasError: boolean;
  error: Error | null;
}

/**
 * Top-level error boundary catching unexpected React rendering errors.
 */
export class ErrorBoundary extends Component<
  ErrorBoundaryProps,
  ErrorBoundaryState
> {
  state: ErrorBoundaryState = {
    hasError: false,
    error: null,
  };

  static getDerivedStateFromError(error: Error): ErrorBoundaryState {
    return { hasError: true, error };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error("Unhandled UI error:", error, info.componentStack);
    captureException(error, { componentStack: info.componentStack });
  }

  private handleReset = () => {
    this.setState({ hasError: false, error: null });
    this.props.onReset?.();
  };

  private handleReturnHome = () => {
    window.location.assign(import.meta.env.BASE_URL || "/");
  };

  render() {
    if (this.state.hasError) {
      return (
        <main className="min-h-dvh bg-background flex items-center justify-center">
          <ErrorPage
            variant="campfire-out"
            code="500"
            role="alert"
            title="The campfire"
            titleAccent="went out"
            description="Something unexpected tripped us up on the trail. Try relighting the page, or head back to basecamp."
            details={this.state.error?.message}
            actions={
              <>
                <Button type="button" onClick={this.handleReset}>
                  <RotateCcw className="mr-2 h-4 w-4" aria-hidden="true" />
                  Try again
                </Button>
                <Button
                  type="button"
                  variant="outline"
                  onClick={this.handleReturnHome}
                >
                  <Home className="mr-2 h-4 w-4" aria-hidden="true" />
                  Back to Trailhead
                </Button>
              </>
            }
          />
        </main>
      );
    }

    return this.props.children;
  }
}
