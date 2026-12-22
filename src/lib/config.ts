/**
 * Where the Twiggy FastAPI backend lives.
 * Order: a URL saved in this browser (Connection settings) > VITE_API_BASE_URL at build time > local default.
 */
const STORAGE_KEY = "twiggy.apiBase";
export const DEFAULT_API_BASE = "http://localhost:8000";

function clean(url: string): string {
  return url.trim().replace(/\/+$/, "");
}

export function envApiBase(): string {
  const fromEnv = import.meta.env["VITE_API_BASE_URL"] as string | undefined;
  return fromEnv && fromEnv.trim() ? clean(fromEnv) : DEFAULT_API_BASE;
}

export function getApiBase(): string {
  if (typeof window !== "undefined") {
    try {
      const saved = window.localStorage.getItem(STORAGE_KEY);
      if (saved) return clean(saved);
    } catch {
      /* storage unavailable */
    }
  }
  return envApiBase();
}

export function setApiBase(url: string | null): void {
  if (typeof window === "undefined") return;
  if (url && url.trim()) window.localStorage.setItem(STORAGE_KEY, clean(url));
  else window.localStorage.removeItem(STORAGE_KEY);
}

export function isValidApiBase(url: string): boolean {
  try {
    const parsed = new URL(url.trim());
    return parsed.protocol === "https:" || parsed.protocol === "http:";
  } catch {
    return false;
  }
}
