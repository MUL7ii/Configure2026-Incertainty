# Architecture, deployment topology and event contracts

Type: grilling
Status: resolved
Blocked by: 01, 02, 03

## Question

What is the final architecture: which Condense blocks (connectors, utilities, custom apps) consume and produce which topics, what the JSON payload and key is for each of the 9 topics, how the dispatch API reaches the browser, and where every credential and config value lives?

## Answer

See [ARCHITECTURE.md](../../architecture/ARCHITECTURE.md) and [event-contracts.md](../../architecture/event-contracts.md).

- Kafka at the edges, NATS inside Condense. Simulator publishes to Kafka; C1/C2 Kafka→NATS bring field events and commands in; C3 NATS→Kafka and C4 NATS→MongoDB take ops events out.
- Linear chain of 6 Python transforms over one typed event stream: geo-tracker, stuck-detector, load-guard, eta-engine, dispatch-optimizer, alert-router. Pass-through plus derived events.
- Budget: 3 topics, 4 connectors, 8 custom apps.
- Mixed fleet (bikes, EV scooters, cargo three-wheelers) with weight and volume; load-guard catches overloads and suggests splits.
- OR-Tools in Suggest and Auto modes with capacity, vehicle-type and soft promise constraints; online-learned road speeds feed ETA and the solver. Heavier ML and EV range are stretch.
- Dispatch-api in Python FastAPI, on Condense via HTTP server option, fallback Render. MongoDB Atlas M0 for history.
- Reassignment: hub orders freely; carried orders only as rescue from a stuck rider.
- Simulated time for all rules; in-memory state; `SIM_SEED` for repeatable demos.
- Monorepo: apps/, shared/ (synced into apps), data/, web/, scripts/.
- Judge access: ask organizers for a view-only invite; fallback screenshots, video, README.
