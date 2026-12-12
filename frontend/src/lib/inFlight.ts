import type { AxiosInstance, AxiosRequestConfig } from 'axios';

const inflightRequests = new Map<string, Promise<unknown>>();

function canonicalizeParams(params: unknown): string {
  if (!params || typeof params !== 'object') return '';
  if (params instanceof URLSearchParams) return params.toString();
  const entries = Object.entries(params as Record<string, unknown>)
    .filter(([, value]) => value !== undefined && value !== null)
    .sort(([a], [b]) => a.localeCompare(b));
  return JSON.stringify(entries);
}

/**
 * Coalesces identical concurrent calls sharing a key while keeping the request
 * uncached once settled so subsequent polls always observe live state.
 */
export function coalesceInFlight<T>(key: string, fetcher: () => Promise<T>): Promise<T> {
  const existing = inflightRequests.get(key) as Promise<T> | undefined;
  if (existing) {
    return existing;
  }

  const pending = fetcher().finally(() => {
    if (inflightRequests.get(key) === pending) {
      inflightRequests.delete(key);
    }
  });
  inflightRequests.set(key, pending);
  return pending;
}

/**
 * Deduplicates concurrent identical Axios GET requests triggered by React
 * StrictMode double-mounts or parallel panel initialization.
 */
export async function coalescedGet<T>(
  client: AxiosInstance,
  url: string,
  config?: AxiosRequestConfig,
): Promise<T> {
  let tokenScope = 'anon';
  try {
    tokenScope = typeof localStorage !== 'undefined' ? localStorage.getItem('aegis_token') || 'anon' : 'anon';
  } catch {
    tokenScope = 'anon';
  }
  const key = `GET:${tokenScope}:${url}:${canonicalizeParams(config?.params)}`;
  return coalesceInFlight(key, async () => {
    const { data } = await client.get<T>(url, config);
    return data;
  });
}
