import { zodResolver } from "@hookform/resolvers/zod";
import { createFileRoute, Link, useRouter } from "@tanstack/react-router";
import { Check, Loader2 } from "lucide-react";
import { useEffect, useState } from "react";
import { Controller, useForm } from "react-hook-form";
import { toast } from "sonner";
import { z } from "zod";
import { AuthShell } from "@/components/site/auth-shell";
import { AllergenPicker, DietPicker, Field, PasswordInput } from "@/components/site/form-bits";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { ApiError, errorMessage } from "@/lib/api";
import { useMeta } from "@/lib/queries";
import { safeRedirect } from "@/lib/redirect";
import { useSession } from "@/lib/session";
import { cn } from "@/lib/utils";

export const Route = createFileRoute("/signup")({
  validateSearch: z.object({ redirect: z.string().optional() }),
  head: () => ({
    meta: [
      { title: "Create your account — Twiggy Genie" },
      {
        name: "description",
        content:
          "Tell Twiggy Genie your city, diet and allergies once, and every recommendation will fit.",
      },
      { property: "og:title", content: "Create your account — Twiggy Genie" },
      {
        property: "og:description",
        content: "Set your city, diet and allergies once, and every recommendation will fit.",
      },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary" },
    ],
  }),
  component: SignupPage,
});

const RULES = [
  { label: "At least 8 characters", test: (p: string) => p.length >= 8 },
  { label: "Contains a letter", test: (p: string) => /[A-Za-z]/.test(p) },
  { label: "Contains a number", test: (p: string) => /\d/.test(p) },
];

const schema = z.object({
  name: z.string().trim().min(1, "Enter your name").max(80, "Name is too long"),
  email: z.string().trim().min(1, "Enter your email").email("Enter a valid email address").max(254),
  password: z
    .string()
    .min(8, "Use at least 8 characters")
    .max(128, "Password is too long")
    .regex(/[A-Za-z]/, "Include at least one letter")
    .regex(/\d/, "Include at least one number"),
  city: z.string().min(1, "Choose your city"),
  address: z.string().trim().max(300, "Address is too long"),
  diet: z.string().min(1),
  allergens: z.array(z.string()),
  budget: z
    .string()
    .trim()
    .regex(/^\d{0,6}$/, "Enter a whole number of rupees"),
});
type Values = z.infer<typeof schema>;

function SignupPage() {
  const { redirect } = Route.useSearch();
  const { signup, isAuthenticated, ready, city } = useSession();
  const router = useRouter();
  const meta = useMeta();
  const [formError, setFormError] = useState<string | null>(null);
  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: {
      name: "",
      email: "",
      password: "",
      city,
      address: "",
      diet: "veg",
      allergens: [],
      budget: "",
    },
  });
  const { errors, isSubmitting } = form.formState;
  const password = form.watch("password");

  useEffect(() => {
    if (ready && isAuthenticated) router.history.replace(safeRedirect(redirect));
  }, [ready, isAuthenticated, redirect, router]);

  const onSubmit = form.handleSubmit(async (values) => {
    setFormError(null);
    try {
      await signup({
        email: values.email,
        password: values.password,
        profile: {
          name: values.name,
          city: values.city,
          diet: values.diet,
          allergens: values.allergens,
          ...(values.address ? { address: values.address } : {}),
          ...(values.budget ? { budget: Number(values.budget) } : {}),
        },
      });
      toast.success("Your account is ready", {
        description: "Recommendations now follow your diet and allergies.",
      });
    } catch (error) {
      if (error instanceof ApiError && error.status === 409) {
        form.setError("email", {
          message: "An account with this email already exists. Try signing in.",
        });
      } else {
        setFormError(errorMessage(error));
      }
    }
  });

  return (
    <AuthShell
      eyebrow="Join Twiggy"
      title="Create your account"
      subtitle={
        <>
          Already have one?{" "}
          <Link
            to="/login"
            search={redirect ? { redirect } : {}}
            className="font-medium text-primary underline underline-offset-4"
          >
            Sign in
          </Link>
        </>
      }
    >
      <form onSubmit={onSubmit} noValidate className="space-y-5">
        {formError ? (
          <p
            role="alert"
            className="rounded-md border border-destructive/30 bg-destructive/5 px-3 py-2.5 text-sm text-destructive"
          >
            {formError}
          </p>
        ) : null}
        <div className="grid gap-5 sm:grid-cols-2">
          <Field id="name" label="Your name" error={errors.name?.message}>
            <Input
              id="name"
              autoComplete="name"
              className="h-10"
              aria-invalid={Boolean(errors.name)}
              {...form.register("name")}
            />
          </Field>
          <Field id="email" label="Email" error={errors.email?.message}>
            <Input
              id="email"
              type="email"
              autoComplete="email"
              className="h-10"
              aria-invalid={Boolean(errors.email)}
              {...form.register("email")}
            />
          </Field>
        </div>
        <Field id="password" label="Password" error={errors.password?.message}>
          <PasswordInput
            id="password"
            autoComplete="new-password"
            aria-invalid={Boolean(errors.password)}
            {...form.register("password")}
          />
          <ul className="mt-2 flex flex-wrap gap-x-4 gap-y-1" aria-label="Password requirements">
            {RULES.map((rule) => {
              const met = rule.test(password);
              return (
                <li
                  key={rule.label}
                  className={cn(
                    "inline-flex items-center gap-1 text-xs",
                    met ? "text-success" : "text-muted-foreground",
                  )}
                >
                  <Check className={cn("size-3", met ? "opacity-100" : "opacity-30")} />{" "}
                  {rule.label}
                </li>
              );
            })}
          </ul>
        </Field>

        <div className="border-t border-border pt-5">
          <p className="font-display text-xl">Your table</p>
          <p className="mt-1 text-xs text-muted-foreground">
            These settings are enforced on every menu, cart and order. You can change them any time.
          </p>
        </div>
        <div className="grid gap-5 sm:grid-cols-2">
          <Field id="city" label="City" error={errors.city?.message}>
            <Controller
              control={form.control}
              name="city"
              render={({ field }) => (
                <Select value={field.value} onValueChange={field.onChange}>
                  <SelectTrigger id="city" className="h-10 w-full bg-background">
                    <SelectValue placeholder="Choose a city" />
                  </SelectTrigger>
                  <SelectContent>
                    {(meta.data?.cities ?? [city]).map((name) => (
                      <SelectItem key={name} value={name}>
                        {name}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              )}
            />
          </Field>
          <Field
            id="budget"
            label="Usual budget per order (₹)"
            error={errors.budget?.message}
            hint="Optional. Orders above it are blocked."
          >
            <Input
              id="budget"
              inputMode="numeric"
              placeholder="e.g. 500"
              className="h-10"
              aria-invalid={Boolean(errors.budget)}
              {...form.register("budget")}
            />
          </Field>
        </div>
        <Field
          id="address"
          label="Delivery address"
          error={errors.address?.message}
          hint="Optional. Delivery times are estimated from your city centre."
        >
          <Input
            id="address"
            autoComplete="street-address"
            className="h-10"
            {...form.register("address")}
          />
        </Field>
        <div>
          <p className="text-sm font-medium">Diet</p>
          <div className="mt-1.5">
            <Controller
              control={form.control}
              name="diet"
              render={({ field }) => <DietPicker value={field.value} onChange={field.onChange} />}
            />
          </div>
        </div>
        <div>
          <p className="text-sm font-medium">Allergies to avoid</p>
          <div className="mt-2">
            <Controller
              control={form.control}
              name="allergens"
              render={({ field }) => (
                <AllergenPicker
                  options={meta.data?.allergens ?? []}
                  value={field.value}
                  onChange={field.onChange}
                />
              )}
            />
          </div>
        </div>
        <Button type="submit" className="h-11 w-full" disabled={isSubmitting}>
          {isSubmitting ? (
            <>
              <Loader2 className="size-4 animate-spin" /> Creating your account
            </>
          ) : (
            "Create account"
          )}
        </Button>
      </form>
    </AuthShell>
  );
}
