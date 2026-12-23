import { Link, useNavigate } from "@tanstack/react-router";
import { LogOut, MapPin, Menu, ReceiptText, ShoppingBag, Sparkles, UserRound } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Sheet, SheetContent, SheetHeader, SheetTitle, SheetTrigger } from "@/components/ui/sheet";
import { errorMessage } from "@/lib/api";
import { useCart, useMeta } from "@/lib/queries";
import { useSession } from "@/lib/session";
import { Wordmark } from "./logo";

const NAV = [
  { to: "/", label: "Discover" },
  { to: "/restaurants", label: "Restaurants" },
  { to: "/genie", label: "Ask Genie" },
  { to: "/orders", label: "Orders" },
] as const;

const navClass =
  "relative py-1 text-sm font-medium text-muted-foreground transition-colors hover:text-foreground data-[status=active]:text-foreground data-[status=active]:after:absolute data-[status=active]:after:inset-x-0 data-[status=active]:after:-bottom-[1.30rem] data-[status=active]:after:h-0.5 data-[status=active]:after:bg-terracotta";

export function CitySelect({ className }: { className?: string }) {
  const { city, setCity, ready } = useSession();
  const meta = useMeta();
  const cities = meta.data?.cities ?? [city];
  return (
    <Select
      value={ready ? city : ""}
      onValueChange={(next) => {
        setCity(next).catch((error: unknown) =>
          toast.error("Couldn't change city", { description: errorMessage(error) }),
        );
      }}
    >
      <SelectTrigger
        className={
          className ??
          "h-9 w-auto gap-2 border-transparent bg-transparent px-2 shadow-none hover:bg-secondary"
        }
        aria-label="Delivery city"
      >
        <MapPin className="size-4 text-terracotta" />
        <SelectValue placeholder="City" />
      </SelectTrigger>
      <SelectContent>
        {cities.map((name) => (
          <SelectItem key={name} value={name}>
            {name}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}

export function SiteHeader() {
  const { ready, isAuthenticated, profile, logout } = useSession();
  const cart = useCart();
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const count = cart.data?.items.reduce((sum, item) => sum + item.quantity, 0) ?? 0;

  const signOut = () => {
    logout();
    toast.success("You're signed out");
    void navigate({ to: "/" });
  };

  return (
    <header className="sticky top-0 z-40 border-b border-border bg-background/92 backdrop-blur-md">
      <div className="container-page flex h-16 items-center gap-4">
        <Sheet open={open} onOpenChange={setOpen}>
          <SheetTrigger asChild>
            <Button variant="ghost" size="icon" className="lg:hidden" aria-label="Open menu">
              <Menu className="size-5" />
            </Button>
          </SheetTrigger>
          <SheetContent side="left" className="w-72">
            <SheetHeader>
              <SheetTitle className="text-left">
                <Wordmark />
              </SheetTitle>
            </SheetHeader>
            <nav className="mt-6 flex flex-col px-4" aria-label="Main">
              {NAV.map((item) => (
                <Link
                  key={item.to}
                  to={item.to}
                  onClick={() => setOpen(false)}
                  activeOptions={{ exact: item.to === "/" }}
                  className="border-b border-border py-3.5 font-display text-xl text-foreground data-[status=active]:text-terracotta"
                >
                  {item.label}
                </Link>
              ))}
              <Link
                to="/account"
                onClick={() => setOpen(false)}
                className="border-b border-border py-3.5 font-display text-xl"
              >
                Account
              </Link>
            </nav>
          </SheetContent>
        </Sheet>

        <Link to="/" aria-label="Twiggy Genie home" className="shrink-0">
          <Wordmark />
        </Link>

        <nav className="ml-8 hidden items-center gap-7 lg:flex" aria-label="Main">
          {NAV.map((item) => (
            <Link
              key={item.to}
              to={item.to}
              activeOptions={{ exact: item.to === "/" }}
              className={navClass}
            >
              {item.label === "Ask Genie" ? (
                <span className="inline-flex items-center gap-1.5">
                  <Sparkles className="size-3.5 text-terracotta" />
                  {item.label}
                </span>
              ) : (
                item.label
              )}
            </Link>
          ))}
        </nav>

        <div className="ml-auto flex items-center gap-1">
          <div className="hidden sm:block">
            <CitySelect />
          </div>
          <Button
            asChild
            variant="ghost"
            size="icon"
            className="relative"
            aria-label={`Cart, ${count} items`}
          >
            <Link to="/cart">
              <ShoppingBag className="size-5" strokeWidth={1.75} />
              {count > 0 ? (
                <span className="absolute -right-0.5 -top-0.5 flex min-w-4.5 items-center justify-center rounded-full bg-terracotta px-1 text-[0.65rem] font-semibold leading-4.5 text-terracotta-foreground">
                  {count}
                </span>
              ) : null}
            </Link>
          </Button>
          {!ready ? (
            <span className="h-9 w-20" />
          ) : isAuthenticated ? (
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button variant="ghost" size="sm" className="gap-2" aria-label="Account menu">
                  <span className="flex size-7 items-center justify-center rounded-full bg-primary text-xs font-semibold text-primary-foreground">
                    {(profile?.name ?? "G").slice(0, 1).toUpperCase()}
                  </span>
                  <span className="hidden max-w-28 truncate lg:inline">
                    {profile?.name ?? "Account"}
                  </span>
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end" className="w-52">
                <DropdownMenuLabel className="truncate font-normal text-muted-foreground">
                  {profile?.email ?? "Evaluation account"}
                </DropdownMenuLabel>
                <DropdownMenuSeparator />
                <DropdownMenuItem asChild>
                  <Link to="/account">
                    <UserRound className="size-4" /> Profile & preferences
                  </Link>
                </DropdownMenuItem>
                <DropdownMenuItem asChild>
                  <Link to="/orders">
                    <ReceiptText className="size-4" /> Your orders
                  </Link>
                </DropdownMenuItem>
                <DropdownMenuSeparator />
                <DropdownMenuItem onSelect={signOut}>
                  <LogOut className="size-4" /> Sign out
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          ) : (
            <Button asChild size="sm" className="ml-1">
              <Link to="/login">Sign in</Link>
            </Button>
          )}
        </div>
      </div>
    </header>
  );
}
