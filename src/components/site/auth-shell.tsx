import type { ReactNode } from "react";
import { AUTH_IMAGE } from "@/lib/images";

export function AuthShell({
  eyebrow,
  title,
  subtitle,
  children,
}: {
  eyebrow: string;
  title: string;
  subtitle: ReactNode;
  children: ReactNode;
}) {
  return (
    <div className="container-page py-10 md:py-14">
      <div className="mx-auto grid max-w-5xl overflow-hidden rounded-lg border border-border bg-card shadow-card md:grid-cols-[1fr_0.85fr]">
        <div className="p-7 sm:p-10">
          <p className="eyebrow">{eyebrow}</p>
          <h1 className="mt-2 text-3xl md:text-4xl">{title}</h1>
          <p className="mt-2 text-sm text-muted-foreground">{subtitle}</p>
          <div className="mt-7">{children}</div>
        </div>
        <div className="relative hidden md:block">
          <img src={AUTH_IMAGE} alt="" className="absolute inset-0 size-full object-cover" />
          <div className="absolute inset-x-0 bottom-0 bg-linear-to-t from-forest-deep/90 to-transparent p-8 pt-24">
            <p className="font-display text-2xl italic leading-snug text-forest-deep-foreground">
              “Order something spicy under ₹300, no peanuts.”
            </p>
            <p className="mt-2 text-sm text-forest-deep-foreground/75">
              Genie remembers your diet and allergies, so you never have to repeat them.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
