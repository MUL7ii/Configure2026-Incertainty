import type { LatLon, VehicleKind } from '../contract';

export const HUB = { hub_id: 'TNAGAR-01', name: 'T. Nagar', lat: 13.0418, lon: 80.2341 };

export interface Locality extends LatLon {
  name: string;
  weight: number;
}

export const LOCALITIES: Locality[] = [
  { name: 'West Mambalam', lat: 13.0409, lon: 80.22, weight: 3 },
  { name: 'Kodambakkam', lat: 13.0492, lon: 80.2243, weight: 3 },
  { name: 'Teynampet', lat: 13.0443, lon: 80.2498, weight: 3 },
  { name: 'Nandanam', lat: 13.0286, lon: 80.2403, weight: 2.5 },
  { name: 'CIT Nagar', lat: 13.0294, lon: 80.2343, weight: 2 },
  { name: 'Ashok Nagar', lat: 13.0359, lon: 80.2146, weight: 2 },
  { name: 'Alwarpet', lat: 13.0339, lon: 80.2545, weight: 1.5 },
  { name: 'Vadapalani', lat: 13.0526, lon: 80.2127, weight: 1.5 },
  { name: 'Mahalinga Puram', lat: 13.0568, lon: 80.2364, weight: 1.5 },
  { name: 'Saidapet', lat: 13.0208, lon: 80.224, weight: 1.2 },
  { name: 'Nungambakkam', lat: 13.0621, lon: 80.2405, weight: 1 },
  { name: 'Gopalapuram', lat: 13.0497, lon: 80.2582, weight: 1 },
  { name: 'Kotturpuram', lat: 13.0194, lon: 80.2436, weight: 0.8 },
];

export const ANNA_SALAI: [number, number][] = [
  [13.0465, 80.2483],
  [13.0425, 80.2477],
  [13.0395, 80.247],
  [13.0356, 80.246],
  [13.034, 80.2445],
  [13.0312, 80.24],
  [13.029, 80.2364],
  [13.0265, 80.233],
];

export const JAM_BUFFER_M = 350;

export const VEHICLES: Record<VehicleKind, { capKg: number; capL: number; kmh: number; battery: boolean }> = {
  bike: { capKg: 12, capL: 40, kmh: 18, battery: false },
  ev_scooter: { capKg: 15, capL: 50, kmh: 20, battery: true },
  cargo_3w: { capKg: 300, capL: 800, kmh: 14, battery: false },
};

export function fleetLayout(): VehicleKind[] {
  return [...Array<VehicleKind>(10).fill('bike'), ...Array<VehicleKind>(3).fill('ev_scooter'), ...Array<VehicleKind>(2).fill('cargo_3w')];
}

const M_PER_DEG_LAT = 111_320;

function toMeters(origin: LatLon, p: LatLon): [number, number] {
  const k = Math.cos((origin.lat * Math.PI) / 180);
  return [(p.lon - origin.lon) * M_PER_DEG_LAT * k, (p.lat - origin.lat) * M_PER_DEG_LAT];
}

export function distanceM(a: LatLon, b: LatLon): number {
  const [x, y] = toMeters(a, b);
  return Math.hypot(x, y);
}

export function headingDeg(from: LatLon, to: LatLon): number {
  const [x, y] = toMeters(from, to);
  return Math.round((Math.atan2(x, y) * 180) / Math.PI + 360) % 360;
}

export function distanceToCorridorM(p: LatLon): number {
  let best = Number.POSITIVE_INFINITY;
  for (let i = 0; i < ANNA_SALAI.length - 1; i++) {
    const a = { lat: ANNA_SALAI[i][0], lon: ANNA_SALAI[i][1] };
    const b = { lat: ANNA_SALAI[i + 1][0], lon: ANNA_SALAI[i + 1][1] };
    const [bx, by] = toMeters(a, b);
    const [px, py] = toMeters(a, p);
    const len2 = bx * bx + by * by;
    const t = len2 === 0 ? 0 : Math.min(1, Math.max(0, (px * bx + py * by) / len2));
    best = Math.min(best, Math.hypot(px - t * bx, py - t * by));
  }
  return best;
}

export function nearestLocality(p: LatLon): string {
  let best = LOCALITIES[0];
  let bestD = Number.POSITIVE_INFINITY;
  for (const l of LOCALITIES) {
    const d = distanceM(p, l);
    if (d < bestD) {
      best = l;
      bestD = d;
    }
  }
  return best.name;
}

export function lerp(a: LatLon, b: LatLon, t: number): LatLon {
  return { lat: a.lat + (b.lat - a.lat) * t, lon: a.lon + (b.lon - a.lon) * t };
}

export function mulberry32(seed: number): () => number {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
