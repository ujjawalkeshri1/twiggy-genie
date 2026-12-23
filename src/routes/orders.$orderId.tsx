import { createFileRoute, Link } from "@tanstack/react-router";
import { ArrowLeft, Info, Loader2, ReceiptText } from "lucide-react";
import { toast } from "sonner";
import { OrderTimeline, StatusPill } from "@/components/food/order-bits";
import { EmptyState, ErrorState, SignInPrompt } from "@/components/site/states";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";
import { ApiError, errorMessage } from "@/lib/api";
import { formatDateTime, isActiveStatus, rupees, shortId } from "@/lib/format";
import { dishImage } from "@/lib/images";
import { useCancelOrder, useOrder } from "@/lib/queries";
import { useSession } from "@/lib/session";

export const Route = createFileRoute("/orders/$orderId")({
  head: () => ({
    meta: [
      { title: "Track your order — Twiggy Genie" },
      { name: "description", content: "Live status, items and total for your Twiggy order." },
      { name: "robots", content: "noindex" },
      { property: "og:title", content: "Track your order — Twiggy Genie" },
      {
        property: "og:description",
        content: "Live status, items and total for your Twiggy order.",
      },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary" },
    ],
  }),
  component: OrderPage,
});

function OrderPage() {
  const { orderId } = Route.useParams();
  const { ready, isAuthenticated } = useSession();
  const order = useOrder(orderId);
  const cancel = useCancelOrder();

  if (ready && !isAuthenticated) {
    return (
      <SignInPrompt title="Sign in to track this order" redirect={`/orders/${orderId}`}>
        Orders can only be seen by the account that placed them.
      </SignInPrompt>
    );
  }
  if (order.isError) {
    const status = order.error instanceof ApiError ? order.error.status : 0;
    if (status === 404 || status === 403) {
      return (
        <EmptyState
          icon={ReceiptText}
          title={
            status === 403 ? "This order belongs to another account" : "We couldn't find that order"
          }
          action={
            <Button asChild>
              <Link to="/orders">Your orders</Link>
            </Button>
          }
        >
          {status === 403
            ? "You can only view orders placed from your own account."
            : "Check the link, or open the order from your orders list."}
        </EmptyState>
      );
    }
    return <ErrorState error={order.error} onRetry={() => void order.refetch()} />;
  }
  if (order.isPending) {
    return (
      <div className="container-page py-12" aria-busy="true" aria-label="Loading order">
        <div className="h-10 w-72 animate-pulse rounded bg-muted" />
        <div className="mt-8 grid gap-8 lg:grid-cols-2">
          <div className="h-80 animate-pulse rounded-lg bg-muted" />
          <div className="h-80 animate-pulse rounded-lg bg-muted" />
        </div>
      </div>
    );
  }

  const o = order.data;
  const active = isActiveStatus(o.status);

  return (
    <div className="container-page py-8">
      <Link
        to="/orders"
        className="inline-flex items-center gap-1.5 text-sm text-muted-foreground hover:text-foreground"
      >
        <ArrowLeft className="size-4" /> All orders
      </Link>
      <div className="mt-5 flex flex-wrap items-end justify-between gap-4 border-b border-border pb-6">
        <div>
          <p className="eyebrow">Order #{shortId(o.order_id)}</p>
          <h1 className="mt-2 text-3xl md:text-4xl">{o.restaurant_name ?? "Your order"}</h1>
          <p className="mt-2 text-sm text-muted-foreground">
            Placed {formatDateTime(o.created_at)}
            {o.restaurant_city ? ` · ${o.restaurant_city}` : ""}
          </p>
        </div>
        <StatusPill status={o.status} />
      </div>

      <div className="mt-8 grid gap-8 lg:grid-cols-[1fr_1fr]">
        <section
          className="rounded-lg border border-border bg-card p-6"
          aria-labelledby="tracking-heading"
        >
          <h2 id="tracking-heading" className="text-2xl">
            Tracking
          </h2>
          <p className="mt-1 text-sm text-muted-foreground">
            {o.status === "DELIVERED"
              ? "This order has been delivered."
              : o.status === "CANCELLED"
                ? "This order was cancelled."
                : `Estimated delivery in about ${o.delivery_eta_minutes} minutes from when it was placed.`}
          </p>
          <div className="mt-6">
            <OrderTimeline order={o} />
          </div>
          <p className="mt-6 flex gap-2 rounded-md bg-secondary p-3 text-xs leading-relaxed text-muted-foreground">
            <Info className="mt-0.5 size-3.5 shrink-0" />
            Simulated tracking: stages advance on a timer for demonstration. This is not live
            courier location data.{active ? " This page refreshes on its own." : ""}
          </p>
          {o.cancellable ? (
            <AlertDialog>
              <AlertDialogTrigger asChild>
                <Button
                  variant="outline"
                  className="mt-5 border-destructive/40 text-destructive hover:bg-destructive hover:text-destructive-foreground"
                  disabled={cancel.isPending}
                >
                  {cancel.isPending ? (
                    <>
                      <Loader2 className="size-4 animate-spin" /> Cancelling
                    </>
                  ) : (
                    "Cancel order"
                  )}
                </Button>
              </AlertDialogTrigger>
              <AlertDialogContent>
                <AlertDialogHeader>
                  <AlertDialogTitle className="font-display text-2xl">
                    Cancel this order?
                  </AlertDialogTitle>
                  <AlertDialogDescription>
                    Your order from {o.restaurant_name} for {rupees(o.total)} will be cancelled.
                    This can't be undone.
                  </AlertDialogDescription>
                </AlertDialogHeader>
                <AlertDialogFooter>
                  <AlertDialogCancel>Keep order</AlertDialogCancel>
                  <AlertDialogAction
                    onClick={() =>
                      cancel.mutate(
                        { orderId: o.order_id },
                        {
                          onSuccess: () => toast.success("Order cancelled"),
                          onError: (e) => {
                            toast.error("Couldn't cancel this order", {
                              description: errorMessage(e),
                            });
                            void order.refetch();
                          },
                        },
                      )
                    }
                  >
                    Yes, cancel it
                  </AlertDialogAction>
                </AlertDialogFooter>
              </AlertDialogContent>
            </AlertDialog>
          ) : active ? (
            <p className="mt-5 text-xs text-muted-foreground">
              This order is out for delivery and can no longer be cancelled.
            </p>
          ) : null}
        </section>

        <section
          className="rounded-lg border border-border bg-card p-6"
          aria-labelledby="items-heading"
        >
          <h2 id="items-heading" className="text-2xl">
            Items
          </h2>
          <ul className="mt-4 divide-y divide-border">
            {o.items.map((item) => (
              <li key={item.dish_id} className="flex items-center gap-3 py-3">
                <img
                  src={dishImage(item.dish_name)}
                  alt=""
                  className="size-12 shrink-0 rounded-md object-cover"
                />
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-medium">{item.dish_name}</p>
                  <p className="text-xs text-muted-foreground">
                    {item.quantity} × {rupees(item.unit_price)}
                  </p>
                </div>
                <p className="text-sm tabular-nums">{rupees(item.quantity * item.unit_price)}</p>
              </li>
            ))}
          </ul>
          <dl className="mt-4 space-y-2 border-t border-border pt-4 text-sm">
            <div className="flex justify-between">
              <dt className="text-muted-foreground">Subtotal</dt>
              <dd className="tabular-nums">{rupees(o.subtotal)}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-muted-foreground">Delivery</dt>
              <dd className="tabular-nums">
                {o.delivery_fee > 0 ? rupees(o.delivery_fee) : "Free"}
              </dd>
            </div>
            <div className="flex items-baseline justify-between pt-1">
              <dt className="font-semibold">Total</dt>
              <dd className="font-display text-2xl tabular-nums">{rupees(o.total)}</dd>
            </div>
          </dl>
          <p className="mt-4 break-all text-xs text-muted-foreground">
            Order ID:{" "}
            <span className="font-mono" data-testid="order-id">
              {o.order_id}
            </span>
          </p>
        </section>
      </div>
    </div>
  );
}
