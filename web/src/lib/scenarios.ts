import type { Command, ScenarioName, Snapshot } from './contract';
import { riderRows } from './selectors';

export const DEFAULT_PUNCTURE_RIDER = 'R7';

export const SCENARIOS: { name: ScenarioName; label: string }[] = [
  { name: 'rain', label: 'Rain' },
  { name: 'jam', label: 'Jam on Anna Salai' },
  { name: 'puncture', label: 'Puncture' },
  { name: 'lunch_surge', label: 'Lunch surge' },
  { name: 'not_home', label: 'Customer not home' },
];

export function scenarioLabel(name: ScenarioName): string {
  return SCENARIOS.find((s) => s.name === name)?.label ?? name;
}

type ScenarioCommand = Extract<Command, { type: 'command.scenario' }>;

export function scenarioCommand(name: ScenarioName, riderId: string = DEFAULT_PUNCTURE_RIDER): ScenarioCommand {
  return {
    type: 'command.scenario',
    data: { name, params: name === 'puncture' ? { rider_id: riderId } : {} },
  };
}

export function endScenarioCommand(name: ScenarioName): ScenarioCommand {
  return { type: 'command.scenario', data: { name, params: { end: true } } };
}

export function punctureCandidate(snapshot: Snapshot | null): string {
  const row = snapshot && riderRows(snapshot).find((r) => r.status === 'active' && r.rider.state !== 'at_hub');
  return row ? row.rider.rider_id : DEFAULT_PUNCTURE_RIDER;
}
