import { cn } from "@/lib/utils";

/** The Twiggy mark: a sprouting twig, with the terracotta leaf as the "genie" spark. */
export function LogoMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 64 64" className={cn("size-8", className)} aria-hidden="true">
      <rect width="64" height="64" rx="14" className="fill-primary" />
      <path
        d="M32 50V25"
        className="stroke-primary-foreground"
        strokeWidth="3.5"
        strokeLinecap="round"
      />
      <path d="M32 34c-9 0-13-5-13-12 8 0 13 4 13 12Z" className="fill-primary-foreground" />
      <path d="M32 28c7 0 11-4 11-11-7 0-11 4-11 11Z" className="fill-terracotta" />
      <circle cx="32" cy="15" r="2.6" className="fill-primary-foreground" />
    </svg>
  );
}

export function Wordmark({
  className,
  inverted = false,
}: {
  className?: string;
  inverted?: boolean;
}) {
  return (
    <span className={cn("inline-flex items-center gap-2.5", className)}>
      <LogoMark />
      <span
        className={cn(
          "font-display text-[1.35rem] leading-none tracking-tight",
          inverted ? "text-forest-deep-foreground" : "text-foreground",
        )}
      >
        Twiggy <span className="italic text-terracotta">Genie</span>
      </span>
    </span>
  );
}
