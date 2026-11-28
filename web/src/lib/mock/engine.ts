import type {
  Alert,
  AlertSeverity,
  Cause,
  Command,
  Constraint,
  LatLon,
  Order,
  OrderStatus,
  Rider,
  RiderState,
  ScenarioName,
  Snapshot,
  Suggestion,
  SuggestionKind,
  VehicleKind,
} from '../contract';
import {
  HUB,
  JAM_BUFFER_M,
  LOCALITIES,
  VEHICLES,
  distanceM,
  distanceToCorridorM,
  fleetLayout,
  headingDeg,
  lerp,
  mulberry32,
  nearestLocality,
} from './world';

const IST_OFFSET_MS = 5.5 * 3600_000;
const START_MS = Date.parse('2026-11-29T12:30:00+05:30');
const PROMISE_MS = 30 * 60_000;
const DETOUR = 1.3;
const HANDOVER_S = 90;
const PICKUP_S = 60;
const OVERLOAD_WAIT_S = 150;
const NOT_HOME_S = 240;
const PUNCTURE_S = 600;
const STEP_S = 15;
const ORDER_RATE = 1 / 50;
const SURGE_FACTOR = 3;
const RAIN_FACTOR = 0.78;
const JAM_FACTOR = 0.35;
const KEEP_DELIVERED_MS = 30 * 60_000;
const MAX_SUGGESTIONS = 6;
const MIN_REASSIGN_GAIN_S = 60;
const MAX_ALERTS = 50;
const SCENARIO_MS: Partial<Record<ScenarioName, number>> = {
  rain: 25 * 60_000,
  jam: 20 * 60_000,
  lunch_surge: 10 * 60_000,
  not_home: NOT_HOME_S * 1000,
};

interface SimRider {
  id: string;
  vehicle: VehicleKind;
  lat: number;
  lon: number;
  heading: number;
  speedKmh: number;
  state: RiderState;
  stuckSince: number | null;
  stuckUntil: number | null;
  holdUntil: number;
  notHomeUntil: number;
  battery: number | null;
}

interface SimOrder {
  id: string;
  locality: string;
  drop: LatLon;
  placedMs: number;
  promiseMs: number;
  weight: number;
  volume: number;
  bulk: boolean;
  riderId: string | null;
  status: OrderStatus;
  assignedBy: string | null;
  seq: number;
  deliveredMs: number | null;
  etaMs: number | null;
  causes: Cause[];
}

interface Flags {
  rain: boolean;
  jam: boolean;
}

interface Candidate {
  kind: SuggestionKind;
  key: string;
  orders: SimOrder[];
  from: string;
  to: string;
  savesPerOrder: number[];
  lateBefore: number;
  lateAfter: number;
  alternatives: number;
  reason: string;
}

export interface MockEngine {
  snapshot(): Snapshot;
  advance(simSeconds: number): void;
  command(cmd: Command): void;
}

export interface MockOptions {
  seed?: number;
}

const toIso = (ms: number) => new Date(ms + IST_OFFSET_MS).toISOString().replace(/\.\d{3}Z$/, '+05:30');
const round1 = (n: number) => Math.round(n * 10) / 10;
const round5 = (n: number) => Math.round(n * 1e5) / 1e5;
const minutes = (s: number) => Math.max(1, Math.round(s / 60));

export function createMockEngine(options: MockOptions = {}): MockEngine {
  const rand = mulberry32(options.seed ?? 11);
  let now = START_MS;
  let mode: Snapshot['mode'] = 'suggest';
  let speed = 1;
  let seq = 0;
  let orderCounter = 0;
  let alertCounter = 0;
  let suggestionCounter = 0;
  let delivered = 40;
  let late = 3;

  const riders: SimRider[] = fleetLayout().map((vehicle, i) => ({
    id: `R${i + 1}`,
    vehicle,
    lat: HUB.lat,
    lon: HUB.lon,
    heading: 0,
    speedKmh: 0,
    state: 'at_hub',
    stuckSince: null,
    stuckUntil: null,
    holdUntil: 0,
    notHomeUntil: 0,
    battery: VEHICLES[vehicle].battery ? 40 + Math.round(rand() * 55) : null,
  }));
  const orders: SimOrder[] = [];
  const alerts: Alert[] = [];
  const scenarios = new Map<ScenarioName, number | null>();
  const atRiskSeen = new Set<string>();
  const overloadSeen = new Set<string>();
  const dismissed = new Set<string>();
  let current = new Map<string, { id: string; created: number; cand: Candidate }>();

  const riderById = (id: string) => riders.find((r) => r.id === id)!;
  const hubPoint: LatLon = { lat: HUB.lat, lon: HUB.lon };

  function flags(): Flags {
    return { rain: scenarios.has('rain'), jam: scenarios.has('jam') };
  }

  function queueOf(riderId: string): SimOrder[] {
    return orders
      .filter((o) => o.riderId === riderId && (o.status === 'assigned' || o.status === 'picked_up'))
      .sort((a, b) => a.seq - b.seq);
  }

  function speedFactor(at: LatLon, f: Flags): number {
    let k = 1;
    if (f.rain) k *= RAIN_FACTOR;
    if (f.jam && distanceToCorridorM(at) < JAM_BUFFER_M) k *= JAM_FACTOR;
    return k;
  }

  function baseMps(vehicle: VehicleKind): number {
    return VEHICLES[vehicle].kmh / 3.6 / DETOUR;
  }

  function leg(a: LatLon, b: LatLon, vehicle: VehicleKind, f: Flags): number {
    return distanceM(a, b) / (baseMps(vehicle) * speedFactor(lerp(a, b, 0.5), f));
  }

  function arrivals(r: SimRider, queue: SimOrder[], f: Flags): Map<string, number> {
    const out = new Map<string, number>();
    const picked = queue.filter((o) => o.status === 'picked_up');
    const waiting = queue.filter((o) => o.status !== 'picked_up');
    let cur: LatLon = r;
    let t = Math.max(0, (r.holdUntil - now) / 1000);
    for (const o of picked) {
      t += leg(cur, o.drop, r.vehicle, f) + HANDOVER_S;
      out.set(o.id, t);
      cur = o.drop;
    }
    if (waiting.length) {
      t += leg(cur, hubPoint, r.vehicle, f) + PICKUP_S;
      cur = hubPoint;
      for (const o of waiting) {
        t += leg(cur, o.drop, r.vehicle, f) + HANDOVER_S;
        out.set(o.id, t);
        cur = o.drop;
      }
    }
    return out;
  }

  function loadOf(queue: SimOrder[]) {
    return {
      kg: queue.reduce((s, o) => s + o.weight, 0),
      l: queue.reduce((s, o) => s + o.volume, 0),
    };
  }

  function isOverloaded(r: SimRider, queue: SimOrder[]): boolean {
    const l = loadOf(queue);
    return l.kg > VEHICLES[r.vehicle].capKg || l.l > VEHICLES[r.vehicle].capL;
  }

  function canCarry(r: SimRider, queue: SimOrder[], extra: SimOrder[]): boolean {
    const all = [...queue, ...extra];
    if (all.some((o) => o.bulk) && r.vehicle !== 'cargo_3w') return false;
    return !isOverloaded(r, all);
  }

  /** Arrival seconds and ranked causes for each order in a rider's (possibly hypothetical) queue. */
  function evaluate(r: SimRider, queue: SimOrder[]): Map<string, { etaS: number; causes: Cause[] }> {
    const f = flags();
    const none: Flags = { rain: false, jam: false };
    const all = arrivals(r, queue, f);
    const base = arrivals(r, queue, none);
    const jamOnly = f.jam ? arrivals(r, queue, { rain: false, jam: true }) : base;
    const rainOnly = f.rain ? arrivals(r, queue, { rain: true, jam: false }) : base;
    const stuckS = r.stuckUntil ? Math.max(0, (r.stuckUntil - now) / 1000) : 0;
    const notHomeS = Math.max(0, (r.notHomeUntil - now) / 1000);
    const overloadS = isOverloaded(r, queue) ? OVERLOAD_WAIT_S : 0;
    const queued = orders.filter((o) => o.status === 'placed').length >= 4 ? 60 : 0;
    const out = new Map<string, { etaS: number; causes: Cause[] }>();
    for (const o of queue) {
      const b = base.get(o.id) ?? 0;
      const waited = Math.min(900, Math.max(0, (now - o.placedMs) / 1000 - 600));
      const queuedS = o.status === 'assigned' ? queued : 0;
      const extra = stuckS + notHomeS + overloadS + queuedS;
      const causes: Cause[] = [
        { cause: 'traffic' as const, seconds: Math.round((jamOnly.get(o.id) ?? b) - b) },
        { cause: 'rain' as const, seconds: Math.round((rainOnly.get(o.id) ?? b) - b) },
        { cause: 'stuck' as const, seconds: Math.round(stuckS) },
        { cause: 'overload' as const, seconds: overloadS },
        { cause: 'not_home' as const, seconds: Math.round(notHomeS) },
        { cause: 'backlog' as const, seconds: Math.round(waited + queuedS) },
      ]
        .filter((c) => c.seconds >= 20)
        .sort((x, y) => y.seconds - x.seconds);
      out.set(o.id, { etaS: (all.get(o.id) ?? b) + extra, causes });
    }
    return out;
  }

  function recompute() {
    for (const o of orders) {
      if (o.status === 'placed' || o.status === 'delivered' || o.status === 'failed') {
        o.etaMs = o.status === 'delivered' ? o.deliveredMs : null;
        o.causes = [];
      }
    }
    for (const r of riders) {
      const queue = queueOf(r.id);
      const result = evaluate(r, queue);
      for (const o of queue) {
        const e = result.get(o.id)!;
        o.etaMs = now + e.etaS * 1000;
        o.causes = e.causes;
      }
    }
  }

  function pushAlert(severity: AlertSeverity, code: string, message: string, refs: Alert['refs'] = {}) {
    alerts.push({ alert_id: `A${++alertCounter}`, severity, code, message, refs, sim_ts: toIso(now) });
    if (alerts.length > MAX_ALERTS) alerts.splice(0, alerts.length - MAX_ALERTS);
  }

  const slackOf = (o: SimOrder) => (o.etaMs === null ? null : Math.round((o.promiseMs - o.etaMs) / 1000));

  function detectAlerts() {
    for (const o of orders) {
      const open = o.status === 'assigned' || o.status === 'picked_up';
      const slack = slackOf(o);
      if (open && slack !== null && slack < 0 && !atRiskSeen.has(o.id)) {
        atRiskSeen.add(o.id);
        pushAlert(
          'info',
          'AT_RISK',
          `Order ${o.id} to ${o.locality} is predicted ${minutes(-slack)} min after its promise`,
          { order_id: o.id, ...(o.riderId ? { rider_id: o.riderId } : {}) },
        );
      } else if ((!open || (slack !== null && slack >= 60)) && atRiskSeen.has(o.id)) {
        atRiskSeen.delete(o.id);
      }
    }
    for (const r of riders) {
      const over = isOverloaded(r, queueOf(r.id));
      if (over && !overloadSeen.has(r.id)) {
        overloadSeen.add(r.id);
        pushAlert('critical', 'OVERLOAD', `Rider ${r.id} is carrying more than the vehicle can hold`, { rider_id: r.id });
      } else if (!over) {
        overloadSeen.delete(r.id);
      }
    }
  }

  function placeOrder(spec: {
    locality: string;
    drop?: LatLon;
    weight: number;
    volume: number;
    bulk?: boolean;
    placedAgoS: number;
    riderId?: string;
    status?: OrderStatus;
  }): SimOrder {
    const loc = LOCALITIES.find((l) => l.name === spec.locality)!;
    const placedMs = now - spec.placedAgoS * 1000;
    const o: SimOrder = {
      id: `O${++orderCounter}`,
      locality: loc.name,
      drop: spec.drop ?? { lat: round5(loc.lat), lon: round5(loc.lon) },
      placedMs,
      promiseMs: placedMs + PROMISE_MS,
      weight: spec.weight,
      volume: spec.volume,
      bulk: spec.bulk ?? false,
      riderId: spec.riderId ?? null,
      status: spec.riderId ? (spec.status ?? 'picked_up') : 'placed',
      assignedBy: spec.riderId ? 'naive' : null,
      seq: ++seq,
      deliveredMs: null,
      etaMs: null,
      causes: [],
    };
    orders.push(o);
    return o;
  }

  function naiveAssign(o: SimOrder) {
    let best: SimRider | null = null;
    let bestScore = Number.POSITIVE_INFINITY;
    for (const r of riders) {
      if (r.stuckUntil) continue;
      if (o.bulk && r.vehicle !== 'cargo_3w') continue;
      const q = queueOf(r.id);
      const fits = canCarry(r, q, [o]) ? 0 : 1e6;
      const score = fits + q.length * 700 + distanceM(r, hubPoint) + loadOf(q).kg * 20;
      if (score < bestScore) {
        best = r;
        bestScore = score;
      }
    }
    if (!best) return;
    o.riderId = best.id;
    o.status = 'assigned';
    o.assignedBy = 'naive';
    o.seq = ++seq;
  }

  function spawnOrder() {
    const total = LOCALITIES.reduce((s, l) => s + l.weight, 0);
    let pick = rand() * total;
    let loc = LOCALITIES[0];
    for (const l of LOCALITIES) {
      pick -= l.weight;
      if (pick <= 0) {
        loc = l;
        break;
      }
    }
    const bulk = rand() < 0.05;
    const o = placeOrder({
      locality: loc.name,
      drop: { lat: round5(loc.lat + (rand() - 0.5) * 0.004), lon: round5(loc.lon + (rand() - 0.5) * 0.004) },
      weight: bulk ? round1(25 + rand() * 30) : round1(0.6 + rand() * 3),
      volume: bulk ? Math.round(100 + rand() * 80) : Math.round(2 + rand() * 10),
      bulk,
      placedAgoS: 0,
    });
    naiveAssign(o);
  }

  function endScenario(name: ScenarioName) {
    scenarios.delete(name);
    if (name === 'puncture') {
      for (const r of riders) {
        if (r.stuckUntil) {
          r.stuckUntil = null;
          r.stuckSince = null;
          pushAlert('info', 'RECOVERED', `Rider ${r.id} is moving again`, { rider_id: r.id });
        }
      }
    }
    if (name === 'not_home') for (const r of riders) r.notHomeUntil = 0;
  }

  function stepRiders(dt: number) {
    const f = flags();
    for (const r of riders) {
      if (r.stuckUntil !== null) {
        if (now >= r.stuckUntil) {
          r.stuckUntil = null;
          r.stuckSince = null;
          pushAlert('info', 'RECOVERED', `Rider ${r.id} is moving again`, { rider_id: r.id });
          if (!riders.some((x) => x.stuckUntil !== null)) scenarios.delete('puncture');
        } else {
          r.speedKmh = 0;
          r.state = 'idle';
          continue;
        }
      }
      if (now < r.holdUntil || now < r.notHomeUntil) {
        r.speedKmh = 0;
        continue;
      }
      const queue = queueOf(r.id);
      const next = queue.find((o) => o.status === 'picked_up');
      const waiting = queue.some((o) => o.status === 'assigned');
      const target: LatLon | null = next ? next.drop : waiting || distanceM(r, hubPoint) > 80 ? hubPoint : null;
      if (!target) {
        r.state = 'at_hub';
        r.speedKmh = 0;
        continue;
      }
      const k = speedFactor(r, f);
      const mps = baseMps(r.vehicle) * k;
      const d = distanceM(r, target);
      r.speedKmh = round1(VEHICLES[r.vehicle].kmh * k);
      if (d <= mps * dt) {
        r.lat = target.lat;
        r.lon = target.lon;
        if (next) {
          next.status = 'delivered';
          next.deliveredMs = now;
          next.etaMs = now;
          delivered += 1;
          if (now > next.promiseMs) late += 1;
          r.holdUntil = now + HANDOVER_S * 1000;
          r.state = 'at_drop';
        } else if (waiting) {
          for (const o of queue) if (o.status === 'assigned') o.status = 'picked_up';
          r.holdUntil = now + PICKUP_S * 1000;
          r.state = 'at_hub';
        } else {
          r.state = 'at_hub';
        }
        r.speedKmh = 0;
      } else {
        r.heading = headingDeg(r, target);
        const t = (mps * dt) / d;
        const p = lerp(r, target, t);
        r.lat = round5(p.lat);
        r.lon = round5(p.lon);
        r.state = next || waiting ? 'moving' : 'idle';
      }
    }
  }

  function step(dt: number) {
    now += dt * 1000;
    for (const [name, end] of [...scenarios]) if (end !== null && now >= end) endScenario(name);
    const rate = ORDER_RATE * (scenarios.has('lunch_surge') ? SURGE_FACTOR : 1);
    let expected = rate * dt;
    while (expected > 0) {
      if (rand() < Math.min(expected, 1)) spawnOrder();
      expected -= 1;
    }
    stepRiders(dt);
    for (let i = orders.length - 1; i >= 0; i--) {
      const o = orders[i];
      if (o.deliveredMs !== null && now - o.deliveredMs > KEEP_DELIVERED_MS) orders.splice(i, 1);
    }
  }

  function candidateFor(kind: SuggestionKind, from: SimRider, moving: SimOrder[], reasonFor: (to: SimRider) => string): Candidate | null {
    const before = evaluate(from, queueOf(from.id));
    const lateBefore = moving.reduce((s, o) => s + Math.max(0, (before.get(o.id)!.etaS * 1000 + now - o.promiseMs) / 1000), 0);
    let best: { to: SimRider; after: Map<string, { etaS: number }>; lateAfter: number; dist: number } | null = null;
    let alternatives = 0;
    for (const to of riders) {
      if (to.id === from.id || to.stuckUntil !== null) continue;
      const q = queueOf(to.id);
      if (!canCarry(to, q, moving)) continue;
      alternatives += 1;
      const hypo = [...q, ...moving.map((o, i) => ({ ...o, riderId: to.id, seq: seq + 1 + i }))];
      const after = evaluate(to, hypo);
      const lateAfter = moving.reduce((s, o) => s + Math.max(0, (after.get(o.id)!.etaS * 1000 + now - o.promiseMs) / 1000), 0);
      const dist = moving.reduce((sum, o) => sum + after.get(o.id)!.etaS, 0);
      if (!best || lateAfter < best.lateAfter - 1 || (Math.abs(lateAfter - best.lateAfter) <= 1 && dist < best.dist)) {
        best = { to, after, lateAfter, dist };
      }
    }
    if (!best) return null;
    const savesPerOrder = moving.map((o) => Math.max(0, Math.round(before.get(o.id)!.etaS - best.after.get(o.id)!.etaS)));
    const total = savesPerOrder.reduce((a, b) => a + b, 0);
    if (total <= 0) return null;
    if (kind === 'reassign' && lateBefore - best.lateAfter < MIN_REASSIGN_GAIN_S) return null;
    return {
      kind,
      key: `${kind}:${moving.map((o) => `${o.id}>${best.to.id}`).join(',')}`,
      orders: moving,
      from: from.id,
      to: best.to.id,
      savesPerOrder,
      lateBefore: Math.round(lateBefore),
      lateAfter: Math.round(best.lateAfter),
      alternatives,
      reason: reasonFor(best.to),
    };
  }

  function findCandidates(): Candidate[] {
    const out: Candidate[] = [];
    const taken = new Set<string>();
    const add = (c: Candidate | null) => {
      if (!c || dismissed.has(c.key) || c.orders.some((o) => taken.has(o.id))) return;
      c.orders.forEach((o) => taken.add(o.id));
      out.push(c);
    };
    for (const r of riders) {
      if (r.stuckUntil === null) continue;
      const q = queueOf(r.id);
      if (q.length) {
        add(candidateFor('rescue', r, q, (to) => `${r.id} is stuck; ${to.id} is the nearest rider who can carry their orders`));
      }
    }
    for (const r of riders) {
      const q = queueOf(r.id);
      if (!isOverloaded(r, q)) continue;
      const moving: SimOrder[] = [];
      const rest = [...q].sort((a, b) => b.weight - a.weight);
      while (rest.length > 1 && isOverloaded(r, q.filter((o) => !moving.includes(o)))) moving.push(rest.shift()!);
      if (moving.length) add(candidateFor('split', r, moving, (to) => `${r.id} carries more than the vehicle can hold; ${to.id} has room`));
    }
    for (const o of orders) {
      if ((o.status !== 'assigned' && o.status !== 'picked_up') || !o.riderId) continue;
      const slack = slackOf(o);
      if (slack === null || slack >= 0) continue;
      const from = riderById(o.riderId);
      if (from.stuckUntil !== null) continue;
      add(candidateFor('reassign', from, [o], (to) => `${to.id} can reach ${o.locality} sooner than ${from.id}`));
    }
    return out;
  }

  function applyCandidate(c: Candidate, by: string) {
    for (const o of c.orders) {
      o.riderId = c.to;
      o.assignedBy = by;
      o.seq = ++seq;
    }
  }

  function refreshSuggestions() {
    if (mode === 'auto') {
      for (let i = 0; i < MAX_SUGGESTIONS; i++) {
        const [first] = findCandidates();
        if (!first) break;
        applyCandidate(first, 'auto');
        pushAlert(
          'info',
          'AUTO_REASSIGN',
          `Auto mode moved ${first.orders.length === 1 ? `order ${first.orders[0].id}` : `${first.orders.length} orders`} from ${first.from} to ${first.to}`,
          { rider_id: first.to },
        );
        recompute();
      }
      current = new Map();
      return;
    }
    const next = new Map<string, { id: string; created: number; cand: Candidate }>();
    const ranked = findCandidates()
      .sort((a, b) => b.savesPerOrder.reduce((x, y) => x + y, 0) - a.savesPerOrder.reduce((x, y) => x + y, 0))
      .slice(0, MAX_SUGGESTIONS);
    for (const cand of ranked) {
      const prev = current.get(cand.key);
      next.set(cand.key, prev ? { ...prev, cand } : { id: `S${++suggestionCounter}`, created: now, cand });
    }
    current = next;
  }

  function settle() {
    recompute();
    detectAlerts();
    refreshSuggestions();
  }

  function startScenario(name: ScenarioName, params: Record<string, unknown>) {
    if (params.end === true) {
      if (scenarios.has(name)) endScenario(name);
      return;
    }
    const duration = SCENARIO_MS[name];
    switch (name) {
      case 'puncture': {
        const id = typeof params.rider_id === 'string' ? params.rider_id : 'R7';
        const r = riders.find((x) => x.id === id);
        if (!r || r.stuckUntil !== null) return;
        r.stuckSince = now;
        r.stuckUntil = now + PUNCTURE_S * 1000;
        r.speedKmh = 0;
        r.state = 'idle';
        scenarios.set('puncture', null);
        pushAlert('critical', 'STUCK', `Rider ${r.id} has stopped near ${nearestLocality(r)} with a puncture`, { rider_id: r.id });
        return;
      }
      case 'not_home': {
        const wanted = typeof params.rider_id === 'string' ? params.rider_id : null;
        const candidates = riders.filter((r) => r.stuckUntil === null && queueOf(r.id).some((o) => o.status === 'picked_up'));
        const pool = wanted ? candidates.filter((r) => r.id === wanted) : candidates;
        const r = pool.sort((a, b) => distanceM(a, queueOf(a.id)[0].drop) - distanceM(b, queueOf(b.id)[0].drop))[0];
        if (!r) return;
        r.notHomeUntil = now + NOT_HOME_S * 1000;
        r.state = 'at_drop';
        scenarios.set('not_home', now + (duration ?? 0));
        const o = queueOf(r.id)[0];
        pushAlert('info', 'NOT_HOME', `Customer not home for order ${o.id}; Rider ${r.id} is waiting`, { rider_id: r.id, order_id: o.id });
        return;
      }
      default: {
        scenarios.set(name, now + (duration ?? 0));
        const notes: Partial<Record<ScenarioName, string>> = {
          rain: 'Rain has started. Every rider is slower',
          jam: 'Heavy traffic on Anna Salai. Riders nearby are slowed',
          lunch_surge: 'Lunch surge. Orders are arriving faster than usual',
        };
        pushAlert('info', 'SCENARIO', notes[name] ?? name);
      }
    }
  }

  function constraintsFor(c: Candidate): Constraint[] {
    return c.lateAfter === 0 ? ['capacity', 'vehicle_type', 'promise'] : ['capacity', 'vehicle_type'];
  }

  function seedInitialState() {
    const idle = new Set(['R6', 'R10', 'R15']);
    const plan: Record<string, { loc: string; kg: number; l: number; bulk?: boolean; ago?: number }[]> = {
      R1: [{ loc: 'Kodambakkam', kg: 2.1, l: 6 }, { loc: 'Mahalinga Puram', kg: 1.5, l: 5 }],
      R2: [{ loc: 'Teynampet', kg: 3, l: 9 }],
      R3: [{ loc: 'Nandanam', kg: 2, l: 7 }, { loc: 'CIT Nagar', kg: 1, l: 4 }],
      R4: [
        { loc: 'West Mambalam', kg: 4.5, l: 14, ago: 600 },
        { loc: 'Ashok Nagar', kg: 5, l: 16, ago: 560 },
        { loc: 'Vadapalani', kg: 3.8, l: 12, ago: 540 },
      ],
      R5: [{ loc: 'Alwarpet', kg: 2.4, l: 8 }],
      R7: [{ loc: 'Nandanam', kg: 2.2, l: 6 }, { loc: 'Kotturpuram', kg: 1.4, l: 5 }],
      R8: [{ loc: 'Gopalapuram', kg: 3.1, l: 10 }],
      R9: [
        { loc: 'Saidapet', kg: 2.2, l: 7, ago: 1380 },
        { loc: 'Ashok Nagar', kg: 1.8, l: 6, ago: 1320 },
      ],
      R11: [{ loc: 'Nungambakkam', kg: 2, l: 6 }],
      R12: [{ loc: 'Kodambakkam', kg: 1.8, l: 5 }],
      R13: [{ loc: 'Teynampet', kg: 2.5, l: 8 }],
      R14: [{ loc: 'Nandanam', kg: 48, l: 150, bulk: true }],
    };
    let n = 0;
    for (const r of riders) {
      if (idle.has(r.id)) continue;
      const list = plan[r.id] ?? [];
      list.forEach((spec) => {
        placeOrder({
          locality: spec.loc,
          weight: spec.kg,
          volume: spec.l,
          bulk: spec.bulk,
          riderId: r.id,
          placedAgoS: spec.ago ?? 240 + ((n++ * 97) % 420),
        });
      });
      const first = orders.find((o) => o.riderId === r.id);
      if (first) {
        const p = lerp(hubPoint, first.drop, 0.25 + rand() * 0.45);
        r.lat = round5(p.lat);
        r.lon = round5(p.lon);
        r.heading = headingDeg(r, first.drop);
        r.state = 'moving';
        r.speedKmh = VEHICLES[r.vehicle].kmh;
      }
    }
  }

  function buildSnapshot(): Snapshot {
    const orderViews: Order[] = orders.map((o) => {
      const slack = slackOf(o);
      return {
        order_id: o.id,
        status: o.status,
        rider_id: o.riderId,
        locality: o.locality,
        drop: o.drop,
        placed_ts: toIso(o.placedMs),
        promise_ts: toIso(o.promiseMs),
        eta_ts: o.etaMs === null ? null : toIso(o.etaMs),
        slack_s: slack,
        at_risk: (o.status === 'assigned' || o.status === 'picked_up') && slack !== null && slack < 0,
        causes: o.causes,
        weight_kg: o.weight,
        volume_l: o.volume,
        bulk: o.bulk,
        assigned_by: o.assignedBy,
      };
    });
    const riderViews: Rider[] = riders.map((r) => {
      const queue = queueOf(r.id);
      const l = loadOf(queue);
      const spec = VEHICLES[r.vehicle];
      return {
        rider_id: r.id,
        vehicle: r.vehicle,
        cap_kg: spec.capKg,
        cap_l: spec.capL,
        lat: r.lat,
        lon: r.lon,
        speed_kmh: r.speedKmh,
        heading: r.heading,
        road_class: distanceToCorridorM(r) < JAM_BUFFER_M ? 'primary' : 'secondary',
        state: r.state,
        stuck: r.stuckUntil !== null,
        stuck_since: r.stuckSince === null ? null : toIso(r.stuckSince),
        load_kg: round1(l.kg),
        load_l: l.l,
        overloaded: l.kg > spec.capKg || l.l > spec.capL,
        battery_pct: r.battery,
        orders: queue.map((o) => o.id),
      };
    });
    const openViews = orderViews.filter((o) => o.status === 'assigned' || o.status === 'picked_up' || o.status === 'placed');
    const stuck = riderViews.filter((r) => r.stuck).length;
    const active = riderViews.filter((r) => !r.stuck && r.orders.length > 0).length;
    const suggestions: Suggestion[] = [...current.values()].map(({ id, created, cand }) => ({
      suggestion_id: id,
      kind: cand.kind,
      moves: cand.orders.map((o, i) => ({ order_id: o.id, from: cand.from, to: cand.to, saves_s: cand.savesPerOrder[i] })),
      saves_s: cand.savesPerOrder.reduce((a, b) => a + b, 0),
      reason: cand.reason,
      explain: {
        late_before_s: cand.lateBefore,
        late_after_s: cand.lateAfter,
        constraints_ok: constraintsFor(cand),
        alternatives: cand.alternatives,
      },
      created_ts: toIso(created),
    }));
    const hour = String(new Date(now + IST_OFFSET_MS).getUTCHours());
    const f = flags();
    return {
      sim_ts: toIso(now),
      mode,
      sim_speed: speed,
      hub: { ...HUB },
      kpis: {
        on_time_pct: round1(((delivered - late) / delivered) * 100),
        delivered,
        late,
        open_orders: openViews.length,
        at_risk: openViews.filter((o) => o.at_risk).length,
        riders_active: active,
        riders_idle: riderViews.length - active - stuck,
        riders_stuck: stuck,
        overloaded: riderViews.filter((r) => r.overloaded).length,
      },
      riders: riderViews,
      orders: orderViews,
      suggestions,
      alerts: alerts.map((a) => ({ ...a })),
      scenarios_active: [...scenarios.keys()],
      learned_speeds: {
        primary: { [hour]: round1(24 * (f.jam ? JAM_FACTOR : 1) * (f.rain ? RAIN_FACTOR : 1)) },
        secondary: { [hour]: round1(19 * (f.rain ? RAIN_FACTOR : 1)) },
      },
      naive_vs_auto: { naive_on_time_pct: 84, auto_on_time_pct: 95 },
    };
  }

  seedInitialState();
  settle();

  return {
    snapshot: buildSnapshot,
    advance(simSeconds) {
      let left = simSeconds;
      while (left > 0) {
        const dt = Math.min(STEP_S, left);
        step(dt);
        left -= dt;
      }
      settle();
    },
    command(cmd) {
      switch (cmd.type) {
        case 'command.dispatch_mode':
          mode = cmd.data.mode;
          break;
        case 'command.sim_speed':
          speed = cmd.data.factor;
          break;
        case 'command.scenario':
          startScenario(cmd.data.name, cmd.data.params ?? {});
          break;
        case 'command.dismiss_suggestion': {
          for (const [key, s] of current) if (s.id === cmd.data.suggestion_id) dismissed.add(key);
          break;
        }
        case 'command.accept_suggestion': {
          for (const s of current.values()) {
            if (s.id === cmd.data.suggestion_id) applyCandidate(s.cand, 'suggestion');
          }
          break;
        }
      }
      settle();
    },
  };
}
