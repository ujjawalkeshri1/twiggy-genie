import { createFileRoute, Link, useNavigate } from "@tanstack/react-router";
import { Clock, Loader2, MapPin, ReceiptText, ShieldCheck, TimerOff } from "lucide-react";
import { useEffect, useState } from "react";
import { toast } from "sonner";
import { DietMark } from "@/components/food/marks";
import { EmptyState, PageHeader, SignInPrompt } from "@/components/site/states";
import { Button } from "@/components/ui/button";
import { errorMessage } from "@/lib/api";
import { rupees } from "@/lib/format";
import { dishImage } from "@/lib/images";
import { usePlaceOrder, useStoredPreview } from "@/lib/queries";
import { useSession } from "@/lib/session";

export const Route = createFileRoute("/checkout")({
  head: () => ({
    meta: [
      { title: "Confirm your order — Twiggy Genie" },
      { name: "description", content: "Review your order summary and confirm to place it." },
      { property: "og:title", content: "Confirm your order — Twiggy Genie" },
      { property: "og:description", content: "Review your order summary and confirm to place it." },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary" },
    ],
  }),
  component: CheckoutPage,
});

function useCountdown(expiresAt: string | undefined): number {
  const [left, setLeft] = useState(() =>
    expiresAt ? Math.max(0, new Date(expiresAt).getTime() - Date.now()) : 0,
  );
  useEffect(() => {
    if (!expiresAt) return;
    const tick = () => setLeft(Math.max(0, new Date(expiresAt).getTime() - Date.now()));
    tick();
    const timer = setInterval(tick, 1000);
    return () => clearInterval(timer);
  }, [expiresAt]);
  return left;
}

function CheckoutPage() {
  const { ready, isAuthenticated } = useSession();
  const { data: preview } = useStoredPreview();
  const place = usePlaceOrder();
  const navigate = useNavigate();
  const left = useCountdown(preview?.expires_at);
  const [error, setError] = useState<string | null>(null);

  if (ready && !isAuthenticated) {
    return (
      <SignInPrompt title="Sign in to check out" redirect="/cart">
        Sign in to review and confirm your order.
      </SignInPrompt>
    );
  }
  if (!preview) {
    return (
      <EmptyState
        icon={ReceiptText}
        title="No order to confirm yet"
        action={
          <Button asChild>
            <Link to="/cart">Go to your cart</Link>
          </Button>
        }
      >
        An order review is prepared from your cart and is valid for a few minutes. Open your cart
        and choose Preview order to start.
      </EmptyState>
    );
  }

  const expired = left <= 0;
  const minutes = Math.floor(left / 60000);
  const seconds = Math.floor((left % 60000) / 1000);

  const confirm = () => {
    setError(null);
    place.mutate(
      { confirmationId: preview.confirmation_id },
      {
        onSuccess: (order) => {
          toast.success("Order placed", {
            description: `${order.restaurant_name ?? "The restaurant"} has your order.`,
          });
          void navigate({ to: "/orders/$orderId", params: { orderId: order.order_id } });
        },
        onError: (err) => setError(errorMessage(err)),
      },
    );
  };

  return (
    <>
      <PageHeader eyebrow="Checkout" title="Confirm your order">
        Please check the details. Your order is placed only when you press the confirm button.
      </PageHeader>
      <div className="container-page grid gap-10 py-8 lg:grid-cols-[1fr_23rem]">
        <section>
          <h2 className="text-2xl">{preview.cart.restaurant_name}</h2>
          <ul className="mt-4 divide-y divide-border border-y border-border">
            {preview.cart.items.map((item) => (
              <li key={item.dish_id} className="flex items-center gap-4 py-4">
                <img
                  src={dishImage(item.dish_name)}
                  alt=""
                  className="size-14 shrink-0 rounded-md object-cover"
                />
                <div className="min-w-0 flex-1">
                  <p className="flex items-center gap-2 font-medium">
                    <DietMark type={item.veg_type} />
                    {item.dish_name}
                  </p>
                  <p className="text-sm text-muted-foreground">
                    {item.quantity} × {rupees(item.unit_price)}
                  </p>
                </div>
                <p className="font-display text-lg tabular-nums">{rupees(item.line_total)}</p>
              </li>
            ))}
          </ul>
          <div className="mt-6 grid gap-4 sm:grid-cols-2">
            <div className="rounded-lg border border-border bg-card p-4">
              <p className="flex items-center gap-2 text-sm font-semibold">
                <MapPin className="size-4 text-terracotta" /> Delivering to
              </p>
              <p className="mt-1.5 text-sm text-muted-foreground">
                {preview.delivery_address ?? "Your city centre"}
              </p>
              <Link
                to="/account"
                className="mt-2 inline-block text-xs font-medium text-primary underline underline-offset-4"
              >
                Change address
              </Link>
            </div>
            <div className="rounded-lg border border-border bg-card p-4">
              <p className="flex items-center gap-2 text-sm font-semibold">
                <Clock className="size-4 text-terracotta" /> Estimated arrival
              </p>
              <p className="mt-1.5 text-sm text-muted-foreground">
                About {preview.delivery_eta_minutes} minutes after you confirm (preparation plus
                travel).
              </p>
            </div>
          </div>
        </section>

        <aside className="h-fit rounded-lg border border-border bg-card p-6 shadow-card lg:sticky lg:top-24">
          <h2 className="text-2xl">Payment summary</h2>
          <dl className="mt-5 space-y-3 text-sm">
            <div className="flex justify-between">
              <dt className="text-muted-foreground">Subtotal</dt>
              <dd className="tabular-nums">{rupees(preview.cart.subtotal)}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-muted-foreground">Delivery</dt>
              <dd className="tabular-nums">
                {preview.cart.delivery_fee > 0 ? rupees(preview.cart.delivery_fee) : "Free"}
              </dd>
            </div>
            <div className="flex items-baseline justify-between border-t border-border pt-3">
              <dt className="font-semibold">Total to pay</dt>
              <dd className="font-display text-2xl tabular-nums">{rupees(preview.cart.total)}</dd>
            </div>
          </dl>

          <div className="mt-5 rounded-md bg-secondary p-3.5 text-xs">
            <p className="flex items-center gap-1.5 font-semibold">
              <ShieldCheck className="size-3.5 text-primary" /> Confirmation ID
            </p>
            <p
              className="mt-1 break-all font-mono text-[0.7rem] text-muted-foreground"
              data-testid="confirmation-id"
            >
              {preview.confirmation_id}
            </p>
            <p className="mt-2 text-muted-foreground" aria-live="polite">
              {expired
                ? "This review has expired."
                : `Valid for ${minutes}:${String(seconds).padStart(2, "0")} more. It only works for this exact cart.`}
            </p>
          </div>
          {preview.additional_confirmation_required ? (
            <p className="mt-3 text-xs text-accent-foreground">
              You confirmed this large order once already. This is the final confirmation.
            </p>
          ) : null}
          {error ? (
            <p
              role="alert"
              className="mt-4 rounded-md border border-destructive/30 bg-destructive/5 px-3 py-2 text-sm text-destructive"
            >
              {error}
            </p>
          ) : null}

          {expired ? (
            <Button asChild className="mt-5 h-11 w-full" variant="outline">
              <Link to="/cart">
                <TimerOff className="size-4" /> Review again from cart
              </Link>
            </Button>
          ) : (
            <Button className="mt-5 h-11 w-full" onClick={confirm} disabled={place.isPending}>
              {place.isPending ? (
                <>
                  <Loader2 className="size-4 animate-spin" /> Placing your order
                </>
              ) : (
                `Confirm and place order · ${rupees(preview.cart.total)}`
              )}
            </Button>
          )}
          <Button asChild variant="ghost" className="mt-2 w-full text-muted-foreground">
            <Link to="/cart">Back to cart</Link>
          </Button>
        </aside>
      </div>
    </>
  );
}
