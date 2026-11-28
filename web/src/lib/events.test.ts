import { describe, expect, it } from 'vitest';
import type { Envelope } from './contract';
import { applyEvent } from './events';
import { iso, makeSnapshot, makeSuggestion } from './fixtures';

function env(type: string, data: Record<string, unknown>, extra: Partial<Envelope> = {}): Envelope {
  return { v: 1, type, sim_ts: iso(30), wall_ts: '', hub_id: 'TNAGAR-01', rider_id: null, order_id: null, data, ...extra };
}

describe('applyEvent', () => {
  it('adds a new alert once', () => {
    const e = env('alert', { alert_id: 'A1', severity: 'critical', code: 'STUCK', message: 'Rider R7 is stuck', refs: { rider_id: 'R7' } });
    const once = applyEvent(makeSnapshot(), e);
    expect(once.alerts).toHaveLength(1);
    expect(once.alerts[0]).toMatchObject({ alert_id: 'A1', sim_ts: iso(30) });
    expect(applyEvent(once, e).alerts).toHaveLength(1);
  });

  it('keeps only the last 50 alerts', () => {
    let snap = makeSnapshot();
    for (let i = 0; i < 55; i++) {
      snap = applyEvent(snap, env('alert', { alert_id: `A${i}`, severity: 'info', code: 'X', message: 'm', refs: {} }));
    }
    expect(snap.alerts).toHaveLength(50);
    expect(snap.alerts.some((a) => a.alert_id === 'A54')).toBe(true);
    expect(snap.alerts.some((a) => a.alert_id === 'A0')).toBe(false);
  });

  it('adds suggestions and removes them when closed', () => {
    const added = applyEvent(
      makeSnapshot(),
      env('dispatch.suggestion', {
        suggestion_id: 'S9',
        kind: 'rescue',
        moves: [{ order_id: 'O1', from: 'R7', to: 'R3', saves_s: 120 }],
        saves_s: 120,
        explain: { late_before_s: 300, late_after_s: 0, constraints_ok: ['capacity'], alternatives: 4 },
      }),
    );
    expect(added.suggestions).toHaveLength(1);
    expect(added.suggestions[0]).toMatchObject({ suggestion_id: 'S9', kind: 'rescue', created_ts: iso(30) });
    const closed = applyEvent(added, env('dispatch.suggestion_closed', { suggestion_id: 'S9', outcome: 'accepted' }));
    expect(closed.suggestions).toEqual([]);
  });

  it('tracks active scenarios', () => {
    const started = applyEvent(makeSnapshot(), env('scenario.started', { name: 'rain', params: {} }));
    expect(started.scenarios_active).toEqual(['rain']);
    expect(applyEvent(started, env('scenario.started', { name: 'rain', params: {} })).scenarios_active).toEqual(['rain']);
    const ended = applyEvent(started, env('scenario.ended', { name: 'rain' }));
    expect(ended.scenarios_active).toEqual([]);
  });

  it('ignores other events and never mutates its input', () => {
    const snap = makeSnapshot({ suggestions: [makeSuggestion()] });
    const before = JSON.stringify(snap);
    expect(applyEvent(snap, env('rider.position', {}))).toBe(snap);
    applyEvent(snap, env('dispatch.suggestion_closed', { suggestion_id: 'S1', outcome: 'dismissed' }));
    expect(JSON.stringify(snap)).toBe(before);
  });
});
