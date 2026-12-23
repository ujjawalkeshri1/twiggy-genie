import { createFileRoute, Link, useNavigate } from "@tanstack/react-router";
import { AlertTriangle, ArrowRight, Loader2, ShoppingBag, Trash2 } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { DietMark } from "@/components/food/marks";
import { QuantityStepper } from "@/components/food/quantity-stepper";
import { EmptyState, ErrorState, PageHeader, SignInPrompt } from "@/components/site/states";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";
import { useCartActions } from "@/hooks/use-cart-actions";
import { ApiError, errorMessage } from "@/lib/api";
import { allergenLabel, rupees } from "@/lib/format";
import { dishImage } from "@/lib/images";
import { useCart, useClearCart, useMeta, usePreviewOrder } from "@/lib/queries";
import { useSession } from "@/lib/session";

export const Route = createFileRoute("/cart")({
  head: () => ({
    meta: [
      { title: "Your cart — Twiggy Genie" },
      {
        name: "description",
        content: "Review the dishes in your cart, adjust quantities and continue to checkout.",
      },
      { property: "og:title", content: "Your cart — Twiggy Genie" },
      {
        property: "og:description",
        content: "Review your dishes, adjust quantities and continue to checkout.",
      },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary" },
    ],
  }),
  component: CartPage,
});

function CartPage() {
  const { ready, isAuthenticated } = useSession();
  const cart = useCart();
  const meta = useMeta();
  const actions = useCartActions();
  const clear = useClearCart();
  const preview = usePreviewOrder();
  const navigate = useNavigate();
  const [confirmLarge, setConfirmLarge] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!ready) return <CartSkeleton />;
  if (!isAuthenticated) {
    return (
      <SignInPrompt title="Sign in to see your cart" redirect="/cart">
        Your cart is saved to your account, along with the diet, allergy and budget settings that
        keep it safe.
      </SignInPrompt>
    );
  }
  if (cart.isError) return <ErrorState error={cart.error} onRetry={() => void cart.refetch()} />;
  if (cart.isPending) return <CartSkeleton />;

  const data = cart.data;
  const threshold = meta.data?.high_value_threshold ?? 2000;

  const review = (extraConfirmed: boolean) => {
    setError(null);
    preview.mutate(
      { extraConfirmed },
      {
        onSuccess: () => void navigate({ to: "/checkout" }),
        onError: (err) => {
          // The server, not this page, decides when a second confirmation is needed.
          if (err instanceof ApiError && err.status === 409 && err.message.includes("additional")) {
            setConfirmLarge(true);
          } else {
            setError(errorMessage(err));
          }
        },
      },
    );
  };

  if (data.items.length === 0) {
    return (
      <EmptyState
        icon={ShoppingBag}
        title="Your cart is empty"
        action={
          <>
            <Button asChild>
              <Link to="/restaurants">Browse restaurants</Link>
            </Button>
            <Button asChild variant="outline">
              <Link to="/genie">Ask Genie</Link>
            </Button>
          </>
        }
      >
        Add a few dishes from a restaurant, or tell Genie what you feel like and it will fill your
        cart for you.
      </EmptyState>
    );
  }

  const blocked = data.items.filter((item) => item.blocked_reason);
  const closed = data.restaurant_is_open === false;
  const cannotCheckout = blocked.length > 0 || closed || data.over_budget;
  const budgetShare = data.budget ? Math.min(100, Math.round((data.total / data.budget) * 100)) : 0;

  return (
    <>
      <PageHeader eyebrow="Your cart" title={data.restaurant_name ?? "Your order"}>
        A cart holds dishes from one restaurant. Prices and totals are calculated by the server.
      </PageHeader>
      <div className="container-page grid gap-10 py-8 lg:grid-cols-[1fr_22rem]">
        <section aria-label="Items in your cart">
          <ul className="divide-y divide-border border-y border-border">
            {data.items.map((item) => (
              <li key={item.dish_id} className="flex gap-4 py-5" data-testid="cart-item">
                <img
                  src={dishImage(item.dish_name)}
                  alt=""
                  className="size-20 shrink-0 rounded-lg object-cover sm:size-24"
                />
                <div className="min-w-0 flex-1">
                  <div className="flex items-start gap-2">
                    <DietMark type={item.veg_type} className="mt-1" />
                    <h2 className="min-w-0 flex-1 font-sans text-base font-semibold tracking-normal">
                      {item.dish_name}
                    </h2>
                    <p className="shrink-0 font-display text-lg">{rupees(item.line_total)}</p>
                  </div>
                  <p className="mt-0.5 text-sm text-muted-foreground">
                    {item.restaurant_name} · {rupees(item.unit_price)} each
                  </p>
                  {item.allergens.length ? (
                    <p className="mt-1 text-xs text-muted-foreground">
                      Contains: {item.allergens.map(allergenLabel).join(", ")}
                    </p>
                  ) : null}
                  {item.blocked_reason ? (
                    <p className="mt-1.5 text-xs font-medium text-destructive">
                      {item.blocked_reason}. Remove it to continue.
                    </p>
                  ) : null}
                  <div className="mt-3 flex items-center gap-3">
                    <QuantityStepper
                      quantity={item.quantity}
                      label={item.dish_name}
                      disabled={actions.busy}
                      onChange={(next) => actions.setQuantity(item.dish_id, item.dish_name, next)}
                    />
                    <Button
                      variant="ghost"
                      size="sm"
                      className="text-muted-foreground hover:text-destructive"
                      onClick={() => actions.removeDish(item.dish_id, item.dish_name)}
                      disabled={actions.busy}
                      aria-label={`Remove ${item.dish_name}`}
                    >
                      <Trash2 className="size-4" /> Remove
                    </Button>
                  </div>
                </div>
              </li>
            ))}
          </ul>
          <div className="mt-5 flex flex-wrap items-center justify-between gap-3">
            {data.restaurant_id ? (
              <Button asChild variant="outline">
                <Link to="/restaurants/$restaurantId" params={{ restaurantId: data.restaurant_id }}>
                  Continue shopping
                </Link>
              </Button>
            ) : (
              <span />
            )}
            <Button
              variant="ghost"
              size="sm"
              className="text-muted-foreground"
              disabled={clear.isPending}
              onClick={() =>
                clear.mutate(undefined, {
                  onSuccess: () => toast.success("Cart emptied"),
                  onError: (e) => toast.error(errorMessage(e)),
                })
              }
            >
              Empty cart
            </Button>
          </div>
        </section>

        <aside
          className="h-fit rounded-lg border border-border bg-card p-6 shadow-card lg:sticky lg:top-24"
          aria-label="Order summary"
        >
          <h2 className="text-2xl">Summary</h2>
          <dl className="mt-5 space-y-3 text-sm">
            <div className="flex justify-between">
              <dt className="text-muted-foreground">Subtotal</dt>
              <dd className="tabular-nums">{rupees(data.subtotal)}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-muted-foreground">Delivery</dt>
              <dd className="tabular-nums">
                {data.delivery_fee > 0 ? rupees(data.delivery_fee) : "Free"}
              </dd>
            </div>
            <div className="flex items-baseline justify-between border-t border-border pt-3">
              <dt className="font-semibold">Total</dt>
              <dd className="font-display text-2xl tabular-nums" data-testid="cart-total">
                {rupees(data.total)}
              </dd>
            </div>
          </dl>

          {data.budget != null ? (
            <div className="mt-5 rounded-md bg-secondary p-3.5">
              <div className="flex justify-between text-xs">
                <span className="font-medium">Your budget</span>
                <span className="tabular-nums text-muted-foreground">
                  {rupees(data.total)} of {rupees(data.budget)}
                </span>
              </div>
              <div
                className="mt-2 h-1.5 overflow-hidden rounded-full bg-border"
                role="progressbar"
                aria-valuenow={budgetShare}
                aria-valuemin={0}
                aria-valuemax={100}
                aria-label="Budget used"
              >
                <div
                  className={`h-full rounded-full ${data.over_budget ? "bg-destructive" : "bg-primary"}`}
                  style={{ width: `${budgetShare}%` }}
                />
              </div>
              <p className="mt-2 text-xs text-muted-foreground">
                {data.over_budget
                  ? "This cart is over your budget. Remove something or raise the budget in your profile."
                  : `${rupees(data.budget - data.total)} left within your budget.`}
              </p>
            </div>
          ) : (
            <p className="mt-5 text-xs text-muted-foreground">
              No budget set.{" "}
              <Link to="/account" className="font-medium text-primary underline underline-offset-4">
                Add one in your profile
              </Link>{" "}
              to cap your orders.
            </p>
          )}

          {data.requires_extra_confirmation ? (
            <p className="mt-4 flex gap-2 text-xs leading-relaxed text-accent-foreground">
              <AlertTriangle className="mt-0.5 size-3.5 shrink-0" />
              Orders above {rupees(threshold)} need one extra confirmation before review.
            </p>
          ) : null}
          {closed ? (
            <p className="mt-4 text-xs font-medium text-destructive">
              This restaurant is closed and can't take orders right now.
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

          <Button
            className="mt-5 h-11 w-full"
            onClick={() => review(false)}
            disabled={preview.isPending || cannotCheckout}
          >
            {preview.isPending ? (
              <>
                <Loader2 className="size-4 animate-spin" /> Preparing your order
              </>
            ) : (
              <>
                Preview order <ArrowRight className="size-4" />
              </>
            )}
          </Button>
          <p className="mt-3 text-center text-xs text-muted-foreground">
            Nothing is ordered until you confirm on the next step.
          </p>
        </aside>
      </div>

      <AlertDialog open={confirmLarge} onOpenChange={setConfirmLarge}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle className="font-display text-2xl">
              This is a large order
            </AlertDialogTitle>
            <AlertDialogDescription>
              Your total is {rupees(data.total)}, which is above {rupees(threshold)}. Please confirm
              that you want to continue with an order of this size.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Go back</AlertDialogCancel>
            <AlertDialogAction onClick={() => review(true)}>
              Yes, continue with {rupees(data.total)}
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </>
  );
}

function CartSkeleton() {
  return (
    <div className="container-page py-12" aria-busy="true" aria-label="Loading your cart">
      <div className="h-10 w-56 animate-pulse rounded bg-muted" />
      <div className="mt-8 grid gap-10 lg:grid-cols-[1fr_22rem]">
        <div className="space-y-4">
          {[0, 1].map((i) => (
            <div key={i} className="h-28 animate-pulse rounded-lg bg-muted" />
          ))}
        </div>
        <div className="h-72 animate-pulse rounded-lg bg-muted" />
      </div>
    </div>
  );
}
