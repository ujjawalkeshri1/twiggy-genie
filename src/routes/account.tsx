import { zodResolver } from "@hookform/resolvers/zod";
import { createFileRoute, useNavigate } from "@tanstack/react-router";
import { Loader2, LogOut } from "lucide-react";
import { useEffect } from "react";
import { Controller, useForm } from "react-hook-form";
import { toast } from "sonner";
import { z } from "zod";
import { AllergenPicker, DietPicker, Field } from "@/components/site/form-bits";
import { ErrorState, PageHeader, SignInPrompt } from "@/components/site/states";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { errorMessage, type Profile } from "@/lib/api";
import { DIET_LABEL } from "@/lib/format";
import { useMeta, useUpdateProfile } from "@/lib/queries";
import { useSession } from "@/lib/session";

export const Route = createFileRoute("/account")({
  head: () => ({
    meta: [
      { title: "Your account — Twiggy Genie" },
      {
        name: "description",
        content: "Manage your city, delivery address, diet, allergies and budget.",
      },
      { property: "og:title", content: "Your account — Twiggy Genie" },
      {
        property: "og:description",
        content: "Manage your city, delivery address, diet, allergies and budget.",
      },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary" },
    ],
  }),
  component: AccountPage,
});

const schema = z.object({
  name: z.string().trim().min(1, "Enter your name").max(80, "Name is too long"),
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

function toValues(profile: Profile): Values {
  return {
    name: profile.name,
    city: profile.city ?? "",
    address: profile.address ?? "",
    diet: profile.diet,
    allergens: profile.allergens,
    budget: profile.budget != null ? String(profile.budget) : "",
  };
}

function AccountPage() {
  const { ready, isAuthenticated, profile, profileLoading, logout } = useSession();
  const navigate = useNavigate();

  if (ready && !isAuthenticated) {
    return (
      <SignInPrompt title="Sign in to manage your account" redirect="/account">
        Your profile holds the diet, allergy and budget settings Twiggy enforces on every order.
      </SignInPrompt>
    );
  }
  if (!ready || profileLoading || !profile) {
    return (
      <div className="container-page py-12" aria-busy="true" aria-label="Loading your account">
        <div className="h-10 w-64 animate-pulse rounded bg-muted" />
        <div className="mt-8 h-96 max-w-3xl animate-pulse rounded-lg bg-muted" />
      </div>
    );
  }

  return (
    <>
      <PageHeader eyebrow="Account" title={`Hello, ${profile.name}`}>
        {profile.email ?? "Evaluation account (created with a test token, no email)"}
      </PageHeader>
      <div className="container-page grid gap-10 py-8 lg:grid-cols-[1fr_20rem]">
        <ProfileForm profile={profile} />
        <aside className="h-fit space-y-5">
          <div className="rounded-lg border border-border bg-card p-5">
            <h2 className="text-xl">Your table at a glance</h2>
            <dl className="mt-4 space-y-2.5 text-sm">
              <div className="flex justify-between gap-4">
                <dt className="text-muted-foreground">City</dt>
                <dd>{profile.city ?? "Not set"}</dd>
              </div>
              <div className="flex justify-between gap-4">
                <dt className="text-muted-foreground">Diet</dt>
                <dd>{DIET_LABEL[profile.diet] ?? profile.diet}</dd>
              </div>
              <div className="flex justify-between gap-4">
                <dt className="text-muted-foreground">Allergies</dt>
                <dd className="text-right">
                  {profile.allergens.length
                    ? profile.allergens.join(", ").replace(/_/g, " ")
                    : "None"}
                </dd>
              </div>
              <div className="flex justify-between gap-4">
                <dt className="text-muted-foreground">Budget</dt>
                <dd>{profile.budget != null ? `₹${profile.budget} per order` : "No limit"}</dd>
              </div>
            </dl>
            {profile.usual_order ? (
              <p className="mt-4 border-t border-border pt-4 text-sm text-muted-foreground">
                Your usual:{" "}
                <span className="font-medium text-foreground">{profile.usual_order.dish_name}</span>{" "}
                from {profile.usual_order.restaurant_name} ({profile.usual_order.times_ordered}{" "}
                ordered).
              </p>
            ) : null}
          </div>
          <Button
            variant="outline"
            className="w-full"
            onClick={() => {
              logout();
              toast.success("You're signed out");
              void navigate({ to: "/" });
            }}
          >
            <LogOut className="size-4" /> Sign out
          </Button>
        </aside>
      </div>
    </>
  );
}

function ProfileForm({ profile }: { profile: Profile }) {
  const meta = useMeta();
  const update = useUpdateProfile();
  const form = useForm<Values>({ resolver: zodResolver(schema), defaultValues: toValues(profile) });
  const { errors, isDirty } = form.formState;

  useEffect(() => {
    form.reset(toValues(profile));
  }, [profile, form]);

  const onSubmit = form.handleSubmit((values) => {
    update.mutate(
      {
        name: values.name,
        city: values.city,
        address: values.address || null,
        diet: values.diet,
        allergens: values.allergens,
        budget: values.budget ? Number(values.budget) : null,
      },
      {
        onSuccess: () =>
          toast.success("Profile saved", {
            description: "Menus and recommendations now follow your new settings.",
          }),
        onError: (error) =>
          toast.error("Couldn't save your profile", { description: errorMessage(error) }),
      },
    );
  });

  if (meta.isError) return <ErrorState error={meta.error} onRetry={() => void meta.refetch()} />;

  return (
    <form
      onSubmit={onSubmit}
      noValidate
      className="max-w-3xl space-y-6 rounded-lg border border-border bg-card p-6 sm:p-8"
    >
      <h2 className="text-2xl">Profile & preferences</h2>
      <div className="grid gap-5 sm:grid-cols-2">
        <Field id="name" label="Name" error={errors.name?.message}>
          <Input
            id="name"
            className="h-10"
            aria-invalid={Boolean(errors.name)}
            {...form.register("name")}
          />
        </Field>
        <Field id="email" label="Email" hint="Your sign-in email can't be changed here.">
          <Input
            id="email"
            className="h-10"
            value={profile.email ?? "No email (evaluation account)"}
            readOnly
            disabled
          />
        </Field>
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
                  {(meta.data?.cities ?? (profile.city ? [profile.city] : [])).map((name) => (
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
          label="Budget per order (₹)"
          error={errors.budget?.message}
          hint="Leave empty for no limit."
        >
          <Input
            id="budget"
            inputMode="numeric"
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
        hint="Delivery times are estimated from your city centre."
      >
        <Input id="address" className="h-10" {...form.register("address")} />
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
      <div className="flex items-center gap-3 border-t border-border pt-5">
        <Button type="submit" disabled={update.isPending || !isDirty}>
          {update.isPending ? (
            <>
              <Loader2 className="size-4 animate-spin" /> Saving
            </>
          ) : (
            "Save changes"
          )}
        </Button>
        {isDirty ? (
          <Button type="button" variant="ghost" onClick={() => form.reset(toValues(profile))}>
            Discard
          </Button>
        ) : null}
      </div>
    </form>
  );
}
