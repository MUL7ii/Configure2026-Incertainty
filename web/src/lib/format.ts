import type { Constraint, VehicleKind } from './contract';

const HUB_TZ = 'Asia/Kolkata';

const clockFull = new Intl.DateTimeFormat('en-GB', {
  timeZone: HUB_TZ,
  hour: '2-digit',
  minute: '2-digit',
  second: '2-digit',
  hourCycle: 'h23',
});
const clockShort = new Intl.DateTimeFormat('en-GB', {
  timeZone: HUB_TZ,
  hour: '2-digit',
  minute: '2-digit',
  hourCycle: 'h23',
});

export function formatClock(ts: string | number, withSeconds = true): string {
  return (withSeconds ? clockFull : clockShort).format(new Date(ts));
}

export function formatMinutes(seconds: number): string {
  const abs = Math.abs(seconds);
  if (abs === 0) return '0 min';
  const m = Math.round(abs / 60);
  return m === 0 ? '<1 min' : `${m} min`;
}

export function formatSlack(slackS: number | null): string {
  if (slackS === null) return 'No estimate yet';
  return slackS < 0 ? `${formatMinutes(slackS)} late` : `${formatMinutes(slackS)} to spare`;
}

export function relativeTime(ts: string, nowTs: string): string {
  const diff = Math.max(0, (new Date(nowTs).getTime() - new Date(ts).getTime()) / 1000);
  if (diff < 60) return 'just now';
  const mins = Math.floor(diff / 60);
  if (mins < 60) return `${mins} min ago`;
  const h = Math.floor(mins / 60);
  const rem = mins % 60;
  return rem === 0 ? `${h} h ago` : `${h} h ${rem} min ago`;
}

const CAUSE_LABELS: Record<string, string> = {
  traffic: 'Traffic on route',
  stuck: 'Rider stuck',
  overload: 'Overload wait',
  backlog: 'Backlog at hub',
  rain: 'Rain',
  not_home: 'Customer not home',
};

export function causeLabel(cause: string): string {
  const known = CAUSE_LABELS[cause];
  if (known) return known;
  const words = cause.replace(/_/g, ' ');
  return words.charAt(0).toUpperCase() + words.slice(1);
}

const VEHICLE_LABELS: Record<VehicleKind, string> = {
  bike: 'Bike',
  ev_scooter: 'EV scooter',
  cargo_3w: 'Cargo three-wheeler',
};

export function vehicleLabel(v: VehicleKind): string {
  return VEHICLE_LABELS[v] ?? v;
}

export function formatPercent(pct: number): string {
  const rounded = Math.round(pct * 10) / 10;
  return `${Number.isInteger(rounded) ? rounded : rounded.toFixed(1)}%`;
}

const CONSTRAINT_LABELS: Record<Constraint, string> = {
  capacity: "Fits the rider's capacity",
  vehicle_type: 'Vehicle can carry these orders',
  promise: 'Every moved order meets its promise',
};

export function constraintLabel(c: Constraint): string {
  return CONSTRAINT_LABELS[c];
}

export function alternativesNote(alternatives: number, orderCount: number): string {
  if (alternatives <= 0) return orderCount > 1 ? 'No other rider could take these orders.' : 'No other rider could take this order.';
  if (orderCount > 1) {
    return `${alternatives} other rider ${alternatives === 1 ? 'option was' : 'options were'} weighed across ${orderCount} orders. This plan saves the most time.`;
  }
  return `${alternatives} other ${alternatives === 1 ? 'rider was' : 'riders were'} weighed for this order. This move saves the most time.`;
}
