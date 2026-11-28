# Charting decisions

Type: grilling
Status: resolved

## Question

What problem, user, scope and shape does Certain Last Mile take?

## Answer

- **Product**: Certain Last Mile. Repo: Configure2026-Incertainty.
- **User and problem**: a hub dispatcher keeping every order inside its promise; live map, at-risk prediction, stuck-rider detection, reassignment suggestions.
- **Team**: solo builder. Python for pipeline apps, Next.js for frontend.
- **City**: one hub at T. Nagar, Chennai; 15 riders; drops within 3 km; about 60 orders per hour at peak (simulated time).
- **Simulator**: custom Python app on Condense. Riders follow real Chennai roads from OpenStreetMap, extracted once and bundled. Speeds vary by hour and road class. Orders follow meal-time demand curves. Publishes rider GPS and order events.
- **MVP scenarios**: lunch surge, corridor traffic jam (Anna Salai), city-wide rain (about 30% slower), stuck rider, customer not home. Stretch: weak GPS, wrong route.
- **Clock**: simulated time at default 5x, adjustable; events still stream live.
- **Promise**: 30 minutes from order placed. At-risk when predicted arrival plus 2-minute buffer passes the promise. ETA from remaining road distance and hour-of-day road speeds.
- **Condense usage**: Geofence utility (hub and drop arrivals), Alerts utility (stuck rider, speed 0 for 3+ min), custom Python transform (ETA, at-risk, reassignment suggestions using OR-Tools), Split utility (alert severity). Missing utilities fall back into the custom transform.
- **Optimization**: OR-Tools solves reassignment as a small routing problem with time windows over nearby riders.
- **Read path**: dispatch API as a second Condense custom app consuming output topics, serving WebSocket and REST via the HTTP server option. Fallback: HTTP output connector to an external backend.
- **Reassignment loop**: dispatcher accepts a suggestion in one click; dispatch API publishes a command; simulator riders obey.
- **Scenario control panel** on the dashboard to trigger scenarios live.
- **Topics (9, prefix pending)**: rider.gps, order.events, rider.geo, rider.stuck, order.state, dispatch.suggestions, alerts.critical, alerts.info, dispatch.commands.
- **Frontend**: Next.js with IBM Carbon Design System, MapLibre on OSM tiles, hosted on Vercel. Dark ops-room layout: map about 70%, right rail alerts and suggestion cards, top KPI strip, bottom scenario panel.
- **Stretch order**: customer live-tracking page, weak GPS, wrong route, on-time trend charts.
- **Timeline (IST 29 Nov)**: plan by 01:00; simulator and pipeline 01:00-11:00 (with sleep); dispatch API and dashboard 11:00-17:00; testing 17:00-20:00; video, README, diagram, LICENSE 20:00-22:30; submit by 23:00.
- **Credentials**: Condense console and Kafka portal logins stay in the browser. Kafka SASL credentials go only into Condense app env vars (masked secrets) and a local gitignored `.env`; never into the frontend, repo, or submission form.
