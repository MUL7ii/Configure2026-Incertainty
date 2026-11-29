import { describe, expect, it } from 'vitest';
import { DEFAULT_PUNCTURE_RIDER, SCENARIOS, endScenarioCommand, punctureCandidate, scenarioCommand, scenarioLabel } from './scenarios';
import { makeOrder, makeRider, makeSnapshot } from './fixtures';

describe('scenarios', () => {
  it('lists the five scenarios in bar order with plain labels', () => {
    expect(SCENARIOS.map((s) => s.label)).toEqual(['Rain', 'Jam on Anna Salai', 'Puncture', 'Lunch surge', 'Customer not home']);
    expect(scenarioLabel('lunch_surge')).toBe('Lunch surge');
  });
  it('builds start commands, sending the rider only for a puncture', () => {
    expect(scenarioCommand('rain')).toEqual({ type: 'command.scenario', data: { name: 'rain', params: {} } });
    expect(scenarioCommand('puncture')).toEqual({
      type: 'command.scenario',
      data: { name: 'puncture', params: { rider_id: DEFAULT_PUNCTURE_RIDER } },
    });
    expect(scenarioCommand('puncture', 'R3').data.params).toEqual({ rider_id: 'R3' });
  });
  it('builds an end command for dismissing a tag', () => {
    expect(endScenarioCommand('jam')).toEqual({ type: 'command.scenario', data: { name: 'jam', params: { end: true } } });
  });
});

describe('punctureCandidate', () => {
  it('picks a rider out on the road with orders, so the puncture matters', () => {
    const snap = makeSnapshot({
      riders: [
        makeRider({ rider_id: 'R2', state: 'at_hub' }),
        makeRider({ rider_id: 'R5', state: 'moving', orders: ['O1'] }),
        makeRider({ rider_id: 'R7', state: 'at_hub' }),
      ],
      orders: [makeOrder({ order_id: 'O1', rider_id: 'R5', status: 'picked_up' })],
    });
    expect(punctureCandidate(snap)).toBe('R5');
  });
  it('skips riders already stuck', () => {
    const snap = makeSnapshot({
      riders: [makeRider({ rider_id: 'R5', state: 'moving', stuck: true, orders: ['O1'] })],
      orders: [makeOrder({ order_id: 'O1', rider_id: 'R5', status: 'picked_up' })],
    });
    expect(punctureCandidate(snap)).toBe(DEFAULT_PUNCTURE_RIDER);
  });
  it('falls back to the default rider without a snapshot', () => {
    expect(punctureCandidate(null)).toBe(DEFAULT_PUNCTURE_RIDER);
  });
});
