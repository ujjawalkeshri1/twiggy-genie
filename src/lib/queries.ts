import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { z } from "zod";
import {
  cartSchema,
  chatHistorySchema,
  dishSchema,
  healthSchema,
  metaSchema,
  orderSchema,
  previewSchema,
  profileSchema,
  request,
  restaurantSchema,
  type Cart,
  type OrderPreview,
} from "./api";
import { isActiveStatus } from "./format";
import { shouldRetry, useSession } from "./session";

/* ----------------------------------------------------------------- catalogue */

export function useHealth() {
  return useQuery({
    queryKey: ["health"],
    // A free hosted backend sleeps when idle and can take about a minute to wake up.
    queryFn: () => request("/health", { schema: healthSchema, auth: "none", timeoutMs: 20_000 }),
    retry: 4,
    retryDelay: 3_000,
    staleTime: 60_000,
    refetchOnWindowFocus: true,
  });
}

export function useMeta() {
  return useQuery({
    queryKey: ["meta"],
    queryFn: () => request("/api/meta", { schema: metaSchema, auth: "none" }),
    staleTime: 10 * 60_000,
    retry: shouldRetry,
  });
}

export interface RestaurantFilters {
  city?: string | undefined;
  cuisine?: string | undefined;
  q?: string | undefined;
  dietary?: string | undefined;
  is_open?: boolean | undefined;
  min_rating?: number | undefined;
  max_price?: number | undefined;
  max_eta_minutes?: number | undefined;
}

export function useRestaurants(filters: RestaurantFilters, enabled = true) {
  const { token, ready } = useSession();
  return useQuery({
    queryKey: ["restaurants", token, filters],
    queryFn: () =>
      request("/api/restaurants", { query: { ...filters }, schema: z.array(restaurantSchema) }),
    enabled: ready && enabled,
    placeholderData: keepPreviousData,
    retry: shouldRetry,
  });
}

export function useRestaurant(id: string) {
  const { token, ready } = useSession();
  return useQuery({
    queryKey: ["restaurant", token, id],
    queryFn: () =>
      request(`/api/restaurants/${encodeURIComponent(id)}`, { schema: restaurantSchema }),
    enabled: ready,
    retry: shouldRetry,
  });
}

export function useMenu(id: string) {
  const { token, ready } = useSession();
  return useQuery({
    queryKey: ["menu", token, id],
    queryFn: () =>
      request(`/api/restaurants/${encodeURIComponent(id)}/menu`, {
        query: { include_blocked: true },
        schema: z.array(dishSchema),
      }),
    enabled: ready,
    retry: shouldRetry,
  });
}

export interface DishFilters {
  city?: string | undefined;
  q?: string | undefined;
  cuisine?: string | undefined;
  max_price?: number | undefined;
  min_spice?: number | undefined;
  max_eta_minutes?: number | undefined;
  limit?: number | undefined;
}

export function useDishes(filters: DishFilters, enabled = true) {
  const { token, ready } = useSession();
  return useQuery({
    queryKey: ["dishes", token, filters],
    queryFn: () => request("/api/dishes", { query: { ...filters }, schema: z.array(dishSchema) }),
    enabled: ready && enabled,
    retry: shouldRetry,
  });
}

/* ----------------------------------------------------------------- cart */

export function useCart() {
  const { token, ready } = useSession();
  return useQuery({
    queryKey: ["cart", token],
    queryFn: () => request("/api/cart", { schema: cartSchema, auth: "required" }),
    enabled: ready && Boolean(token),
    retry: shouldRetry,
  });
}

function useCartMutation<V>(fn: (vars: V) => Promise<Cart>) {
  const { token } = useSession();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: fn,
    onSuccess: (cart) => {
      queryClient.setQueryData(["cart", token], cart);
      queryClient.removeQueries({ queryKey: ["preview"] });
    },
    onError: () => {
      void queryClient.invalidateQueries({ queryKey: ["cart", token] });
    },
  });
}

export function useAddToCart() {
  return useCartMutation((vars: { dishId: string; quantity?: number }) =>
    request("/api/cart/items", {
      method: "POST",
      query: { dish_id: vars.dishId, quantity: vars.quantity ?? 1 },
      schema: cartSchema,
      auth: "required",
    }),
  );
}

export function useUpdateQuantity() {
  return useCartMutation((vars: { dishId: string; quantity: number }) =>
    request(`/api/cart/items/${encodeURIComponent(vars.dishId)}`, {
      method: "PATCH",
      query: { quantity: vars.quantity },
      schema: cartSchema,
      auth: "required",
    }),
  );
}

export function useRemoveItem() {
  return useCartMutation((vars: { dishId: string }) =>
    request(`/api/cart/items/${encodeURIComponent(vars.dishId)}`, {
      method: "DELETE",
      schema: cartSchema,
      auth: "required",
    }),
  );
}

export function useClearCart() {
  return useCartMutation((_: void) =>
    request("/api/cart", { method: "DELETE", schema: cartSchema, auth: "required" }),
  );
}

/* ----------------------------------------------------------------- orders */

export function usePreviewOrder() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (vars: { extraConfirmed: boolean }) =>
      request("/api/orders/preview", {
        method: "POST",
        query: { extra_confirmed: vars.extraConfirmed },
        schema: previewSchema,
        auth: "required",
      }),
    onSuccess: (preview) => {
      queryClient.setQueryData<OrderPreview>(["preview"], preview);
    },
  });
}

/** The order review prepared on the cart page (lives only in memory). */
export function useStoredPreview() {
  return useQuery<OrderPreview | null>({
    queryKey: ["preview"],
    queryFn: () => null,
    staleTime: Infinity,
    gcTime: Infinity,
    enabled: false,
    initialData: null,
  });
}

export function usePlaceOrder() {
  const { token } = useSession();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (vars: { confirmationId: string }) =>
      request("/api/orders", {
        method: "POST",
        query: { confirmation_id: vars.confirmationId },
        schema: orderSchema,
        auth: "required",
      }),
    onSuccess: (order) => {
      queryClient.setQueryData(["preview"], null);
      queryClient.setQueryData(["order", token, order.order_id], order);
      void queryClient.invalidateQueries({ queryKey: ["cart", token] });
      void queryClient.invalidateQueries({ queryKey: ["orders", token] });
      void queryClient.invalidateQueries({ queryKey: ["profile", token] });
    },
  });
}

export function useOrders() {
  const { token, ready } = useSession();
  return useQuery({
    queryKey: ["orders", token],
    queryFn: () => request("/api/orders", { schema: z.array(orderSchema), auth: "required" }),
    enabled: ready && Boolean(token),
    retry: shouldRetry,
    refetchInterval: (query) =>
      query.state.data?.some((o) => isActiveStatus(o.status)) ? 5_000 : false,
  });
}

export function useOrder(orderId: string) {
  const { token, ready } = useSession();
  return useQuery({
    queryKey: ["order", token, orderId],
    queryFn: () =>
      request(`/api/orders/${encodeURIComponent(orderId)}`, {
        schema: orderSchema,
        auth: "required",
      }),
    enabled: ready && Boolean(token),
    retry: shouldRetry,
    refetchInterval: (query) =>
      query.state.data && isActiveStatus(query.state.data.status) ? 3_000 : false,
  });
}

export function useCancelOrder() {
  const { token } = useSession();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (vars: { orderId: string }) =>
      request(`/api/orders/${encodeURIComponent(vars.orderId)}/cancel`, {
        method: "POST",
        schema: orderSchema,
        auth: "required",
      }),
    onSuccess: (order) => {
      queryClient.setQueryData(["order", token, order.order_id], order);
      void queryClient.invalidateQueries({ queryKey: ["orders", token] });
    },
  });
}

/* ----------------------------------------------------------------- profile + chat */

export interface ProfileInput {
  name: string;
  city: string;
  address: string | null;
  diet: string;
  allergens: string[];
  budget: number | null;
}

export function useUpdateProfile() {
  const { token } = useSession();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: ProfileInput) =>
      request("/api/profile", {
        method: "PUT",
        body: input,
        schema: profileSchema,
        auth: "required",
      }),
    onSuccess: async (profile) => {
      queryClient.setQueryData(["profile", token], profile);
      // Menus, recommendations and the cart all depend on diet, allergens, city and budget.
      await queryClient.invalidateQueries({
        predicate: (q) => q.queryKey[0] !== "profile" && q.queryKey[0] !== "meta",
      });
    },
  });
}

export function useChatHistory() {
  const { token, ready } = useSession();
  return useQuery({
    queryKey: ["chat-history", token],
    queryFn: () => request("/api/chat/history", { schema: chatHistorySchema, auth: "required" }),
    enabled: ready && Boolean(token),
    retry: shouldRetry,
    staleTime: Infinity,
  });
}

export function useClearChat() {
  const { token } = useSession();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () =>
      request("/api/chat/history", {
        method: "DELETE",
        schema: z.object({ cleared: z.boolean() }),
        auth: "required",
      }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["chat-history", token] }),
  });
}
