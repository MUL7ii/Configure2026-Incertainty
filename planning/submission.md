# Submission kit: Certain Last Mile

Draft answers for the Configure 2026 form and a script for the 5-minute video. Edit freely before submitting.

## One-liner

A real-time control tower for a quick-commerce dark store in T. Nagar, Chennai. It runs as an eight-service streaming pipeline on Condense. It spots stuck riders, overloaded vehicles and orders about to miss their promise, then proposes or makes reassignments, each with a plain-language explanation.

## Problem

Ten-minute delivery hubs run on thin margins and tight promises. A dispatcher watching 15 riders across bikes, EV scooters and cargo three-wheelers learns about a puncture, an Anna Salai jam or a lunch rush when the customer complains. Naive "nearest free rider" dispatch also ignores vehicle capacity: it puts a 17 kg order on a bike rated for 12 kg.

## Solution

- **Live picture**: every rider on the real T. Nagar road network, every order against its promise, on a Gantt-style lane per rider and a map.
- **Early warning**: the pipeline derives stuck riders (3+ minutes stationary away from the hub or a drop), overloads (kg and litres against the vehicle), and at-risk orders. At-risk orders use ETAs from road speeds learned online from the GPS stream itself.
- **Decisions, not noise**: at most three suggestions at a time (reassign, split, rescue), each with the minutes it saves.
- **Explainable**: every suggestion shows lateness before and after, the constraints it checked (capacity, vehicle type, promise) and how many alternatives it weighed.
- **Suggest or Auto**: the dispatcher accepts with one click, or switches to Auto and lets OR-Tools assign orders as they arrive.

## How it uses Condense

- **Eight services in Condense Core**, chained over the hackathon Kafka cluster through eight team topics:
  - simulator (input connector)
  - geo-tracker, stuck-detector, load-guard, eta-engine, dispatch-optimizer, alert-router (transforms)
  - dispatch-api (transform with HTTPS exposure)
- **Built in the browser IDE**, published as versioned custom applications, configured entirely through environment variables. Credentials are password-type variables and never live in code.
- **Pass-through design**: each transform forwards the full event stream and appends what it derives, so any stage's topic is a complete, replayable view of the hub.
- **Five-application limit**: one multi-role runtime image is published as a version of an existing app, then deployed once per role with a `ROLE` variable. That makes eight running services from five applications.
- **Upgrades in place**: canvas Edit → version → Save. The simulator went 1.0.0 → 1.0.2 without redeploying the pipeline.

## Technical highlights

- Real OpenStreetMap drive graph (2,879 nodes) with Dijkstra routing. Speeds by road class and hour, anchored to published Chennai congestion figures.
- OR-Tools RoutingModel with soft promise windows, weight and volume capacity, allowed vehicles per order, droppable stops and a 300 ms budget.
- Online learned speeds: an exponentially weighted average per road class and hour from live rider GPS.
- Repeatable simulation: seeded, with store hours, lunch peaks and five scenarios (rain, Anna Salai jam, puncture, lunch surge, customer not home).
- About 400 Python tests and 92 web tests; test-first throughout.

## Honest results

On six seeds of 60 simulated minutes with a puncture, a lunch surge and a jam:

- Naive dispatch hit 92.5% on time but overloaded bikes.
- Auto kept every vehicle within capacity and cut mean lateness, but reached 85.2% on time.

Suggest mode is the default for that reason: the dispatcher stays in charge and the optimizer explains itself. (Update these numbers if the Auto work lands.)

## Video script (5 minutes)

1. **0:00–0:30, the problem.** T. Nagar hub, 15 riders, mixed vehicles, 30-minute promises. What a dispatcher can't see.
2. **0:30–1:15, Condense.** Pipelines canvas with eight services running. Open one transform's environment variables (topics in, topic out). Mention the runtime-image trick for the application limit.
3. **1:15–2:00, the dashboard at rest.** KPI strip, rider lanes, map with learned speeds, Alerts tab.
4. **2:00–3:15, disruption.** Start Lunch surge, then Puncture on a loaded rider. Show the Stuck badge, the at-risk orders and the suggestion card. Open Why (before/after lateness, constraints, alternatives). Accept, and watch the lanes update as the simulator applies it through Kafka.
5. **3:15–4:00, overload.** Point at an Overloaded badge from naive dispatch and the split suggestion.
6. **4:00–4:40, Auto.** Switch to Auto; orders are assigned by OR-Tools, and the vehicle capacity stays green.
7. **4:40–5:00, close.** What's next: Auto quality, MongoDB history, real rider app feed in place of the simulator.

## Links to fill in

- Repository: https://github.com/MUL7ii/Configure2026-Incertainty (make public before submitting)
- Live dashboard: (Vercel URL, if deployed)
- Video: (upload link)
