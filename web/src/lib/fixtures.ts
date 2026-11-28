import type { Order, Rider, Snapshot, Suggestion } from './contract';

export const NOW = '2026-11-29T12:00:00+05:30';

export function iso(offsetSec: number, base = NOW): string {
  return new Date(new Date(base).getTime() + offsetSec * 1000).toISOString();
}

export function makeRider(over: Partial<Rider> = {}): Rider {
  return {
    rider_id: 'R1',
    vehicle: 'bike',
    cap_kg: 12,
    cap_l: 40,
    lat: 13.04,
    lon: 80.23,
    speed_kmh: 18,
    heading: 90,
    road_class: 'secondary',
    state: 'moving',
    stuck: false,
    stuck_since: null,
    load_kg: 3,
    load_l: 10,
    overloaded: false,
    battery_pct: null,
    orders: [],
    ...over,
  };
}

export function makeOrder(over: Partial<Order> = {}): Order {
  const slack = over.slack_s ?? 600;
  return {
    order_id: 'O1',
    status: 'picked_up',
    rider_id: 'R1',
    locality: 'Kodambakkam',
    drop: { lat: 13.05, lon: 80.22 },
    placed_ts: iso(-600),
    promise_ts: iso(1200),
    eta_ts: iso(1200 - slack),
    slack_s: slack,
    at_risk: slack < 0,
    causes: [],
    weight_kg: 2,
    volume_l: 6,
    bulk: false,
    assigned_by: 'naive',
    ...over,
  };
}

export function makeSuggestion(over: Partial<Suggestion> = {}): Suggestion {
  return {
    suggestion_id: 'S1',
    kind: 'reassign',
    moves: [{ order_id: 'O1', from: 'R1', to: 'R2', saves_s: 300 }],
    saves_s: 300,
    reason: 'R2 is closer',
    explain: { late_before_s: 400, late_after_s: 100, constraints_ok: ['capacity', 'vehicle_type', 'promise'], alternatives: 5 },
    created_ts: NOW,
    ...over,
  };
}

export function makeSnapshot(over: Partial<Snapshot> = {}): Snapshot {
  return {
    sim_ts: NOW,
    mode: 'suggest',
    sim_speed: 1,
    hub: { hub_id: 'TNAGAR-01', lat: 13.0418, lon: 80.2341, name: 'T. Nagar' },
    kpis: {
      on_time_pct: 92.5,
      delivered: 40,
      late: 3,
      open_orders: 0,
      at_risk: 0,
      riders_active: 0,
      riders_idle: 0,
      riders_stuck: 0,
      overloaded: 0,
    },
    riders: [],
    orders: [],
    suggestions: [],
    alerts: [],
    scenarios_active: [],
    learned_speeds: {},
    naive_vs_auto: null,
    ...over,
  };
}
