export const API_TOKEN_HEADER = "X-Wealth-Recon-Token";

const MUTATING_METHODS = new Set(["POST", "PUT", "PATCH", "DELETE"]);

let cachedToken: string | null = null;
let inflightBootstrap: Promise<string | null> | null = null;
let installed = false;

function isSameOriginApiUrl(input: RequestInfo | URL): boolean {
  try {
    const raw =
      typeof input === "string"
        ? input
        : input instanceof URL
          ? input.toString()
          : input.url;
    if (raw.startsWith("/api/") || raw === "/api") {
      return true;
    }
    const parsed = new URL(raw, window.location.origin);
    return parsed.origin === window.location.origin && parsed.pathname.startsWith("/api/");
  } catch {
    return false;
  }
}

export function clearCachedApiToken(): void {
  cachedToken = null;
}

async function fetchBootstrapToken(origFetch: typeof window.fetch): Promise<string | null> {
  if (inflightBootstrap) {
    return inflightBootstrap;
  }
  inflightBootstrap = (async () => {
    try {
      const res = await origFetch("/api/bootstrap", { cache: "no-store" });
      if (!res.ok) return null;
      const data = await res.json();
      if (data && typeof data.api_token === "string" && data.api_token.length > 0) {
        cachedToken = data.api_token;
        return cachedToken;
      }
      return null;
    } catch {
      return null;
    } finally {
      inflightBootstrap = null;
    }
  })();
  return inflightBootstrap;
}

export function installApiTokenInterceptor(): void {
  if (installed || typeof window === "undefined" || typeof window.fetch !== "function") {
    return;
  }
  installed = true;
  const origFetch = window.fetch.bind(window);
  // Warm the in-memory token proactively on startup (never persisted to storage)
  void fetchBootstrapToken(origFetch);

  window.fetch = async (input: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
    const method = (
      init?.method ?? (input instanceof Request ? input.method : "GET")
    ).toUpperCase();

    if (!MUTATING_METHODS.has(method) || !isSameOriginApiUrl(input)) {
      return origFetch(input, init);
    }

    const token = cachedToken ?? (await fetchBootstrapToken(origFetch));
    const buildHeaders = (tok: string | null) => {
      const headers = new Headers(
        init?.headers ?? (input instanceof Request ? input.headers : undefined)
      );
      if (tok) {
        headers.set(API_TOKEN_HEADER, tok);
      }
      return headers;
    };

    const res = await origFetch(input, { ...init, headers: buildHeaders(token) });
    if (res.status === 403 && !(input instanceof Request && input.bodyUsed)) {
      // Backend may have restarted with a new per-launch token; refresh once and retry
      const fresh = await fetchBootstrapToken(origFetch);
      if (fresh && fresh !== token) {
        return origFetch(input, { ...init, headers: buildHeaders(fresh) });
      }
    }
    return res;
  };
}
