export type VehicleKind = 'bike' | 'ev_scooter' | 'cargo_3w';
export type DispatchMode = 'suggest' | 'auto';
export type RiderState = 'moving' | 'idle' | 'at_hub' | 'at_drop';
export type OrderStatus = 'placed' | 'assigned' | 'picked_up' | 'delivered' | 'failed';
export type CauseKind = 'traffic' | 'stuck' | 'overload' | 'backlog' | 'rain' | 'not_home';
export type ScenarioName = 'rain' | 'jam' | 'puncture' | 'lunch_surge' | 'not_home';
export type SuggestionKind = 'reassign' | 'rescue' | 'split';
export type Constraint = 'capacity' | 'vehicle_type' | 'promise';
export type AlertSeverity = 'critical' | 'info';
export type SimSpeed = 1 | 5 | 10;

export interface LatLon {
  lat: number;
  lon: number;
}

export interface Hub extends LatLon {
  hub_id: string;
  name: string;
}

export interface Kpis {
  on_time_pct: number;
  delivered: number;
  late: number;
  open_orders: number;
  at_risk: number;
  riders_active: number;
  riders_idle: number;
  riders_stuck: number;
  overloaded: number;
}

export interface Rider {
  rider_id: string;
  vehicle: VehicleKind;
  cap_kg: number;
  cap_l: number;
  lat: number;
  lon: number;
  speed_kmh: number;
  heading: number;
  road_class: string;
  state: RiderState;
  stuck: boolean;
  stuck_since: string | null;
  load_kg: number;
  load_l: number;
  overloaded: boolean;
  battery_pct: number | null;
  orders: string[];
}

export interface Cause {
  cause: CauseKind;
  seconds: number;
}

export interface Order {
  order_id: string;
  status: OrderStatus;
  rider_id: string | null;
  locality: string;
  drop: LatLon;
  placed_ts: string;
  promise_ts: string;
  eta_ts: string | null;
  slack_s: number | null;
  at_risk: boolean;
  causes: Cause[];
  weight_kg: number;
  volume_l: number;
  bulk: boolean;
  assigned_by: string | null;
}

export interface Move {
  order_id: string;
  from: string;
  to: string;
  saves_s: number;
}

export interface SuggestionExplain {
  late_before_s: number;
  late_after_s: number;
  constraints_ok: Constraint[];
  alternatives: number;
}

export interface Suggestion {
  suggestion_id: string;
  kind: SuggestionKind;
  moves: Move[];
  saves_s: number;
  reason: string;
  explain: SuggestionExplain;
  created_ts: string;
}

export interface Alert {
  alert_id: string;
  severity: AlertSeverity;
  code: string;
  message: string;
  refs: { rider_id?: string; order_id?: string };
  sim_ts: string;
}

export interface NaiveVsAuto {
  naive_on_time_pct: number;
  auto_on_time_pct: number;
}

export interface Snapshot {
  sim_ts: string;
  mode: DispatchMode;
  sim_speed: number;
  hub: Hub;
  kpis: Kpis;
  riders: Rider[];
  orders: Order[];
  suggestions: Suggestion[];
  alerts: Alert[];
  scenarios_active: ScenarioName[];
  learned_speeds: Record<string, Record<string, number>>;
  naive_vs_auto: NaiveVsAuto | null;
}

export interface Envelope<T = Record<string, unknown>> {
  v: number;
  type: string;
  sim_ts: string;
  wall_ts: string;
  hub_id: string;
  rider_id: string | null;
  order_id: string | null;
  data: T;
}

export type StreamMessage =
  | { kind: 'snapshot'; data: Snapshot }
  | { kind: 'event'; data: Envelope };

export type Command =
  | { type: 'command.accept_suggestion'; data: { suggestion_id: string } }
  | { type: 'command.dismiss_suggestion'; data: { suggestion_id: string } }
  | { type: 'command.scenario'; data: { name: ScenarioName; params: Record<string, unknown> } }
  | { type: 'command.sim_speed'; data: { factor: number } }
  | { type: 'command.dispatch_mode'; data: { mode: DispatchMode } };
