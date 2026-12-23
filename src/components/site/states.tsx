import { Link } from "@tanstack/react-router";
import { CloudOff, RefreshCw, type LucideIcon } from "lucide-react";
import type { ReactNode } from "react";
import { Button } from "@/components/ui/button";
import { ApiError } from "@/lib/api";
import { cn } from "@/lib/utils";

export function EmptyState({
  icon: Icon,
  title,
  children,
  action,
  className,
}: {
  icon: LucideIcon;
  title: string;
  children?: ReactNode;
  action?: ReactNode;
  className?: string | undefined;
}) {
  return (
    <div
      className={cn(
        "mx-auto flex max-w-md flex-col items-center px-6 py-16 text-center animate-fade",
        className,
      )}
    >
      <span className="flex size-14 items-center justify-center rounded-full border border-border bg-card text-primary">
        <Icon className="size-6" strokeWidth={1.5} />
      </span>
      <h2 className="mt-5 text-2xl">{title}</h2>
      {children ? (
        <p className="mt-2 text-sm leading-relaxed text-muted-foreground">{children}</p>
      ) : null}
      {action ? <div className="mt-6 flex flex-wrap justify-center gap-2">{action}</div> : null}
    </div>
  );
}

/** Shown when a request failed. Distinguishes "server unreachable" from other errors. */
export function ErrorState({
  error,
  onRetry,
  className,
}: {
  error: unknown;
  onRetry?: () => void;
  className?: string;
}) {
  const unreachable = error instanceof ApiError && error.unreachable;
  return (
    <EmptyState
      icon={unreachable ? CloudOff : RefreshCw}
      title={unreachable ? "We can't reach the kitchen" : "That didn't load"}
      className={className}
      action={
        <>
          {onRetry ? (
            <Button onClick={onRetry} variant="default">
              Try again
            </Button>
          ) : null}
          {unreachable ? (
            <Button asChild variant="outline">
              <Link to="/connection">Connection settings</Link>
            </Button>
          ) : null}
        </>
      }
    >
      {unreachable
        ? "The Twiggy server isn't responding, so we can't show live restaurants, menus or orders right now."
        : error instanceof ApiError
          ? error.message
          : "Something went wrong. Please try again."}
    </EmptyState>
  );
}

export function SignInPrompt({
  title,
  children,
  redirect,
}: {
  title: string;
  children: ReactNode;
  redirect: string;
}) {
  return (
    <div className="container-page">
      <div className="mx-auto my-16 max-w-lg rounded-lg border border-border bg-card p-10 text-center shadow-card">
        <p className="eyebrow">Members only</p>
        <h1 className="mt-3 text-3xl">{title}</h1>
        <p className="mt-3 text-sm leading-relaxed text-muted-foreground">{children}</p>
        <div className="mt-7 flex flex-wrap justify-center gap-3">
          <Button asChild>
            <Link to="/login" search={{ redirect }}>
              Sign in
            </Link>
          </Button>
          <Button asChild variant="outline">
            <Link to="/signup" search={{ redirect }}>
              Create an account
            </Link>
          </Button>
        </div>
      </div>
    </div>
  );
}

export function PageHeader({
  eyebrow,
  title,
  children,
}: {
  eyebrow?: string;
  title: string;
  children?: ReactNode;
}) {
  return (
    <header className="border-b border-border bg-card/60">
      <div className="container-page py-9 md:py-11">
        {eyebrow ? <p className="eyebrow">{eyebrow}</p> : null}
        <h1 className="mt-2 text-3xl md:text-[2.6rem] md:leading-[1.1]">{title}</h1>
        {children ? (
          <div className="mt-3 max-w-2xl text-[0.95rem] leading-relaxed text-muted-foreground">
            {children}
          </div>
        ) : null}
      </div>
    </header>
  );
}
