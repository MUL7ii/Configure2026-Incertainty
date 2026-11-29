# Certain Last Mile

A real-time control tower for a quick-commerce dark store in T. Nagar, Chennai. It watches every rider and order as events stream through Condense. It flags trouble before a promise is missed, proposes reassignments with a plain-language "why", and can dispatch on its own.

Built for Configure 2026, track **Logistics and Last-Mile Optimization**.

**Live demo:** https://mul7ii.github.io/Configure2026-Incertainty/ (the dashboard on built-in demo data; the live version reads the Condense pipeline).

## The problem

A dispatcher at a 10-minute-delivery hub juggles 15 riders on mixed vehicles in some of Chennai's densest streets. When it rains, Anna Salai jams, a rider gets a puncture or a lunch rush hits, they find out from an angry customer, not from a screen. Naive "nearest free rider" dispatch also puts a 20 kg order on a bike built for 12.

Certain Last Mile turns the raw stream of GPS pings and order events into three answers, live:

1. **What is going wrong right now?** Stuck riders, overloaded vehicles, orders that will miss their promise.
2. **What should I do about it?** At most three suggestions at a time, each with the minutes it saves.
3. **Why?** Every suggestion and alert shows its causes, the constraints it respects and the alternatives it beat.

## What runs on Condense

Eight services run in the team's Condense Core workspace (region centralindia), chained over the hackathon Kafka cluster:

```
simulator ─▶ field.events ─▶ geo-tracker ─▶ geo ─▶ stuck-detector ─▶ stuck ─▶ load-guard ─▶ load
                ▲                                                                            │
     dispatch.commands                                                                       ▼
                ▲                     ops.events ◀─ alert-router ◀─ plan ◀─ dispatch-optimizer ◀─ eta ◀─ eta-engine
                │                         │
                └──── dispatch-api ◀──────┘──▶ WebSocket ─▶ Next.js + Carbon dashboard
```

| Service | Condense type | What it adds |
|---|---|---|
| simulator | Input connector | 15 riders on the real OpenStreetMap road graph of T. Nagar, with orders that have weight and volume, a lunch peak, store hours and five scenarios. It also applies dispatcher commands |
| geo-tracker | Transform | Hub and drop geofences and the rider state machine |
| stuck-detector | Transform | A rider stationary on the road for 3+ minutes, or at a drop for 6+ minutes; never while waiting at the hub |
| load-guard | Transform | Load against vehicle capacity (kg and litres), overload alerts and split suggestions |
| eta-engine | Transform | Road speeds learned online from live GPS per road class and hour, an ETA per order, at-risk events |
| dispatch-optimizer | Transform | OR-Tools routing (soft promise windows, capacity, allowed vehicles, 300 ms budget). Suggest mode proposes; Auto mode assigns |
| alert-router | Transform | Deduplicated dispatcher alerts with severity and causes |
| dispatch-api | Transform with HTTPS | Live snapshot, WebSocket feed and command intake for the dashboard |

Every transform passes upstream events through unchanged and appends its own derived events, so each topic is a complete, replayable view of the hub at that stage.

**Working within the 5-application limit.** The workspace allows five applications. The four transforms published first each have their own app. eta-engine, dispatch-optimizer and dispatch-api run from one multi-role runtime image ([runtime/](runtime/)). It holds every service, and a `ROLE` variable picks which one starts. That image is published as a version of an existing app and deployed once per role.

## The dashboard

- **Rider lanes (Gantt):** each rider's next drops against their promise times, coloured on time, tight or late, with load bars.
- **Map:** riders on real roads, hub and drops, plus the road speeds learned right now.
- **KPI strip:** on-time %, at-risk orders, active, idle and stuck riders, overloaded vehicles.
- **Suggestions:** at most three at a time, each with Accept / Dismiss / Why. Accepting publishes a command to Kafka, and the simulator applies it.
- **At-risk and Alerts tabs**, plus a **Scenarios** drawer: Rain, Jam on Anna Salai, Puncture (pick the rider), Lunch surge, Customer not home.
- **Suggest / Auto** dispatch mode and a 1x / 5x / 10x simulation speed.

Without `NEXT_PUBLIC_DISPATCH_URL` the dashboard runs on built-in demo data and labels itself "Demo data". That build is published to GitHub Pages by [.github/workflows/pages.yml](.github/workflows/pages.yml).

## Run it locally

Requires Python 3.11+ and Node 20+.

```bash
python -m venv .venv
.venv/Scripts/pip install -r requirements.txt -r requirements-dev.txt   # Windows
# .venv/bin/pip install ...                                            # macOS / Linux

# Whole pipeline in one process on an in-memory bus, API on :8090
.venv/Scripts/python scripts/run_local_stack.py --serve --port 8090

# Naive versus Auto dispatch on the same seed
.venv/Scripts/python scripts/run_local_stack.py --compare --minutes 60 --scenario puncture@15

cd web
npm install
echo NEXT_PUBLIC_DISPATCH_URL=http://localhost:8090 > .env.local
npm run dev          # http://localhost:3200
```

To run against Kafka instead, copy `.env.example` to `.env`, fill in the broker credentials and start any app with `BUS=kafka`. Each app reads `IN_TOPICS`, `OUT_TOPIC` and `GROUP`. The `TOPIC_PREFIX` value is added to topic and consumer-group names.

### Deploying to Condense

`python scripts/package_app.py <app>` writes `dist/<app>.tar.gz` (the app, shared code, road graph and a root Dockerfile) and `dist/<app>.env.json`. Upload the bundle into a Condense custom application's workspace and the variables through **Add Variables → Upload JSON**, then publish. `python scripts/package_app.py runtime` builds the multi-role image. `dist/` is gitignored because the env file carries credentials.

## Configuration

| Variable | Used by | Meaning |
|---|---|---|
| `BUS` | all | `kafka` (default), `nats` or `memory` |
| `KAFKA_BOOTSTRAP`, `KAFKA_USERNAME`, `KAFKA_PASSWORD`, `KAFKA_SECURITY_PROTOCOL`, `KAFKA_SASL_MECHANISM` | all | Broker connection; the password is a secret |
| `TOPIC_PREFIX` | all | Team prefix for topics and consumer groups |
| `IN_TOPICS`, `OUT_TOPIC`, `GROUP` | transforms | Logical topics and consumer group |
| `ROLE` | runtime image | Which service to start |
| `SIM_SEED`, `SIM_SPEED`, `SIM_START`, `SIM_CLOSE`, `RIDER_COUNT` | simulator | Repeatable seed, speed, opening time, closing time (`off` disables), fleet size |
| `PORT`, `CORS_ORIGIN`, `GROUP` | dispatch-api | HTTP port, allowed dashboard origins, consumer group override |
| `NEXT_PUBLIC_DISPATCH_URL` | web | dispatch-api base URL |

## Results, honestly

`scripts/run_local_stack.py --compare` runs naive dispatch and Auto on the same seed and the same order stream. The test covered 12 seeds of 60 simulated minutes, with a puncture at 15 minutes, a lunch surge at 20 and an Anna Salai jam at 25:

| | On time | Late orders | Mean lateness of late orders |
|---|---|---|---|
| Naive nearest-rider dispatch | 89.7% | 40 of 390 | 2.4 min |
| Auto (OR-Tools) | 85.4% | 57 of 390 | 4.0 min |

- Auto never loads a vehicle beyond its capacity.
- Naive regularly does. On one seed, 10 of its 34 trips were over a bike's 12 kg limit.
- The simulator charges overloaded riders a 4-minute delay to secure the load before leaving, but naive still gains throughput from it.
- Auto finds its own failure modes too: a punctured rider still at the hub, riders returning from far away, and back-to-back trips merged into one overloaded pickup. Each fix came with a regression test.
- Results move a few points between runs because the solver works to a wall-clock budget.

Auto is not yet better than an experienced dispatcher's rule of thumb on punctuality, so **Suggest** is the default: the dispatcher stays in charge, and every suggestion explains itself.

## Tests

```bash
.venv/Scripts/python -m pytest -q     # 436 tests: simulator, every transform, API, runtime, packaging
.venv/Scripts/ruff check .
cd web && npm test                    # 110 Vitest tests: dashboard logic and components
```

The same checks run on every push in [.github/workflows/ci.yml](.github/workflows/ci.yml).

## Repository layout

```
apps/<service>/     one folder per Condense service: main.py, Dockerfile, requirements.txt
shared/clm_shared/  event envelope, bus adapters, road graph, speed model, policy
runtime/            multi-role image for the Condense application limit
data/               T. Nagar drive graph extracted from OpenStreetMap
web/                Next.js + IBM Carbon dashboard
scripts/            graph extraction, local stack, Condense packaging
tests/              pytest suite
planning/           research, architecture, design and backlog
```

## Data and licences

Road data © OpenStreetMap contributors, available under the Open Database Licence (ODbL); see [data/NOTICE](data/NOTICE). Map tiles © OpenStreetMap contributors. Code is MIT licensed; see [LICENSE](LICENSE).
