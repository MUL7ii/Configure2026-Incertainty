# Certain Last Mile: Design

## Principles

1. **Calm first.** The default screen answers one question: "Is anything going to break a promise?" Everything else is one click away.
2. **Colour means risk, nothing else.** Green on time, amber tight (under 3 min spare), red late. Neutral greys for everything that is not risk.
3. **Explain every judgement.** Any at-risk flag, overload or suggestion opens a "Why" panel listing its causes with minutes attributed to each.
4. **One primary action per card.** Accept is primary; Dismiss is ghost.
5. **Plain words from the glossary.** Rider, Order, Promise, Drop, Hub. No jargon, no internal codes on the surface.
6. **Breathing room.** Carbon spacing scale, at least `$spacing-06` between regions, max three suggestions visible, collapsed sections by default.

## System

- IBM Carbon Design System, `@carbon/react`, theme g100 (dark), IBM Plex Sans and Mono.
- Icons: `@carbon/icons-react` (Bicycle, DeliveryTruck, Flash for EV, Warning, Time).
- Data viz: Carbon palette tokens for risk (`$support-success`, `$support-warning`, `$support-error`).
- Map: MapLibre GL on OpenStreetMap raster tiles, dimmed, with risk-coloured rider markers. Footer carries ODbL attribution.

## Layout

```
┌ Header: Certain Last Mile · Hub T. Nagar · Dispatch mode [Suggest|Auto] · sim clock · speed ┐
├ KPI row (4 tiles, large numbers): On-time %, At-risk orders, Riders (active/idle/stuck), Overloaded ┤
├──────────── Main (≈70%) ─────────────┬──────── Right rail (≈30%) ────────┤
│ Tabs: [Rider lanes] [Map]             │ Suggestions (max 3, "Why" link)    │
│ Gantt: one lane per rider, order bars │ Tabs: [At-risk] [Alerts]           │
│ promise markers, now-line, load chip  │                                    │
│ Map panel can dock beside lanes       │                                    │
├──────────────────────────────────────┴────────────────────────────────────┤
│ Scenario bar (collapsible): Rain · Jam on Anna Salai · Puncture · Lunch surge · Not home │
└───────────────────────────────────────────────────────────────────────────┘
```

## Explainability ("Why" panel)

- **At-risk order:** predicted arrival vs promise, then a ranked cause list: traffic on route (+n min vs free-flow), rider stuck (+n min), overload wait, backlog at hub, rain factor.
- **Suggestion:** what moves, minutes saved per order, total lateness before and after, constraints satisfied (capacity, vehicle type, promise), alternatives considered count.
- **Learned speed:** small note on the Map tab: "Speeds learned from live GPS: Anna Salai 11 km/h now vs 32 free-flow".
