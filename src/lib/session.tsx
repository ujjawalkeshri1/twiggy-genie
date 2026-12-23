import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { z } from "zod";
import {
  ApiError,
  UNAUTHORIZED_EVENT,
  getToken,
  profileSchema,
  request,
  setToken,
  tokenExpiry,
  tokenSchema,
  type Profile,
} from "./api";

const CITY_KEY = "twiggy.city";
export const DEFAULT_CITY = "Bengaluru";

export interface SignupInput {
  email: string;
  password: string;
  profile: {
    name: string;
    city: string;
    address?: string;
    diet: string;
    allergens: string[];
    budget?: number;
  };
}

interface SessionValue {
  /** false until the browser session has been read (avoids SSR/client mismatch). */
  ready: boolean;
  token: string | null;
  isAuthenticated: boolean;
  profile: Profile | undefined;
  profileLoading: boolean;
  city: string;
  setCity: (city: string) => Promise<void>;
  login: (email: string, password: string) => Promise<void>;
  signup: (input: SignupInput) => Promise<void>;
  logout: (reason?: "expired") => void;
  expired: boolean;
}

const SessionContext = createContext<SessionValue | null>(null);

export function SessionProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const [ready, setReady] = useState(false);
  const [token, setTokenState] = useState<string | null>(null);
  const [guestCity, setGuestCity] = useState(DEFAULT_CITY);
  const [expired, setExpired] = useState(false);

  const logout = useCallback(
    (reason?: "expired") => {
      setToken(null);
      setTokenState(null);
      setExpired(reason === "expired");
      queryClient.removeQueries({
        predicate: (q) => q.queryKey[0] !== "meta" && q.queryKey[0] !== "health",
      });
    },
    [queryClient],
  );

  useEffect(() => {
    const stored = getToken();
    const expiry = stored ? tokenExpiry(stored) : null;
    if (stored && expiry !== null && expiry <= Date.now()) {
      setToken(null);
      setExpired(true);
    } else {
      setTokenState(stored);
    }
    try {
      const savedCity = window.localStorage.getItem(CITY_KEY);
      if (savedCity) setGuestCity(savedCity);
    } catch {
      /* ignore */
    }
    setReady(true);
  }, []);

  // The server said the token is no longer valid, or its expiry time passed.
  useEffect(() => {
    const onUnauthorized = () => logout("expired");
    window.addEventListener(UNAUTHORIZED_EVENT, onUnauthorized);
    return () => window.removeEventListener(UNAUTHORIZED_EVENT, onUnauthorized);
  }, [logout]);

  useEffect(() => {
    if (!token) return;
    const expiry = tokenExpiry(token);
    if (expiry === null) return;
    const wait = Math.min(expiry - Date.now(), 2_000_000_000);
    const timer = setTimeout(() => logout("expired"), Math.max(0, wait));
    return () => clearTimeout(timer);
  }, [token, logout]);

  const profileQuery = useQuery({
    queryKey: ["profile", token],
    queryFn: () => request("/api/profile", { schema: profileSchema, auth: "required" }),
    enabled: ready && Boolean(token),
    staleTime: 30_000,
  });

  const acceptToken = useCallback(
    (value: string) => {
      setToken(value);
      setTokenState(value);
      setExpired(false);
      queryClient.removeQueries({
        predicate: (q) => q.queryKey[0] !== "meta" && q.queryKey[0] !== "health",
      });
    },
    [queryClient],
  );

  const login = useCallback(
    async (email: string, password: string) => {
      const result = await request("/api/auth/login", {
        method: "POST",
        body: { email, password },
        schema: tokenSchema,
        auth: "none",
      });
      acceptToken(result.access_token);
    },
    [acceptToken],
  );

  const signup = useCallback(
    async (input: SignupInput) => {
      const result = await request("/api/auth/signup", {
        method: "POST",
        body: input,
        schema: tokenSchema,
        auth: "none",
      });
      acceptToken(result.access_token);
    },
    [acceptToken],
  );

  const profile = token ? profileQuery.data : undefined;
  const city = profile?.city ?? guestCity;

  const setCity = useCallback(
    async (next: string) => {
      setGuestCity(next);
      try {
        window.localStorage.setItem(CITY_KEY, next);
      } catch {
        /* ignore */
      }
      if (!token) return;
      const updated = await request("/api/profile", {
        method: "PUT",
        body: { city: next, address: `${next} city centre` },
        schema: profileSchema,
        auth: "required",
      });
      queryClient.setQueryData(["profile", token], updated);
      await queryClient.invalidateQueries({
        predicate: (q) => q.queryKey[0] !== "profile" && q.queryKey[0] !== "meta",
      });
    },
    [token, queryClient],
  );

  const value = useMemo<SessionValue>(
    () => ({
      ready,
      token,
      isAuthenticated: Boolean(token),
      profile,
      profileLoading: Boolean(token) && profileQuery.isPending,
      city,
      setCity,
      login,
      signup,
      logout,
      expired,
    }),
    [ready, token, profile, profileQuery.isPending, city, setCity, login, signup, logout, expired],
  );

  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}

export function useSession(): SessionValue {
  const value = useContext(SessionContext);
  if (!value) throw new Error("useSession must be used inside SessionProvider");
  return value;
}

/**
 * Retry reads only when the server could not be reached (it may be waking from sleep);
 * never retry a 4xx. Used for queries only, never for actions that change data.
 */
export function shouldRetry(failureCount: number, error: unknown): boolean {
  return error instanceof ApiError && error.unreachable && failureCount < 3;
}

export const okSchema = z.unknown();
