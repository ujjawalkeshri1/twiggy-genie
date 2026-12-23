import { Minus, Plus } from "lucide-react";
import { cn } from "@/lib/utils";

export function QuantityStepper({
  quantity,
  onChange,
  disabled,
  label,
  min = 1,
  className,
}: {
  quantity: number;
  onChange: (next: number) => void;
  disabled?: boolean;
  label: string;
  min?: number;
  className?: string;
}) {
  const button =
    "flex size-8 items-center justify-center text-primary transition-colors hover:bg-secondary disabled:pointer-events-none disabled:opacity-40";
  return (
    <div
      className={cn(
        "inline-flex items-center rounded-md border border-primary/30 bg-card",
        className,
      )}
    >
      <button
        type="button"
        className={cn(button, "rounded-l-md")}
        onClick={() => onChange(quantity - 1)}
        disabled={disabled || quantity <= min}
        aria-label={`Decrease quantity of ${label}`}
      >
        <Minus className="size-3.5" />
      </button>
      <span
        className="w-8 text-center text-sm font-semibold tabular-nums"
        aria-live="polite"
        aria-label={`Quantity of ${label}`}
      >
        {quantity}
      </span>
      <button
        type="button"
        className={cn(button, "rounded-r-md")}
        onClick={() => onChange(quantity + 1)}
        disabled={disabled || quantity >= 99}
        aria-label={`Increase quantity of ${label}`}
      >
        <Plus className="size-3.5" />
      </button>
    </div>
  );
}
