import type { Command, Envelope, Snapshot, StreamMessage } from './contract';

export type LiveStatus = 'connecting' | 'live' | 'reconnecting';

const BASE_DELAY_MS = 1000;
const MAX_DELAY_MS = 15_000;

export function backoffDelay(attempt: number): number {
  return Math.min(BASE_DELAY_MS * 2 ** attempt, MAX_DELAY_MS);
}

function trimBase(baseUrl: string): string {
  return baseUrl.replace(/\/+$/, '');
}

export function toStreamUrl(baseUrl: string): string {
  return `${trimBase(baseUrl).replace(/^http/, 'ws')}/stream`;
}

export interface LiveOptions {
  baseUrl: string;
  onSnapshot: (snapshot: Snapshot) => void;
  onEvent: (event: Envelope) => void;
  onStatus: (status: LiveStatus) => void;
  fetchFn?: typeof fetch;
  WebSocketCtor?: typeof WebSocket;
}

export interface LiveSource {
  start(): void;
  stop(): void;
  send(command: Command): Promise<void>;
}

export function createLiveSource(options: LiveOptions): LiveSource {
  const base = trimBase(options.baseUrl);
  const doFetch = options.fetchFn ?? ((...args: Parameters<typeof fetch>) => fetch(...args));
  const Socket = options.WebSocketCtor ?? WebSocket;

  let attempt = 0;
  let stopped = true;
  let socket: WebSocket | null = null;
  let timer: ReturnType<typeof setTimeout> | null = null;
  let session = 0;

  function scheduleReconnect(mine: number) {
    if (stopped || mine !== session) return;
    options.onStatus('reconnecting');
    const delay = backoffDelay(attempt);
    attempt += 1;
    timer = setTimeout(connect, delay);
  }

  async function connect() {
    timer = null;
    const mine = ++session;
    if (attempt === 0) options.onStatus('connecting');
    try {
      const res = await doFetch(`${base}/snapshot`);
      if (!res.ok) throw new Error(`snapshot ${res.status}`);
      const snapshot = (await res.json()) as Snapshot;
      if (stopped || mine !== session) return;
      options.onSnapshot(snapshot);
    } catch {
      scheduleReconnect(mine);
      return;
    }

    const ws = new Socket(toStreamUrl(base));
    socket = ws;
    ws.onopen = () => {
      if (mine !== session) return;
      attempt = 0;
      options.onStatus('live');
    };
    ws.onmessage = (e: MessageEvent<string>) => {
      if (mine !== session) return;
      try {
        const msg = JSON.parse(e.data) as StreamMessage;
        if (msg.kind === 'snapshot') options.onSnapshot(msg.data);
        else if (msg.kind === 'event') options.onEvent(msg.data);
      } catch {
        // A malformed frame must not take the stream down.
      }
    };
    ws.onclose = () => scheduleReconnect(mine);
  }

  return {
    start() {
      if (!stopped) return;
      stopped = false;
      attempt = 0;
      void connect();
    },
    stop() {
      stopped = true;
      session += 1;
      if (timer) clearTimeout(timer);
      timer = null;
      socket?.close();
      socket = null;
    },
    async send(command) {
      const res = await doFetch(`${base}/commands`, {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify(command),
      });
      if (!res.ok) throw new Error(`Command rejected (${res.status})`);
    },
  };
}
