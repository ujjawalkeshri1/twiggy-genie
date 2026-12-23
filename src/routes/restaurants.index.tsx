import { createFileRoute } from "@tanstack/react-router";
import { Search, SlidersHorizontal, UtensilsCrossed, X } from "lucide-react";
import { useEffect, useState } from "react";
import { z } from "zod";
import { RestaurantCard, RestaurantCardSkeleton } from "@/components/food/restaurant-card";
import { CitySelect } from "@/components/site/header";
import { EmptyState, ErrorState, PageHeader } from "@/components/site/states";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";
import { DIET_LABEL } from "@/lib/format";
import { useMeta, useRestaurants } from "@/lib/queries";
import { useSession } from "@/lib/session";

const searchSchema = z.object({
  q: z.string().optional(),
  cuisine: z.string().optional(),
  diet: z.string().optional(),
  open: z.boolean().optional(),
  rating: z.number().optional(),
  eta: z.number().optional(),
  price: z.number().optional(),
});

export const Route = createFileRoute("/restaurants/")({
  validateSearch: searchSchema,
  head: () => ({
    meta: [
      { title: "Restaurants near you — Twiggy Genie" },
      {
        name: "description",
        content: "Browse restaurants by city, cuisine, diet, rating, price and delivery time.",
      },
      { property: "og:title", content: "Restaurants near you — Twiggy Genie" },
      {
        property: "og:description",
        content: "Browse restaurants by city, cuisine, diet, rating, price and delivery time.",
      },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary_large_image" },
    ],
  }),
  component: RestaurantsPage,
});

const ANY = "any";

function RestaurantsPage() {
  const search = Route.useSearch();
  const navigate = Route.useNavigate();
  const { city, profile } = useSession();
  const meta = useMeta();
  const [text, setText] = useState(search.q ?? "");

  useEffect(() => setText(search.q ?? ""), [search.q]);
  // Debounced search-as-you-type, kept in the URL so results are shareable.
  useEffect(() => {
    const handle = setTimeout(() => {
      const next = text.trim();
      if (next !== (search.q ?? "")) {
        void navigate({
          to: ".",
          search: (prev) => ({ ...prev, q: next || undefined }),
          replace: true,
        });
      }
    }, 300);
    return () => clearTimeout(handle);
  }, [text, search.q, navigate]);

  const restaurants = useRestaurants({
    city,
    q: search.q,
    cuisine: search.cuisine,
    dietary: search.diet,
    is_open: search.open ? true : undefined,
    min_rating: search.rating,
    max_eta_minutes: search.eta,
    max_price: search.price,
  });

  const set = (patch: Partial<z.infer<typeof searchSchema>>) =>
    void navigate({ to: ".", search: (prev) => ({ ...prev, ...patch }), replace: true });
  const activeCount = [
    search.cuisine,
    search.diet,
    search.open,
    search.rating,
    search.eta,
    search.price,
  ].filter(Boolean).length;
  const clear = () => {
    setText("");
    void navigate({ to: ".", search: {}, replace: true });
  };

  return (
    <>
      <PageHeader eyebrow={`Delivering in ${city}`} title="Restaurants">
        {profile
          ? `Showing kitchens with dishes that fit your ${DIET_LABEL[profile.diet]?.toLowerCase() ?? profile.diet} profile${profile.allergens.length ? " and avoid your allergens" : ""}.`
          : "Every restaurant, rating and delivery time here comes live from the Twiggy catalogue."}
      </PageHeader>

      <div className="container-page py-8">
        <div className="rounded-lg border border-border bg-card p-4">
          <div className="flex flex-col gap-3 md:flex-row">
            <div className="flex h-10 flex-1 items-center gap-2 rounded-md border border-input bg-background px-3">
              <Search className="size-4 text-muted-foreground" />
              <label htmlFor="restaurant-search" className="sr-only">
                Search restaurants
              </label>
              <input
                id="restaurant-search"
                value={text}
                onChange={(e) => setText(e.target.value)}
                placeholder="Search by restaurant or cuisine"
                className="min-w-0 flex-1 bg-transparent text-sm outline-hidden placeholder:text-muted-foreground/80"
              />
              {text ? (
                <button
                  type="button"
                  onClick={() => setText("")}
                  aria-label="Clear search"
                  className="text-muted-foreground hover:text-foreground"
                >
                  <X className="size-4" />
                </button>
              ) : null}
            </div>
            <CitySelect className="h-10 w-full gap-2 md:w-44" />
          </div>

          <div className="mt-4 grid grid-cols-2 gap-3 border-t border-border pt-4 md:grid-cols-5">
            <FilterSelect
              label="Cuisine"
              value={search.cuisine ?? ANY}
              onChange={(v) => set({ cuisine: v === ANY ? undefined : v })}
              options={[
                [ANY, "All cuisines"],
                ...(meta.data?.cuisines ?? []).map((c): [string, string] => [c.name, c.name]),
              ]}
            />
            <FilterSelect
              label="Diet"
              value={search.diet ?? ANY}
              onChange={(v) => set({ diet: v === ANY ? undefined : v })}
              options={[
                [ANY, "Any diet"],
                ["veg", "Vegetarian"],
                ["jain", "Jain-friendly"],
                ["eggetarian", "Eggetarian"],
              ]}
            />
            <FilterSelect
              label="Rating"
              value={search.rating ? String(search.rating) : ANY}
              onChange={(v) => set({ rating: v === ANY ? undefined : Number(v) })}
              options={[
                [ANY, "Any rating"],
                ["4.5", "4.5 and above"],
                ["4", "4.0 and above"],
                ["3.5", "3.5 and above"],
              ]}
            />
            <FilterSelect
              label="Delivery time"
              value={search.eta ? String(search.eta) : ANY}
              onChange={(v) => set({ eta: v === ANY ? undefined : Number(v) })}
              options={[
                [ANY, "Any time"],
                ["20", "Within 20 min"],
                ["30", "Within 30 min"],
                ["45", "Within 45 min"],
              ]}
            />
            <FilterSelect
              label="Dish price"
              value={search.price ? String(search.price) : ANY}
              onChange={(v) => set({ price: v === ANY ? undefined : Number(v) })}
              options={[
                [ANY, "Any price"],
                ["150", "Under ₹150"],
                ["200", "Under ₹200"],
                ["300", "Under ₹300"],
              ]}
            />
          </div>

          <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2.5">
              <Switch
                id="open-only"
                checked={Boolean(search.open)}
                onCheckedChange={(checked) => set({ open: checked ? true : undefined })}
              />
              <Label htmlFor="open-only" className="text-sm font-normal">
                Open now only
              </Label>
            </div>
            {activeCount > 0 || search.q ? (
              <Button variant="ghost" size="sm" onClick={clear}>
                <X className="size-3.5" /> Clear filters
              </Button>
            ) : (
              <span className="inline-flex items-center gap-1.5 text-xs text-muted-foreground">
                <SlidersHorizontal className="size-3.5" /> Filters apply instantly
              </span>
            )}
          </div>
        </div>

        <p className="mt-6 text-sm text-muted-foreground" aria-live="polite">
          {restaurants.isSuccess
            ? `${restaurants.data.length} ${restaurants.data.length === 1 ? "restaurant" : "restaurants"} in ${city}`
            : restaurants.isPending
              ? "Finding restaurants"
              : ""}
        </p>

        {restaurants.isError ? (
          <ErrorState error={restaurants.error} onRetry={() => void restaurants.refetch()} />
        ) : restaurants.isPending ? (
          <div className="mt-5 grid gap-x-6 gap-y-9 sm:grid-cols-2 lg:grid-cols-3">
            {Array.from({ length: 9 }, (_, i) => (
              <RestaurantCardSkeleton key={i} />
            ))}
          </div>
        ) : restaurants.data.length === 0 ? (
          <EmptyState
            icon={UtensilsCrossed}
            title="No restaurants match"
            action={<Button onClick={clear}>Clear filters</Button>}
          >
            Nothing in {city} fits those filters{profile ? " and your profile" : ""}. Try widening
            the delivery time or price, or pick another city.
          </EmptyState>
        ) : (
          <div
            className={`mt-5 grid gap-x-6 gap-y-9 sm:grid-cols-2 lg:grid-cols-3 ${restaurants.isPlaceholderData ? "opacity-60" : ""} transition-opacity`}
          >
            {restaurants.data.map((restaurant, index) => (
              <RestaurantCard key={restaurant.id} restaurant={restaurant} priority={index < 3} />
            ))}
          </div>
        )}
      </div>
    </>
  );
}

function FilterSelect({
  label,
  value,
  onChange,
  options,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  options: [string, string][];
}) {
  return (
    <div>
      <span className="mb-1 block text-xs font-medium text-muted-foreground">{label}</span>
      <Select value={value} onValueChange={onChange}>
        <SelectTrigger className="h-9 w-full bg-background" aria-label={label}>
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          {options.map(([key, text]) => (
            <SelectItem key={key} value={key}>
              {text}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    </div>
  );
}
