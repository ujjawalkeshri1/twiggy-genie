import { createFileRoute, Link } from "@tanstack/react-router";
import { ChevronRight, ReceiptText } from "lucide-react";
import { StatusPill } from "@/components/food/order-bits";
import { EmptyState, ErrorState, PageHeader, SignInPrompt } from "@/components/site/states";
import { Button } from "@/components/ui/button";
import type { Order } from "@/lib/api";
import { formatDateTime, isActiveStatus, rupees, shortId } from "@/lib/format";
import { dishImage } from "@/lib/images";
import { useOrders } from "@/lib/queries";
import { useSession } from "@/lib/session";

export const Route = createFileRoute("/orders/")({
  head: () => ({
    meta: [
      { title: "Your orders — Twiggy Genie" },
      { name: "description", content: "Track current orders and look back at previous ones." },
      { property: "og:title", content: "Your orders — Twiggy Genie" },
      {
        property: "og:description",
        content: "Track current orders and look back at previous ones.",
      },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary" },
    ],
  }),
  component: OrdersPage,
});

function OrderCard({ order }: { order: Order }) {
  const first = order.items[0];
  return (
    <Link
      to="/orders/$orderId"
      params={{ orderId: order.order_id }}
      className="group flex items-center gap-4 rounded-lg border border-border bg-card p-4 transition-colors hover:border-primary/40"
      data-testid="order-card"
    >
      {first ? (
        <img
          src={dishImage(first.dish_name)}
          alt=""
          className="size-16 shrink-0 rounded-md object-cover"
        />
      ) : null}
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
          <h3 className="truncate text-xl">{order.restaurant_name ?? "Restaurant"}</h3>
          <StatusPill status={order.status} />
        </div>
        <p className="mt-1 truncate text-sm text-muted-foreground">
          {order.items.map((item) => `${item.quantity} × ${item.dish_name}`).join(", ")}
        </p>
        <p className="mt-1 text-xs text-muted-foreground">
          #{shortId(order.order_id)} · {formatDateTime(order.created_at)} ·{" "}
          <span className="font-medium text-foreground">{rupees(order.total)}</span>
        </p>
      </div>
      <ChevronRight className="size-5 shrink-0 text-muted-foreground transition-transform group-hover:translate-x-0.5" />
    </Link>
  );
}

function OrdersPage() {
  const { ready, isAuthenticated } = useSession();
  const orders = useOrders();

  if (ready && !isAuthenticated) {
    return (
      <SignInPrompt title="Sign in to see your orders" redirect="/orders">
        Your order history and live tracking are private to your account.
      </SignInPrompt>
    );
  }

  const current = orders.data?.filter((o) => isActiveStatus(o.status)) ?? [];
  const past = orders.data?.filter((o) => !isActiveStatus(o.status)) ?? [];

  return (
    <>
      <PageHeader eyebrow="Orders" title="Your orders">
        Delivery progress is simulated: each order moves through its stages on a timer, not by a
        real courier.
      </PageHeader>
      <div className="container-page py-8">
        {orders.isError ? (
          <ErrorState error={orders.error} onRetry={() => void orders.refetch()} />
        ) : orders.isPending ? (
          <div className="space-y-3" aria-busy="true" aria-label="Loading orders">
            {[0, 1, 2].map((i) => (
              <div key={i} className="h-24 animate-pulse rounded-lg bg-muted" />
            ))}
          </div>
        ) : orders.data.length === 0 ? (
          <EmptyState
            icon={ReceiptText}
            title="No orders yet"
            action={
              <>
                <Button asChild>
                  <Link to="/restaurants">Find something to eat</Link>
                </Button>
                <Button asChild variant="outline">
                  <Link to="/genie">Ask Genie</Link>
                </Button>
              </>
            }
          >
            When you place an order it will appear here, with its progress from the kitchen to your
            door.
          </EmptyState>
        ) : (
          <div className="grid gap-10 lg:grid-cols-2">
            <section aria-labelledby="current-heading">
              <h2 id="current-heading" className="text-2xl">
                In progress <span className="text-muted-foreground">({current.length})</span>
              </h2>
              <div className="mt-4 space-y-3">
                {current.length ? (
                  current.map((o) => <OrderCard key={o.order_id} order={o} />)
                ) : (
                  <p className="rounded-lg border border-dashed border-border p-6 text-sm text-muted-foreground">
                    Nothing on its way right now.
                  </p>
                )}
              </div>
            </section>
            <section aria-labelledby="past-heading">
              <h2 id="past-heading" className="text-2xl">
                Previous orders <span className="text-muted-foreground">({past.length})</span>
              </h2>
              <div className="mt-4 space-y-3">
                {past.length ? (
                  past.map((o) => <OrderCard key={o.order_id} order={o} />)
                ) : (
                  <p className="rounded-lg border border-dashed border-border p-6 text-sm text-muted-foreground">
                    Delivered and cancelled orders will be kept here.
                  </p>
                )}
              </div>
            </section>
          </div>
        )}
      </div>
    </>
  );
}
