import { describe, expect, it } from 'vitest';
import { iso, makeOrder, NOW } from './fixtures';
import { buildTicks, layoutLane, offsetToPct, WINDOW_S } from './gantt';

describe('offsetToPct', () => {
  it('maps the 40 minute window onto 0 to 100', () => {
    expect(WINDOW_S).toBe(2400);
    expect(offsetToPct(0)).toBe(0);
    expect(offsetToPct(1200)).toBe(50);
    expect(offsetToPct(2400)).toBe(100);
  });
  it('clamps outside the window', () => {
    expect(offsetToPct(-90)).toBe(0);
    expect(offsetToPct(5000)).toBe(100);
  });
});

describe('buildTicks', () => {
  const ticks = buildTicks(NOW);
  it('has a tick every 5 minutes from now to +40', () => {
    expect(ticks).toHaveLength(9);
    expect(ticks.map((t) => t.offsetMin)).toEqual([0, 5, 10, 15, 20, 25, 30, 35, 40]);
    expect(ticks[1].leftPct).toBeCloseTo(12.5);
    expect(ticks[8].leftPct).toBe(100);
  });
  it('labels now and offsets, with the wall clock time', () => {
    expect(ticks[0].label).toBe('Now');
    expect(ticks[0].clock).toBe('12:00');
    expect(ticks[2].label).toBe('+10 min');
    expect(ticks[2].clock).toBe('12:10');
    expect(ticks[2].major).toBe(true);
    expect(ticks[1].major).toBe(false);
  });
});

describe('layoutLane', () => {
  it('counts orders that have no arrival estimate yet', () => {
    const orders = [makeOrder({ order_id: 'O1', eta_ts: null, slack_s: null }), makeOrder({ order_id: 'O2', eta_ts: iso(600) })];
    const { bars, pending } = layoutLane(orders, NOW);
    expect(bars.map((b) => b.orderId)).toEqual(['O2']);
    expect(pending).toBe(1);
  });

  it('lays orders end to end from now to each arrival', () => {
    const orders = [
      makeOrder({ order_id: 'O1', eta_ts: iso(600), promise_ts: iso(1200), slack_s: 600 }),
      makeOrder({ order_id: 'O2', eta_ts: iso(1200), promise_ts: iso(1260), slack_s: 60 }),
    ];
    const { bars, beyond } = layoutLane(orders, NOW);
    expect(beyond).toBe(0);
    expect(bars.map((b) => [b.orderId, b.startPct, b.endPct])).toEqual([
      ['O1', 0, 25],
      ['O2', 25, 50],
    ]);
    expect(bars[0].risk).toBe('ok');
    expect(bars[1].risk).toBe('tight');
  });

  it('puts a promise marker where the promise falls', () => {
    const [bar] = layoutLane(
      [makeOrder({ eta_ts: iso(600), promise_ts: iso(1800), slack_s: 1200 })],
      NOW,
    ).bars;
    expect(bar.promisePct).toBe(75);
    expect(bar.promiseOutside).toBeNull();
  });

  it('flags promises outside the window instead of drawing them off-track', () => {
    const late = layoutLane([makeOrder({ eta_ts: iso(600), promise_ts: iso(3600), slack_s: 3000 })], NOW).bars[0];
    expect(late.promisePct).toBe(100);
    expect(late.promiseOutside).toBe('after');
    const past = layoutLane([makeOrder({ eta_ts: iso(600), promise_ts: iso(-60), slack_s: -660 })], NOW).bars[0];
    expect(past.promisePct).toBe(0);
    expect(past.promiseOutside).toBe('before');
  });

  it('clips bars that run past the window and counts bars entirely beyond it', () => {
    const orders = [
      makeOrder({ order_id: 'O1', eta_ts: iso(2000), slack_s: 400, promise_ts: iso(2400) }),
      makeOrder({ order_id: 'O2', eta_ts: iso(3000), slack_s: 100, promise_ts: iso(3100) }),
      makeOrder({ order_id: 'O3', eta_ts: iso(3600), slack_s: 100, promise_ts: iso(3700) }),
    ];
    const { bars, beyond } = layoutLane(orders, NOW);
    expect(bars.map((b) => b.orderId)).toEqual(['O1', 'O2']);
    expect(bars[1].endPct).toBe(100);
    expect(bars[1].clipped).toBe(true);
    expect(bars[0].clipped).toBe(false);
    expect(beyond).toBe(1);
  });

  it('keeps tiny and overdue bars visible', () => {
    const { bars } = layoutLane([makeOrder({ eta_ts: iso(-30), slack_s: -400, promise_ts: iso(-430) })], NOW);
    expect(bars[0].startPct).toBe(0);
    expect(bars[0].widthPct).toBeGreaterThanOrEqual(2);
  });

  it('skips orders without an arrival estimate', () => {
    const { bars, beyond } = layoutLane([makeOrder({ eta_ts: null, slack_s: null })], NOW);
    expect(bars).toEqual([]);
    expect(beyond).toBe(0);
  });
});
