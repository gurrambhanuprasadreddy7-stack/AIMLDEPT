import React from "react";
import { RefreshCw, ShieldAlert } from "lucide-react";

type ErrorBoundaryState = { error: Error | null };

/**
 * Last-resort UI boundary. A failed lazy chunk (for example after a deploy
 * replaces hashed assets) must show a recovery action instead of a blank page.
 */
export class ErrorBoundary extends React.Component<
  { children: React.ReactNode },
  ErrorBoundaryState
> {
  state: ErrorBoundaryState = { error: null };

  static getDerivedStateFromError(error: Error): ErrorBoundaryState {
    return { error };
  }

  componentDidCatch(error: Error, info: React.ErrorInfo) {
    console.error("Unhandled interface error", error, info);
  }

  render() {
    if (this.state.error) {
      return (
        <div className="flex min-h-screen items-center justify-center bg-bggray px-4">
          <div className="w-full max-w-lg rounded-2xl border border-line bg-white p-8 text-center shadow-xl">
            <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-navy text-blue-200">
              <ShieldAlert className="h-7 w-7" />
            </div>
            <h1 className="mt-5 font-heading text-2xl font-bold text-navy">
              Something went wrong
            </h1>
            <p className="mt-3 text-sm leading-6 text-mutedtext">
              The page could not be displayed. Reloading usually fixes a stale
              version of the site after an update. No data has been changed.
            </p>
            <div className="mt-6 flex flex-wrap justify-center gap-3">
              <button
                type="button"
                className="btn-primary"
                onClick={() => window.location.reload()}
              >
                <RefreshCw className="h-4 w-4" /> Reload the page
              </button>
              <a href="/" className="btn-navy">
                Back to home
              </a>
            </div>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}
