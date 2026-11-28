import { describe, expect, it } from 'vitest';
import type { Snapshot } from '../contract';
import { createMockEngine } from './engine';
import { orderRisk } from '../selectors';

const LOCALITIES = [
  'West Mambalam',
  'Kodambakkam',
  'Teynampet',
  'Nandanam',
  'CIT Nagar',
  'Ashok Nagar',
  'Alwarpet',
  'Vadapalani',
  'Mahalinga Puram',
  'Saidapet',
  'Nungambakkam',
  'Gopalapuram',
  'Kotturpuram',
];

const open = (s: Snapshot) => s.orders.filter((o) => o.status !== 'delivered' && o.status !== 'failed');

describe('mock engine: initial snapshot', () => {
  const snap = createMockEngine().snapshot();

  it('is the T. Nagar hub with the default fleet', () => {
    expect(snap.hub).toMatchObject({ hub_id: 'TNAGAR-01', name: 'T. Nagar', lat: 13.0418, lon: 80.2341 });
    expect(snap.riders).toHaveLength(15);
    const kinds = (from: number, to: number) => new Set(snap.riders.slice(from, to).map((r) => r.vehicle));
    expect(snap.riders.map((r) => r.rider_id)).toEqual(Array.from({ length: 15 }, (_, i) => `R${i + 1}`));
    expect([...kinds(0, 10)]).toEqual(['bike']);
    expect([...kinds(10, 13)]).toEqual(['ev_scooter']);
    expect([...kinds(13, 15)]).toEqual(['cargo_3w']);
    expect(snap.riders[0]).toMatchObject({ cap_kg: 12, cap_l: 40 });
    expect(snap.riders[10].battery_pct).not.toBeNull();
    expect(snap.riders[0].battery_pct).toBeNull();
  });

  it('uses real localities and a Chennai clock', () => {
    expect(snap.sim_ts).toMatch(/\+05:30$/);
    for (const o of snap.orders) expect(LOCALITIES).toContain(o.locality);
  });

  it('is internally consistent', () => {
    for (const o of open(snap)) {
      if (o.rider_id) {
        const r = snap.riders.find((x) => x.rider_id === o.rider_id)!;
        expect(r.orders).toContain(o.order_id);
      }
      expect(new Date(o.promise_ts).getTime() - new Date(o.placed_ts).getTime()).toBe(30 * 60 * 1000);
    }
    for (const r of snap.riders) {
      const mine = open(snap).filter((o) => o.rider_id === r.rider_id);
      expect(r.orders.sort()).toEqual(mine.map((o) => o.order_id).sort());
      expect(r.load_kg).toBeCloseTo(mine.reduce((s, o) => s + o.weight_kg, 0), 5);
      expect(r.overloaded).toBe(r.load_kg > r.cap_kg || r.load_l > r.cap_l);
    }
    const k = snap.kpis;
    expect(k.open_orders).toBe(open(snap).length);
    expect(k.at_risk).toBe(open(snap).filter((o) => orderRisk(o) === 'late').length);
    expect(k.riders_active + k.riders_idle + k.riders_stuck).toBe(15);
    expect(k.overloaded).toBe(snap.riders.filter((r) => r.overloaded).length);
    expect(k.on_time_pct).toBeCloseTo(((k.delivered - k.late) / k.delivered) * 100, 1);
  });

  it('opens with something worth a dispatcher look, but not a crisis', () => {
    expect(snap.kpis.overloaded).toBe(1);
    expect(snap.kpis.at_risk).toBeGreaterThanOrEqual(1);
    expect(snap.kpis.at_risk).toBeLessThanOrEqual(4);
    expect(snap.suggestions.length).toBeGreaterThanOrEqual(1);
    expect(snap.mode).toBe('suggest');
    expect(snap.sim_speed).toBe(1);
    expect(snap.naive_vs_auto).not.toBeNull();
  });

  it('explains every at-risk order', () => {
    const risky = snap.orders.filter((o) => o.at_risk);
    expect(risky.length).toBeGreaterThan(0);
    for (const o of risky) expect(o.causes.length).toBeGreaterThan(0);
    for (const s of snap.suggestions) {
      expect(s.moves.length).toBeGreaterThan(0);
      expect(s.explain.constraints_ok).toContain('capacity');
      expect(s.saves_s).toBeGreaterThan(0);
    }
  });
});

describe('mock engine: time', () => {
  it('is deterministic for a seed', () => {
    const a = createMockEngine({ seed: 7 });
    const b = createMockEngine({ seed: 7 });
    for (let i = 0; i < 30; i++) {
      a.advance(10);
      b.advance(10);
    }
    expect(a.snapshot()).toEqual(b.snapshot());
    const c = createMockEngine({ seed: 8 });
    for (let i = 0; i < 30; i++) c.advance(10);
    expect(c.snapshot()).not.toEqual(a.snapshot());
  });

  it('moves the clock and the riders, and delivers orders', () => {
    const e = createMockEngine();
    const before = e.snapshot();
    e.advance(600);
    const after = e.snapshot();
    expect(new Date(after.sim_ts).getTime() - new Date(before.sim_ts).getTime()).toBe(600_000);
    expect(after.kpis.delivered).toBeGreaterThan(before.kpis.delivered);
    const moved = after.riders.filter((r, i) => r.lat !== before.riders[i].lat || r.lon !== before.riders[i].lon);
    expect(moved.length).toBeGreaterThan(5);
  });

  it('keeps ordering coming, and forgets delivered orders after 30 minutes', () => {
    const e = createMockEngine();
    e.advance(3600);
    const s = e.snapshot();
    expect(open(s).length).toBeGreaterThan(8);
    const now = new Date(s.sim_ts).getTime();
    for (const o of s.orders.filter((x) => x.status === 'delivered')) {
      expect(now - new Date(o.eta_ts ?? o.promise_ts).getTime()).toBeLessThanOrEqual(30 * 60 * 1000);
    }
  });
});

describe('mock engine: commands', () => {
  it('switches dispatch mode and speed', () => {
    const e = createMockEngine();
    e.command({ type: 'command.dispatch_mode', data: { mode: 'auto' } });
    e.command({ type: 'command.sim_speed', data: { factor: 10 } });
    expect(e.snapshot()).toMatchObject({ mode: 'auto', sim_speed: 10 });
  });

  it('rain slows everyone and shows up as a cause', () => {
    const e = createMockEngine();
    const before = e.snapshot();
    e.command({ type: 'command.scenario', data: { name: 'rain', params: {} } });
    const after = e.snapshot();
    expect(after.scenarios_active).toEqual(['rain']);
    const slower = after.orders.filter((o) => {
      const b = before.orders.find((x) => x.order_id === o.order_id);
      return b && b.slack_s !== null && o.slack_s !== null && o.slack_s < b.slack_s;
    });
    expect(slower.length).toBeGreaterThan(5);
    expect(after.orders.some((o) => o.causes.some((c) => c.cause === 'rain'))).toBe(true);
    expect(after.alerts.some((a) => /rain/i.test(a.message))).toBe(true);
  });

  it('a jam on Anna Salai is a traffic cause for riders near it', () => {
    const e = createMockEngine();
    e.command({ type: 'command.scenario', data: { name: 'jam', params: {} } });
    const s = e.snapshot();
    expect(s.scenarios_active).toContain('jam');
    expect(s.orders.some((o) => o.causes.some((c) => c.cause === 'traffic'))).toBe(true);
  });

  it('a puncture sticks the chosen rider and proposes a rescue', () => {
    const e = createMockEngine();
    e.command({ type: 'command.scenario', data: { name: 'puncture', params: { rider_id: 'R7' } } });
    const s = e.snapshot();
    const r7 = s.riders.find((r) => r.rider_id === 'R7')!;
    expect(r7.stuck).toBe(true);
    expect(r7.stuck_since).not.toBeNull();
    expect(s.kpis.riders_stuck).toBe(1);
    expect(s.alerts.some((a) => a.severity === 'critical' && a.refs.rider_id === 'R7')).toBe(true);
    expect(s.orders.filter((o) => o.rider_id === 'R7').every((o) => o.causes.some((c) => c.cause === 'stuck'))).toBe(true);
    expect(s.suggestions.some((x) => x.kind === 'rescue' && x.moves.every((m) => m.from === 'R7'))).toBe(true);
  });

  it('puncture defaults to R7', () => {
    const e = createMockEngine();
    e.command({ type: 'command.scenario', data: { name: 'puncture', params: {} } });
    expect(e.snapshot().riders.find((r) => r.rider_id === 'R7')!.stuck).toBe(true);
  });

  it('a stuck rider recovers on their own after a while', () => {
    const e = createMockEngine();
    e.command({ type: 'command.scenario', data: { name: 'puncture', params: { rider_id: 'R2' } } });
    e.advance(15 * 60);
    expect(e.snapshot().riders.find((r) => r.rider_id === 'R2')!.stuck).toBe(false);
    expect(e.snapshot().scenarios_active).not.toContain('puncture');
  });

  it('lunch surge floods the hub with orders', () => {
    const calm = createMockEngine({ seed: 3 });
    const surge = createMockEngine({ seed: 3 });
    surge.command({ type: 'command.scenario', data: { name: 'lunch_surge', params: {} } });
    calm.advance(600);
    surge.advance(600);
    const placed = (s: Snapshot) => s.orders.length + s.kpis.delivered;
    expect(placed(surge.snapshot())).toBeGreaterThan(placed(calm.snapshot()) + 5);
  });

  it('customer not home delays the rider and explains it', () => {
    const e = createMockEngine();
    e.command({ type: 'command.scenario', data: { name: 'not_home', params: {} } });
    const s = e.snapshot();
    expect(s.orders.some((o) => o.causes.some((c) => c.cause === 'not_home'))).toBe(true);
  });

  it('a scenario can be ended on request', () => {
    const e = createMockEngine();
    e.command({ type: 'command.scenario', data: { name: 'rain', params: {} } });
    e.command({ type: 'command.scenario', data: { name: 'rain', params: { end: true } } });
    expect(e.snapshot().scenarios_active).toEqual([]);
  });

  it('accepting a suggestion moves the orders and clears it', () => {
    const e = createMockEngine();
    e.command({ type: 'command.scenario', data: { name: 'puncture', params: { rider_id: 'R7' } } });
    const s = e.snapshot();
    const rescue = s.suggestions.find((x) => x.kind === 'rescue')!;
    const move = rescue.moves[0];
    e.command({ type: 'command.accept_suggestion', data: { suggestion_id: rescue.suggestion_id } });
    const after = e.snapshot();
    expect(after.suggestions.find((x) => x.suggestion_id === rescue.suggestion_id)).toBeUndefined();
    expect(after.orders.find((o) => o.order_id === move.order_id)!.rider_id).toBe(move.to);
    expect(after.kpis.at_risk).toBeLessThanOrEqual(s.kpis.at_risk);
  });

  it('dismissing a suggestion removes it and it does not come straight back', () => {
    const e = createMockEngine();
    const first = e.snapshot().suggestions[0];
    e.command({ type: 'command.dismiss_suggestion', data: { suggestion_id: first.suggestion_id } });
    e.advance(30);
    const after = e.snapshot();
    expect(after.suggestions.find((x) => x.suggestion_id === first.suggestion_id)).toBeUndefined();
    const same = after.suggestions.find(
      (x) => x.moves.map((m) => `${m.order_id}>${m.to}`).join() === first.moves.map((m) => `${m.order_id}>${m.to}`).join(),
    );
    expect(same).toBeUndefined();
  });

  it('auto mode applies fixes without asking', () => {
    const e = createMockEngine();
    e.command({ type: 'command.dispatch_mode', data: { mode: 'auto' } });
    e.command({ type: 'command.scenario', data: { name: 'puncture', params: { rider_id: 'R7' } } });
    e.advance(30);
    const s = e.snapshot();
    expect(s.suggestions).toEqual([]);
    expect(s.orders.filter((o) => o.rider_id === 'R7' && o.status !== 'delivered')).toEqual([]);
    expect(s.orders.some((o) => o.assigned_by === 'auto')).toBe(true);
  });

  it('never loads a rider past capacity by accepting a suggestion', () => {
    const e = createMockEngine();
    for (let i = 0; i < 20; i++) {
      for (const sg of e.snapshot().suggestions) {
        e.command({ type: 'command.accept_suggestion', data: { suggestion_id: sg.suggestion_id } });
      }
      e.advance(60);
    }
    const mid = e.snapshot();
    const bulkOnBike = mid.orders.some(
      (o) => o.bulk && o.status !== 'delivered' && mid.riders.find((r) => r.rider_id === o.rider_id)?.vehicle !== 'cargo_3w' && o.rider_id,
    );
    expect(bulkOnBike).toBe(false);
  });
});
