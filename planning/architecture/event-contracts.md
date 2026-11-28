# Event contracts

All messages are JSON with one envelope. Kafka key is `rider_id` or `order_id` (or `hub_id` for hub-wide events). Topics are single-partition.

```json
{
  "v": 1,
  "type": "rider.position",
  "sim_ts": "2026-11-29T12:41:05+05:30",
  "wall_ts": "2026-11-29T03:12:44Z",
  "hub_id": "TNAGAR-01",
  "rider_id": "R7",
  "order_id": null,
  "data": {}
}
```

## Field events (simulator, Kafka `incertainty_field.events`)

| type | data |
|---|---|
| `rider.position` | `lat, lon, speed_kmh, heading, road_class, battery_pct?` |
| `rider.registered` | `vehicle: bike \| ev_scooter \| cargo_3w, cap_kg, cap_l` (emitted at start and on request) |
| `order.placed` | `drop: {lat, lon}, locality, promise_ts, weight_kg, volume_l, bulk: bool` |
| `order.assigned` | `rider_id, by: naive \| suggestion \| auto` |
| `order.picked_up` | `rider_id` |
| `order.delivered` | `rider_id` |
| `order.attempt_failed` | `rider_id, reason: customer_not_home` |
| `scenario.started` | `name, params` |
| `scenario.ended` | `name` |

## Commands (dispatch-api, Kafka `incertainty_dispatch.commands`)

| type | data |
|---|---|
| `command.accept_suggestion` | `suggestion_id` |
| `command.dismiss_suggestion` | `suggestion_id` |
| `command.scenario` | `name: rain \| jam \| puncture \| lunch_surge \| not_home, params` |
| `command.sim_speed` | `factor` |
| `command.dispatch_mode` | `mode: suggest \| auto` |

Commands also enter the pipeline through connector C2, so transforms see mode changes and accepted suggestions.

## Ops events (pipeline, appended to the stream; Kafka `incertainty_ops.events`)

| type | producer | data |
|---|---|---|
| `rider.geo` | geo-tracker | `event: enter \| exit, zone: hub \| drop, order_id?` |
| `rider.state` | geo-tracker | `state: moving \| idle \| at_hub \| at_drop` |
| `rider.stuck` | stuck-detector | `since_ts, lat, lon` |
| `rider.recovered` | stuck-detector | `stuck_for_s` |
| `rider.load` | load-guard | `kg, l, cap_kg, cap_l, overloaded: bool` |
| `rider.overloaded` | load-guard | `kg_over, l_over, orders` |
| `order.eta` | eta-engine | `eta_ts, promise_ts, slack_s, at_risk: bool, causes: [{cause, seconds}]` |
| `order.at_risk` | eta-engine | `slack_s, causes: [{cause: traffic \| stuck \| overload \| backlog \| rain \| not_home, seconds}]` |
| `order.recovered` | eta-engine | `slack_s` |
| `speed.learned` | eta-engine | `road_class, hour, kmh, samples` (throttled) |
| `dispatch.suggestion` | dispatch-optimizer | `suggestion_id, kind: reassign \| rescue \| split, moves: [{order_id, from, to, saves_s}], saves_s, explain: {late_before_s, late_after_s, constraints_ok: [capacity, vehicle_type, promise], alternatives}` |
| `dispatch.assignment` | dispatch-optimizer | `order_id, rider_id, mode: auto` |
| `dispatch.suggestion_closed` | dispatch-optimizer | `suggestion_id, outcome: accepted \| dismissed \| expired` |
| `alert` | alert-router | `alert_id, severity: critical \| info, code, message, refs` |

## NATS subjects inside Condense

`clm.field` → `clm.geo` → `clm.stuck` → `clm.load` → `clm.eta` → `clm.plan` → `clm.ops`
