# Dispatch API contract

FastAPI service. Consumes `ops.events` (everything the pipeline emits, field events included), keeps one in-memory `Snapshot`, serves the dashboard, and publishes dashboard commands to `dispatch.commands`.

## Endpoints

- `GET /health` → `{"ok": true, "last_event_ts": "...", "events_seen": n}`
- `GET /snapshot` → `Snapshot`
- `WS /stream` → server pushes `{"kind": "snapshot", "data": Snapshot}` every 1 s (wall) and `{"kind": "event", "data": Envelope}` immediately for `alert`, `dispatch.suggestion`, `dispatch.suggestion_closed`, `scenario.started`, `scenario.ended`.
- `POST /commands` body `{"type": "command.accept_suggestion" | "command.dismiss_suggestion" | "command.scenario" | "command.sim_speed" | "command.dispatch_mode", "data": {...}}` → `202 {"accepted": true}`; validation error → 422.

CORS: `CORS_ORIGIN` (comma list). Port: `PORT` (default 8080).

## Snapshot

```json
{
  "sim_ts": "2026-11-29T12:41:05+05:30",
  "mode": "suggest",
  "sim_speed": 5,
  "hub": {"hub_id": "TNAGAR-01", "lat": 13.0418, "lon": 80.2341, "name": "T. Nagar"},
  "kpis": {
    "on_time_pct": 92.5, "delivered": 40, "late": 3, "open_orders": 22, "at_risk": 2,
    "riders_active": 11, "riders_idle": 3, "riders_stuck": 1, "overloaded": 1
  },
  "riders": [{
    "rider_id": "R7", "vehicle": "bike", "cap_kg": 12, "cap_l": 40,
    "lat": 13.04, "lon": 80.23, "speed_kmh": 18.2, "heading": 92, "road_class": "secondary",
    "state": "moving", "stuck": false, "stuck_since": null,
    "load_kg": 6.5, "load_l": 22, "overloaded": false, "battery_pct": null,
    "orders": ["O12", "O15"]
  }],
  "orders": [{
    "order_id": "O12", "status": "placed | assigned | picked_up | delivered | failed",
    "rider_id": "R7", "locality": "Kodambakkam", "drop": {"lat": 13.05, "lon": 80.22},
    "placed_ts": "...", "promise_ts": "...", "eta_ts": "...", "slack_s": 240, "at_risk": false,
    "causes": [{"cause": "traffic", "seconds": 180}],
    "weight_kg": 3.2, "volume_l": 9, "bulk": false, "assigned_by": "naive"
  }],
  "suggestions": [{
    "suggestion_id": "S4", "kind": "reassign", "moves": [{"order_id": "O30", "from": "R6", "to": "R15", "saves_s": 480}],
    "saves_s": 480, "reason": "...", "explain": {"late_before_s": 600, "late_after_s": 120, "constraints_ok": ["capacity", "vehicle_type", "promise"], "alternatives": 12},
    "created_ts": "..."
  }],
  "alerts": [{"alert_id": "A9", "severity": "critical", "code": "STUCK", "message": "Rider R7 has not moved for 4 min near Nandanam", "refs": {"rider_id": "R7"}, "sim_ts": "..."}],
  "scenarios_active": ["rain"],
  "learned_speeds": {"primary": {"12": 21.5}, "secondary": {"12": 18.0}},
  "naive_vs_auto": {"naive_on_time_pct": 84.0, "auto_on_time_pct": 95.0}
}
```

Delivered orders older than 30 simulated minutes drop out of `orders`; alerts keep the last 50.
