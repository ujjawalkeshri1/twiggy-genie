import { Link } from "@tanstack/react-router";
import { useHealth } from "@/lib/queries";
import { Wordmark } from "./logo";

export function SiteFooter() {
  const health = useHealth();
  return (
    <footer className="mt-20 bg-forest-deep text-forest-deep-foreground">
      <div className="container-page grid gap-10 py-12 md:grid-cols-[1.4fr_1fr_1fr]">
        <div>
          <Wordmark inverted />
          <p className="mt-4 max-w-sm text-sm leading-relaxed text-forest-deep-foreground/70">
            Your intelligent companion for discovering, choosing and ordering food across Bengaluru,
            Mumbai, Delhi, Hyderabad, Chennai and Pune.
          </p>
        </div>
        <nav aria-label="Explore" className="text-sm">
          <p className="font-semibold tracking-wide">Explore</p>
          <ul className="mt-3 space-y-2 text-forest-deep-foreground/75">
            <li>
              <Link to="/restaurants" className="hover:text-forest-deep-foreground">
                Restaurants
              </Link>
            </li>
            <li>
              <Link to="/genie" className="hover:text-forest-deep-foreground">
                Ask Genie
              </Link>
            </li>
            <li>
              <Link to="/orders" className="hover:text-forest-deep-foreground">
                Track an order
              </Link>
            </li>
          </ul>
        </nav>
        <nav aria-label="Account" className="text-sm">
          <p className="font-semibold tracking-wide">Account</p>
          <ul className="mt-3 space-y-2 text-forest-deep-foreground/75">
            <li>
              <Link to="/account" className="hover:text-forest-deep-foreground">
                Profile & preferences
              </Link>
            </li>
            <li>
              <Link to="/cart" className="hover:text-forest-deep-foreground">
                Cart
              </Link>
            </li>
            <li>
              <Link to="/connection" className="hover:text-forest-deep-foreground">
                Connection settings
              </Link>
            </li>
          </ul>
        </nav>
      </div>
      <div className="border-t border-forest-deep-foreground/15">
        <div className="container-page flex flex-wrap items-center justify-between gap-2 py-4 text-xs text-forest-deep-foreground/60">
          <span>Twiggy Genie. Order tracking is simulated; no real food is delivered.</span>
          <span className="inline-flex items-center gap-2">
            <span
              className={`size-1.5 rounded-full ${health.isSuccess ? "bg-veg" : health.isError ? "bg-nonveg" : "bg-forest-deep-foreground/40"}`}
            />
            {health.isSuccess
              ? "Kitchen server online"
              : health.isError
                ? "Kitchen server offline"
                : "Checking server"}
          </span>
        </div>
      </div>
    </footer>
  );
}
