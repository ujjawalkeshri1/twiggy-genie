import { createFileRoute, Link, useNavigate } from "@tanstack/react-router";
import { ArrowRight, Flame, Search, ShieldCheck, Sparkles, Timer, Wallet } from "lucide-react";
import { useState, type FormEvent } from "react";
import { DishCard } from "@/components/food/dish-card";
import { RestaurantCard, RestaurantCardSkeleton } from "@/components/food/restaurant-card";
import { CitySelect } from "@/components/site/header";
import { ErrorState } from "@/components/site/states";
import { Button } from "@/components/ui/button";
import { DIET_LABEL, allergenLabel } from "@/lib/format";
import { HERO_IMAGE, cuisineImage } from "@/lib/images";
import { useDishes, useMeta, useRestaurants } from "@/lib/queries";
import { useSession } from "@/lib/session";

export const Route = createFileRoute("/")({
  head: () => ({
    meta: [
      { title: "Twiggy Genie — discover, choose and order food" },
      {
        name: "description",
        content:
          "Tell Genie what you feel like eating. It finds real dishes that fit your diet, allergies and budget, and orders only when you say yes.",
      },
      { property: "og:title", content: "Twiggy Genie — discover, choose and order food" },
      {
        property: "og:description",
        content:
          "An AI food companion for six Indian cities: discovery, menus, cart and ordering in one conversation.",
      },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary_large_image" },
    ],
  }),
  component: Home,
});

const PROMPTS = [
  "Spicy vegetarian dinner under ₹300",
  "Chicken biryani for two",
  "Something without peanuts, quick",
  "A dessert under ₹150",
];

function Home() {
  const { city, profile, isAuthenticated } = useSession();
  const navigate = useNavigate();
  const [ask, setAsk] = useState("");
  const [search, setSearch] = useState("");
  const meta = useMeta();
  const restaurants = useRestaurants({ city, is_open: true });
  const dishes = useDishes({ city, limit: 8 });

  const askGenie = (text: string) =>
    void navigate({ to: "/genie", search: text.trim() ? { ask: text.trim() } : {} });
  const onAsk = (event: FormEvent) => {
    event.preventDefault();
    askGenie(ask);
  };
  const onSearch = (event: FormEvent) => {
    event.preventDefault();
    void navigate({ to: "/restaurants", search: search.trim() ? { q: search.trim() } : {} });
  };

  const top = restaurants.data?.slice(0, 6) ?? [];
  const personal = isAuthenticated && profile;

  return (
    <>
      {/* Hero */}
      <section className="border-b border-border">
        <div className="container-page grid items-center gap-10 py-10 md:py-14 lg:grid-cols-[1.05fr_1fr] lg:gap-14">
          <div className="min-w-0 animate-rise">
            <p className="eyebrow">Food delivery, with a companion</p>
            <h1 className="mt-4 text-[2.6rem] leading-[1.04] sm:text-5xl lg:text-[3.6rem]">
              Say what you’re craving.{" "}
              <span className="italic text-primary">Genie handles the rest.</span>
            </h1>
            <p className="mt-5 max-w-xl text-[1.05rem] leading-relaxed text-muted-foreground">
              Twiggy Genie is your intelligent companion for discovering, choosing and ordering
              food. It respects your diet, allergies and budget, and never places an order until you
              confirm.
            </p>

            <form
              onSubmit={onAsk}
              className="mt-7 rounded-lg border border-border bg-card p-2 shadow-card"
            >
              <label htmlFor="ask-genie" className="sr-only">
                Ask Genie for a recommendation
              </label>
              <div className="flex items-center gap-2">
                <Sparkles className="ml-2 size-5 shrink-0 text-terracotta" />
                <input
                  id="ask-genie"
                  value={ask}
                  onChange={(e) => setAsk(e.target.value)}
                  placeholder="Try “spicy veg dinner under ₹300, no peanuts”"
                  className="h-11 min-w-0 flex-1 bg-transparent text-[0.95rem] outline-hidden placeholder:text-muted-foreground/80"
                />
                <Button type="submit" className="h-11 px-5">
                  Ask Genie
                </Button>
              </div>
            </form>
            <div className="mt-3 flex flex-wrap gap-2">
              {PROMPTS.map((prompt) => (
                <button
                  key={prompt}
                  type="button"
                  onClick={() => askGenie(prompt)}
                  className="rounded-full border border-border bg-background px-3 py-1.5 text-xs text-muted-foreground transition-colors hover:border-primary/40 hover:text-foreground"
                >
                  {prompt}
                </button>
              ))}
            </div>

            <div className="mt-7 flex flex-col gap-3 sm:flex-row sm:items-center">
              <form
                onSubmit={onSearch}
                className="flex h-10 shrink-0 items-center gap-2 rounded-md border border-input bg-background px-3 sm:flex-1"
              >
                <Search className="size-4 text-muted-foreground" />
                <label htmlFor="home-search" className="sr-only">
                  Search restaurants or cuisines
                </label>
                <input
                  id="home-search"
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder="Search restaurants or cuisines"
                  className="min-w-0 flex-1 bg-transparent text-sm outline-hidden placeholder:text-muted-foreground/80"
                />
              </form>
              <CitySelect className="h-10 w-full gap-2 sm:w-44" />
            </div>
          </div>

          <div className="relative min-w-0 animate-fade">
            <div className="aspect-[4/3] overflow-hidden rounded-lg bg-muted lg:aspect-[5/5.2]">
              <img
                src={HERO_IMAGE}
                alt="A shared Indian dinner table with biryani, dosa and curries"
                fetchPriority="high"
                className="size-full object-cover"
              />
            </div>
            <div className="absolute -bottom-5 left-4 right-4 rounded-lg border border-border bg-card p-4 shadow-card sm:left-auto sm:right-6 sm:w-72">
              <p className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-terracotta">
                <ShieldCheck className="size-4" /> Safe by design
              </p>
              <p className="mt-1.5 text-sm leading-relaxed text-muted-foreground">
                Dishes with your allergens are blocked on the server, not just hidden on screen.
              </p>
            </div>
          </div>
        </div>
      </section>

      {/* Quick filters */}
      <section className="container-page pt-14" aria-labelledby="trending-heading">
        <h2 id="trending-heading" className="sr-only">
          Trending ways to browse
        </h2>
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          {[
            { icon: Timer, label: "Here in 30 minutes", search: { eta: 30 } },
            { icon: Wallet, label: "Meals under ₹200", search: { price: 200 } },
            { icon: Flame, label: "Top rated, 4.5+", search: { rating: 4.5 } },
            { icon: ShieldCheck, label: "Vegetarian kitchens", search: { diet: "veg" } },
          ].map(({ icon: Icon, label, search: params }) => (
            <Link
              key={label}
              to="/restaurants"
              search={params}
              className="group flex items-center gap-3 rounded-lg border border-border bg-card px-4 py-3.5 transition-colors hover:border-primary/40"
            >
              <span className="flex size-9 shrink-0 items-center justify-center rounded-full bg-secondary text-primary">
                <Icon className="size-4" strokeWidth={1.75} />
              </span>
              <span className="text-sm font-medium leading-tight">{label}</span>
            </Link>
          ))}
        </div>
      </section>

      {/* Cuisines */}
      <section className="container-page pt-16" aria-labelledby="cuisines-heading">
        <div className="flex items-end justify-between gap-4">
          <div>
            <p className="eyebrow">Popular cuisines</p>
            <h2 id="cuisines-heading" className="mt-2 text-3xl">
              What are you in the mood for?
            </h2>
          </div>
          <Link
            to="/restaurants"
            className="hidden items-center gap-1 text-sm font-medium text-primary hover:underline sm:inline-flex"
          >
            All restaurants <ArrowRight className="size-4" />
          </Link>
        </div>
        {meta.isError ? (
          <ErrorState error={meta.error} onRetry={() => void meta.refetch()} className="py-10" />
        ) : (
          <div className="mt-6 grid grid-cols-2 gap-3 sm:grid-cols-4">
            {(meta.data?.cuisines ?? Array.from({ length: 8 }, () => null)).map((cuisine, index) =>
              cuisine ? (
                <Link
                  key={cuisine.name}
                  to="/restaurants"
                  search={{ cuisine: cuisine.name }}
                  className="group relative block aspect-[4/3] overflow-hidden rounded-lg bg-muted"
                >
                  <img
                    src={cuisineImage(cuisine.name)}
                    alt=""
                    loading="lazy"
                    className="size-full object-cover transition-transform duration-500 ease-out group-hover:scale-[1.05]"
                  />
                  <span className="absolute inset-x-0 bottom-0 bg-linear-to-t from-forest-deep/85 to-transparent px-4 pb-3 pt-10">
                    <span className="block font-display text-xl text-forest-deep-foreground">
                      {cuisine.name}
                    </span>
                    <span className="text-xs text-forest-deep-foreground/75">
                      {cuisine.restaurants} restaurants
                    </span>
                  </span>
                </Link>
              ) : (
                <div key={index} className="aspect-[4/3] animate-pulse rounded-lg bg-muted" />
              ),
            )}
          </div>
        )}
      </section>

      {/* Featured restaurants */}
      <section className="container-page pt-16" aria-labelledby="featured-heading">
        <div className="flex items-end justify-between gap-4">
          <div>
            <p className="eyebrow">Featured in {city}</p>
            <h2 id="featured-heading" className="mt-2 text-3xl">
              {personal ? "Top rated kitchens that suit you" : "Top rated and open now"}
            </h2>
          </div>
          <Link
            to="/restaurants"
            className="inline-flex shrink-0 items-center gap-1 text-sm font-medium text-primary hover:underline"
          >
            See all <ArrowRight className="size-4" />
          </Link>
        </div>
        {restaurants.isError ? (
          <ErrorState
            error={restaurants.error}
            onRetry={() => void restaurants.refetch()}
            className="py-10"
          />
        ) : (
          <div className="mt-6 grid gap-x-6 gap-y-9 sm:grid-cols-2 lg:grid-cols-3">
            {restaurants.isPending
              ? Array.from({ length: 6 }, (_, i) => <RestaurantCardSkeleton key={i} />)
              : top.map((restaurant) => (
                  <RestaurantCard key={restaurant.id} restaurant={restaurant} />
                ))}
          </div>
        )}
        {restaurants.isSuccess && top.length === 0 ? (
          <p className="mt-6 text-sm text-muted-foreground">
            No open restaurants in {city} match your profile right now.
          </p>
        ) : null}
      </section>

      {/* Recommended dishes */}
      <section className="container-page pt-16" aria-labelledby="dishes-heading">
        <p className="eyebrow">{personal ? "Chosen for you" : "Recommended dishes"}</p>
        <h2 id="dishes-heading" className="mt-2 text-3xl">
          {personal
            ? `Highly rated and right for your ${DIET_LABEL[profile.diet]?.toLowerCase() ?? profile.diet} table`
            : `Best-loved dishes in ${city}`}
        </h2>
        {personal ? (
          <p className="mt-2 text-sm text-muted-foreground">
            Filtered by the server for your profile
            {profile.allergens.length
              ? `: no ${profile.allergens.map((a) => allergenLabel(a).toLowerCase()).join(", ")}`
              : ""}
            {profile.budget != null ? `, within your ₹${profile.budget} budget where possible` : ""}
            .
          </p>
        ) : (
          <p className="mt-2 text-sm text-muted-foreground">
            <Link to="/signup" className="font-medium text-primary underline underline-offset-4">
              Create an account
            </Link>{" "}
            to see only dishes that fit your diet and allergies.
          </p>
        )}
        {dishes.isError ? (
          <ErrorState
            error={dishes.error}
            onRetry={() => void dishes.refetch()}
            className="py-10"
          />
        ) : (
          <div className="mt-6 grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
            {dishes.isPending
              ? Array.from({ length: 4 }, (_, i) => (
                  <div key={i} className="h-80 animate-pulse rounded-lg bg-muted" />
                ))
              : dishes.data.map((dish) => <DishCard key={dish.id} dish={dish} />)}
          </div>
        )}
      </section>

      {/* How Genie works */}
      <section className="container-page pt-20" aria-labelledby="how-heading">
        <div className="rounded-lg bg-forest-deep px-6 py-12 text-forest-deep-foreground md:px-12">
          <p className="eyebrow">How Genie works</p>
          <h2 id="how-heading" className="mt-2 max-w-xl text-3xl">
            One conversation, from craving to doorstep
          </h2>
          <ol className="mt-9 grid gap-8 md:grid-cols-3">
            {[
              [
                "Ask in your own words",
                "“Something spicy under ₹300 that arrives in 30 minutes, no peanuts.” Genie works out the rest and asks when it isn’t sure.",
              ],
              [
                "See real options",
                "Every dish, price and delivery time comes from the live menu. You can watch each step Genie takes.",
              ],
              [
                "Confirm, then relax",
                "Nothing is ordered until you say yes. Larger orders are checked twice. Then track it to your door.",
              ],
            ].map(([title, body], index) => (
              <li key={title}>
                <span className="font-display text-4xl italic text-terracotta">{index + 1}</span>
                <h3 className="mt-2 text-xl text-forest-deep-foreground">{title}</h3>
                <p className="mt-2 text-sm leading-relaxed text-forest-deep-foreground/70">
                  {body}
                </p>
              </li>
            ))}
          </ol>
          <Button
            asChild
            className="mt-10 bg-terracotta text-terracotta-foreground hover:bg-terracotta/90"
          >
            <Link to="/genie">
              Start a conversation <ArrowRight className="size-4" />
            </Link>
          </Button>
        </div>
      </section>
    </>
  );
}
