import { describe, expect, it, vi, afterEach } from "vitest";
import { ApiError, apiDelete, apiGet, apiPatch, apiPost, apiUpload } from "./client";

describe("api client", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("returns parsed JSON on 200 OK for GET/POST/PATCH/DELETE/UPLOAD", async () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockImplementation(async () =>
      new Response(JSON.stringify({ ok: true }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      })
    );

    expect(await apiGet<{ ok: boolean }>("/api/health")).toEqual({ ok: true });
    expect(await apiPost<{ ok: boolean }>("/api/test", { a: 1 })).toEqual({ ok: true });
    expect(await apiPatch<{ ok: boolean }>("/api/test/1", { b: 2 })).toEqual({ ok: true });
    expect(await apiDelete<{ ok: boolean }>("/api/test/1")).toEqual({ ok: true });
    expect(await apiUpload<{ ok: boolean }>("/api/upload", new FormData())).toEqual({ ok: true });
    expect(fetchSpy).toHaveBeenCalledTimes(5);
  });

  it("throws ApiError with JSON detail or plain-text fallback on non-OK response", async () => {
    vi.spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ detail: "User not found" }), {
          status: 404,
          headers: { "Content-Type": "application/json" },
        })
      )
      .mockResolvedValueOnce(new Response("Upstream gateway error", { status: 502 }));

    await expect(apiPost("/api/users", { name: "x" })).rejects.toMatchObject({
      name: "ApiError",
      status: 404,
      detail: "User not found",
    });

    await expect(apiGet("/api/fail")).rejects.toMatchObject({
      name: "ApiError",
      status: 502,
      detail: "Upstream gateway error",
    });

    expect(new ApiError(400, "bad")).toBeInstanceOf(Error);
  });
});
