import { supabase } from "./supabase";
import { supabaseFallbackDownload, supabaseFallbackRequest } from "./supabaseFallback";

const rawApiBase = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.trim();

export const isApiConfigured = Boolean(rawApiBase || import.meta.env.DEV);

export const API_BASE_URL = (
  rawApiBase || (import.meta.env.DEV ? "http://127.0.0.1:8000/api/v1" : "")
).replace(/\/+$/, "");

// Cached access token updated via Supabase auth listener (avoids getSession() overhead per request)
let cachedToken: string | null = null;
let authListenerBound = false;

function ensureAuthListener() {
  if (authListenerBound || !supabase) return;
  authListenerBound = true;
  supabase.auth.onAuthStateChange((_event, session) => {
    cachedToken = session?.access_token ?? null;
    if (!session) {
      responseCache.clear();
    }
  });
}

// Fast in-memory GET cache + in-flight request deduplication for instantaneous tab switching
interface CacheEntry {
  data: any;
  timestamp: number;
}
const responseCache = new Map<string, CacheEntry>();
const inflightRequests = new Map<string, Promise<any>>();
const DEFAULT_CACHE_TTL_MS = 25_000;

export function invalidateApiCache(prefix?: string): void {
  if (!prefix) {
    responseCache.clear();
    return;
  }
  for (const key of responseCache.keys()) {
    if (key.includes(prefix)) {
      responseCache.delete(key);
    }
  }
}

export function getCachedApiData<T = any>(path: string): T | null {
  const entry = responseCache.get(path);
  return entry ? (entry.data as T) : null;
}

async function getAuthHeaders(isJson = true): Promise<Record<string, string>> {
  ensureAuthListener();
  const headers: Record<string, string> = {};
  if (isJson) {
    headers["Content-Type"] = "application/json";
  }
  if (!cachedToken && supabase) {
    const { data } = await supabase.auth.getSession();
    cachedToken = data.session?.access_token ?? null;
  }
  if (cachedToken) {
    headers["Authorization"] = `Bearer ${cachedToken}`;
  }
  return headers;
}

export async function apiRequest<T = any>(
  path: string,
  options: RequestInit = {},
  cacheOptions?: { ttlMs?: number; skipCache?: boolean },
): Promise<T> {
  const method = (options.method || "GET").toUpperCase();
  const isGet = method === "GET" && !options.body;
  const ttlMs = cacheOptions?.ttlMs ?? DEFAULT_CACHE_TTL_MS;

  // Return fresh cached GET instantly
  if (isGet && !cacheOptions?.skipCache) {
    const cached = responseCache.get(path);
    if (cached && Date.now() - cached.timestamp < ttlMs) {
      return cached.data as T;
    }
    const existing = inflightRequests.get(path);
    if (existing) {
      return existing as Promise<T>;
    }
  }

  const isFormData = options.body instanceof FormData;
  const run = (async (): Promise<T> => {
    let json: T;
    if (!API_BASE_URL) {
      // RLS-enforced direct Supabase mode when FastAPI container URL is not yet configured
      json = await supabaseFallbackRequest<T>(path, options);
    } else {
      const authHeaders = await getAuthHeaders(!isFormData);
      const resp = await fetch(`${API_BASE_URL}${path}`, {
        ...options,
        headers: {
          ...authHeaders,
          ...(options.headers || {}),
        },
      });
      if (!resp.ok) {
        let message = `Request failed (${resp.status})`;
        try {
          const errBody = await resp.json();
          message = errBody.detail || errBody.error || message;
        } catch {
          const txt = await resp.text();
          if (txt) message = txt.slice(0, 240);
        }
        throw new Error(message);
      }
      if (resp.status === 204) return undefined as T;
      json = (await resp.json()) as T;
    }

    if (isGet) {
      responseCache.set(path, { data: json, timestamp: Date.now() });
    } else if (method !== "GET" && !path.includes("/analyze-frame")) {
      // Auto-invalidate matching resource family on mutations so UI stays consistent
      const baseSegment = "/" + path.split("/").filter(Boolean)[0];
      invalidateApiCache(baseSegment);
      invalidateApiCache("/dashboard");
    }
    return json;
  })();

  if (isGet && !cacheOptions?.skipCache) {
    inflightRequests.set(path, run);
    run.finally(() => inflightRequests.delete(path)).catch(() => undefined);
  }

  return run;
}

export async function apiDownload(path: string, filename: string): Promise<void> {
  let blob: Blob;
  if (!API_BASE_URL) {
    blob = await supabaseFallbackDownload(path);
  } else {
    const headers = await getAuthHeaders(false);
    const resp = await fetch(`${API_BASE_URL}${path}`, { headers });
    if (!resp.ok) {
      throw new Error(`Export failed (${resp.status})`);
    }
    blob = await resp.blob();
  }
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}
