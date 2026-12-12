import { describe, expect, it, vi } from 'vitest';

vi.mock('../contexts/AuthContext', () => ({
  useAuth: () => ({
    user: { id: 'u-1', email: 'alice@example.com' },
    session: { access_token: 'tok-1' },
    loading: false,
  }),
}));

const selectWorkspaceByIdMock = vi.fn();

vi.mock('../contexts/WorkspaceContext', () => ({
  useWorkspace: () => ({
    workspaces: [
      { id: 'ws-1', name: 'SecOps', slug: 'secops', owner_id: 'u-1', role: 'owner', created_at: '', updated_at: '' },
      { id: 'ws-2', name: 'Payments', slug: 'payments', owner_id: 'u-1', role: 'admin', created_at: '', updated_at: '' },
    ],
    currentWorkspace: { id: 'ws-1', name: 'SecOps', slug: 'secops', owner_id: 'u-1', role: 'owner', created_at: '', updated_at: '' },
    selectWorkspaceById: selectWorkspaceByIdMock,
  }),
}));

describe('workspace target selector', () => {
  it('WorkplaceTargetSelector renders active workplace and excludes personal', async () => {
    const React = await import('react');
    const { renderToStaticMarkup } = await import('react-dom/server');
    const { default: WorkplaceTargetSelector } = await import('../components/WorkplaceTargetSelector');

    const html = renderToStaticMarkup(React.createElement(WorkplaceTargetSelector));
    expect(html).toContain('Which workplace are you working in?');
    expect(html).toContain('SecOps');
    expect(html).toContain('Personal excluded');
  });

  it('buildWorkspaceWebSocketUrl chooses ws or wss matching page protocol', async () => {
    const { buildWorkspaceWebSocketUrl } = await import('../services/workspaceService');
    expect(
      buildWorkspaceWebSocketUrl('ws-123', 'tok abc', { protocol: 'http:', host: 'localhost:3000' }),
    ).toBe('ws://localhost:3000/api/workspaces/ws-123/ws?token=tok%20abc');
    expect(
      buildWorkspaceWebSocketUrl('ws-123', 'tok', { protocol: 'https:', host: 'aegis.sec' }),
    ).toBe('wss://aegis.sec/api/workspaces/ws-123/ws?token=tok');
  });

  it('e2ee utilities wrap room keys, encrypt messages, and backup/restore identity keys', async () => {
    const {
      getOrCreateIdentityKeyPair,
      importPrivateIdentityKey,
      generateWorkspaceAesKey,
      wrapWorkspaceKeyForMember,
      unwrapWorkspaceKeyFromEnvelope,
      encryptChatPayload,
      decryptChatPayload,
      encryptIdentityBackup,
      decryptIdentityBackup,
    } = await import('../lib/e2ee');

    const alicePair = await getOrCreateIdentityKeyPair('alice-1');
    const bobPair = await getOrCreateIdentityKeyPair('bob-1');
    const alicePriv = await importPrivateIdentityKey(alicePair.privateKeyJwk);
    const bobPriv = await importPrivateIdentityKey(bobPair.privateKeyJwk);

    const { key: roomKey } = await generateWorkspaceAesKey();
    const wrapped = await wrapWorkspaceKeyForMember(roomKey, alicePriv, bobPair.publicKeyJwk);
    const unwrapped = await unwrapWorkspaceKeyFromEnvelope(
      bobPriv,
      alicePair.publicKeyJwk,
      wrapped.wrapped_key,
      wrapped.iv,
    );

    const cipher = await encryptChatPayload(roomKey, {
      content: 'Zero-knowledge briefing note',
      reply_preview: 'Prev',
      reply_sender_name: 'Alice',
    });
    const plain = await decryptChatPayload(unwrapped.key, cipher.ciphertext, cipher.iv);
    expect(plain.content).toBe('Zero-knowledge briefing note');
    expect(plain.reply_preview).toBe('Prev');

    const backup = await encryptIdentityBackup(alicePair, 'strong-passphrase-99');
    const restored = await decryptIdentityBackup(backup, 'strong-passphrase-99');
    expect(restored.publicKeyJwk.x).toBe(alicePair.publicKeyJwk.x);
  });

  it('createWorkspaceChatSocket cancels StrictMode unmount before opening and avoids closing CONNECTING sockets mid-handshake', async () => {
    vi.useFakeTimers();
    const created: Array<{
      readyState: number;
      close: ReturnType<typeof vi.fn>;
      onopen: (() => void) | null;
      onclose: ((ev: { code: number }) => void) | null;
    }> = [];

    class MockWebSocket {
      static CONNECTING = 0;
      static OPEN = 1;
      static CLOSING = 2;
      static CLOSED = 3;

      readyState = 0;
      onopen: (() => void) | null = null;
      onmessage: ((ev: { data: string }) => void) | null = null;
      onclose: ((ev: { code: number }) => void) | null = null;
      close = vi.fn((code?: number) => {
        this.readyState = MockWebSocket.CLOSED;
        this.onclose?.({ code: code ?? 1000 });
      });
      send = vi.fn();

      constructor(_url: string) {
        created.push(this);
      }
    }

    vi.stubGlobal('WebSocket', MockWebSocket);
    vi.stubGlobal('localStorage', { getItem: () => 'tok-1' });

    try {
      const { createWorkspaceChatSocket } = await import('../services/workspaceService');
      const statuses: string[] = [];

      // 1. StrictMode-style immediate mount + close opens zero WebSockets
      const s1 = createWorkspaceChatSocket('ws-1', { onStatusChange: (s) => statuses.push(s) });
      s1.close();
      await vi.runAllTimersAsync();
      expect(created).toHaveLength(0);

      // 2. Closing while CONNECTING waits for onopen to close with 1000 instead of aborting mid-handshake
      const s2 = createWorkspaceChatSocket('ws-1', { onStatusChange: (s) => statuses.push(s) });
      await vi.advanceTimersByTimeAsync(0);
      expect(created).toHaveLength(1);
      expect(created[0].readyState).toBe(MockWebSocket.CONNECTING);

      s2.close();
      expect(created[0].close).not.toHaveBeenCalled();

      created[0].readyState = MockWebSocket.OPEN;
      created[0].onopen?.();
      expect(created[0].close).toHaveBeenCalledWith(1000, 'Client closed');
      expect(statuses[statuses.length - 1]).toBe('disconnected');
    } finally {
      vi.unstubAllGlobals();
      vi.useRealTimers();
    }
  });

  it('clearAllE2EEKeys removes identity and room keys without clearing theme preferences', async () => {
    const store = new Map<string, string>([
      ['aegis_e2ee_identity_u1', '{"publicKeyJwk":{},"privateKeyJwk":{}}'],
      ['aegis_e2ee_room_key_u1_ws1_v1', 'abc123'],
      ['aegis_e2ee_identity_u2', '{"publicKeyJwk":{},"privateKeyJwk":{}}'],
      ['aegis-theme', 'dark'],
    ]);
    vi.stubGlobal('localStorage', {
      get length() {
        return store.size;
      },
      key: (i: number) => [...store.keys()][i] ?? null,
      getItem: (k: string) => store.get(k) ?? null,
      setItem: (k: string, v: string) => {
        store.set(k, v);
      },
      removeItem: (k: string) => {
        store.delete(k);
      },
    });

    try {
      const { clearAllE2EEKeys } = await import('../lib/e2ee');
      clearAllE2EEKeys('u1');
      expect(store.has('aegis_e2ee_identity_u1')).toBe(false);
      expect(store.has('aegis_e2ee_room_key_u1_ws1_v1')).toBe(false);
      expect(store.has('aegis_e2ee_identity_u2')).toBe(true);

      clearAllE2EEKeys();
      expect(store.has('aegis_e2ee_identity_u2')).toBe(false);
      expect(store.get('aegis-theme')).toBe('dark');
    } finally {
      vi.unstubAllGlobals();
    }
  });

  it('coalesceInFlight deduplicates concurrent identical async calls and releases on completion', async () => {
    const { coalesceInFlight } = await import('../lib/inFlight');
    let invocations = 0;
    const fetcher = async () => {
      invocations += 1;
      return `ok-${invocations}`;
    };

    const [a, b] = await Promise.all([
      coalesceInFlight('key-1', fetcher),
      coalesceInFlight('key-1', fetcher),
    ]);
    expect(a).toBe('ok-1');
    expect(b).toBe('ok-1');
    expect(invocations).toBe(1);

    const c = await coalesceInFlight('key-1', fetcher);
    expect(c).toBe('ok-2');
    expect(invocations).toBe(2);
  });
});
