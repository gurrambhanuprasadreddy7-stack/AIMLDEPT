// Use a same-origin API by default. In development Vite proxies /api and
// /uploads to the FastAPI process, so the app works unchanged on localhost,
// another laptop, or a phone that opens the Vite Network URL. Production should
// use the same reverse-proxy layout, or set VITE_API_BASE_URL at build time.
const configuredApiBase = (import.meta.env.VITE_API_BASE_URL || "")
  .trim()
  .replace(/\/+$/, "");

function withApiVersion(base: string): string {
  if (!base) return "/api/v1";
  return /\/api\/v1$/i.test(base) ? base : `${base}/api/v1`;
}

const API_BASE = withApiVersion(configuredApiBase);

const API_ORIGIN = (() => {
  if (!configuredApiBase) return "";
  try {
    return new URL(configuredApiBase).origin;
  } catch {
    return "";
  }
})();

/**
 * Resolve API-served file paths (for example /uploads/images/...) against the
 * API origin. When the frontend and API share an origin this is a no-op.
 * Absolute, protocol-relative, data, and blob URLs are returned unchanged.
 */
export function assetUrl(url?: string | null): string {
  if (!url) return "";
  if (/^(?:[a-z][a-z0-9+.-]*:|\/\/)/i.test(url)) return url;
  if (!url.startsWith("/") || !API_ORIGIN) return url;
  return `${API_ORIGIN}${url}`;
}

export function getAccessToken(): string | null {
  return localStorage.getItem("vemu_access_token");
}

// Incremented whenever credentials are cleared. An in-flight refresh compares
// this value before storing its result, so signing out cannot be undone by a
// refresh response that arrives a moment later.
let tokenEpoch = 0;

export function setTokens(access: string, refresh?: string) {
  tokenEpoch += 1;
  localStorage.setItem("vemu_access_token", access);
  if (refresh) localStorage.setItem("vemu_refresh_token", refresh);
}

export function clearTokens() {
  tokenEpoch += 1;
  localStorage.removeItem("vemu_access_token");
  localStorage.removeItem("vemu_refresh_token");
}

// Share one refresh request across every 401 that arrives at the same time.
// Without this, a page that loads several protected resources at once fires a
// refresh request per failure.
let refreshPromise: Promise<boolean> | null = null;

async function tryRefresh(): Promise<boolean> {
  if (!refreshPromise) {
    refreshPromise = (async () => {
      const epoch = tokenEpoch;
      const refresh = localStorage.getItem("vemu_refresh_token");
      if (!refresh) return false;
      try {
        const res = await fetch(`${API_BASE}/auth/refresh`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ refresh_token: refresh })
        });
        if (!res.ok) {
          // Keep the tokens on a transient 5xx/network problem so the user can
          // retry; only discard credentials the API has explicitly rejected.
          if ([400, 401, 403].includes(res.status)) clearTokens();
          return false;
        }
        const data = await res.json();
        if (!data?.access_token) {
          clearTokens();
          return false;
        }
        // Signing out while this request was in flight wins.
        if (epoch !== tokenEpoch) return false;
        setTokens(data.access_token, data.refresh_token);
        return true;
      } catch {
        return false;
      }
    })().finally(() => {
      refreshPromise = null;
    });
  }
  return refreshPromise;
}

export class ApiError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

function formatApiError(detail: unknown, fallback: string): string {
  if (typeof detail === "string" && detail.trim()) return detail;
  if (Array.isArray(detail)) {
    const messages = detail
      .map((item) => {
        if (typeof item === "string") return item;
        if (item && typeof item === "object" && "msg" in item) {
          return String((item as { msg?: unknown }).msg ?? "");
        }
        return "";
      })
      .filter(Boolean);
    if (messages.length) return messages.join(" ");
  }
  if (detail && typeof detail === "object") {
    try {
      return JSON.stringify(detail);
    } catch {
      return fallback;
    }
  }
  return fallback;
}

export async function apiRequest<T = any>(path: string, options: RequestInit = {}, retry = true): Promise<T> {
  const headers: Record<string, string> = {
    ...(options.headers as Record<string, string>)
  };
  // Only set a content type when a JSON body is actually present. Sending it
  // on GET requests turns a simple cross-origin request into a preflight.
  if (options.body != null && !(options.body instanceof FormData) && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }
  const token = getAccessToken();
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }

  let res: Response;
  try {
    res = await fetch(`${API_BASE}${path}`, { ...options, headers });
  } catch {
    throw new ApiError(
      "Unable to reach the server. Check your connection and try again.",
      0
    );
  }
  if (res.status === 401 && retry && (await tryRefresh())) {
    return apiRequest<T>(path, options, false);
  }
  if (!res.ok) {
    const body = await res.json().catch(() => null);
    const detail = body && typeof body === "object" && "detail" in body
      ? (body as { detail?: unknown }).detail
      : null;
    throw new ApiError(
      formatApiError(detail, `Request failed (HTTP ${res.status}).`),
      res.status
    );
  }
  if (res.status === 204) return undefined as T;
  const text = await res.text();
  if (!text) return undefined as T;
  try {
    return JSON.parse(text) as T;
  } catch {
    return text as unknown as T;
  }
}

/**
 * Download a file from a URL returned by the API (for example the one-time
 * credentials link). The URL may be an absolute API URL or a path beginning
 * with /api/v1. A 410 response means the one-time link was already used.
 */
export async function downloadOneTimeFile(url: string, filename: string) {
  const token = getAccessToken();
  // The API returns either an absolute URL or a path such as
  // /api/v1/admin/...; resolve relative paths against the API origin so
  // one-time downloads work when the frontend and API use different origins.
  const absoluteUrl = /^https?:\/\//i.test(url)
    ? url
    : new URL(assetUrl(url), window.location.origin).toString();
  const res = await fetch(absoluteUrl, {
    cache: "no-store",
    headers: token ? { Authorization: `Bearer ${token}` } : {}
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: `HTTP ${res.status}` }));
    throw new Error(err.detail || "Failed to download the file");
  }
  const blob = await res.blob();
  const objectUrl = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = objectUrl;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(objectUrl);
}

export async function downloadProtectedFile(path: string, filename: string) {
  const token = getAccessToken();
  const res = await fetch(`${API_BASE}${path}`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {}
  });
  if (!res.ok) throw new Error("Failed to download report");
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

export { API_BASE };
