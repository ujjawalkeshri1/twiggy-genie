import { createFileRoute, Link } from "@tanstack/react-router";
import { ArrowLeft, Clock, MapPin, ShoppingBag, UtensilsCrossed } from "lucide-react";
import { useMemo, useState } from "react";
import { DishRow } from "@/components/food/dish-card";
import { OpenBadge, Rating } from "@/components/food/marks";
import { EmptyState, ErrorState } from "@/components/site/states";
import { Button } from "@/components/ui/button";
import { ApiError } from "@/lib/api";
import { priceBand, rupees } from "@/lib/format";
import { restaurantImage } from "@/lib/images";
import { useCart, useMenu, useRestaurant } from "@/lib/queries";
import { cn } from "@/lib/utils";

export const Route = createFileRoute("/restaurants/$restaurantId")({
  head: () => ({
    meta: [
      { title: "Restaurant menu — Twiggy Genie" },
      {
        name: "description",
        content: "Menu, prices, allergens, spice levels and delivery times for this restaurant.",
      },
      { property: "og:title", content: "Restaurant menu — Twiggy Genie" },
      {
        property: "og:description",
        content: "Menu, prices, allergens, spice levels and delivery times.",
      },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary_large_image" },
    ],
  }),
  component: RestaurantPage,
});

const CATEGORIES = [
  { key: "all", label: "Full menu" },
  { key: "veg", label: "Vegetarian" },
  { key: "jain", label: "Jain-friendly" },
  { key: "egg", label: "Egg" },
  { key: "nonveg", label: "Non-vegetarian" },
  { key: "spicy", label: "Spicy" },
  { key: "quick", label: "Ready in 15 min" },
] as const;
type CategoryKey = (typeof CATEGORIES)[number]["key"];

function RestaurantPage() {
  const { restaurantId } = Route.useParams();
  const restaurant = useRestaurant(restaurantId);
  const menu = useMenu(restaurantId);
  const cart = useCart();
  const [category, setCategory] = useState<CategoryKey>("all");

  const counts = useMemo(() => {
    const dishes = menu.data ?? [];
    return {
      all: dishes.length,
      veg: dishes.filter((d) => d.veg_type === "veg").length,
      jain: dishes.filter((d) => d.jain_friendly).length,
      egg: dishes.filter((d) => d.veg_type === "egg").length,
      nonveg: dishes.filter((d) => d.veg_type === "nonveg").length,
      spicy: dishes.filter((d) => d.spice_level >= 4).length,
      quick: dishes.filter((d) => d.prep_minutes <= 15).length,
    } satisfies Record<CategoryKey, number>;
  }, [menu.data]);

  const visible = useMemo(() => {
    const dishes = menu.data ?? [];
    const filtered = dishes.filter((d) => {
      switch (category) {
        case "veg":
          return d.veg_type === "veg";
        case "jain":
          return d.jain_friendly;
        case "egg":
          return d.veg_type === "egg";
        case "nonveg":
          return d.veg_type === "nonveg";
        case "spicy":
          return d.spice_level >= 4;
        case "quick":
          return d.prep_minutes <= 15;
        default:
          return true;
      }
    });
    // Dishes the user can order first; blocked ones stay visible below with the reason.
    return [...filtered].sort(
      (a, b) => Number(Boolean(a.blocked_reason)) - Number(Boolean(b.blocked_reason)),
    );
  }, [menu.data, category]);

  if (restaurant.isError) {
    const missing = restaurant.error instanceof ApiError && restaurant.error.status === 404;
    return missing ? (
      <EmptyState
        icon={UtensilsCrossed}
        title="We couldn't find that restaurant"
        action={
          <Button asChild>
            <Link to="/restaurants">Browse restaurants</Link>
          </Button>
        }
      >
        It may have been removed, or the link is incorrect.
      </EmptyState>
    ) : (
      <ErrorState error={restaurant.error} onRetry={() => void restaurant.refetch()} />
    );
  }

  const r = restaurant.data;
  const blockedCount = menu.data?.filter((d) => d.blocked_reason).length ?? 0;
  const cartCount = cart.data?.items.reduce((sum, item) => sum + item.quantity, 0) ?? 0;
  const cartHere = cart.data?.restaurant_id === restaurantId && cartCount > 0;

  return (
    <div className="pb-24">
      <section className="border-b border-border bg-card/60">
        <div className="container-page py-6">
          <Link
            to="/restaurants"
            className="inline-flex items-center gap-1.5 text-sm text-muted-foreground hover:text-foreground"
          >
            <ArrowLeft className="size-4" /> All restaurants
          </Link>
          <div className="mt-5 grid gap-7 md:grid-cols-[1fr_22rem] md:items-end">
            <div>
              {r ? (
                <>
                  <p className="eyebrow">{r.cuisine}</p>
                  <h1 className="mt-2 text-4xl md:text-5xl">{r.name}</h1>
                  <div className="mt-4 flex flex-wrap items-center gap-x-5 gap-y-2 text-sm text-muted-foreground">
                    <Rating value={r.rating} className="text-foreground" />
                    <span className="inline-flex items-center gap-1.5">
                      <MapPin className="size-4" />
                      {r.city}
                    </span>
                    <span>{priceBand(r.price_band)}</span>
                    <span className="inline-flex items-center gap-1.5">
                      <Clock className="size-4" />
                      {r.open_hours} · about {r.travel_minutes} min away
                    </span>
                    <OpenBadge open={r.is_open} />
                  </div>
                  <p className="mt-4 max-w-2xl text-[0.95rem] leading-relaxed text-muted-foreground">
                    {r.description_clean}
                  </p>
                  {!r.is_open ? (
                    <p
                      role="status"
                      className="mt-4 inline-block rounded-md border border-border bg-secondary px-3 py-2 text-sm text-secondary-foreground"
                    >
                      This restaurant is closed right now and isn't taking orders. You can still
                      browse the menu.
                    </p>
                  ) : null}
                </>
              ) : (
                <div aria-hidden="true">
                  <div className="h-4 w-24 animate-pulse rounded bg-muted" />
                  <div className="mt-3 h-11 w-2/3 animate-pulse rounded bg-muted" />
                  <div className="mt-4 h-4 w-1/2 animate-pulse rounded bg-muted" />
                </div>
              )}
            </div>
            <div className="aspect-[16/10] overflow-hidden rounded-lg bg-muted">
              {r ? (
                <img
                  src={restaurantImage(r)}
                  alt={`${r.cuisine} food at ${r.name}`}
                  fetchPriority="high"
                  className="size-full object-cover"
                />
              ) : null}
            </div>
          </div>
        </div>
      </section>

      <section className="container-page pt-8" aria-labelledby="menu-heading">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <h2 id="menu-heading" className="text-3xl">
            Menu
          </h2>
          {blockedCount > 0 ? (
            <p className="text-sm text-muted-foreground">
              {blockedCount} {blockedCount === 1 ? "dish is" : "dishes are"} unavailable for your
              diet or allergens.
            </p>
          ) : null}
        </div>
        <div
          className="mt-4 flex gap-2 overflow-x-auto pb-1"
          role="tablist"
          aria-label="Menu categories"
        >
          {CATEGORIES.filter((c) => c.key === "all" || counts[c.key] > 0).map((c) => (
            <button
              key={c.key}
              type="button"
              role="tab"
              aria-selected={category === c.key}
              onClick={() => setCategory(c.key)}
              className={cn(
                "shrink-0 rounded-full border px-3.5 py-1.5 text-sm transition-colors",
                category === c.key
                  ? "border-primary bg-primary text-primary-foreground"
                  : "border-border bg-card text-muted-foreground hover:text-foreground",
              )}
            >
              {c.label} <span className="tabular-nums opacity-70">{counts[c.key]}</span>
            </button>
          ))}
        </div>

        {menu.isError ? (
          <ErrorState error={menu.error} onRetry={() => void menu.refetch()} />
        ) : menu.isPending || !r ? (
          <div className="mt-4 grid gap-x-12 md:grid-cols-2" aria-hidden="true">
            {Array.from({ length: 6 }, (_, i) => (
              <div key={i} className="flex gap-4 border-b border-border py-5">
                <div className="flex-1 space-y-2">
                  <div className="h-4 w-2/3 animate-pulse rounded bg-muted" />
                  <div className="h-4 w-1/4 animate-pulse rounded bg-muted" />
                  <div className="h-3 w-1/2 animate-pulse rounded bg-muted" />
                </div>
                <div className="size-28 animate-pulse rounded-lg bg-muted" />
              </div>
            ))}
          </div>
        ) : visible.length === 0 ? (
          <EmptyState icon={UtensilsCrossed} title="Nothing in this category">
            Try another category to see more of the menu.
          </EmptyState>
        ) : (
          <ul className="mt-2 grid gap-x-12 md:grid-cols-2 [&>li]:border-b [&>li]:border-border">
            {visible.map((dish) => (
              <DishRow key={dish.id} dish={dish} cuisine={r.cuisine} restaurantOpen={r.is_open} />
            ))}
          </ul>
        )}
      </section>

      {cartHere && cart.data ? (
        <div className="fixed inset-x-0 bottom-0 z-30 border-t border-border bg-card/95 backdrop-blur-md animate-rise">
          <div className="container-page flex items-center justify-between gap-4 py-3">
            <p className="text-sm">
              <span className="font-semibold">
                {cartCount} {cartCount === 1 ? "item" : "items"}
              </span>
              <span className="text-muted-foreground"> · {rupees(cart.data.total)}</span>
            </p>
            <Button asChild>
              <Link to="/cart">
                <ShoppingBag className="size-4" /> View cart
              </Link>
            </Button>
          </div>
        </div>
      ) : null}
    </div>
  );
}
