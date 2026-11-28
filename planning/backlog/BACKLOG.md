# Certain Last Mile: Backlog

Theme → Epics → Features → User stories (with acceptance criteria) → Tasks (estimate in hours). **MVP** items must ship by 23:00 IST 29 Nov; **Stretch** only after every MVP story is done.

## Theme

**T1. Keep every quick-commerce promise in real time.** A hub dispatcher sees trouble before it happens, understands why, and fixes it in one click, powered by a live Condense pipeline over realistic Chennai operations.

---

## E1. Realistic city simulation (MVP)

### F1.1 Road network and speed model
- **US1.1.1** As the builder, I want the real T. Nagar road network bundled offline so riders move on real streets without online services.
  - AC: graph JSON under 1 MB gzipped loads in under 1 s; shortest path between any two nodes returns in under 50 ms; ODbL NOTICE present.
  - Tasks: extract graph with osmnx (0.5h); slim JSON writer + loader (0.5h); tests for loader and routing (0.5h).
- **US1.1.2** As the builder, I want hour-of-day speeds per road class so travel times look like Chennai traffic.
  - AC: speed(class, hour) matches the research table; rain and jam multipliers apply.
  - Tasks: speed model + tests (0.5h).

### F1.2 Riders, fleet and orders
- **US1.2.1** As a dispatcher, I want 15 riders with bikes, EV scooters and cargo three-wheelers so the fleet reflects a real dark store.
  - AC: R1-R10 bike 12 kg/40 L, R11-R13 EV 15 kg/50 L with battery, R14-R15 cargo 300 kg/800 L; `rider.registered` emitted at start.
- **US1.2.2** As a dispatcher, I want orders to arrive with meal-time peaks, real locality drops, weight and volume, and ~10% bulk orders.
  - AC: `order.placed` with promise = placed + 30 min; arrival rate follows the demand curve; seedable.
- **US1.2.3** As a dispatcher, I want naive hub dispatch (nearest idle rider, FIFO, batch up to 2 same-direction, wait up to 2 min) so the optimizer has something to beat.
  - AC: `order.assigned{by: naive}`; occasional overload happens.
- **US1.2.4** As a dispatcher, I want riders to pick up, drive, deliver and return realistically, emitting GPS every simulated second.
  - Tasks for F1.2: domain model (1h); demand generator (0.5h); naive dispatcher (1h); rider movement along route (1h); event emission (0.5h); tests throughout (1.5h).

### F1.3 Scenarios and control
- **US1.3.1** As a dispatcher, I want to trigger Rain, Jam on Anna Salai, Puncture, Lunch surge and Customer not home live so I can see the system react.
  - AC: `command.scenario` changes simulation within 1 simulated second; `scenario.started/ended` emitted.
- **US1.3.2** As a dispatcher, I want accepted suggestions and Auto assignments to be obeyed by riders.
  - AC: `command.accept_suggestion` and `dispatch.assignment` produce `order.assigned{by: suggestion|auto}`.
- **US1.3.3** As the builder, I want simulation speed control and a fixed seed for repeatable demos.
  - Tasks for F1.3: scenario engine (1h); command consumer (0.5h); tests (0.5h).

### F1.4 Kafka edge
- **US1.4.1** As the builder, I want the simulator to publish to `incertainty_field.events` and consume `incertainty_dispatch.commands` and `incertainty_ops.events` with SASL, retries and reconnects.
  - Tasks: Kafka adapter with in-memory fake for tests (1h).

## E2. Live intelligence pipeline on Condense (MVP)

### F2.1 Shared event layer
- **US2.1.1** As the builder, I want one envelope type and a NATS transform runner so each transform is a pure function plus a thin I/O shell.
  - AC: `Transform.handle(event) -> list[event]` pure and unit-tested; runner passes through input and appends outputs.
  - Tasks: envelope + validation (0.5h); runner over nats-py with reconnect (1h); tests (0.5h).

### F2.2 geo-tracker
- **US2.2.1** As a dispatcher, I want to know when a rider reaches or leaves the hub or a drop, and whether they are moving or idle.
  - AC: enter/exit at 60 m radius with hysteresis; state transitions emitted once.

### F2.3 stuck-detector
- **US2.3.1** As a dispatcher, I want a rider who has not moved for 3+ simulated minutes away from hub or drop flagged as stuck, and cleared when they move.

### F2.4 load-guard
- **US2.4.1** As a dispatcher, I want every rider's load tracked against capacity and vehicle type, with overloads flagged.
  - AC: `rider.load` on change; `rider.overloaded` when kg or L exceed capacity or a bulk order sits on a non-cargo vehicle.

### F2.5 eta-engine
- **US2.5.1** As a dispatcher, I want each open order's predicted arrival compared with its promise and flagged at-risk with causes.
  - AC: ETA from remaining route and learned speeds; at-risk when ETA + 2 min > promise; causes with seconds attributed (traffic, stuck, overload, backlog, rain, not_home).
- **US2.5.2** As a dispatcher, I want road speeds learned from live GPS so predictions improve as conditions change.
  - AC: EWMA per road class and hour; `speed.learned` throttled to once per class per simulated minute.

### F2.6 dispatch-optimizer
- **US2.6.1** As a dispatcher, I want reassignment, rescue and split suggestions that explain the minutes saved and the constraints met.
  - AC: OR-Tools solve under 300 ms; emit only if saves 2+ min; `explain` populated.
- **US2.6.2** As a dispatcher, I want Auto mode to assign new hub orders every 15 simulated seconds respecting capacity, vehicle type and promises.

### F2.7 alert-router
- **US2.7.1** As a dispatcher, I want stuck, at-risk, overload and failed-attempt signals turned into deduplicated alerts with severity.

### F2.8 Condense deployment
- **US2.8.1** As a judge, I want the whole chain running on Condense: 3 topics, 4 connectors, 8 apps, visible on the pipeline canvas.
  - Tasks: create topics (0.25h); broker connection (0.25h); build and publish apps (2h); connectors and wiring (1h); smoke test (0.5h).

## E3. Dispatcher experience (MVP)

### F3.1 Dispatch API
- **US3.1.1** As the dashboard, I want a live snapshot plus a WebSocket stream of ops events and a REST endpoint for commands.
  - AC: `GET /snapshot`, `WS /stream`, `POST /commands`; snapshot rebuilt from `incertainty_ops.events`; CORS limited to the dashboard origin.

### F3.2 Dashboard (Next.js + Carbon, calm mix)
- **US3.2.1** As a dispatcher, I want a KPI row (on-time %, at-risk, riders active/idle/stuck, overloaded) to see health at a glance.
- **US3.2.2** As a dispatcher, I want Gantt rider lanes with order bars, promise markers and load chips.
- **US3.2.3** As a dispatcher, I want a map panel with risk-coloured riders, hub and drops.
- **US3.2.4** As a dispatcher, I want up to three suggestions with Accept/Dismiss and a "Why" panel.
- **US3.2.5** As a dispatcher, I want an at-risk tab and alerts tab with causes.
- **US3.2.6** As a dispatcher, I want a scenario bar, Suggest/Auto toggle and simulation speed control.

## E4. Submission (MVP)

- **US4.1** As a judge, I want a README with setup, env vars (no values), data generator, reproduction steps and architecture diagram.
- **US4.2** As a judge, I want a 5-minute demo video showing scenario, input events, pipeline, output and UI.
- **US4.3** As organizers, we need LICENSE (MIT), public repo, write-up and declarations by 23:00 IST.

## Stretch (in order)

1. Customer live-tracking page.
2. Weak GPS scenario, wrong-route scenario.
3. On-time trend chart from MongoDB history (naive vs Auto comparison).
4. EV battery range constraint in the solver.
5. Online regression (`river`) for drop dwell time.

## MVP cut line

Everything in E1-E4 above the Stretch list. If time runs short, cut in this order: US2.5.2 learned speeds (fall back to the static model), US2.6.2 Auto mode, US3.2.3 map panel (Gantt only), MongoDB connector C4.

## Build order

1. shared + simulator core (TDD) → 2. transforms (TDD, pure functions) → 3. dispatch-api → 4. local end-to-end with an in-memory bus → 5. Condense deployment → 6. dashboard → 7. README, diagram, video prep.
