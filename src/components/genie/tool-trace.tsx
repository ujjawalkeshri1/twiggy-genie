import {
  Ban,
  ChevronDown,
  ClipboardCheck,
  ListChecks,
  Loader2,
  MapPin,
  PackageCheck,
  Search,
  ShieldAlert,
  ShoppingBag,
  Truck,
  XCircle,
  type LucideIcon,
} from "lucide-react";
import { useState } from "react";
import type { ToolCall } from "@/lib/api";
import { cn } from "@/lib/utils";

export interface LiveTool {
  id: number;
  name: string;
  arguments: Record<string, unknown>;
  result?: ToolCall;
}

const ICONS: Record<string, LucideIcon> = {
  search_restaurants: Search,
  get_menu: ListChecks,
  add_to_cart: ShoppingBag,
  view_cart: ShoppingBag,
  preview_order: ClipboardCheck,
  place_order: PackageCheck,
  track_order: Truck,
  cancel_order: XCircle,
};

function describe(name: string, args: Record<string, unknown>): string {
  const has = (key: string) => args[key] !== undefined && args[key] !== null && args[key] !== "";
  switch (name) {
    case "search_restaurants": {
      const bits: string[] = [];
      if (has("cuisine")) bits.push(String(args["cuisine"]));
      if (has("dish_query")) bits.push(`serving “${String(args["dish_query"])}”`);
      if (has("query")) bits.push(`named “${String(args["query"])}”`);
      if (has("dietary")) bits.push(String(args["dietary"]));
      if (has("max_price")) bits.push(`up to ₹${String(args["max_price"])}`);
      if (has("max_eta_minutes")) bits.push(`within ${String(args["max_eta_minutes"])} min`);
      if (has("min_spice")) bits.push(`spice ${String(args["min_spice"])}+`);
      return `Searching restaurants${has("city") ? ` in ${String(args["city"])}` : ""}${bits.length ? ` (${bits.join(", ")})` : ""}`;
    }
    case "get_menu":
      return `Reading the menu of ${String(args["restaurant_id"] ?? "a restaurant")}`;
    case "add_to_cart":
      return `${args["replace"] ? "Setting" : "Adding"} ${String(args["quantity"] ?? 1)} × ${String(args["dish_id"] ?? "dish")} ${args["replace"] ? "in" : "to"} your cart`;
    case "view_cart":
      return "Checking your cart";
    case "preview_order":
      return args["extra_confirmed"]
        ? "Preparing the order review (large order confirmed)"
        : "Preparing the order review";
    case "place_order":
      return "Placing your order";
    case "track_order":
      return "Checking order status";
    case "cancel_order":
      return "Cancelling the order";
    default:
      return name;
  }
}

export function ToolTrace({ tools, running }: { tools: LiveTool[]; running: boolean }) {
  const [open, setOpen] = useState(false);
  if (tools.length === 0) return null;
  const expanded = open || running;
  const blocked = tools.filter((t) => t.result?.blocked_by_guardrail).length;
  return (
    <div
      className="mb-2.5 rounded-md border border-border bg-background/70 text-xs"
      data-testid="tool-trace"
    >
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={expanded}
        className="flex w-full items-center gap-2 px-3 py-2 text-left font-medium text-muted-foreground hover:text-foreground"
      >
        {running ? (
          <Loader2 className="size-3.5 animate-spin text-terracotta" />
        ) : (
          <MapPin className="size-3.5 text-terracotta" />
        )}
        <span>
          {running
            ? "Genie is working"
            : `Genie took ${tools.length} ${tools.length === 1 ? "step" : "steps"}`}
          {blocked ? ` · ${blocked} stopped by a safety rule` : ""}
        </span>
        <ChevronDown
          className={cn("ml-auto size-3.5 transition-transform", expanded && "rotate-180")}
        />
      </button>
      {expanded ? (
        <ol className="space-y-2 border-t border-border px-3 py-2.5">
          {tools.map((tool) => {
            const Icon = ICONS[tool.name] ?? ListChecks;
            const result = tool.result;
            return (
              <li key={tool.id} className="flex gap-2.5">
                <Icon className="mt-0.5 size-3.5 shrink-0 text-primary" />
                <div className="min-w-0 flex-1">
                  <p className="text-foreground">
                    {describe(tool.name, tool.arguments)}{" "}
                    <code className="ml-1 rounded bg-muted px-1 font-mono text-[0.68rem] text-muted-foreground">
                      {tool.name}
                    </code>
                  </p>
                  {result ? (
                    <p
                      className={cn(
                        "mt-0.5 flex items-start gap-1",
                        result.ok ? "text-muted-foreground" : "text-destructive",
                      )}
                    >
                      {result.blocked_by_guardrail ? (
                        <ShieldAlert className="mt-px size-3 shrink-0" />
                      ) : !result.ok ? (
                        <Ban className="mt-px size-3 shrink-0" />
                      ) : null}
                      <span>
                        {result.summary.replace(
                          /^Refused: Guardrail: /,
                          "Stopped by a safety rule: ",
                        )}{" "}
                        <span className="tabular-nums opacity-60">· {result.ms} ms</span>
                      </span>
                    </p>
                  ) : (
                    <p className="mt-0.5 text-muted-foreground">Running</p>
                  )}
                </div>
              </li>
            );
          })}
        </ol>
      ) : null}
    </div>
  );
}
