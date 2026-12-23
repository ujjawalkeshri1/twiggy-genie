import { describe, expect, it } from "vitest";
import { tokenExpiry } from "@/lib/api";
import {
  isValidApiBase,
  LOCAL_API_BASE,
  PRODUCTION_API_BASE,
  resolveDefaultApiBase,
} from "@/lib/config";
import { safeRedirect } from "@/lib/redirect";

describe("post sign-in redirect", () => {
  it("only allows paths inside the app", () => {
    expect(safeRedirect("/cart")).toBe("/cart");
    expect(safeRedirect("/genie?ask=dosa")).toBe("/genie?ask=dosa");
    expect(safeRedirect(undefined)).toBe("/");
    expect(safeRedirect("https://evil.example.com")).toBe("/");
    expect(safeRedirect("//evil.example.com")).toBe("/");
    expect(safeRedirect("/\\evil.example.com")).toBe("/");
  });
});

describe("session token expiry", () => {
  it("reads the expiry from a JWT payload and tolerates garbage", () => {
    const payload = btoa(JSON.stringify({ sub: "u1", exp: 1_900_000_000 }));
    expect(tokenExpiry(`x.${payload}.y`)).toBe(1_900_000_000_000);
    expect(tokenExpiry("not-a-token")).toBeNull();
  });
});

describe("backend address", () => {
  it("accepts only http(s) URLs", () => {
    expect(isValidApiBase("https://api.example.com")).toBe(true);
    expect(isValidApiBase("http://localhost:8000")).toBe(true);
    expect(isValidApiBase("javascript:alert(1)")).toBe(false);
    expect(isValidApiBase("api.example.com")).toBe(false);
  });

  it("uses the hosted backend everywhere except on the developer's own machine", () => {
    expect(resolveDefaultApiBase(undefined, "twiggy-genie.lovable.app")).toBe(PRODUCTION_API_BASE);
    expect(resolveDefaultApiBase(undefined, undefined)).toBe(PRODUCTION_API_BASE);
    expect(resolveDefaultApiBase("", "localhost")).toBe(LOCAL_API_BASE);
    expect(resolveDefaultApiBase(undefined, "127.0.0.1")).toBe(LOCAL_API_BASE);
    expect(PRODUCTION_API_BASE.startsWith("https://")).toBe(true);
  });

  it("lets VITE_API_BASE_URL override the default on any host", () => {
    expect(resolveDefaultApiBase("https://api.example.com/", "localhost")).toBe(
      "https://api.example.com",
    );
    expect(resolveDefaultApiBase("http://localhost:8000", "twiggy-genie.lovable.app")).toBe(
      "http://localhost:8000",
    );
  });
});
