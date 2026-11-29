# Submission kit: Certain Last Mile

Answers for the Configure 2026 form and a script for the 5-minute video. Edit freely before submitting.

## Links

- Repository: https://github.com/MUL7ii/Configure2026-Incertainty
- Live dashboard (demo data, no login): https://mul7ii.github.io/Configure2026-Incertainty/
- Video: (upload link)
- Track: Logistics and Last-Mile Optimization

## One-liner

A real-time control tower for a quick-commerce dark store in T. Nagar, Chennai. It runs as an eight-service streaming pipeline on Condense. It spots stuck riders, overloaded vehicles and orders about to miss their promise, then proposes or makes reassignments, each with a plain-language explanation.

## Problem

Ten-minute delivery hubs run on thin margins and tight promises. A dispatcher watching 15 riders across bikes, EV scooters and cargo three-wheelers learns about a puncture, an Anna Salai jam or a lunch rush when the customer complains. Naive "nearest free rider" dispatch also ignores vehicle capacity: it puts a 17 kg order on a bike rated for 12 kg.

The dispatcher needs three answers, live: what is going wrong, what to do about it, and why that fix is right.

## Solution

- **Live picture.** Every rider moves on the real T. Nagar street network. Every order shows against its promise, both on a lane per rider and on a map.
- **Early warning.** The pipeline flags three kinds of trouble, each with its cause:
  - stuck riders: 3+ minutes stationary on the road, or 6+ minutes at a drop
  - overloaded vehicles, by kg and litres against the vehicle's capacity
  - orders at risk of missing their promise, using ETAs from road speeds learned from the GPS stream itself
- **Decisions, not noise.** The dispatcher sees at most three suggestions at a time:
  - rescue: take orders off a stuck rider
  - reassign: move an order to a rider who gets it there sooner
  - split: move the fewest orders needed to bring an overloaded vehicle back within capacity

  Each suggestion states the minutes it saves. Alerts are deduplicated, so an order hovering at its deadline raises one alert, not one a minute.
- **Explainable.** Every suggestion shows:
  - lateness before and after
  - the constraints it checked (capacity, vehicle type, promise)
  - how many alternatives it weighed
- **Suggest or Auto.** In Suggest mode the dispatcher accepts a suggestion with one click; the command travels over Kafka and the field applies it. In Auto mode, OR-Tools assigns orders as they arrive.

## How it uses Condense

- **Eight services in Condense Core**, chained over the hackathon Kafka cluster through eight team topics:
  - simulator (input connector)
  - geo-tracker, stuck-detector, load-guard, eta-engine, dispatch-optimizer and alert-router (transforms)
  - dispatch-api (transform)
- **Built in the browser IDE.** Each service is a versioned custom application, configured entirely through environment variables. Credentials are password-type variables and never live in code.
- **Pass-through design.** Each transform forwards the full event stream and appends what it derives, so any stage's topic is a complete, replayable view of the hub.
- **Five-application limit.** One multi-role runtime image is published as a version of an existing app. It is then deployed once per role, with a `ROLE` variable choosing the service, so five applications run eight services.
- **Upgrades in place.** A canvas node is upgraded with Edit → Version → Save. The simulator went from 1.0.0 to 1.0.4 this way without redeploying the pipeline.
- **Restart-safe.** If the simulator restarts, every downstream service notices the clock jump and starts a fresh picture instead of mixing the two runs.

## Mobility relevance

- **Real roads.**
  - The street network is the actual OpenStreetMap drive graph of T. Nagar: 2,879 junctions and 6,970 road segments, with curves kept.
  - Riders follow it turn by turn.
- **Indian quick-commerce conditions.**
  - The fleet mixes bikes, EV scooters and cargo three-wheelers.
  - Orders carry weight and volume.
  - Demand has a lunch peak, and the store closes at night.
- **Disruptions a dispatcher meets every day.** Five can be triggered live:
  - rain
  - a jam on Anna Salai
  - a puncture on a chosen rider
  - a lunch surge
  - a customer who is not home

## Technical highlights

- **Routing.** Dijkstra over the OpenStreetMap graph. Speeds vary by road class and hour, anchored to published Chennai congestion figures.
- **Optimizer.** An OR-Tools RoutingModel with:
  - soft promise windows
  - weight and volume capacity
  - allowed vehicles per order
  - droppable stops
  - a 300 ms solving budget
- **Online learned speeds.** An exponentially weighted average per road class and hour, fed by live rider GPS.
- **Repeatable simulation.** Seeded, with store hours, lunch peaks and five scenarios.
- **Tests.** 438 Python tests and 110 web tests, written test-first. A CI workflow runs them on every push.

## Honest results

The comparison covered 12 seeds of 60 simulated minutes, each with a puncture, a lunch surge and a jam, on the same order stream for both strategies:

- Naive dispatch was 89.7% on time, but it overloads bikes.
- Auto (OR-Tools) kept every vehicle within capacity, at 85.4% on time.

That is why Suggest mode is the default: the dispatcher stays in charge, and the optimizer explains itself.

## Video script (5 minutes)

**Before recording:**

- Condense Core is open on the pipelines canvas, with all eight services running.
- The dashboard is open at http://localhost:3200, showing "Live", at 1x speed.
- Scenarios are closed. If no lunch rush is running, start Lunch surge about two minutes before recording so the lanes are busy.
- Fallback: if the live feed misbehaves, use the public demo link. It shows the same dashboard on built-in data.

| Time | Screen | Say |
|---|---|---|
| 0:00–0:30 | Dashboard, lanes tab | "This is the dispatcher's screen for a quick-commerce dark store in T. Nagar, Chennai. Fifteen riders on bikes, EV scooters and cargo three-wheelers, and every order promised in minutes. Today a dispatcher finds out about a puncture or a jam when the customer calls. Certain Last Mile finds out first." |
| 0:30–1:15 | Condense canvas; open one transform node's variables | "Everything runs on Condense. A simulator streams rider GPS and order events into Kafka. Six transforms each add one layer of meaning: geofences, stuck riders, load against vehicle capacity, learned road speeds and ETAs, OR-Tools dispatch, and deduplicated alerts. Each one passes the full stream through, so every topic is a replayable view of the hub. The workspace allows five applications, so three services share one runtime image and a ROLE variable picks which one runs: eight services from five apps." |
| 1:15–2:00 | Dashboard: KPI strip, then the Map tab, then back to lanes | "Up top: on-time rate, orders at risk, riders active and idle, and overloaded vehicles. The map shows riders on the real street network, and the speeds the pipeline has learned from their GPS right now. Each lane is one rider: the next drops against their promise times, green when there's slack, amber when it's tight, red when it will be late." |
| 2:00–3:15 | Scenarios → Puncture on a rider who is carrying orders | "Now a puncture. Within a few minutes the rider is flagged stuck. Their orders turn red, each with its cause. A rescue suggestion appears, showing how many minutes it saves." Click **Why?**: "Before and after lateness, the constraints it checked (capacity, vehicle type, promise) and the alternatives it weighed." Click **Accept**: "The command goes back through Kafka, and the simulator hands the orders over. The lanes update by themselves." |
| 3:15–4:00 | A rider with the Overloaded tag, or the Alerts tab | "Capacity matters too. This bike is carrying more than its 12 kg. The split suggestion moves the fewest orders needed to bring it back within capacity, and says so." |
| 4:00–4:40 | Dispatch mode → Auto | "In Auto mode, OR-Tools assigns new orders itself, inside a 300-millisecond budget, and never loads a vehicle beyond capacity. We measured it honestly: across 12 runs, plain nearest-rider dispatch was more punctual, but it overloads bikes. So Suggest is the default and the dispatcher stays in charge." |
| 4:40–5:00 | Dashboard wide shot | "Certain Last Mile: real-time streaming on Condense, real roads, and suggestions that explain themselves. Next steps: a real rider app feed in place of the simulator, and stored history for the KPIs. Thank you." |

**Recording tips:**

- Record at 1440×900 or 1920×1080, with browser zoom at 100%.
- A puncture is flagged stuck after 3 simulated minutes. At 1x that is real time, so cut the wait in editing or switch to 5x for a moment.
