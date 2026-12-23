import { useQueryClient } from "@tanstack/react-query";
import { createFileRoute } from "@tanstack/react-router";
import { CheckCircle2, CloudOff, Loader2 } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { toast } from "sonner";
import { PageHeader } from "@/components/site/states";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { envApiBase, getApiBase, isValidApiBase, setApiBase } from "@/lib/config";
import { useHealth } from "@/lib/queries";
import { useSession } from "@/lib/session";

export const Route = createFileRoute("/connection")({
  head: () => ({
    meta: [
      { title: "Connection settings — Twiggy Genie" },
      { name: "description", content: "Choose which Twiggy server this browser talks to." },
      { name: "robots", content: "noindex" },
      { property: "og:title", content: "Connection settings — Twiggy Genie" },
      { property: "og:description", content: "Choose which Twiggy server this browser talks to." },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary" },
    ],
  }),
  component: ConnectionPage,
});

function ConnectionPage() {
  const health = useHealth();
  const queryClient = useQueryClient();
  const { logout } = useSession();
  const [current, setCurrent] = useState("");
  const [value, setValue] = useState("");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const base = getApiBase();
    setCurrent(base);
    setValue(base);
  }, []);

  const apply = (next: string | null) => {
    setApiBase(next);
    const base = getApiBase();
    setCurrent(base);
    setValue(base);
    logout(); // a session token belongs to one server
    queryClient.clear();
    void health.refetch();
    toast.success("Connection updated", { description: `Now talking to ${base}` });
  };

  const onSubmit = (event: FormEvent) => {
    event.preventDefault();
    if (!isValidApiBase(value)) {
      setError("Enter a full address starting with https:// or http://");
      return;
    }
    setError(null);
    apply(value);
  };

  return (
    <>
      <PageHeader eyebrow="Settings" title="Connection">
        Twiggy Genie's pages talk to a separate Twiggy server that holds restaurants, carts and
        orders. Use this page if that server has moved.
      </PageHeader>
      <div className="container-page max-w-2xl py-8">
        <div className="rounded-lg border border-border bg-card p-6">
          <p className="flex items-center gap-2 text-sm font-medium">
            {health.isFetching ? (
              <>
                <Loader2 className="size-4 animate-spin" /> Checking the server
              </>
            ) : health.isSuccess ? (
              <>
                <CheckCircle2 className="size-4 text-success" /> Connected
                {health.data.agent_mode === "llm"
                  ? ` · Genie uses ${health.data.llm_model}`
                  : " · Genie uses its built-in planner"}
              </>
            ) : (
              <>
                <CloudOff className="size-4 text-destructive" /> Not reachable
              </>
            )}
          </p>
          <p
            className="mt-1 break-all font-mono text-xs text-muted-foreground"
            data-testid="api-base"
          >
            {current}
          </p>

          <form onSubmit={onSubmit} className="mt-6 space-y-3">
            <Label htmlFor="api-base">Server address</Label>
            <Input
              id="api-base"
              value={value}
              onChange={(e) => setValue(e.target.value)}
              placeholder="https://your-twiggy-api.onrender.com"
              className="h-10 font-mono text-sm"
              aria-invalid={Boolean(error)}
            />
            {error ? (
              <p role="alert" className="text-xs font-medium text-destructive">
                {error}
              </p>
            ) : null}
            <div className="flex flex-wrap gap-2">
              <Button type="submit">Save and test</Button>
              <Button
                type="button"
                variant="outline"
                onClick={() => apply(null)}
                suppressHydrationWarning
              >
                Use the default ({envApiBase()})
              </Button>
            </div>
          </form>
          <p className="mt-5 text-xs leading-relaxed text-muted-foreground">
            This is saved in this browser only, and changing it signs you out. Only use an address
            you trust: it will receive your sign-in details.
          </p>
        </div>
      </div>
    </>
  );
}
