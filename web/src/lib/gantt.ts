import type { Order } from './contract';
import { formatClock } from './format';
import { orderRisk, type OrderRisk } from './selectors';

export const WINDOW_MIN = 40;
export const WINDOW_S = WINDOW_MIN * 60;
export const TICK_MIN = 5;
const MIN_BAR_PCT = 2;

export function offsetToPct(offsetS: number): number {
  return (Math.min(Math.max(offsetS, 0), WINDOW_S) / WINDOW_S) * 100;
}

export interface Tick {
  offsetMin: number;
  leftPct: number;
  label: string;
  clock: string;
  major: boolean;
}

export function buildTicks(nowTs: string): Tick[] {
  const now = new Date(nowTs).getTime();
  const ticks: Tick[] = [];
  for (let m = 0; m <= WINDOW_MIN; m += TICK_MIN) {
    ticks.push({
      offsetMin: m,
      leftPct: offsetToPct(m * 60),
      label: m === 0 ? 'Now' : `+${m} min`,
      clock: formatClock(now + m * 60_000, false),
      major: m % 10 === 0,
    });
  }
  return ticks;
}

export interface LaneBar {
  orderId: string;
  order: Order;
  startPct: number;
  endPct: number;
  widthPct: number;
  risk: OrderRisk;
  clipped: boolean;
  promisePct: number;
  promiseOutside: 'before' | 'after' | null;
}

export interface LaneLayout {
  bars: LaneBar[];
  beyond: number;
  pending: number;
}

/**
 * A rider drives their orders one after another, so each bar starts where the
 * previous order arrives (the first starts now) and ends at its own arrival.
 * Orders must already be sorted by arrival.
 */
export function layoutLane(orders: Order[], nowTs: string): LaneLayout {
  const now = new Date(nowTs).getTime();
  const bars: LaneBar[] = [];
  let beyond = 0;
  let pending = 0;
  let cursorS = 0;

  for (const order of orders) {
    if (!order.eta_ts) {
      pending += 1;
      continue;
    }
    const etaS = (new Date(order.eta_ts).getTime() - now) / 1000;
    const startS = Math.min(Math.max(cursorS, 0), Math.max(etaS, 0));
    cursorS = Math.max(cursorS, etaS);
    if (startS >= WINDOW_S) {
      beyond += 1;
      continue;
    }
    const startPct = offsetToPct(startS);
    const endPct = Math.max(offsetToPct(etaS), Math.min(startPct + MIN_BAR_PCT, 100));
    const promiseS = (new Date(order.promise_ts).getTime() - now) / 1000;
    bars.push({
      orderId: order.order_id,
      order,
      startPct,
      endPct,
      widthPct: endPct - startPct,
      risk: orderRisk(order),
      clipped: etaS > WINDOW_S,
      promisePct: offsetToPct(promiseS),
      promiseOutside: promiseS < 0 ? 'before' : promiseS > WINDOW_S ? 'after' : null,
    });
  }
  return { bars, beyond, pending };
}
