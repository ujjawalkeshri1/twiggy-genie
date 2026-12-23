import { z } from "zod";
import { getApiBase } from "./config";

/* ------------------------------------------------------------------ session token */

const TOKEN_KEY = "twiggy.token";
export const UNAUTHORIZED_EVENT = "twiggy:unauthorized";

export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  try {
    return window.localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

export function setToken(token: string | null): void {
  if (typeof window === "undefined") return;
  if (token) window.localStorage.setItem(TOKEN_KEY, token);
  else window.localStorage.removeItem(TOKEN_KEY);
}

/** Expiry (ms since epoch) read from the JWT payload. The server remains the authority. */
export function tokenExpiry(token: string): number | null {
  try {
    const part = token.split(".")[1];
    if (!part) return null;
    const payload: unknown = JSON.parse(atob(part.replace(/-/g, "+").replace(/_/g, "/")));
    const exp = (payload as { exp?: unknown }).exp;
    return typeof exp === "number" ? exp * 1000 : null;
  } catch {
    return null;
  }
}

/* ------------------------------------------------------------------ errors */

export type ApiErrorKind = "network" | "timeout" | "http" | "invalid";

export class ApiError extends Error {
  readonly status: number;
  readonly kind: ApiErrorKind;
  constructor(message: string, kind: ApiErrorKind, status = 0) {
    super(message);
    this.name = "ApiError";
    this.kind = kind;
    this.status = status;
  }
  get unreachable(): boolean {
    return this.kind === "network" || this.kind === "timeout";
  }
}

export function errorMessage(
  error: unknown,
  fallback = "Something went wrong. Please try again.",
): string {
  if (error instanceof ApiError) return error.message;
  return fallback;
}

function detailToMessage(body: unknown, status: number): string {
  const detail = (body as { detail?: unknown } | null)?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    const messages = detail
      .map((item) => {
        const msg = (item as { msg?: unknown }).msg;
        return typeof msg === "string" ? msg.replace(/^Value error, /, "") : null;
      })
      .filter((m): m is string => Boolean(m));
    if (messages.length) return messages.join(". ");
  }
  if (status === 401) return "Please sign in again.";
  if (status >= 500) return "The Twiggy server had a problem. Please try again in a moment.";
  return `Request failed (${status}).`;
}

/* ------------------------------------------------------------------ request */

type Query = Record<string, string | number | boolean | null | undefined>;

interface RequestOptions<T> {
  method?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
  query?: Query;
  body?: unknown;
  schema: z.ZodType<T>;
  /** "required": fail without a token. "optional": send it when present. "none": never send. */
  auth?: "required" | "optional" | "none";
  timeoutMs?: number;
}

export function buildUrl(path: string, query?: Query): string {
  const url = new URL(getApiBase() + path);
  for (const [key, value] of Object.entries(query ?? {})) {
    if (value !== undefined && value !== null && value !== "")
      url.searchParams.set(key, String(value));
  }
  return url.toString();
}

export async function request<T>(path: string, options: RequestOptions<T>): Promise<T> {
  const { method = "GET", query, body, schema, auth = "optional", timeoutMs = 15_000 } = options;
  const token = auth === "none" ? null : getToken();
  if (auth === "required" && !token) {
    throw new ApiError("Please sign in to continue.", "http", 401);
  }
  const headers: Record<string, string> = { Accept: "application/json" };
  if (token) headers["Authorization"] = `Bearer ${token}`;
  if (body !== undefined) headers["Content-Type"] = "application/json";

  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  let response: Response;
  try {
    response = await fetch(buildUrl(path, query), {
      method,
      headers,
      signal: controller.signal,
      ...(body !== undefined ? { body: JSON.stringify(body) } : {}),
    });
  } catch (cause) {
    if (cause instanceof DOMException && cause.name === "AbortError") {
      throw new ApiError("The Twiggy server took too long to respond.", "timeout");
    }
    throw new ApiError(
      "Can't reach the Twiggy server. Check your connection and try again.",
      "network",
    );
  } finally {
    clearTimeout(timer);
  }

  let payload: unknown = null;
  try {
    payload = await response.json();
  } catch {
    payload = null;
  }
  if (!response.ok) {
    if (response.status === 401 && token && typeof window !== "undefined") {
      window.dispatchEvent(new Event(UNAUTHORIZED_EVENT));
    }
    throw new ApiError(detailToMessage(payload, response.status), "http", response.status);
  }
  const parsed = schema.safeParse(payload);
  if (!parsed.success) {
    console.error("Unexpected API response for", path, parsed.error.issues.slice(0, 3));
    throw new ApiError(
      "The server sent a response this app doesn't understand.",
      "invalid",
      response.status,
    );
  }
  return parsed.data;
}

/* ------------------------------------------------------------------ schemas */

export const DIETS = ["veg", "jain", "eggetarian", "nonveg"] as const;
export type Diet = (typeof DIETS)[number];

export const tokenSchema = z.object({ access_token: z.string(), user_id: z.string() });

export const usualOrderSchema = z.object({
  dish_id: z.string(),
  dish_name: z.string(),
  times_ordered: z.number(),
  restaurant_id: z.string(),
  restaurant_name: z.string().nullable(),
});

export const profileSchema = z.object({
  user_id: z.string(),
  name: z.string(),
  email: z.string().nullable(),
  address: z.string().nullable(),
  city: z.string().nullable(),
  diet: z.enum(DIETS),
  allergens: z.array(z.string()),
  budget: z.number().nullable(),
  is_evaluation_user: z.boolean().optional(),
  usual_order: usualOrderSchema.nullable().optional(),
});
export type Profile = z.infer<typeof profileSchema>;

export const metaSchema = z.object({
  cities: z.array(z.string()),
  cuisines: z.array(z.object({ name: z.string(), restaurants: z.number() })),
  allergens: z.array(z.string()),
  diets: z.array(z.string()),
  restaurant_count: z.number(),
  dish_count: z.number(),
  delivery_fee: z.number(),
  high_value_threshold: z.number(),
});
export type Meta = z.infer<typeof metaSchema>;

export const restaurantSchema = z.object({
  id: z.string(),
  name: z.string(),
  city: z.string(),
  cuisine: z.string(),
  description: z.string(),
  description_clean: z.string(),
  rating: z.number(),
  open_hours: z.string(),
  is_open: z.boolean(),
  price_band: z.number(),
  travel_minutes: z.number(),
  eta_minutes: z.number().nullable().optional(),
  matching_dishes: z.number().optional(),
  min_price: z.number().nullable().optional(),
});
export type Restaurant = z.infer<typeof restaurantSchema>;

export const dishSchema = z.object({
  id: z.string(),
  restaurant_id: z.string(),
  name: z.string(),
  veg_type: z.string(),
  jain_friendly: z.boolean(),
  spice_level: z.number(),
  allergens: z.array(z.string()),
  price: z.number(),
  prep_minutes: z.number(),
  rating: z.number(),
  eta_minutes: z.number().nullable(),
  blocked_reason: z.string().nullable(),
  restaurant_name: z.string().optional(),
  restaurant_city: z.string().optional(),
  restaurant_cuisine: z.string().optional(),
});
export type Dish = z.infer<typeof dishSchema>;

export const cartItemSchema = z.object({
  dish_id: z.string(),
  dish_name: z.string(),
  restaurant_id: z.string(),
  restaurant_name: z.string().nullable(),
  quantity: z.number(),
  unit_price: z.number(),
  line_total: z.number(),
  veg_type: z.string(),
  spice_level: z.number().optional(),
  prep_minutes: z.number().optional(),
  allergens: z.array(z.string()),
  blocked_reason: z.string().nullable().optional(),
});
export type CartItem = z.infer<typeof cartItemSchema>;

export const cartSchema = z.object({
  items: z.array(cartItemSchema),
  subtotal: z.number(),
  delivery_fee: z.number(),
  total: z.number(),
  restaurant_id: z.string().nullable(),
  restaurant_name: z.string().nullable(),
  restaurant_is_open: z.boolean().nullable().optional(),
  budget: z.number().nullable(),
  over_budget: z.boolean(),
  requires_extra_confirmation: z.boolean(),
});
export type Cart = z.infer<typeof cartSchema>;

export const previewSchema = z.object({
  confirmation_id: z.string(),
  cart: cartSchema,
  delivery_eta_minutes: z.number(),
  delivery_address: z.string().nullable(),
  expires_in_minutes: z.number(),
  expires_at: z.string(),
  additional_confirmation_required: z.boolean(),
});
export type OrderPreview = z.infer<typeof previewSchema>;

export const orderSchema = z.object({
  order_id: z.string(),
  status: z.string(),
  restaurant_id: z.string(),
  restaurant_name: z.string().nullable(),
  restaurant_city: z.string().nullable().optional(),
  subtotal: z.number(),
  delivery_fee: z.number(),
  total: z.number(),
  delivery_eta_minutes: z.number(),
  created_at: z.string(),
  updated_at: z.string(),
  cancellable: z.boolean(),
  tracking_mode: z.string(),
  items: z.array(
    z.object({
      dish_id: z.string(),
      dish_name: z.string(),
      quantity: z.number(),
      unit_price: z.number(),
    }),
  ),
  transitions: z.array(z.object({ status: z.string(), created_at: z.string() })),
});
export type Order = z.infer<typeof orderSchema>;

export const healthSchema = z.object({
  status: z.string(),
  agent_mode: z.string().optional(),
  llm_model: z.string().nullable().optional(),
});

/* chat */
export const suggestionSchema = z.object({
  id: z.string(),
  name: z.string(),
  price: z.number(),
  restaurant_id: z.string().nullable().optional(),
  restaurant_name: z.string().nullable().optional(),
  veg_type: z.string(),
  spice_level: z.number(),
  allergens: z.array(z.string()),
  eta_minutes: z.number().nullable().optional(),
  rating: z.number().nullable().optional(),
});
export type Suggestion = z.infer<typeof suggestionSchema>;

export const toolCallSchema = z.object({
  id: z.number(),
  name: z.string(),
  arguments: z.record(z.string(), z.unknown()),
  ok: z.boolean(),
  summary: z.string(),
  ms: z.number(),
  blocked_by_guardrail: z.boolean().optional(),
});
export type ToolCall = z.infer<typeof toolCallSchema>;

export const chatFlagsSchema = z.object({
  awaiting_confirmation: z.boolean().optional(),
  requires_extra_confirmation: z.boolean().optional(),
  needs_clarification: z.boolean().optional(),
  refused: z.boolean().optional(),
  order_id: z.string().optional(),
});
export type ChatFlags = z.infer<typeof chatFlagsSchema>;

export const chatMetaSchema = z.object({
  mode: z.string().optional(),
  tool_calls: z.array(toolCallSchema).optional(),
  flags: chatFlagsSchema.optional(),
  suggestions: z.array(suggestionSchema).optional(),
  latency_ms: z.number().optional(),
  note: z.string().nullable().optional(),
});
export type ChatMeta = z.infer<typeof chatMetaSchema>;

export const chatHistorySchema = z.object({
  mode: z.string(),
  model: z.string().nullable(),
  messages: z.array(
    z.object({
      id: z.number(),
      role: z.string(),
      content: z.string(),
      meta: chatMetaSchema,
      created_at: z.string(),
    }),
  ),
});
export type ChatHistory = z.infer<typeof chatHistorySchema>;
