import { describe, expect, it, vi, beforeEach } from "vitest";
import { API_TOKEN_HEADER, clearCachedApiToken, installApiTokenInterceptor } from "./apiToken";

describe("apiToken interceptor", () => {
  beforeEach(() => {
    clearCachedApiToken();
  });

  it("attaches X-Wealth-Recon-Token on mutating /api requests", async () => {
    const mockFetch = vi.fn(async (input: RequestInfo | URL, _init?: RequestInit) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url === "/api/bootstrap") {
        return new Response(JSON.stringify({ api_token: "test-token-123" }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }
      return new Response(JSON.stringify({ ok: true }), { status: 200 });
    });

    vi.stubGlobal("fetch", mockFetch);
    installApiTokenInterceptor();

    // Flush proactive bootstrap
    await Promise.resolve();
    await Promise.resolve();

    await window.fetch("/api/users", { method: "GET" });
    const getCall = mockFetch.mock.calls.find(
      (c) => c[0] === "/api/users" && (c[1]?.method ?? "GET") === "GET"
    );
    expect(getCall).toBeDefined();

    await window.fetch("/api/users", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name: "Synth" }),
    });
    const postCall = mockFetch.mock.calls.find(
      (c) => c[0] === "/api/users" && c[1]?.method === "POST"
    );
    expect(postCall).toBeDefined();
    const headers = new Headers(postCall?.[1]?.headers);
    expect(headers.get(API_TOKEN_HEADER)).toBe("test-token-123");

    vi.unstubAllGlobals();
  });
});
