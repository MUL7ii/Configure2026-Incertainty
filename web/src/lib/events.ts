import type { Alert, Envelope, ScenarioName, Snapshot, Suggestion } from './contract';

const MAX_ALERTS = 50;

/** Folds a pushed event into the latest snapshot so the UI reacts before the next 1 s frame. */
export function applyEvent(snapshot: Snapshot, event: Envelope): Snapshot {
  const d = event.data as Record<string, unknown>;
  switch (event.type) {
    case 'alert': {
      const alert = { ...(d as unknown as Omit<Alert, 'sim_ts'>), sim_ts: event.sim_ts };
      if (snapshot.alerts.some((a) => a.alert_id === alert.alert_id)) return snapshot;
      return { ...snapshot, alerts: [...snapshot.alerts, alert].slice(-MAX_ALERTS) };
    }
    case 'dispatch.suggestion': {
      const s = d as unknown as Omit<Suggestion, 'created_ts' | 'reason'> & { reason?: string };
      if (snapshot.suggestions.some((x) => x.suggestion_id === s.suggestion_id)) return snapshot;
      const suggestion: Suggestion = { ...s, reason: s.reason ?? '', created_ts: event.sim_ts };
      return { ...snapshot, suggestions: [...snapshot.suggestions, suggestion] };
    }
    case 'dispatch.suggestion_closed':
      return {
        ...snapshot,
        suggestions: snapshot.suggestions.filter((s) => s.suggestion_id !== d.suggestion_id),
      };
    case 'scenario.started': {
      const name = d.name as ScenarioName;
      if (snapshot.scenarios_active.includes(name)) return snapshot;
      return { ...snapshot, scenarios_active: [...snapshot.scenarios_active, name] };
    }
    case 'scenario.ended':
      return { ...snapshot, scenarios_active: snapshot.scenarios_active.filter((n) => n !== d.name) };
    default:
      return snapshot;
  }
}
