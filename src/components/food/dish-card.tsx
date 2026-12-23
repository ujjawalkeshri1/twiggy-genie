import { Link } from "@tanstack/react-router";
import { Clock, Plus } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useCartActions } from "@/hooks/use-cart-actions";
import type { Dish } from "@/lib/api";
import { allergenLabel, rupees } from "@/lib/format";
import { dishImage } from "@/lib/images";
import { cn } from "@/lib/utils";
import { DietMark, Rating, SpiceMeter } from "./marks";
import { QuantityStepper } from "./quantity-stepper";

export function AddControl({
  dishId,
  name,
  compact = false,
}: {
  dishId: string;
  name: string;
  compact?: boolean;
}) {
  const { quantityOf, addDish, setQuantity, pendingDishId, busy } = useCartActions();
  const quantity = quantityOf(dishId);
  const pending = busy && pendingDishId === dishId;
  if (quantity > 0) {
    return (
      <QuantityStepper
        quantity={quantity}
        label={name}
        min={0}
        disabled={pending}
        onChange={(next) => setQuantity(dishId, name, next)}
      />
    );
  }
  return (
    <Button
      size="sm"
      variant="outline"
      className={cn(
        "border-primary/40 text-primary hover:bg-primary hover:text-primary-foreground",
        compact ? "h-8 px-3" : "h-8 px-4",
      )}
      onClick={() => addDish(dishId, name)}
      disabled={pending}
      aria-label={`Add ${name} to cart`}
    >
      <Plus className="size-3.5" />
      {pending ? "Adding" : "Add"}
    </Button>
  );
}

/** Dish tile used in recommendations (links to its restaurant). */
export function DishCard({ dish }: { dish: Dish }) {
  return (
    <article
      className="flex flex-col overflow-hidden rounded-lg border border-border bg-card"
      data-testid="dish-card"
    >
      <Link
        to="/restaurants/$restaurantId"
        params={{ restaurantId: dish.restaurant_id }}
        className="group block"
      >
        <div className="aspect-[5/4] overflow-hidden bg-muted">
          <img
            src={dishImage(dish.name, dish.restaurant_cuisine)}
            alt={dish.name}
            loading="lazy"
            className="size-full object-cover transition-transform duration-500 ease-out group-hover:scale-[1.04]"
          />
        </div>
      </Link>
      <div className="flex flex-1 flex-col p-4">
        <div className="flex items-start gap-2">
          <DietMark type={dish.veg_type} className="mt-1" />
          <h3 className="min-w-0 flex-1 font-sans text-[0.95rem] font-semibold leading-snug tracking-normal">
            {dish.name}
          </h3>
          <Rating value={dish.rating} className="shrink-0 text-xs" />
        </div>
        <p className="mt-1 truncate text-xs text-muted-foreground">{dish.restaurant_name}</p>
        <div className="mt-2 flex items-center gap-3 text-xs text-muted-foreground">
          <SpiceMeter level={dish.spice_level} />
          {dish.eta_minutes ? (
            <span className="inline-flex items-center gap-1">
              <Clock className="size-3" />
              {dish.eta_minutes} min
            </span>
          ) : null}
        </div>
        <div className="mt-auto flex items-center justify-between pt-4">
          <span className="font-display text-lg">{rupees(dish.price)}</span>
          <AddControl dishId={dish.id} name={dish.name} compact />
        </div>
      </div>
    </article>
  );
}

/** A menu line on the restaurant page. Blocked dishes are shown, dimmed, with the reason. */
export function DishRow({
  dish,
  cuisine,
  restaurantOpen,
}: {
  dish: Dish;
  cuisine: string;
  restaurantOpen: boolean;
}) {
  const blocked = Boolean(dish.blocked_reason);
  return (
    <li
      className={cn("flex gap-4 py-5", blocked && "opacity-60")}
      data-testid="dish-row"
      data-dish-id={dish.id}
    >
      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-2">
          <DietMark type={dish.veg_type} />
          {dish.jain_friendly ? (
            <span className="rounded-sm border border-veg/40 px-1.5 py-px text-[0.65rem] font-semibold uppercase tracking-wider text-veg">
              Jain
            </span>
          ) : null}
          <Rating value={dish.rating} className="text-xs text-muted-foreground" />
        </div>
        <h3 className="mt-1.5 font-sans text-base font-semibold tracking-normal">{dish.name}</h3>
        <p className="mt-0.5 font-display text-lg">{rupees(dish.price)}</p>
        <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted-foreground">
          <SpiceMeter level={dish.spice_level} />
          <span className="inline-flex items-center gap-1">
            <Clock className="size-3" />
            {dish.prep_minutes} min prep
            {dish.eta_minutes ? ` · ${dish.eta_minutes} min to you` : ""}
          </span>
        </div>
        <p className="mt-2 text-xs text-muted-foreground">
          {dish.allergens.length ? (
            <>
              Contains:{" "}
              <span className="font-medium text-foreground/80">
                {dish.allergens.map(allergenLabel).join(", ")}
              </span>
            </>
          ) : (
            "No listed allergens"
          )}
        </p>
        {blocked ? (
          <p className="mt-2 text-xs font-medium text-destructive">{dish.blocked_reason}</p>
        ) : null}
      </div>
      <div className="relative w-28 shrink-0 sm:w-36">
        <div className="aspect-square overflow-hidden rounded-lg bg-muted">
          <img
            src={dishImage(dish.name, cuisine)}
            alt={dish.name}
            loading="lazy"
            className={cn("size-full object-cover", blocked && "grayscale")}
          />
        </div>
        <div className="-mt-4 flex justify-center">
          {blocked ? null : restaurantOpen ? (
            <div className="rounded-md bg-card shadow-card">
              <AddControl dishId={dish.id} name={dish.name} />
            </div>
          ) : (
            <span className="rounded-md bg-card px-2.5 py-1.5 text-xs font-medium text-muted-foreground shadow-card">
              Closed
            </span>
          )}
        </div>
      </div>
    </li>
  );
}
