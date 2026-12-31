import { renderHook, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { usePortfolioData } from "./usePortfolioData";

describe("usePortfolioData", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    localStorage.clear();
  });

  it("loads users and portfolio endpoints with AbortSignal and populates state", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.startsWith("/api/users")) {
        return new Response(JSON.stringify({ users: [{ id: 1, name: "Default", slug: "default", files_count: 0, holdings_count: 0, transactions_count: 0 }] }), { status: 200 });
      }
      if (url.startsWith("/api/dashboard/summary")) {
        return new Response(JSON.stringify({ kpis: { current_value: 1000 }, asset_allocation: [], source_files: [] }), { status: 200 });
      }
      if (url.startsWith("/api/holdings") || url.startsWith("/api/transactions") || url.startsWith("/api/fund-ledger")) {
        return new Response(JSON.stringify({ items: [], summary: {} }), { status: 200 });
      }
      return new Response(JSON.stringify({}), { status: 200 });
    });

    const { result } = renderHook(() => usePortfolioData());

    await waitFor(() => expect(result.current.loading).toBe(false));
    expect(result.current.error).toBeNull();
    expect(result.current.users).toHaveLength(1);
    expect(result.current.kpis?.current_value).toBe(1000);
  });

  it("skips portfolio fetches when no users exist yet", async () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.startsWith("/api/users")) {
        return new Response(JSON.stringify({ users: [] }), { status: 200 });
      }
      return new Response(JSON.stringify({}), { status: 200 });
    });

    const { result } = renderHook(() => usePortfolioData());

    await waitFor(() => expect(result.current.loading).toBe(false));
    expect(result.current.usersLoaded).toBe(true);
    expect(result.current.users).toHaveLength(0);
    expect(result.current.error).toBeNull();
    expect(fetchSpy).toHaveBeenCalledTimes(1);
  });

  it("surfaces ApiError detail when an API endpoint fails", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.startsWith("/api/users")) {
        return new Response(
          JSON.stringify({ users: [{ id: 1, name: "Priya", slug: "priya", files_count: 0, holdings_count: 0, transactions_count: 0 }] }),
          { status: 200 }
        );
      }
      if (url.startsWith("/api/dashboard/summary")) {
        return new Response(JSON.stringify({ detail: "Database unavailable" }), { status: 503 });
      }
      return new Response(JSON.stringify({ items: [] }), { status: 200 });
    });

    const { result } = renderHook(() => usePortfolioData());

    await waitFor(() => expect(result.current.loading).toBe(false));
    expect(result.current.error).toBe("Database unavailable");
  });

  it("sets usersError instead of silently showing onboarding when /api/users fails", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.startsWith("/api/users")) {
        return new Response(JSON.stringify({ detail: "Internal Server Error" }), { status: 500 });
      }
      return new Response(JSON.stringify({}), { status: 200 });
    });

    const { result } = renderHook(() => usePortfolioData());

    await waitFor(() => expect(result.current.usersLoaded).toBe(true));
    expect(result.current.users).toHaveLength(0);
    expect(result.current.usersError).toContain("Unable to reach the backend API");
  });
});
