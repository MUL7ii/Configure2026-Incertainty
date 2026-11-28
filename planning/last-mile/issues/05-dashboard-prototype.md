# Dashboard look and behaviour

Type: prototype
Status: resolved
Blocked by:

## Question

How should the dispatcher dashboard look and behave with Next.js and IBM Carbon (dark theme, g100)? Rough layout: map about 70%, right rail alert feed and suggestion cards with Accept, top KPI strip, bottom scenario panel. Produce a static clickable mock with fake data to react to.

## Answer

Prototype in `planning/prototype-dashboard/` (run `npm run dev -- -p 3100`, open `/prototype?variant=A|B|C`). Three variants: A Map-first, B Triage queue, C Rider lanes (Gantt).

Verdict (builder, 28 Nov): a "calm mix" plus explainability. Gantt rider lanes are the main view; the map sits in a resizable side panel that can swap with the Gantt; at-risk orders are a tab in the right rail; the suggestion stack shows at most three items. Generous spacing and progressive disclosure to avoid data fatigue: details on hover or click, not on the surface. Every at-risk order and every suggestion explains itself ("why late": traffic +4 min, overload, stuck rider; "why this move": saves 6 min, fits capacity, nearest free three-wheeler). Design rules in [DESIGN.md](../../design/DESIGN.md).
