import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { makeSnapshot } from './fixtures';
import { backoffDelay, createLiveSource, toStreamUrl, type LiveStatus } from './live';
import type { Command, Snapshot, StreamMessage } from './contract';

describe('backoffDelay', () => {
  it('doubles from one second and caps at fifteen', () => {
    expect([0, 1, 2, 3, 4, 5, 9].map(backoffDelay)).toEqual([1000, 2000, 4000, 8000, 15000, 15000, 15000]);
  });
});

describe('toStreamUrl', () => {
  it('swaps the scheme and tolerates a trailing slash', () => {
    expect(toStreamUrl('http://localhost:8080')).toBe('ws://localhost:8080/stream');
    expect(toStreamUrl('https://dispatch.example.com/')).toBe('wss://dispatch.example.com/stream');
  });
});

class FakeSocket {
  static all: FakeSocket[] = [];
  onopen: (() => void) | null = null;
  onmessage: ((e: { data: string }) => void) | null = null;
  onclose: (() => void) | null = null;
  onerror: (() => void) | null = null;
  closed = false;
  constructor(public url: string) {
    FakeSocket.all.push(this);
  }
  close() {
    this.closed = true;
  }
  open() {
    this.onopen?.();
  }
  push(msg: StreamMessage) {
    this.onmessage?.({ data: JSON.stringify(msg) });
  }
  drop() {
    this.onclose?.();
  }
}

function setup(fetchImpl?: (url: string, init?: RequestInit) => Promise<Response>) {
  const snaps: Snapshot[] = [];
  const statuses: LiveStatus[] = [];
  const events: string[] = [];
  const fetchFn = vi.fn(
    fetchImpl ??
      (async () => new Response(JSON.stringify(makeSnapshot({ sim_speed: 5 })), { status: 200 })),
  );
  const source = createLiveSource({
    baseUrl: 'http://dispatch.test',
    onSnapshot: (s) => snaps.push(s),
    onEvent: (e) => events.push(e.type),
    onStatus: (s) => statuses.push(s),
    fetchFn: fetchFn as unknown as typeof fetch,
    WebSocketCtor: FakeSocket as unknown as typeof WebSocket,
  });
  return { source, snaps, statuses, events, fetchFn };
}

const flush = async () => {
  await vi.advanceTimersByTimeAsync(0);
};

describe('createLiveSource', () => {
  beforeEach(() => {
    vi.useFakeTimers();
    FakeSocket.all = [];
  });
  afterEach(() => vi.useRealTimers());

  it('loads the snapshot first, then streams', async () => {
    const t = setup();
    t.source.start();
    await flush();
    expect(t.fetchFn.mock.calls[0][0]).toBe('http://dispatch.test/snapshot');
    expect(t.snaps).toHaveLength(1);
    expect(FakeSocket.all[0].url).toBe('ws://dispatch.test/stream');
    FakeSocket.all[0].open();
    expect(t.statuses).toEqual(['connecting', 'live']);
    FakeSocket.all[0].push({ kind: 'snapshot', data: makeSnapshot({ sim_speed: 10 }) });
    expect(t.snaps.at(-1)!.sim_speed).toBe(10);
    FakeSocket.all[0].push({
      kind: 'event',
      data: { v: 1, type: 'alert', sim_ts: '', wall_ts: '', hub_id: 'H', rider_id: null, order_id: null, data: {} },
    });
    expect(t.events).toEqual(['alert']);
  });

  it('reconnects with backoff after the socket drops, and resets once open', async () => {
    const t = setup();
    t.source.start();
    await flush();
    FakeSocket.all[0].open();
    FakeSocket.all[0].drop();
    expect(t.statuses.at(-1)).toBe('reconnecting');
    await vi.advanceTimersByTimeAsync(999);
    expect(t.fetchFn).toHaveBeenCalledTimes(1);
    await vi.advanceTimersByTimeAsync(1);
    expect(t.fetchFn).toHaveBeenCalledTimes(2);
    FakeSocket.all[1].drop();
    await vi.advanceTimersByTimeAsync(1999);
    expect(t.fetchFn).toHaveBeenCalledTimes(2);
    await vi.advanceTimersByTimeAsync(1);
    expect(t.fetchFn).toHaveBeenCalledTimes(3);
    FakeSocket.all[2].open();
    FakeSocket.all[2].drop();
    await vi.advanceTimersByTimeAsync(1000);
    expect(t.fetchFn).toHaveBeenCalledTimes(4);
  });

  it('retries when the snapshot request fails', async () => {
    let calls = 0;
    const t = setup(async () => {
      calls += 1;
      if (calls === 1) throw new Error('offline');
      return new Response(JSON.stringify(makeSnapshot()), { status: 200 });
    });
    t.source.start();
    await flush();
    expect(t.statuses).toEqual(['connecting', 'reconnecting']);
    await vi.advanceTimersByTimeAsync(1000);
    expect(t.snaps).toHaveLength(1);
  });

  it('stops cleanly', async () => {
    const t = setup();
    t.source.start();
    await flush();
    t.source.stop();
    expect(FakeSocket.all[0].closed).toBe(true);
    FakeSocket.all[0].drop();
    await vi.advanceTimersByTimeAsync(60_000);
    expect(t.fetchFn).toHaveBeenCalledTimes(1);
  });

  it('posts commands as json and rejects on a non-2xx answer', async () => {
    const t = setup(async (url, init) => {
      if (url.endsWith('/commands')) return new Response(init?.body as string, { status: 422 });
      return new Response(JSON.stringify(makeSnapshot()), { status: 200 });
    });
    const cmd: Command = { type: 'command.dispatch_mode', data: { mode: 'auto' } };
    await expect(t.source.send(cmd)).rejects.toThrow(/422/);
    const call = t.fetchFn.mock.calls.find((c) => String(c[0]).endsWith('/commands'))!;
    expect(call[1]?.method).toBe('POST');
    expect(JSON.parse(call[1]?.body as string)).toEqual(cmd);
  });
});
