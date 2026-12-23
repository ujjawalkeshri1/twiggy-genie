export function rupees(value: number): string {
  return `₹${Number.isInteger(value) ? value : value.toFixed(2)}`;
}

export const DIET_LABEL: Record<string, string> = {
  veg: "Vegetarian",
  jain: "Jain",
  eggetarian: "Eggetarian",
  nonveg: "Non-vegetarian",
};

export const ALLERGEN_LABEL: Record<string, string> = {
  dairy: "Dairy",
  gluten: "Gluten",
  soy: "Soy",
  peanut: "Peanut",
  tree_nut: "Tree nuts",
  egg: "Egg",
  shellfish: "Shellfish",
};

export function allergenLabel(key: string): string {
  return ALLERGEN_LABEL[key] ?? key.replace(/_/g, " ");
}

export const ORDER_STEPS = [
  "PLACED",
  "ACCEPTED",
  "PREPARING",
  "OUT_FOR_DELIVERY",
  "DELIVERED",
] as const;

export const STATUS_LABEL: Record<string, string> = {
  PLACED: "Order placed",
  ACCEPTED: "Accepted by restaurant",
  PREPARING: "Being prepared",
  OUT_FOR_DELIVERY: "Out for delivery",
  DELIVERED: "Delivered",
  CANCELLED: "Cancelled",
};

export function statusLabel(status: string): string {
  return STATUS_LABEL[status] ?? status;
}

export function isActiveStatus(status: string): boolean {
  return status !== "DELIVERED" && status !== "CANCELLED";
}

export function formatDateTime(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleString("en-IN", {
    day: "numeric",
    month: "short",
    hour: "numeric",
    minute: "2-digit",
  });
}

export function formatTime(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleTimeString("en-IN", {
    hour: "numeric",
    minute: "2-digit",
    second: "2-digit",
  });
}

export function priceBand(band: number): string {
  return "₹".repeat(Math.max(1, Math.min(4, band)));
}

export function shortId(id: string): string {
  return id.slice(0, 8).toUpperCase();
}
