import type { Alert, Cause, Order, Rider, Snapshot, Suggestion } from './contract';
import { formatMinutes, formatPercent } from './format';

export type Risk = 'ok' | 'tight' | 'late';
export type OrderRisk = Risk | 'unknown';
export type RiderRisk = Risk | 'none';
export type RiderStatus = 'stuck' | 'idle' | 'returning' | 'active';

export const TIGHT_SLACK_S = 180;
export const MAX_VISIBLE_SUGGESTIONS = 3;

const RISK_RANK: Record<Risk, number> = { ok: 0, tight: 1, late: 2 };

export function orderRisk(order: Order): OrderRisk {
  if (order.slack_s === null) return order.at_risk ? 'late' : 'unknown';
  if (order.slack_s < 0) return 'late';
  if (order.slack_s < TIGHT_SLACK_S) return 'tight';
  return 'ok';
}

export function worstRisk(risks: OrderRisk[]): RiderRisk {
  let worst: RiderRisk = 'none';
  for (const r of risks) {
    if (r === 'unknown') continue;
    if (worst === 'none' || RISK_RANK[r] > RISK_RANK[worst]) worst = r;
  }
  return worst;
}

export function isOpen(order: Order): boolean {
  return order.status !== 'delivered' && order.status !== 'failed';
}

function etaMs(order: Order): number {
  return order.eta_ts ? new Date(order.eta_ts).getTime() : Number.POSITIVE_INFINITY;
}

export function groupOrdersByRider(snapshot: Snapshot): { byRider: Map<string, Order[]>; unassigned: Order[] } {
  const byRider = new Map<string, Order[]>();
  const unassigned: Order[] = [];
  for (const order of snapshot.orders) {
    if (!isOpen(order)) continue;
    if (!order.rider_id) {
      unassigned.push(order);
      continue;
    }
    const list = byRider.get(order.rider_id);
    if (list) list.push(order);
    else byRider.set(order.rider_id, [order]);
  }
  for (const list of byRider.values()) list.sort((a, b) => etaMs(a) - etaMs(b));
  return { byRider, unassigned };
}

export function riderStatus(rider: Rider, openOrderCount: number): RiderStatus {
  if (rider.stuck) return 'stuck';
  if (openOrderCount > 0) return 'active';
  return rider.state === 'at_hub' || rider.state === 'idle' ? 'idle' : 'returning';
}

export interface RiderRow {
  rider: Rider;
  orders: Order[];
  status: RiderStatus;
  risk: RiderRisk;
  needsAttention: boolean;
}

function riderNumber(id: string): number {
  const n = Number.parseInt(id.replace(/\D/g, ''), 10);
  return Number.isNaN(n) ? Number.MAX_SAFE_INTEGER : n;
}

export function riderRows(snapshot: Snapshot): RiderRow[] {
  const { byRider } = groupOrdersByRider(snapshot);
  const rows = snapshot.riders.map((rider): RiderRow => {
    const orders = byRider.get(rider.rider_id) ?? [];
    const status = riderStatus(rider, orders.length);
    const risk = worstRisk(orders.map(orderRisk));
    return { rider, orders, status, risk, needsAttention: rider.stuck || rider.overloaded || risk === 'late' };
  });
  return rows.sort(
    (a, b) =>
      Number(b.needsAttention) - Number(a.needsAttention) ||
      riderNumber(a.rider.rider_id) - riderNumber(b.rider.rider_id),
  );
}

export function idleAtHub(rows: RiderRow[]): Set<string> {
  return new Set(rows.filter((r) => r.status === 'idle' && r.rider.state === 'at_hub').map((r) => r.rider.rider_id));
}

export function topCause(order: Order): Cause | null {
  let best: Cause | null = null;
  for (const c of order.causes) if (!best || c.seconds > best.seconds) best = c;
  return best;
}

export function atRiskOrders(snapshot: Snapshot): Order[] {
  return snapshot.orders
    .filter((o) => isOpen(o) && orderRisk(o) === 'late')
    .sort((a, b) => (a.slack_s ?? 0) - (b.slack_s ?? 0));
}

export function splitSuggestions(
  suggestions: Suggestion[],
  expanded: boolean,
): { visible: Suggestion[]; hidden: number } {
  const sorted = [...suggestions].sort((a, b) => b.saves_s - a.saves_s);
  if (expanded) return { visible: sorted, hidden: 0 };
  return {
    visible: sorted.slice(0, MAX_VISIBLE_SUGGESTIONS),
    hidden: Math.max(0, sorted.length - MAX_VISIBLE_SUGGESTIONS),
  };
}

export function suggestionSummary(s: Suggestion): string {
  const { moves, kind } = s;
  const froms = new Set(moves.map((m) => m.from));
  const tos = new Set(moves.map((m) => m.to));
  const first = moves[0];
  if (!first) return 'Reassign orders';
  const single = froms.size === 1 && tos.size === 1;
  const count = moves.length === 1 ? `order ${first.order_id}` : `${moves.length} orders`;
  if (!single) {
    if (kind === 'rescue') return `Rescue ${moves.length} orders from ${[...froms].join(' and ')}`;
    return `Move ${moves.length} orders between riders`;
  }
  const route = `from ${first.from} to ${first.to}`;
  if (kind === 'rescue') return `Rescue ${count} ${route}`;
  if (kind === 'split') return `Split off ${count} ${route}`;
  return `Move ${count} ${route}`;
}

export function suggestionBenefit(s: Suggestion): string {
  if (s.kind === 'split' && s.saves_s < 60) return 'Brings the vehicle back within capacity';
  return `Saves ${formatMinutes(s.saves_s)}`;
}

export function noSuggestionNote(snapshot: Snapshot): string {
  const troubled = atRiskOrders(snapshot).length > 0 || snapshot.riders.some((r) => r.overloaded || r.stuck);
  return troubled
    ? 'No reassignment would help right now. The optimizer keeps checking.'
    : 'Nothing to reassign. Every promise looks safe.';
}

export function alertsNewestFirst(alerts: Alert[]): Alert[] {
  return [...alerts].sort((a, b) => new Date(b.sim_ts).getTime() - new Date(a.sim_ts).getTime());
}

export type Tone = 'calm' | 'warning';

export interface KpiTiles {
  onTime: { value: string; comparison: string | null; detail: string };
  atRisk: { value: string; tone: Tone; detail: string };
  riders: { value: string; parts: { label: string; value: number }[]; tone: Tone };
  overloaded: { value: string; tone: Tone; detail: string };
}

export function kpiTiles(snapshot: Snapshot): KpiTiles {
  const k = snapshot.kpis;
  const nva = snapshot.naive_vs_auto;
  const atRisk = atRiskOrders(snapshot).length;
  return {
    onTime: {
      value: k.delivered > 0 ? formatPercent(k.on_time_pct) : '–',
      detail: k.delivered > 0 ? `${k.delivered} orders delivered` : 'No deliveries yet',
      comparison: nva
        ? `Naive dispatch ${formatPercent(nva.naive_on_time_pct)} vs auto ${formatPercent(nva.auto_on_time_pct)}`
        : null,
    },
    atRisk: {
      value: String(atRisk),
      tone: atRisk > 0 ? 'warning' : 'calm',
      detail: atRisk === 0 ? 'Every promise looks safe' : `of ${k.open_orders} open orders`,
    },
    riders: {
      value: String(k.riders_active + k.riders_idle + k.riders_stuck),
      tone: k.riders_stuck > 0 ? 'warning' : 'calm',
      parts: [
        { label: 'Active', value: k.riders_active },
        { label: 'Idle', value: k.riders_idle },
        { label: 'Stuck', value: k.riders_stuck },
      ],
    },
    overloaded: {
      value: String(k.overloaded),
      tone: k.overloaded > 0 ? 'warning' : 'calm',
      detail: k.overloaded === 0 ? 'All loads fit' : 'carrying more than capacity',
    },
  };
}

export function loadPercent(used: number, cap: number): number {
  return cap > 0 ? Math.round((used / cap) * 100) : 0;
}
