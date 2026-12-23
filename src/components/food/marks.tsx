import { Flame, Star } from "lucide-react";
import { cn } from "@/lib/utils";

const DIET_TEXT: Record<string, string> = {
  veg: "Vegetarian",
  egg: "Contains egg",
  nonveg: "Non-vegetarian",
};

/** The Indian food-label mark: a dot in a square, green for veg, amber for egg, red for non-veg. */
export function DietMark({ type, className }: { type: string; className?: string }) {
  const color =
    type === "veg"
      ? "border-veg text-veg"
      : type === "egg"
        ? "border-egg text-egg"
        : "border-nonveg text-nonveg";
  return (
    <span
      role="img"
      aria-label={DIET_TEXT[type] ?? type}
      title={DIET_TEXT[type] ?? type}
      className={cn(
        "inline-flex size-4 shrink-0 items-center justify-center rounded-[3px] border-[1.5px]",
        color,
        className,
      )}
    >
      <span className="size-1.5 rounded-full bg-current" />
    </span>
  );
}

export function SpiceMeter({ level, className }: { level: number; className?: string }) {
  if (level <= 0) {
    return <span className={cn("text-xs text-muted-foreground", className)}>Not spicy</span>;
  }
  return (
    <span
      className={cn("inline-flex items-center gap-0.5", className)}
      role="img"
      aria-label={`Spice level ${level} of 5`}
    >
      {[1, 2, 3, 4, 5].map((step) => (
        <Flame
          key={step}
          className={cn(
            "size-3",
            step <= level ? "fill-terracotta text-terracotta" : "text-border",
          )}
          strokeWidth={1.75}
        />
      ))}
    </span>
  );
}

export function Rating({ value, className }: { value: number; className?: string }) {
  return (
    <span
      className={cn("inline-flex items-center gap-1 text-sm font-medium tabular-nums", className)}
    >
      <Star className="size-3.5 fill-terracotta text-terracotta" strokeWidth={1.5} />
      {value.toFixed(1)}
    </span>
  );
}

export function OpenBadge({ open, className }: { open: boolean; className?: string }) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 text-xs font-medium",
        open ? "text-success" : "text-muted-foreground",
        className,
      )}
    >
      <span
        className={cn("size-1.5 rounded-full", open ? "bg-success" : "bg-muted-foreground/60")}
      />
      {open ? "Open now" : "Closed"}
    </span>
  );
}
