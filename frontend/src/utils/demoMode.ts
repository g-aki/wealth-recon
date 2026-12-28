export const DEMO_STORAGE_KEY = "wealth_recon_db_mode";
export const DEMO_HEADER_NAME = "X-DB-Mode";

let installed = false;

export function isDemoModeSelected(): boolean {
  try {
    return window.localStorage.getItem(DEMO_STORAGE_KEY) === "demo";
  } catch {
    return false;
  }
}

export function setDemoModeSelected(enabled: boolean): void {
  try {
    if (enabled) {
      window.localStorage.setItem(DEMO_STORAGE_KEY, "demo");
    } else {
      window.localStorage.removeItem(DEMO_STORAGE_KEY);
    }
  } catch {
    // Ignore storage errors (e.g. restricted browser contexts)
  }
}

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

export function installDemoFetchInterceptor(): void {
  if (installed || typeof window === "undefined" || typeof window.fetch !== "function") {
    return;
  }
  installed = true;
  const origFetch = window.fetch.bind(window);
  window.fetch = (input: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
    if (!isDemoModeSelected() || !isSameOriginApiUrl(input)) {
      return origFetch(input, init);
    }
    const headers = new Headers(
      init?.headers ?? (input instanceof Request ? input.headers : undefined)
    );
    headers.set(DEMO_HEADER_NAME, "demo");
    return origFetch(input, { ...init, headers });
  };
}
