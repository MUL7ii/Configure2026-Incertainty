import { describe, expect, it } from 'vitest';
import {
  alternativesNote,
  causeLabel,
  constraintLabel,
  formatClock,
  formatMinutes,
  formatPercent,
  formatSlack,
  relativeTime,
  vehicleLabel,
} from './format';

describe('formatClock', () => {
  it('shows hub-local wall clock regardless of the offset in the timestamp', () => {
    expect(formatClock('2026-11-29T12:41:05+05:30')).toBe('12:41:05');
    expect(formatClock('2026-11-29T07:11:05Z')).toBe('12:41:05');
  });
  it('can drop seconds', () => {
    expect(formatClock('2026-11-29T12:41:05+05:30', false)).toBe('12:41');
  });
});

describe('formatMinutes', () => {
  it('rounds seconds to whole minutes', () => {
    expect(formatMinutes(180)).toBe('3 min');
    expect(formatMinutes(200)).toBe('3 min');
    expect(formatMinutes(230)).toBe('4 min');
  });
  it('never shows 0 min for a non-zero value', () => {
    expect(formatMinutes(20)).toBe('<1 min');
    expect(formatMinutes(0)).toBe('0 min');
  });
  it('uses the absolute value', () => {
    expect(formatMinutes(-300)).toBe('5 min');
  });
});

describe('formatSlack', () => {
  it('says how much spare time is left', () => {
    expect(formatSlack(240)).toBe('4 min to spare');
  });
  it('says how late an order is predicted to be', () => {
    expect(formatSlack(-420)).toBe('7 min late');
  });
  it('handles unknown', () => {
    expect(formatSlack(null)).toBe('No estimate yet');
  });
});

describe('relativeTime', () => {
  const now = '2026-11-29T12:10:00+05:30';
  it('reads naturally', () => {
    expect(relativeTime('2026-11-29T12:09:50+05:30', now)).toBe('just now');
    expect(relativeTime('2026-11-29T12:07:00+05:30', now)).toBe('3 min ago');
    expect(relativeTime('2026-11-29T10:50:00+05:30', now)).toBe('1 h 20 min ago');
    expect(relativeTime('2026-11-29T09:10:00+05:30', now)).toBe('3 h ago');
  });
  it('clamps future timestamps to just now', () => {
    expect(relativeTime('2026-11-29T12:30:00+05:30', now)).toBe('just now');
  });
});

describe('labels', () => {
  it('uses glossary words', () => {
    expect(causeLabel('traffic')).toBe('Traffic on route');
    expect(causeLabel('stuck')).toBe('Rider stuck');
    expect(causeLabel('overload')).toBe('Overload wait');
    expect(causeLabel('backlog')).toBe('Backlog at hub');
    expect(causeLabel('rain')).toBe('Rain');
    expect(causeLabel('not_home')).toBe('Customer not home');
    expect(vehicleLabel('cargo_3w')).toBe('Cargo three-wheeler');
    expect(vehicleLabel('ev_scooter')).toBe('EV scooter');
    expect(vehicleLabel('bike')).toBe('Bike');
  });
  it('falls back to a readable label for unknown causes', () => {
    expect(causeLabel('flat_tyre')).toBe('Flat tyre');
  });
});

describe('constraintLabel', () => {
  it('phrases each check as a plain statement', () => {
    expect(constraintLabel('capacity')).toBe("Fits the rider's capacity");
    expect(constraintLabel('vehicle_type')).toBe('Vehicle can carry these orders');
    expect(constraintLabel('promise')).toBe('Every moved order meets its promise');
  });
});

describe('formatPercent', () => {
  it('keeps one decimal only when needed', () => {
    expect(formatPercent(92.5)).toBe('92.5%');
    expect(formatPercent(95)).toBe('95%');
    expect(formatPercent(91.96)).toBe('92%');
  });
});

describe('alternativesNote', () => {
  it('counts other riders for a single-order move', () => {
    expect(alternativesNote(14, 1)).toBe('14 other riders were weighed for this order. This move saves the most time.');
    expect(alternativesNote(1, 1)).toBe('1 other rider was weighed for this order. This move saves the most time.');
  });

  it('counts rider options across orders for a multi-order plan', () => {
    expect(alternativesNote(40, 3)).toBe('40 other rider options were weighed across 3 orders. This plan saves the most time.');
  });

  it('says so when no other rider could take the order', () => {
    expect(alternativesNote(0, 1)).toBe('No other rider could take this order.');
  });
});
