const DEFAULT_API_BASE = '/api';

function readEnvApiBaseUrl(): string | undefined {
  return import.meta.env?.VITE_API_BASE_URL;
}

/**
 * Resolve the backend `/api` base URL from `VITE_API_BASE_URL`, falling back
 * to the same-origin `/api` proxy path used by Vite dev server and Nginx.
 */
export function getApiBaseUrl(configuredBaseUrl?: string): string {
  const raw = (configuredBaseUrl ?? readEnvApiBaseUrl() ?? '').trim().replace(/\/+$/, '');
  if (!raw) {
    return DEFAULT_API_BASE;
  }

  if (/^https?:\/\//i.test(raw)) {
    const parsed = new URL(raw);
    const pathname = parsed.pathname.replace(/\/+$/, '');
    const apiPath = !pathname || pathname === '/' ? DEFAULT_API_BASE : pathname;
    return `${parsed.origin}${apiPath}`;
  }

  return raw.startsWith('/') ? raw : `/${raw}`;
}

/**
 * Build a full API URL for a route relative to `/api` (e.g. `/auth/me`).
 */
export function buildApiUrl(path: string, configuredBaseUrl?: string): string {
  const base = getApiBaseUrl(configuredBaseUrl);
  const normalizedPath = path.startsWith('/') ? path : `/${path}`;
  return `${base}${normalizedPath}`;
}

/**
 * Build the WebSocket `/api` base URL (`ws://` or `wss://`), deriving from an
 * absolute `VITE_API_BASE_URL` when configured or the page location otherwise.
 */
export function buildWebSocketApiBase(
  loc?: Pick<Location, 'protocol' | 'host'>,
  configuredBaseUrl?: string,
): string {
  const useExplicitLocation = loc !== undefined && configuredBaseUrl === undefined;
  if (!useExplicitLocation) {
    const base = getApiBaseUrl(configuredBaseUrl);
    if (/^https?:\/\//i.test(base)) {
      const parsed = new URL(base);
      const wsProtocol = parsed.protocol === 'https:' ? 'wss:' : 'ws:';
      const pathname = parsed.pathname.replace(/\/+$/, '');
      return `${wsProtocol}//${parsed.host}${pathname}`;
    }
  }

  const targetLoc =
    loc ??
    (typeof window !== 'undefined'
      ? window.location
      : { protocol: 'http:', host: 'localhost:3000' });
  const wsProtocol = targetLoc.protocol === 'https:' ? 'wss:' : 'ws:';
  const relativeBase = getApiBaseUrl(useExplicitLocation ? DEFAULT_API_BASE : configuredBaseUrl);
  const relativePath = relativeBase.startsWith('/') ? relativeBase : `/${relativeBase}`;
  return `${wsProtocol}//${targetLoc.host}${relativePath}`;
}
