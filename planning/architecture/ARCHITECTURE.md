# Certain Last Mile: Architecture

Status: decided in ticket 04 (planning/last-mile/issues/04-architecture-and-contracts.md). Event payloads live in [event-contracts.md](event-contracts.md).

## Shape

```
                    Condense Core (v3, embedded NATS)
                    ┌──────────────────────────────────────────────────────────────┐
 simulator ──Kafka──▶ C1 Kafka→NATS ─┐                                              │
 (custom app)       │                ▼                                              │
                    │            clm.field ─▶ geo-tracker ─▶ clm.geo ─▶ stuck-detector │
 dispatch-api ─Kafka▶ C2 Kafka→NATS ─┘                                     │         │
 (commands)         │                                                    clm.stuck   │
                    │   load-guard ◀────────────────────────────────────────┘         │
                    │       │                                                         │
                    │   clm.load ─▶ eta-engine ─▶ clm.eta ─▶ dispatch-optimizer       │
                    │                                            │                    │
                    │                                        clm.plan ─▶ alert-router │
                    │                                                        │        │
                    │                                                     clm.ops     │
                    │                                       C3 NATS→Kafka ◀──┤        │
                    │                                       C4 NATS→MongoDB ◀┘        │
                    └──────────────────────────────────────────────────────────────┘
 C3 ─▶ Kafka incertainty_ops.events ─▶ dispatch-api ─WebSocket─▶ Next.js dashboard (Vercel)
                                    └▶ simulator (applies dispatch.assignment in Auto mode)
```

## Components

| # | Component | Kind | Reads | Writes | Job |
|---|---|---|---|---|---|
| 1 | simulator | custom app | Kafka `incertainty_dispatch.commands`, `incertainty_ops.events` (assignments only) | Kafka `incertainty_field.events` | Riders on real T. Nagar roads, orders with weight and volume, scenarios, naive dispatch, applies accepted and auto assignments |
| 2 | geo-tracker | custom transform | `clm.field` | `clm.geo` | Hub and drop geofences, rider state (moving, idle, at_hub, at_drop) |
| 3 | stuck-detector | custom transform | `clm.geo` | `clm.stuck` | Rider stationary away from hub or drop for 3+ simulated minutes |
| 4 | load-guard | custom transform | `clm.stuck` | `clm.load` | Load per rider vs vehicle capacity and allowed vehicle type; overload events and split suggestions |
| 5 | eta-engine | custom transform | `clm.load` | `clm.eta` | Online-learned road speeds by class and hour, ETA per order, at-risk edge events |
| 6 | dispatch-optimizer | custom transform | `clm.eta` | `clm.plan` | OR-Tools: Suggest mode emits suggestions; Auto mode emits assignments every 15 simulated seconds |
| 7 | alert-router | custom transform | `clm.plan` | `clm.ops` | Turns stuck, at-risk, overload, failed-attempt signals into alerts with severity |
| 8 | dispatch-api | custom app (fallback Render) | Kafka `incertainty_ops.events` | Kafka `incertainty_dispatch.commands`, WebSocket, REST | Live snapshot for dashboard, command intake, KPIs from MongoDB |
| 9 | web | Next.js + Carbon on Vercel | dispatch-api | dispatch-api | Dispatcher dashboard |

Every transform passes all incoming events through unchanged and appends its own derived events. Ordering is kept with single-partition topics.

## Budget

- Kafka topics: 3 of 10 (`incertainty_field.events`, `incertainty_ops.events`, `incertainty_dispatch.commands`).
- Connectors: 4 of 10 (C1, C2 Kafka→NATS; C3 NATS→Kafka; C4 NATS→MongoDB).
- Custom apps: 8 on Condense (simulator, 6 transforms, dispatch-api).

## Key rules

- All rules run on simulated time (`sim_ts`). Simulator clock default 5x, adjustable.
- State is in memory per transform and rebuilds from the live stream after restart.
- Simulator reports only what devices and an order system would report; stuck, at-risk and overload are derived by the pipeline.
- Reassignment: hub orders move freely; carried orders move only in a rescue from a stuck rider.
- Simulator seed `SIM_SEED` makes runs repeatable.

## Fleet

| Riders | Vehicle | Capacity |
|---|---|---|
| R1-R10 | bike | 12 kg, 40 L |
| R11-R13 | EV scooter | 15 kg, 50 L, battery % |
| R14-R15 | cargo three-wheeler | 300 kg, 800 L |

About 10% of orders are bulk and fit only a three-wheeler. Naive dispatch occasionally overloads a rider.

## Optimization and learning

- OR-Tools RoutingModel: time dimension with soft promise bounds, weight and volume capacity dimensions, allowed vehicles per order, rider positions as starts, open routes, 300 ms limit, PARALLEL_CHEAPEST_INSERTION + GUIDED_LOCAL_SEARCH.
- Suggest mode: solve on at-risk or overload, debounce 5-10 s, emit only when saving 2+ minutes.
- Auto mode: batch solve every 15 simulated seconds for unassigned hub orders.
- Learned speeds: exponentially weighted average of observed GPS speed per road class and hour, seeded from the TomTom-anchored model, feeding ETA and solver travel times.

## Repo layout

```
apps/<name>/            one folder per Condense app: Dockerfile, requirements.txt, main.py
shared/                 envelope, road graph loader, speed model; synced into apps by scripts/sync_shared.py
data/                   tnagar_drive.json.gz road graph + NOTICE (ODbL)
web/                    Next.js + Carbon dashboard
scripts/                graph extraction, shared sync
```

How Condense builds an app from a GitHub repo is verified at the start of the build; layout adapts if each app needs its own repo root.

## Config and secrets

| Where | Variables |
|---|---|
| simulator, dispatch-api | `KAFKA_BOOTSTRAP`, `KAFKA_USERNAME`, `KAFKA_PASSWORD` (secret), `KAFKA_SECURITY_PROTOCOL=SASL_PLAINTEXT`, `KAFKA_SASL_MECHANISM=SCRAM-SHA-512`, `TOPIC_PREFIX=incertainty_` |
| simulator | `SIM_SEED`, `SIM_SPEED`, `RIDER_COUNT` |
| dispatch-api | `MONGO_URI` (secret), `CORS_ORIGIN` |
| transforms | NATS input and output subjects set on the Condense canvas |
| connectors | Kafka SASL credentials in the Condense broker connection; Mongo URI in connector config |
| web | `NEXT_PUBLIC_DISPATCH_URL` |
| local dev | `.env` (gitignored) |

Secrets never enter git, the frontend, Vercel or the submission form.

## Judge access

Ask organizers whether judges can get a view-only workspace invite. Fallback: canvas screenshots, video and README.

## Update 29 Nov 00:30: broker adapter

Findings from the live workspace: custom apps start in an empty code-server (Python 3.12, git, no Docker), nothing broker-related is injected into the dev container, and the docs do not name the env vars a deployed transform receives. The hackathon Kafka is registered as broker connection `hackathon-kafka` (test passed).

Decision: every app talks to the broker through `clm_shared.bus`, selected by `BUS=kafka|nats|memory`, with `IN_TOPICS` (comma-separated) and `OUT_TOPIC`. Default is Kafka, which is proven reachable. The chain therefore runs over Kafka topics (8 of 10):

`incertainty_field.events`, `incertainty_dispatch.commands` → geo-tracker → `incertainty_geo` → stuck-detector → `incertainty_stuck` → load-guard → `incertainty_load` → eta-engine → `incertainty_eta` → dispatch-optimizer → `incertainty_plan` → alert-router → `incertainty_ops.events`

If the canvas wires custom transforms over the embedded NATS broker, set `BUS=nats` plus `NATS_URL`; the code does not change. NATS connectors (Kafka→NATS, NATS→MongoDB) remain optional extras for history.
