import { Eye, EyeOff } from "lucide-react";
import { forwardRef, useState, type InputHTMLAttributes, type ReactNode } from "react";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { DIETS } from "@/lib/api";
import { DIET_LABEL, allergenLabel } from "@/lib/format";
import { cn } from "@/lib/utils";

export function Field({
  id,
  label,
  error,
  hint,
  children,
}: {
  id: string;
  label: string;
  error?: string | undefined;
  hint?: string;
  children: ReactNode;
}) {
  return (
    <div>
      <Label htmlFor={id} className="text-sm">
        {label}
      </Label>
      <div className="mt-1.5">{children}</div>
      {error ? (
        <p id={`${id}-error`} role="alert" className="mt-1.5 text-xs font-medium text-destructive">
          {error}
        </p>
      ) : hint ? (
        <p className="mt-1.5 text-xs text-muted-foreground">{hint}</p>
      ) : null}
    </div>
  );
}

export const PasswordInput = forwardRef<HTMLInputElement, InputHTMLAttributes<HTMLInputElement>>(
  function PasswordInput({ className, ...props }, ref) {
    const [visible, setVisible] = useState(false);
    return (
      <div className="relative">
        <Input
          ref={ref}
          type={visible ? "text" : "password"}
          className={cn("h-10 pr-10", className)}
          {...props}
        />
        <button
          type="button"
          onClick={() => setVisible((v) => !v)}
          aria-label={visible ? "Hide password" : "Show password"}
          aria-pressed={visible}
          className="absolute inset-y-0 right-0 flex w-10 items-center justify-center text-muted-foreground hover:text-foreground"
        >
          {visible ? <EyeOff className="size-4" /> : <Eye className="size-4" />}
        </button>
      </div>
    );
  },
);

export function DietPicker({
  value,
  onChange,
}: {
  value: string;
  onChange: (diet: string) => void;
}) {
  return (
    <div role="radiogroup" aria-label="Diet" className="grid grid-cols-2 gap-2 sm:grid-cols-4">
      {DIETS.map((diet) => (
        <button
          key={diet}
          type="button"
          role="radio"
          aria-checked={value === diet}
          onClick={() => onChange(diet)}
          className={cn(
            "rounded-md border px-3 py-2 text-sm transition-colors",
            value === diet
              ? "border-primary bg-primary text-primary-foreground"
              : "border-input bg-background hover:border-primary/40",
          )}
        >
          {DIET_LABEL[diet]}
        </button>
      ))}
    </div>
  );
}

export function AllergenPicker({
  options,
  value,
  onChange,
}: {
  options: string[];
  value: string[];
  onChange: (next: string[]) => void;
}) {
  if (options.length === 0) {
    return (
      <p className="text-sm text-muted-foreground">Allergen options load from the Twiggy server.</p>
    );
  }
  return (
    <div className="grid grid-cols-2 gap-x-4 gap-y-2.5 sm:grid-cols-4">
      {options.map((allergen) => {
        const id = `allergen-${allergen}`;
        const checked = value.includes(allergen);
        return (
          <div key={allergen} className="flex items-center gap-2">
            <Checkbox
              id={id}
              checked={checked}
              onCheckedChange={(next) =>
                onChange(next === true ? [...value, allergen] : value.filter((a) => a !== allergen))
              }
            />
            <Label htmlFor={id} className="text-sm font-normal">
              {allergenLabel(allergen)}
            </Label>
          </div>
        );
      })}
    </div>
  );
}
