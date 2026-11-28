import { describe, expect, it } from 'vitest';
import { DEFAULT_PUNCTURE_RIDER, SCENARIOS, endScenarioCommand, scenarioCommand, scenarioLabel } from './scenarios';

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
