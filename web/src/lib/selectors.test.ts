import { describe, expect, it } from 'vitest';
import { makeOrder, makeRider, makeSnapshot, makeSuggestion, iso } from './fixtures';
import {
  alertsNewestFirst,
  atRiskOrders,
  groupOrdersByRider,
  idleAtHub,
  suggestionBenefit,
  noSuggestionNote,
  isOpen,
  kpiTiles,
  orderRisk,
  riderRows,
  riderStatus,
  splitSuggestions,
  suggestionSummary,
  topCause,
  worstRisk,
} from './selectors';

describe('orderRisk', () => {
  it('is late when the predicted arrival is after the promise', () => {
    expect(orderRisk(makeOrder({ slack_s: -1 }))).toBe('late');
  });
  it('is tight with less than 3 minutes spare', () => {
    expect(orderRisk(makeOrder({ slack_s: 0 }))).toBe('tight');
    expect(orderRisk(makeOrder({ slack_s: 179 }))).toBe('tight');
  });
  it('is on time from 3 minutes spare', () => {
    expect(orderRisk(makeOrder({ slack_s: 180 }))).toBe('ok');
  });
  it('trusts the at_risk flag over a missing slack', () => {
    expect(orderRisk(makeOrder({ slack_s: null, at_risk: true }))).toBe('late');
    expect(orderRisk(makeOrder({ slack_s: null, at_risk: false }))).toBe('unknown');
  });
});

describe('worstRisk', () => {
  it('ranks late over tight over ok', () => {
    expect(worstRisk(['ok', 'late', 'tight'])).toBe('late');
    expect(worstRisk(['ok', 'tight'])).toBe('tight');
    expect(worstRisk(['ok'])).toBe('ok');
    expect(worstRisk([])).toBe('none');
  });
});

describe('isOpen', () => {
  it('excludes delivered and failed orders', () => {
    expect(isOpen(makeOrder({ status: 'delivered' }))).toBe(false);
    expect(isOpen(makeOrder({ status: 'failed' }))).toBe(false);
    expect(isOpen(makeOrder({ status: 'assigned' }))).toBe(true);
    expect(isOpen(makeOrder({ status: 'placed', rider_id: null }))).toBe(true);
  });
});

describe('groupOrdersByRider', () => {
  it('groups open orders by rider, soonest arrival first', () => {
    const snap = makeSnapshot({
      orders: [
        makeOrder({ order_id: 'O2', rider_id: 'R1', eta_ts: iso(900) }),
        makeOrder({ order_id: 'O1', rider_id: 'R1', eta_ts: iso(300) }),
        makeOrder({ order_id: 'O3', rider_id: 'R2', eta_ts: iso(100) }),
        makeOrder({ order_id: 'O4', rider_id: 'R2', status: 'delivered' }),
        makeOrder({ order_id: 'O5', rider_id: null, status: 'placed', eta_ts: null }),
      ],
    });
    const g = groupOrdersByRider(snap);
    expect(g.byRider.get('R1')!.map((o) => o.order_id)).toEqual(['O1', 'O2']);
    expect(g.byRider.get('R2')!.map((o) => o.order_id)).toEqual(['O3']);
    expect(g.unassigned.map((o) => o.order_id)).toEqual(['O5']);
  });
});

describe('riderStatus', () => {
  it('stuck wins over everything', () => {
    expect(riderStatus(makeRider({ stuck: true }), 2)).toBe('stuck');
  });
  it('idle when nothing is carried', () => {
    expect(riderStatus(makeRider({ state: 'at_hub' }), 0)).toBe('idle');
  });
  it('returning when riding back empty', () => {
    expect(riderStatus(makeRider({ state: 'moving' }), 0)).toBe('returning');
    expect(riderStatus(makeRider({ state: 'at_drop' }), 0)).toBe('returning');
  });
  it('active when carrying orders', () => {
    expect(riderStatus(makeRider(), 1)).toBe('active');
  });
});

describe('riderRows', () => {
  it('pins stuck, overloaded and late riders first, then orders by rider number', () => {
    const snap = makeSnapshot({
      riders: [
        makeRider({ rider_id: 'R10' }),
        makeRider({ rider_id: 'R2', state: 'at_hub' }),
        makeRider({ rider_id: 'R3', overloaded: true }),
        makeRider({ rider_id: 'R4', stuck: true }),
        makeRider({ rider_id: 'R5' }),
      ],
      orders: [makeOrder({ order_id: 'O1', rider_id: 'R5', slack_s: -60 })],
    });
    const rows = riderRows(snap);
    expect(rows.map((r) => r.rider.rider_id)).toEqual(['R3', 'R4', 'R5', 'R2', 'R10']);
    expect(rows.find((r) => r.rider.rider_id === 'R5')!.risk).toBe('late');
    expect(rows.find((r) => r.rider.rider_id === 'R2')!.status).toBe('idle');
  });
});

describe('atRiskOrders', () => {
  it('lists at-risk orders by smallest slack with the top cause', () => {
    const snap = makeSnapshot({
      orders: [
        makeOrder({
          order_id: 'O1',
          slack_s: -60,
          causes: [
            { cause: 'rain', seconds: 30 },
            { cause: 'traffic', seconds: 120 },
          ],
        }),
        makeOrder({ order_id: 'O2', slack_s: -400, causes: [] }),
        makeOrder({ order_id: 'O3', slack_s: 500 }),
      ],
    });
    const list = atRiskOrders(snap);
    expect(list.map((o) => o.order_id)).toEqual(['O2', 'O1']);
    expect(topCause(list[1])).toEqual({ cause: 'traffic', seconds: 120 });
    expect(topCause(list[0])).toBeNull();
  });
});

describe('suggestions', () => {
  it('shows at most three, largest saving first, and counts the rest', () => {
    const s = (id: string, saves: number) => makeSuggestion({ suggestion_id: id, saves_s: saves });
    const all = [s('a', 60), s('b', 600), s('c', 300), s('d', 120), s('e', 30)];
    const collapsed = splitSuggestions(all, false);
    expect(collapsed.visible.map((x) => x.suggestion_id)).toEqual(['b', 'c', 'd']);
    expect(collapsed.hidden).toBe(2);
    const open = splitSuggestions(all, true);
    expect(open.visible).toHaveLength(5);
    expect(open.hidden).toBe(0);
  });

  it('summarises moves in one plain line', () => {
    expect(suggestionSummary(makeSuggestion())).toBe('Move order O1 from R1 to R2');
    const multi = makeSuggestion({
      kind: 'rescue',
      moves: [
        { order_id: 'O1', from: 'R7', to: 'R3', saves_s: 100 },
        { order_id: 'O2', from: 'R7', to: 'R3', saves_s: 200 },
      ],
    });
    expect(suggestionSummary(multi)).toBe('Rescue 2 orders from R7 to R3');
    const split = makeSuggestion({
      kind: 'split',
      moves: [{ order_id: 'O9', from: 'R4', to: 'R14', saves_s: 100 }],
    });
    expect(suggestionSummary(split)).toBe('Split off order O9 from R4 to R14');
    const spread = makeSuggestion({
      moves: [
        { order_id: 'O1', from: 'R1', to: 'R2', saves_s: 1 },
        { order_id: 'O2', from: 'R3', to: 'R4', saves_s: 1 },
      ],
    });
    expect(suggestionSummary(spread)).toBe('Move 2 orders between riders');
    expect(suggestionSummary({ ...spread, kind: 'rescue' })).toBe('Rescue 2 orders from R1 and R3');
  });
});

describe('alertsNewestFirst', () => {
  it('sorts by simulated time, newest first', () => {
    const mk = (id: string, off: number) => ({
      alert_id: id,
      severity: 'info' as const,
      code: 'X',
      message: id,
      refs: {},
      sim_ts: iso(off),
    });
    const sorted = alertsNewestFirst([mk('a', -300), mk('b', 0), mk('c', -60)]);
    expect(sorted.map((a) => a.alert_id)).toEqual(['b', 'c', 'a']);
  });
});

describe('kpiTiles', () => {
  it('turns the snapshot into the four tiles', () => {
    const snap = makeSnapshot({
      kpis: {
        on_time_pct: 92.5,
        delivered: 40,
        late: 3,
        open_orders: 22,
        at_risk: 2,
        riders_active: 11,
        riders_idle: 3,
        riders_stuck: 1,
        overloaded: 1,
      },
      naive_vs_auto: { naive_on_time_pct: 84, auto_on_time_pct: 95 },
      orders: [makeOrder({ order_id: 'O1', slack_s: -60 }), makeOrder({ order_id: 'O2', slack_s: -300 })],
    });
    const t = kpiTiles(snap);
    expect(t.onTime.value).toBe('92.5%');
    expect(t.onTime.comparison).toBe('Naive dispatch 84% vs auto 95%');
    expect(t.atRisk.value).toBe('2');
    expect(t.atRisk.tone).toBe('warning');
    expect(t.riders.value).toBe('15');
    expect(t.riders.parts).toEqual([
      { label: 'Active', value: 11 },
      { label: 'Idle', value: 3 },
      { label: 'Stuck', value: 1 },
    ]);
    expect(t.overloaded.tone).toBe('warning');
  });
  it('shows no on-time rate before anything is delivered', () => {
    const snap = makeSnapshot();
    snap.kpis = { ...snap.kpis, on_time_pct: 100, delivered: 0 };
    const t = kpiTiles(snap);
    expect(t.onTime.value).toBe('–');
    expect(t.onTime.detail).toBe('No deliveries yet');
  });
  it('counts the same at-risk orders the at-risk list shows', () => {
    const snap = makeSnapshot({
      kpis: { ...makeSnapshot().kpis, at_risk: 2, open_orders: 3 },
      orders: [
        makeOrder({ order_id: 'O1', slack_s: -120 }),
        makeOrder({ order_id: 'O2', slack_s: 400, at_risk: true }),
        makeOrder({ order_id: 'O3', slack_s: 900 }),
      ],
    });
    const t = kpiTiles(snap);
    expect(t.atRisk.value).toBe(String(atRiskOrders(snap).length));
    expect(t.atRisk.value).toBe('1');
  });
  it('is calm when nothing is wrong and omits comparison when unavailable', () => {
    const t = kpiTiles(makeSnapshot());
    expect(t.atRisk.tone).toBe('calm');
    expect(t.overloaded.tone).toBe('calm');
    expect(t.onTime.comparison).toBeNull();
  });
});

describe('idleAtHub', () => {
  it('collects only riders with nothing to do who are at the hub', () => {
    const snap = makeSnapshot({
      riders: [
        makeRider({ rider_id: 'R1', state: 'at_hub' }),
        makeRider({ rider_id: 'R2', state: 'moving' }),
        makeRider({ rider_id: 'R3', state: 'at_hub', orders: ['O1'] }),
        makeRider({ rider_id: 'R4', state: 'at_hub', stuck: true }),
      ],
      orders: [makeOrder({ order_id: 'O1', rider_id: 'R3', status: 'assigned' })],
    });
    expect([...idleAtHub(riderRows(snap))]).toEqual(['R1']);
  });
});

describe('suggestionBenefit', () => {
  it('leads with the time saved', () => {
    expect(suggestionBenefit(makeSuggestion({ kind: 'reassign', saves_s: 300 }))).toBe('Saves 5 min');
  });
  it('explains a split that saves no time by the capacity it restores', () => {
    expect(suggestionBenefit(makeSuggestion({ kind: 'split', saves_s: 0 }))).toBe('Brings the vehicle back within capacity');
  });
  it('still leads with time when a split also saves minutes', () => {
    expect(suggestionBenefit(makeSuggestion({ kind: 'split', saves_s: 240 }))).toBe('Saves 4 min');
  });
});

describe('noSuggestionNote', () => {
  it('says all is well only when nothing is at risk or overloaded', () => {
    expect(noSuggestionNote(makeSnapshot({ orders: [] }))).toBe('Nothing to reassign. Every promise looks safe.');
  });
  it('does not claim promises are safe while orders are at risk', () => {
    const snap = makeSnapshot({ orders: [makeOrder({ order_id: 'O1', slack_s: -60 })] });
    expect(noSuggestionNote(snap)).toBe('No reassignment would help right now. The optimizer keeps checking.');
  });
});
