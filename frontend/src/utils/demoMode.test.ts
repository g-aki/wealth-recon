import { beforeEach, describe, expect, it, vi } from "vitest";
import {
  DEMO_HEADER_NAME,
  installDemoFetchInterceptor,
  isDemoModeSelected,
  setDemoModeSelected,
} from "./demoMode";

describe("demoMode fetch interceptor", () => {
  const fetchSpy = vi.fn<(input: RequestInfo | URL, init?: RequestInit) => Promise<Response>>(
    async () => new Response("{}")
  );

  beforeEach(() => {
    window.localStorage.clear();
    fetchSpy.mockClear();
    window.fetch = fetchSpy as unknown as typeof window.fetch;
  });

  it("injects X-DB-Mode header only for same-origin /api/ calls when demo mode is selected", async () => {
    // Reset module state cleanly so install binds to our spy
    vi.resetModules();
    const mod = await import("./demoMode");
    mod.installDemoFetchInterceptor();

    expect(isDemoModeSelected()).toBe(false);
    await window.fetch("/api/users");
    expect(fetchSpy).toHaveBeenCalledTimes(1);
    expect(fetchSpy.mock.calls[0][1]).toBeUndefined();

    setDemoModeSelected(true);
    expect(isDemoModeSelected()).toBe(true);

    await window.fetch("/api/users?user_id=1");
    const init = fetchSpy.mock.calls[1][1] as RequestInit;
    expect(new Headers(init.headers).get(DEMO_HEADER_NAME)).toBe("demo");

    // External URLs must never receive X-DB-Mode
    await window.fetch("https://example.com/api/other");
    expect(fetchSpy.mock.calls[2][1]).toBeUndefined();

    // Non-API same-origin path must never receive X-DB-Mode
    await window.fetch("/static/logo.png");
    expect(fetchSpy.mock.calls[3][1]).toBeUndefined();

    // Turning off demo mode stops sending the header
    setDemoModeSelected(false);
    await window.fetch("/api/users");
    expect(fetchSpy.mock.calls[4][1]).toBeUndefined();
  });

  it("re-exports cleanly", () => {
    expect(typeof installDemoFetchInterceptor).toBe("function");
  });
});
