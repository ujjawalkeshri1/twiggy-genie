import { Link } from "@tanstack/react-router";
import { Clock } from "lucide-react";
import type { Restaurant } from "@/lib/api";
import { priceBand, rupees } from "@/lib/format";
import { restaurantImage } from "@/lib/images";
import { cn } from "@/lib/utils";
import { OpenBadge, Rating } from "./marks";

export function RestaurantCard({
  restaurant,
  priority = false,
}: {
  restaurant: Restaurant;
  priority?: boolean;
}) {
  return (
    <Link
      to="/restaurants/$restaurantId"
      params={{ restaurantId: restaurant.id }}
      className="group block rounded-lg outline-hidden focus-visible:ring-3 focus-visible:ring-ring/50"
      data-testid="restaurant-card"
    >
      <div className="relative aspect-[4/3] overflow-hidden rounded-lg bg-muted">
        <img
          src={restaurantImage(restaurant)}
          alt={`${restaurant.cuisine} food at ${restaurant.name}`}
          loading={priority ? "eager" : "lazy"}
          className={cn(
            "size-full object-cover transition-transform duration-500 ease-out group-hover:scale-[1.04]",
            !restaurant.is_open && "opacity-60 grayscale-[0.6]",
          )}
        />
        {!restaurant.is_open ? (
          <span className="absolute left-3 top-3 rounded-sm bg-foreground/85 px-2 py-1 text-[0.7rem] font-semibold uppercase tracking-wider text-background">
            Closed
          </span>
        ) : restaurant.eta_minutes ? (
          <span className="absolute bottom-3 left-3 inline-flex items-center gap-1 rounded-sm bg-background/95 px-2 py-1 text-xs font-medium text-foreground">
            <Clock className="size-3" /> {restaurant.eta_minutes} min
          </span>
        ) : null}
      </div>
      <div className="pt-3.5">
        <div className="flex items-start justify-between gap-3">
          <h3 className="truncate text-xl leading-snug group-hover:text-primary">
            {restaurant.name}
          </h3>
          <Rating value={restaurant.rating} className="mt-1 shrink-0" />
        </div>
        <p className="mt-0.5 truncate text-sm text-muted-foreground">
          {restaurant.cuisine} · {restaurant.city} · {priceBand(restaurant.price_band)}
        </p>
        <div className="mt-2 flex items-center justify-between gap-3 text-xs text-muted-foreground">
          <OpenBadge open={restaurant.is_open} />
          {restaurant.min_price != null ? <span>From {rupees(restaurant.min_price)}</span> : null}
        </div>
      </div>
    </Link>
  );
}

export function RestaurantCardSkeleton() {
  return (
    <div aria-hidden="true">
      <div className="aspect-[4/3] animate-pulse rounded-lg bg-muted" />
      <div className="mt-4 h-5 w-2/3 animate-pulse rounded bg-muted" />
      <div className="mt-2 h-4 w-1/2 animate-pulse rounded bg-muted" />
    </div>
  );
}
