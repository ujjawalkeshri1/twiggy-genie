import { Link } from "@tanstack/react-router";
import { CloudOff, Loader2 } from "lucide-react";
import { useEffect, useState } from "react";
import { useHealth } from "@/lib/queries";
import { useSession } from "@/lib/session";

/** A thin notice when the FastAPI backend cannot be reached. Nothing is faked while it is down. */
export function ConnectionBanner() {
  const health = useHealth();
  const { expired } = useSession();
  // The hosted server sleeps when idle. Say so once the first check is clearly slow.
  const [slow, setSlow] = useState(false);
  const waiting = health.isPending;
  useEffect(() => {
    if (!waiting) {
      setSlow(false);
      return;
    }
    const timer = setTimeout(() => setSlow(true), 4_000);
    return () => clearTimeout(timer);
  }, [waiting]);
  if (waiting && (slow || health.failureCount > 0)) {
    return (
      <div role="status" className="border-b border-border bg-secondary text-secondary-foreground">
        <div className="container-page flex items-center gap-3 py-2.5 text-sm">
          <Loader2 className="size-4 shrink-0 animate-spin" />
          <span>
            <span className="font-medium">Waking up the Twiggy server.</span> It rests when idle, so
            the first visit can take up to a minute.
          </span>
        </div>
      </div>
    );
  }
  if (health.isError) {
    return (
      <div role="alert" className="border-b border-warning/30 bg-accent text-accent-foreground">
        <div className="container-page flex flex-wrap items-center gap-x-3 gap-y-1 py-2.5 text-sm">
          <CloudOff className="size-4 shrink-0" />
          <span className="font-medium">The Twiggy server is not reachable.</span>
          <span className="text-accent-foreground/80">
            Restaurants, menus and orders are unavailable until it is back.
          </span>
          <button
            type="button"
            onClick={() => void health.refetch()}
            className="ml-auto font-medium underline underline-offset-4"
          >
            Retry
          </button>
          <Link to="/connection" className="font-medium underline underline-offset-4">
            Connection settings
          </Link>
        </div>
      </div>
    );
  }
  if (expired) {
    return (
      <div role="status" className="border-b border-border bg-secondary text-secondary-foreground">
        <div className="container-page flex flex-wrap items-center gap-3 py-2.5 text-sm">
          <span>Your session has expired. Please sign in again to continue ordering.</span>
          <Link to="/login" className="ml-auto font-medium underline underline-offset-4">
            Sign in
          </Link>
        </div>
      </div>
    );
  }
  return null;
}
