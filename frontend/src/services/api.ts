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

export function setTokens(access: string, refresh?: string) {
  localStorage.setItem("vemu_access_token", access);
  if (refresh) localStorage.setItem("vemu_refresh_token", refresh);
}

export function clearTokens() {
  localStorage.removeItem("vemu_access_token");
  localStorage.removeItem("vemu_refresh_token");
}

async function tryRefresh(): Promise<boolean> {
  const refresh = localStorage.getItem("vemu_refresh_token");
  if (!refresh) return false;
  const res = await fetch(`${API_BASE}/auth/refresh`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ refresh_token: refresh })
  });
  if (!res.ok) {
    clearTokens();
    return false;
  }
  const data = await res.json();
  setTokens(data.access_token);
  return true;
}

export async function apiRequest<T = any>(path: string, options: RequestInit = {}, retry = true): Promise<T> {
  const headers: Record<string, string> = {
    ...(options.headers as Record<string, string>)
  };
  if (!(options.body instanceof FormData) && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }
  const token = getAccessToken();
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }

  const res = await fetch(`${API_BASE}${path}`, { ...options, headers });
  if (res.status === 401 && retry && (await tryRefresh())) {
    return apiRequest<T>(path, options, false);
  }
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: `HTTP ${res.status}` }));
    throw new Error(err.detail || "Request failed");
  }
  return res.json();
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
