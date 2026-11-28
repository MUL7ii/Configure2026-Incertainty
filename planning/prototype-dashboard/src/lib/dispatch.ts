'use client';
import { useCallback, useEffect, useReducer } from 'react';

export const HUB = { lat: 13.0418, lon: 80.2341 };
const KM_LAT = 111;
const KM_LON = 108.1;
const MAX_SUGGESTIONS = 6;

export interface Rider {
  id: string;
  lat: number;
  lon: number;
  stuck: boolean;
  stuckTicks: number;
  reason?: string;
  vehicle: 'bike' | 'ev' | 'cargo';
  capKg: number;
  capL: number;
  battery?: number;
}
export interface Order {
  id: string;
  area: string;
  lat: number;
  lon: number;
  riderId: string;
  promiseSec: number;
  etaSec: number;
  waitSec: number;
  missed: boolean;
  weightKg: number;
  volumeL: number;
  bulk: boolean;
}
export interface Suggestion {
  id: string;
  orderId: string;
  from: string;
  to: string;
  saveSec: number;
  kind: 'move' | 'split';
  kg: number;
}
export interface Alert {
  id: number;
  at: number;
  level: 'error' | 'warning' | 'info' | 'success';
  text: string;
}
export interface State {
  clock: number;
  riders: Rider[];
  orders: Order[];
  suggestions: Suggestion[];
  alerts: Alert[];
  dismissed: string[];
  delivered: number;
  onTime: number;
  nextOrder: number;
  nextId: number;
  rain: boolean;
  mode: 'suggest' | 'auto';
}

export type ScenarioKey = 'rain' | 'jam' | 'puncture' | 'surge' | 'notHome' | 'reset';
export const SCENARIOS: { key: ScenarioKey; label: string }[] = [
  { key: 'rain', label: 'Rain' },
  { key: 'jam', label: 'Jam on Anna Salai' },
  { key: 'puncture', label: 'Puncture R7' },
  { key: 'surge', label: 'Lunch surge' },
  { key: 'notHome', label: 'Customer not home' },
  { key: 'reset', label: 'Reset' },
];

type Action =
  | { type: 'tick' }
  | { type: 'scenario'; key: ScenarioKey }
  | { type: 'accept'; id: string }
  | { type: 'dismiss'; id: string }
  | { type: 'mode'; mode: 'suggest' | 'auto' };

const AREAS: [string, number, number][] = [
  ['Panagal Park', 13.0382, 80.234],
  ['Usman Road', 13.042, 80.23],
  ['West Mambalam', 13.039, 80.22],
  ['Kodambakkam', 13.051, 80.225],
  ['Nandanam', 13.0305, 80.2386],
  ['Teynampet', 13.043, 80.249],
  ['Saidapet', 13.0213, 80.2231],
  ['Ashok Nagar', 13.0373, 80.2123],
  ['Vadapalani', 13.05, 80.212],
  ['Pondy Bazaar', 13.0405, 80.2337],
];

export const distKm = (a: { lat: number; lon: number }, b: { lat: number; lon: number }) =>
  Math.hypot((a.lat - b.lat) * KM_LAT, (a.lon - b.lon) * KM_LON);

export const VEHICLE_INFO = {
  bike: { icon: '\u{1F3CD}\uFE0F', name: 'Bike' },
  ev: { icon: '\u{1F6F5}', name: 'EV scooter' },
  cargo: { icon: '\u{1F6FA}', name: 'Cargo three-wheeler' },
} as const;

export function loadOf(s: State, r: Rider) {
  const mine = s.orders.filter((o) => o.riderId === r.id);
  const kg = mine.reduce((a, o) => a + o.weightKg, 0);
  const l = mine.reduce((a, o) => a + o.volumeL, 0);
  return { kg, l, over: kg > r.capKg + 0.001 || l > r.capL + 0.001 };
}
const fits = (s: State, r: Rider, o: Order) => {
  if (o.bulk && r.vehicle !== 'cargo') return false;
  const ld = loadOf(s, r);
  return ld.kg + o.weightKg <= r.capKg && ld.l + o.volumeL <= r.capL;
};

export type Risk = 'late' | 'tight' | 'ok';
export const riskOf = (o: Order): Risk => {
  const l = o.etaSec - o.promiseSec;
  return l > 0 ? 'late' : l > -180 ? 'tight' : 'ok';
};

export const lateSec = (o: Order) => o.etaSec - o.promiseSec;
export const isAtRisk = (o: Order) => lateSec(o) > 0;

export function riderStatus(s: State, r: Rider): 'active' | 'idle' | 'stuck' {
  if (r.stuck) return 'stuck';
  return s.orders.some((o) => o.riderId === r.id) ? 'active' : 'idle';
}

export function kpis(s: State) {
  const counts = { active: 0, idle: 0, stuck: 0 };
  s.riders.forEach((r) => counts[riderStatus(s, r)]++);
  return {
    onTimePct: s.delivered ? Math.round((s.onTime / s.delivered) * 100) : 100,
    atRisk: s.orders.filter(isAtRisk).length,
    open: s.orders.length,
    ...counts,
  };
}

export const fmtClock = (sec: number) => {
  const h = Math.floor(sec / 3600) % 24;
  const m = Math.floor(sec / 60) % 60;
  const x = Math.floor(sec) % 60;
  return [h, m, x].map((n) => String(n).padStart(2, '0')).join(':');
};
export const fmtMS = (sec: number) => {
  const a = Math.abs(Math.round(sec));
  return `${sec < 0 ? '-' : ''}${Math.floor(a / 60)}:${String(a % 60).padStart(2, '0')}`;
};
export const mins = (sec: number) => Math.max(1, Math.round(Math.abs(sec) / 60));

function mulberry(a: number) {
  return () => {
    a |= 0;
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function randPoint(r: () => number) {
  const km = 0.3 + Math.sqrt(r()) * 2.7;
  const a = r() * 2 * Math.PI;
  return { lat: HUB.lat + (Math.sin(a) * km) / KM_LAT, lon: HUB.lon + (Math.cos(a) * km) / KM_LON };
}
function areaOf(p: { lat: number; lon: number }) {
  return AREAS.reduce((best, a) =>
    distKm(p, { lat: a[1], lon: a[2] }) < distKm(p, { lat: best[1], lon: best[2] }) ? a : best,
  )[0];
}

const lastEta = (s: State, riderId: string, excl?: string) =>
  s.orders.filter((o) => o.riderId === riderId && o.id !== excl).reduce((m, o) => Math.max(m, o.etaSec), 0);
const leg = (r: Rider, o: { lat: number; lon: number }) => 120 + distKm(r, o) * 180;
const newEtaFor = (s: State, r: Rider, o: Order) => lastEta(s, r.id, o.id) + leg(r, o);

function alert(s: State, level: Alert['level'], text: string) {
  s.alerts.unshift({ id: s.nextId++, at: s.clock, level, text });
  s.alerts.length = Math.min(s.alerts.length, 40);
}

function addOrder(s: State, r: () => number, riderId: string, promiseSec: number, etaSec: number, bulk = false) {
  const p = randPoint(r);
  const weightKg = bulk ? 18 + Math.round(r() * 12) : Math.round((0.5 + r() * 2.5) * 10) / 10;
  const volumeL = bulk ? 40 + Math.round(r() * 20) : Math.round(2 + r() * 8);
  s.orders.push({
    id: `O${s.nextOrder++}`,
    area: areaOf(p),
    ...p,
    riderId,
    promiseSec,
    etaSec,
    waitSec: 0,
    missed: false,
    weightKg,
    volumeL,
    bulk,
  });
}

function leastLoaded(s: State, cargoOnly = false) {
  const free = s.riders.filter((x) => !x.stuck && (!cargoOnly || x.vehicle === 'cargo'));
  return free.reduce((b, x) => (lastEta(s, x.id) < lastEta(s, b.id) ? x : b), free[0]);
}

function delay(s: State, o: Order, sec: number) {
  s.orders.forEach((x) => {
    if (x.riderId === o.riderId && x.etaSec >= o.etaSec) x.etaSec += sec;
  });
}

function applyAccept(s: State, g: Suggestion, auto = false) {
  const o = s.orders.find((x) => x.id === g.orderId);
  const to = s.riders.find((x) => x.id === g.to);
  if (!o || !to) return;
  const prefix = auto ? 'Auto-accepted' : 'Accepted';
  if (g.kind === 'split') {
    const frac = Math.min(g.kg / o.weightKg, 0.9);
    const part: Order = {
      ...o,
      id: `O${s.nextOrder++}`,
      riderId: to.id,
      weightKg: Math.round(g.kg * 10) / 10,
      volumeL: Math.round(o.volumeL * frac),
      waitSec: 0,
    };
    o.weightKg = Math.round((o.weightKg - part.weightKg) * 10) / 10;
    o.volumeL -= part.volumeL;
    part.etaSec = lastEta(s, to.id) + leg(to, o);
    s.orders.push(part);
    alert(s, 'success', `${prefix}: ${g.kg} kg of ${o.id} moved from ${g.from} to ${g.to}.`);
  } else {
    const oldEta = o.etaSec;
    s.orders.forEach((x) => {
      if (x.riderId === g.from && x.id !== o.id && x.etaSec > oldEta) x.etaSec = Math.max(30, x.etaSec - 180);
    });
    o.riderId = to.id;
    o.etaSec = newEtaFor(s, to, o);
    alert(s, 'success', `${prefix}: ${o.id} moved from ${g.from} to ${g.to}, saves ${mins(g.saveSec)} min.`);
  }
  s.suggestions = s.suggestions.filter((x) => x.id !== g.id);
}

function regen(s: State) {
  const live = new Set(s.orders.filter(isAtRisk).map((o) => o.id));
  const over = new Set(s.riders.filter((r) => loadOf(s, r).over).map((r) => r.id));
  s.suggestions = s.suggestions.filter((g) => {
    const o = s.orders.find((x) => x.id === g.orderId);
    if (!o || o.riderId !== g.from) return false;
    return g.kind === 'split' ? over.has(g.from) : live.has(o.id);
  });
  for (const r of s.riders) {
    if (s.suggestions.length >= MAX_SUGGESTIONS) break;
    if (!over.has(r.id) || s.suggestions.some((g) => g.from === r.id && g.kind === 'split')) continue;
    const ld = loadOf(s, r);
    const heavy = s.orders
      .filter((o) => o.riderId === r.id && !s.dismissed.includes(o.id) && o.weightKg > 1)
      .sort((a, b) => b.weightKg - a.weightKg)[0];
    if (!heavy) continue;
    const kg = Math.min(Math.ceil(Math.max(ld.kg - r.capKg, 1)), Math.floor(heavy.weightKg));
    const probe = { ...heavy, weightKg: kg, volumeL: Math.round(heavy.volumeL * (kg / heavy.weightKg)), bulk: false };
    const tos = s.riders
      .filter((x) => !x.stuck && x.id !== r.id && fits(s, x, probe))
      .sort((a, b) => distKm(a, heavy) - distKm(b, heavy));
    if (tos[0]) {
      s.suggestions.push({
        id: `S${s.nextId++}`,
        orderId: heavy.id,
        from: r.id,
        to: tos[0].id,
        saveSec: 0,
        kind: 'split',
        kg,
      });
    }
  }
  const risky = s.orders
    .filter((o) => isAtRisk(o) && !s.dismissed.includes(o.id) && !s.suggestions.some((g) => g.orderId === o.id))
    .sort((a, b) => lateSec(b) - lateSec(a));
  for (const o of risky) {
    if (s.suggestions.length >= MAX_SUGGESTIONS) break;
    let best: { r: Rider; eta: number } | null = null;
    for (const r of s.riders) {
      if (r.stuck || r.id === o.riderId || !fits(s, r, o)) continue;
      const eta = newEtaFor(s, r, o);
      if (!best || eta < best.eta) best = { r, eta };
    }
    if (best && o.etaSec - best.eta >= 120) {
      s.suggestions.push({
        id: `S${s.nextId++}`,
        orderId: o.id,
        from: o.riderId,
        to: best.r.id,
        saveSec: o.etaSec - best.eta,
        kind: 'move',
        kg: o.weightKg,
      });
    }
  }
  if (s.mode === 'auto') {
    [...s.suggestions].forEach((g) => applyAccept(s, g, true));
  }
}

function createInitial(): State {
  const r = mulberry(7);
  const s: State = {
    clock: 13 * 3600 + 5 * 60,
    riders: [],
    orders: [],
    suggestions: [],
    alerts: [],
    dismissed: [],
    delivered: 41,
    onTime: 37,
    nextOrder: 12,
    nextId: 1,
    rain: false,
    mode: 'suggest',
  };
  for (let i = 1; i <= 15; i++) {
    const vehicle = i <= 10 ? 'bike' : i <= 13 ? 'ev' : 'cargo';
    const cap = { bike: [12, 40], ev: [15, 50], cargo: [300, 800] }[vehicle];
    s.riders.push({
      id: `R${i}`,
      ...randPoint(r),
      stuck: false,
      stuckTicks: 0,
      vehicle,
      capKg: cap[0],
      capL: cap[1],
      battery: vehicle === 'ev' ? [82, 64, 35][i - 11] : undefined,
    });
  }
  const pool = s.riders.filter((x) => x.id !== 'R13' && x.id !== 'R15');
  for (let i = 0; i < 25; i++) {
    const bulk = i === 4 || i === 17;
    const rd = bulk ? s.riders.find((x) => x.id === 'R14')! : pool[i % pool.length];
    const prev = lastEta(s, rd.id);
    const eta = prev ? prev + 240 + r() * 240 : 180 + r() * 300;
    addOrder(s, r, rd.id, 420 + r() * 1300, eta, bulk);
  }
  s.orders.filter((_, i) => i % 5 === 2).forEach((o) => delay(s, o, 200));
  ['R3', 'R9'].forEach((id) =>
    s.orders
      .filter((o) => o.riderId === id)
      .forEach((o) => {
        o.weightKg = 7;
        o.volumeL = 16;
      }),
  );
  alert(s, 'info', 'Hub T. Nagar online. 15 Riders on shift.');
  regen(s);
  return s;
}

function runScenario(s: State, key: ScenarioKey) {
  const rnd = Math.random;
  if (key === 'rain') {
    s.rain = true;
    const pick = s.orders
      .filter((o) => !isAtRisk(o) && o.promiseSec > 0)
      .sort(() => rnd() - 0.5)
      .slice(0, 6);
    pick.forEach((o) => delay(s, o, Math.max(0, o.promiseSec - o.etaSec) + 90 + rnd() * 150));
    alert(s, 'warning', `Rain over T. Nagar. Riders slowed, ${pick.length} more Orders now At-Risk.`);
  } else if (key === 'jam') {
    let hit = s.riders.filter((x) => x.lon > HUB.lon + 0.006);
    if (hit.length < 3) hit = s.riders.slice().sort(() => rnd() - 0.5).slice(0, 4);
    hit.forEach((x) => {
      s.orders
        .filter((o) => o.riderId === x.id)
        .slice(0, 1)
        .forEach((o) => delay(s, o, 240));
    });
    hit.slice(0, 2).forEach((x) => {
      x.stuck = true;
      x.stuckTicks = 45;
      x.reason = 'Jam';
    });
    alert(s, 'error', `Jam on Anna Salai. ${hit.length} Riders delayed, ${Math.min(2, hit.length)} held at signal.`);
  } else if (key === 'puncture') {
    const x = s.riders.find((q) => q.id === 'R7')!;
    x.stuck = true;
    x.stuckTicks = -1;
    x.reason = 'Puncture';
    s.orders.filter((o) => o.riderId === 'R7').forEach((o) => (o.etaSec += 600));
    alert(s, 'error', 'R7 reports a puncture. Rider stuck, Orders need Reassignment.');
  } else if (key === 'surge') {
    for (let i = 0; i < 8; i++) {
      const bulk = rnd() < 0.1;
      const rd = leastLoaded(s, bulk);
      addOrder(s, rnd, rd.id, 1800, lastEta(s, rd.id) + 200 + rnd() * 240, bulk);
    }
    alert(s, 'warning', 'Lunch surge: 8 new Orders landed at the Hub.');
  } else if (key === 'notHome') {
    const free = s.orders.filter((q) => !s.riders.find((x) => x.id === q.riderId)!.stuck);
    const o = free[Math.floor(rnd() * free.length)];
    if (o) {
      o.waitSec = 90;
      delay(s, o, 300);
      alert(s, 'warning', `Customer not home for ${o.id} at ${o.area}. ${o.riderId} waiting, later Drops pushed.`);
    }
  }
  regen(s);
}

function tick(s: State) {
  s.clock++;
  for (const r of s.riders) {
    if (r.stuckTicks > 0 && --r.stuckTicks === 0) {
      r.stuck = false;
      r.reason = undefined;
      alert(s, 'info', `${r.id} is moving again.`);
    }
  }
  const speed = s.rain ? 0.7 : 1;
  for (const o of s.orders) {
    o.promiseSec--;
    if (o.waitSec > 0) o.waitSec--;
    const rd = s.riders.find((x) => x.id === o.riderId)!;
    if (!rd.stuck) o.etaSec -= speed;
    if (o.promiseSec < 0 && !o.missed) {
      o.missed = true;
      alert(s, 'error', `${o.id} missed its Promise (${o.riderId}).`);
    }
  }
  for (const o of s.orders) {
    if (o.etaSec <= 0) {
      s.delivered++;
      if (o.promiseSec >= 0) s.onTime++;
    }
  }
  s.orders = s.orders.filter((o) => o.etaSec > 0);
  for (const r of s.riders) {
    if (r.stuck) continue;
    if (r.battery !== undefined) r.battery = Math.max(0, r.battery - 0.015);
    const mine = s.orders.filter((o) => o.riderId === r.id);
    if (mine.length) {
      const h = mine.reduce((a, b) => (b.etaSec < a.etaSec ? b : a));
      const k = speed / Math.max(h.etaSec, 1);
      r.lat += (h.lat - r.lat) * k;
      r.lon += (h.lon - r.lon) * k;
    } else {
      r.lat += (HUB.lat - r.lat) * 0.01 + (Math.random() - 0.5) * 0.00006;
      r.lon += (HUB.lon - r.lon) * 0.01 + (Math.random() - 0.5) * 0.00006;
    }
  }
  if (s.clock % 15 === 0 && s.orders.length < 25) {
    const bulk = Math.random() < 0.1;
    const rd = leastLoaded(s, bulk);
    addOrder(s, Math.random, rd.id, 1800, lastEta(s, rd.id) + 240 + Math.random() * 240, bulk);
  }
  if (s.clock % 5 === 0) regen(s);
  else s.suggestions = s.suggestions.filter((g) => s.orders.some((o) => o.id === g.orderId));
}

function reducer(prev: State, a: Action): State {
  if (a.type === 'scenario' && a.key === 'reset') return createInitial();
  const s = structuredClone(prev);
  if (a.type === 'tick') tick(s);
  else if (a.type === 'scenario') runScenario(s, a.key);
  else if (a.type === 'dismiss') {
    const g = s.suggestions.find((x) => x.id === a.id);
    if (g) s.dismissed.push(g.orderId);
    s.suggestions = s.suggestions.filter((x) => x.id !== a.id);
  } else if (a.type === 'mode') {
    s.mode = a.mode;
    alert(
      s,
      'info',
      a.mode === 'auto'
        ? 'Dispatch mode: Auto. Suggestions are accepted for you.'
        : 'Dispatch mode: Suggest. You approve each change.',
    );
    regen(s);
  } else if (a.type === 'accept') {
    const g = s.suggestions.find((x) => x.id === a.id);
    if (g) applyAccept(s, g);
    regen(s);
  }
  return s;
}

export function useDispatch() {
  const [state, dispatch] = useReducer(reducer, undefined, createInitial);
  useEffect(() => {
    const t = setInterval(() => dispatch({ type: 'tick' }), 1000);
    return () => clearInterval(t);
  }, []);
  const scenario = useCallback((key: ScenarioKey) => dispatch({ type: 'scenario', key }), []);
  const accept = useCallback((id: string) => dispatch({ type: 'accept', id }), []);
  const setMode = useCallback((mode: 'suggest' | 'auto') => dispatch({ type: 'mode', mode }), []);
  const dismiss = useCallback((id: string) => dispatch({ type: 'dismiss', id }), []);
  return { state, kpis: kpis(state), scenario, accept, dismiss, setMode };
}
export type Store = ReturnType<typeof useDispatch>;

export const suggestionText = (g: Suggestion) =>
  g.kind === 'split'
    ? `Split ${g.orderId}: move ${g.kg} kg to ${g.to}`
    : `Move ${g.orderId} from ${g.from} to ${g.to}, saves ${mins(g.saveSec)} min`;
