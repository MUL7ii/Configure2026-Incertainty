'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import type { Command, Snapshot } from './contract';
import { applyEvent } from './events';
import { createLiveSource, type LiveSource, type LiveStatus } from './live';
import { createMockEngine, type MockEngine } from './mock/engine';

export type ConnectionStatus = LiveStatus | 'demo';

export interface DispatchState {
  snapshot: Snapshot | null;
  status: ConnectionStatus;
  demo: boolean;
  send: (command: Command) => Promise<void>;
}

const DISPATCH_URL = process.env.NEXT_PUBLIC_DISPATCH_URL?.trim() || '';
const MOCK_TICK_MS = 1000;

interface Pending {
  mode?: Snapshot['mode'];
  speed?: number;
  hidden: string[];
}

function withPending(snapshot: Snapshot | null, pending: Pending): Snapshot | null {
  if (!snapshot) return null;
  return {
    ...snapshot,
    mode: pending.mode ?? snapshot.mode,
    sim_speed: pending.speed ?? snapshot.sim_speed,
    suggestions: snapshot.suggestions.filter((s) => !pending.hidden.includes(s.suggestion_id)),
  };
}

export function useDispatch(): DispatchState {
  const [raw, setRaw] = useState<Snapshot | null>(null);
  const [status, setStatus] = useState<ConnectionStatus>(DISPATCH_URL ? 'connecting' : 'demo');
  const [pending, setPending] = useState<Pending>({ hidden: [] });
  const live = useRef<LiveSource | null>(null);
  const mock = useRef<MockEngine | null>(null);

  useEffect(() => {
    const onSnapshot = (next: Snapshot) => {
      setRaw(next);
      setPending((p) => (p.mode || p.speed || p.hidden.length ? { hidden: [] } : p));
    };

    if (DISPATCH_URL) {
      const source = createLiveSource({
        baseUrl: DISPATCH_URL,
        onSnapshot,
        onEvent: (event) => setRaw((prev) => (prev ? applyEvent(prev, event) : prev)),
        onStatus: setStatus,
      });
      live.current = source;
      source.start();
      return () => {
        source.stop();
        live.current = null;
      };
    }

    const engine = createMockEngine();
    mock.current = engine;
    onSnapshot(engine.snapshot());
    const timer = setInterval(() => {
      engine.advance(engine.snapshot().sim_speed);
      onSnapshot(engine.snapshot());
    }, MOCK_TICK_MS);
    return () => {
      clearInterval(timer);
      mock.current = null;
    };
  }, []);

  const send = useCallback(async (command: Command) => {
    setPending((p) => {
      switch (command.type) {
        case 'command.dispatch_mode':
          return { ...p, mode: command.data.mode };
        case 'command.sim_speed':
          return { ...p, speed: command.data.factor };
        case 'command.accept_suggestion':
        case 'command.dismiss_suggestion':
          return { ...p, hidden: [...p.hidden, command.data.suggestion_id] };
        default:
          return p;
      }
    });
    try {
      if (mock.current) {
        mock.current.command(command);
        setRaw(mock.current.snapshot());
        setPending({ hidden: [] });
      } else if (live.current) {
        await live.current.send(command);
      }
    } catch (error) {
      setPending({ hidden: [] });
      throw error;
    }
  }, []);

  return { snapshot: withPending(raw, pending), status, demo: !DISPATCH_URL, send };
}
