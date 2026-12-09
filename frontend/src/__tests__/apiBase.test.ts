import { describe, expect, it } from 'vitest';
import { buildApiUrl, buildWebSocketApiBase, getApiBaseUrl } from '../lib/apiBase';
import { buildWorkspaceWebSocketUrl } from '../services/workspaceService';

describe('apiBase URL resolution', () => {
  it('defaults to /api when empty or relative', () => {
    expect(getApiBaseUrl('')).toBe('/api');
    expect(getApiBaseUrl('   ')).toBe('/api');
    expect(getApiBaseUrl('/api/')).toBe('/api');
    expect(buildApiUrl('/auth/me', '')).toBe('/api/auth/me');
  });

  it('normalizes absolute backend URLs with or without /api suffix', () => {
    expect(getApiBaseUrl('https://aegis-api.onrender.com/api/')).toBe('https://aegis-api.onrender.com/api');
    expect(getApiBaseUrl('https://aegis-api.onrender.com')).toBe('https://aegis-api.onrender.com/api');
    expect(buildApiUrl('/auth/oauth/google', 'https://aegis-api.onrender.com')).toBe(
      'https://aegis-api.onrender.com/api/auth/oauth/google',
    );
  });

  it('derives ws/wss WebSocket URLs from configured backend URL or page location', () => {
    expect(buildWebSocketApiBase(undefined, 'https://aegis-api.onrender.com/api')).toBe(
      'wss://aegis-api.onrender.com/api',
    );
    expect(buildWebSocketApiBase(undefined, 'http://localhost:8000/api')).toBe(
      'ws://localhost:8000/api',
    );
    expect(
      buildWorkspaceWebSocketUrl(
        'ws-42',
        'tok 1',
        { protocol: 'https:', host: 'aegis.vercel.app' },
        'https://aegis-api.onrender.com',
      ),
    ).toBe('wss://aegis-api.onrender.com/api/workspaces/ws-42/ws?token=tok%201');
  });
});
