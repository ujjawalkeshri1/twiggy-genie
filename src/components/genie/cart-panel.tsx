import { Link } from "@tanstack/react-router";
import { ShoppingBag } from "lucide-react";
import { DietMark } from "@/components/food/marks";
import { Button } from "@/components/ui/button";
import { DIET_LABEL, allergenLabel, rupees } from "@/lib/format";
import { useCart } from "@/lib/queries";
import { useSession } from "@/lib/session";

/** Live cart beside the conversation. It reads the same server cart Genie's tools change. */
export function CartPanel() {
  const cart = useCart();
  const { profile } = useSession();
  const items = cart.data?.items ?? [];
  return (
    <aside className="flex h-full flex-col" aria-label="Live cart">
      <div className="border-b border-border px-5 py-4">
        <p className="eyebrow">Live cart</p>
        <h2 className="mt-1 truncate text-xl">{cart.data?.restaurant_name ?? "Nothing yet"}</h2>
      </div>
      <div className="flex-1 overflow-y-auto px-5 py-4">
        {cart.isPending ? (
          <div className="space-y-3" aria-hidden="true">
            <div className="h-10 animate-pulse rounded bg-muted" />
            <div className="h-10 animate-pulse rounded bg-muted" />
          </div>
        ) : cart.isError ? (
          <p className="text-sm text-muted-foreground">Your cart couldn't be loaded.</p>
        ) : items.length === 0 ? (
          <div className="py-8 text-center">
            <ShoppingBag className="mx-auto size-7 text-muted-foreground/60" strokeWidth={1.5} />
            <p className="mt-3 text-sm text-muted-foreground">
              Dishes Genie adds for you appear here straight away.
            </p>
          </div>
        ) : (
          <ul className="space-y-3.5" data-testid="genie-cart-items">
            {items.map((item) => (
              <li key={item.dish_id} className="flex items-start gap-2.5 text-sm animate-fade">
                <DietMark type={item.veg_type} className="mt-0.5" />
                <span className="min-w-0 flex-1">
                  <span className="block font-medium leading-snug">{item.dish_name}</span>
                  <span className="text-xs text-muted-foreground">
                    {item.quantity} × {rupees(item.unit_price)}
                  </span>
                </span>
                <span className="tabular-nums">{rupees(item.line_total)}</span>
              </li>
            ))}
          </ul>
        )}
      </div>
      {cart.data && items.length > 0 ? (
        <div className="border-t border-border px-5 py-4">
          <dl className="space-y-1.5 text-sm">
            <div className="flex justify-between text-muted-foreground">
              <dt>Delivery</dt>
              <dd>{cart.data.delivery_fee > 0 ? rupees(cart.data.delivery_fee) : "Free"}</dd>
            </div>
            <div className="flex items-baseline justify-between">
              <dt className="font-semibold">Total</dt>
              <dd className="font-display text-xl tabular-nums" data-testid="genie-cart-total">
                {rupees(cart.data.total)}
              </dd>
            </div>
          </dl>
          {cart.data.budget != null ? (
            <p className="mt-1 text-xs text-muted-foreground">Budget {rupees(cart.data.budget)}</p>
          ) : null}
          <Button asChild variant="outline" className="mt-3 w-full">
            <Link to="/cart">Open cart</Link>
          </Button>
        </div>
      ) : null}
      {profile ? (
        <div className="border-t border-border bg-secondary/60 px-5 py-3.5 text-xs text-muted-foreground">
          <p className="font-semibold text-foreground">Genie always respects</p>
          <p className="mt-1">
            {DIET_LABEL[profile.diet] ?? profile.diet} · {profile.city ?? "no city"}
            {profile.allergens.length
              ? ` · no ${profile.allergens.map((a) => allergenLabel(a).toLowerCase()).join(", ")}`
              : ""}
            {profile.budget != null ? ` · up to ${rupees(profile.budget)}` : ""}
          </p>
          <Link
            to="/account"
            className="mt-1 inline-block font-medium text-primary underline underline-offset-4"
          >
            Edit preferences
          </Link>
        </div>
      ) : null}
    </aside>
  );
}
