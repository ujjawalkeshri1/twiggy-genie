/**
 * Where the Twiggy FastAPI backend lives.
 * Order: a URL saved in this browser (Connection settings) > VITE_API_BASE_URL at build time >
 * the local backend on localhost, the hosted backend anywhere else.
 */
const STORAGE_KEY = "twiggy.apiBase";
/** The FastAPI backend on a developer's own machine. */
export const LOCAL_API_BASE = "http://localhost:8000";
/** The hosted FastAPI backend (a public address, not a secret). */
export const PRODUCTION_API_BASE = "https://twiggy-genie-backend-bdm4.onrender.com";

const LOCAL_HOSTS = new Set(["localhost", "127.0.0.1", "::1", "[::1]"]);

function clean(url: string): string {
  return url.trim().replace(/\/+$/, "");
}

/**
 * Default backend address: VITE_API_BASE_URL when set; otherwise the local backend when the
 * app itself is opened on this machine, and the hosted backend everywhere else, so a
 * published or preview site never depends on localhost.
 */
export function resolveDefaultApiBase(
  envValue: string | undefined,
  hostname: string | undefined,
): string {
  if (envValue && envValue.trim()) return clean(envValue);
  if (hostname && LOCAL_HOSTS.has(hostname)) return LOCAL_API_BASE;
  return PRODUCTION_API_BASE;
}

export function envApiBase(): string {
  return resolveDefaultApiBase(
    import.meta.env["VITE_API_BASE_URL"] as string | undefined,
    typeof window !== "undefined" ? window.location.hostname : undefined,
  );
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
