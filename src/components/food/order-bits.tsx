import { Check, X } from "lucide-react";
import type { Order } from "@/lib/api";
import { ORDER_STEPS, formatTime, statusLabel } from "@/lib/format";
import { cn } from "@/lib/utils";

export function StatusPill({ status }: { status: string }) {
  const tone =
    status === "DELIVERED"
      ? "bg-success/12 text-success"
      : status === "CANCELLED"
        ? "bg-muted text-muted-foreground"
        : "bg-accent text-accent-foreground";
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-semibold",
        tone,
      )}
      data-testid="order-status"
    >
      {status !== "DELIVERED" && status !== "CANCELLED" ? (
        <span className="size-1.5 animate-pulse rounded-full bg-current" />
      ) : null}
      {statusLabel(status)}
    </span>
  );
}

export function OrderTimeline({ order }: { order: Order }) {
  const reached = new Map(order.transitions.map((t) => [t.status, t.created_at]));
  const cancelled = order.status === "CANCELLED";
  const steps: string[] = cancelled
    ? [...ORDER_STEPS.filter((s) => reached.has(s)), "CANCELLED"]
    : [...ORDER_STEPS];
  const currentIndex = steps.indexOf(order.status);
  return (
    <ol className="relative" aria-label="Order progress">
      {steps.map((step, index) => {
        const done = reached.has(step);
        const current = index === currentIndex;
        const isCancel = step === "CANCELLED";
        const at = reached.get(step);
        return (
          <li
            key={step}
            className="relative flex gap-4 pb-7 last:pb-0"
            aria-current={current ? "step" : undefined}
          >
            {index < steps.length - 1 ? (
              <span
                className={cn(
                  "absolute left-[0.6875rem] top-6 h-full w-px",
                  done && reached.has(steps[index + 1] ?? "") ? "bg-primary" : "bg-border",
                )}
              />
            ) : null}
            <span
              className={cn(
                "relative z-10 flex size-[1.4375rem] shrink-0 items-center justify-center rounded-full border",
                isCancel
                  ? "border-destructive bg-destructive text-destructive-foreground"
                  : done
                    ? "border-primary bg-primary text-primary-foreground"
                    : "border-border bg-card",
                current && !isCancel && order.status !== "DELIVERED" && "ring-4 ring-primary/15",
              )}
            >
              {isCancel ? <X className="size-3" /> : done ? <Check className="size-3" /> : null}
            </span>
            <div className="-mt-0.5">
              <p className={cn("text-sm font-medium", !done && "text-muted-foreground")}>
                {statusLabel(step)}
              </p>
              <p className="text-xs text-muted-foreground">{at ? formatTime(at) : "Waiting"}</p>
            </div>
          </li>
        );
      })}
    </ol>
  );
}
