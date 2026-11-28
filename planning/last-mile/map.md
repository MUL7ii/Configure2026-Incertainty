# Map: Certain Last Mile

Label: wayfinder:map

## Destination

A build-ready plan in `planning/` by 01:00 IST 29 Nov: MVP scope, architecture with a topic plan of 10 or fewer topics, event contracts, design direction, and an agile backlog (theme, epics, features, user stories, tasks). The build itself sits past this map.

## Notes

- Domain: real-time last-mile operations for a quick-commerce hub, built on Condense for Configure 2026 (Logistics and Last-Mile Optimization track). Solo builder; deadline 23:59 IST 29 Nov, internal submit target 23:00.
- Skills every session consults: grilling, domain-modeling (glossary at `planning/GLOSSARY.md`), prototype for UI questions, research for outside facts.
- Tracker: local markdown. Tickets in `planning/last-mile/issues/`, research notes in `planning/last-mile/research/` (no research branches; nothing outside `planning/` is committed during planning).
- Judging weights drive trade-offs: Condense use 30%, mobility relevance 25%, technical completeness 20%, innovation 15%, presentation 10%.
- Hard limits: 10 topics, 10 connectors, synthetic data only, real-time only, team topic prefix on every resource.
- Standing preferences: no tool attribution in repo or commits; comments only when essential; secrets never in git.

## Decisions so far

- [Charting decisions](issues/00-charting-decisions.md): dispatcher control tower at one T. Nagar hub; realistic OSM-route simulator as Condense custom app; 5 MVP scenarios; 5x clock; 30-min promise; Condense utilities plus Python transform with OR-Tools; Next.js + Carbon on Vercel; 9-topic plan; timeline.
- [Verify Condense workspace capabilities](issues/01-verify-workspace.md): v3.0.0, NATS inside pipelines, Kafka at the edges via connectors; no prebuilt utilities, so every processing stage is a custom app; prefix `incertainty_`; SASL_PLAINTEXT + SCRAM-SHA-512; custom apps in Python, JS, Java, Go or Rust.
- [OR-Tools for reassignment suggestions](issues/03-ortools-reassignment.md): RoutingModel with soft time windows, 300 ms bounded solve, triggered on at-risk with debounce; suggest only when saving 2+ min.
- [Realistic roads and speeds for T. Nagar](issues/02-osm-routes-and-speeds.md): osmnx graph bundled as 92 KB gzipped JSON, networkx Dijkstra on hour-of-day speed model, real locality clusters for drops, ODbL attribution.
- [Architecture, deployment topology and event contracts](issues/04-architecture-and-contracts.md): Kafka edges, NATS chain of 6 Python transforms incl. load-guard and OR-Tools Suggest/Auto, mixed fleet with capacity, 3 topics, 4 connectors, 8 apps.
- [Dashboard look and behaviour](issues/05-dashboard-prototype.md): calm mix (Gantt main, map panel, at-risk tab, max 3 suggestions) with "Why" explanations; rules in design/DESIGN.md.
- [Agile backlog and MVP cut line](issues/06-backlog-and-mvp-cut.md): 4 epics, stories with acceptance criteria, cut order and build order in backlog/BACKLOG.md.

## Not yet specified

- Demo video storyline and which scenario sequence best shows real-time value; depends on the backlog and prototype.
- README and architecture diagram structure for submission; depends on final architecture.

## Out of scope


- Building and deploying the solution (execution follows this map).
- Real vehicle data, real customer locations, or any live infrastructure.
