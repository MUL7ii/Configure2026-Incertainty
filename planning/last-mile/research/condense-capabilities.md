# Condense capabilities (docs research, 2026-11-28)

Source index: https://docs.condense.io/llms.txt. v3.0.0 docs are thin; most connector/utility detail lives in v2.6.0 pages. v3 adds an embedded NATS JetStream broker alongside Kafka; confirm which broker each connector uses.

## Custom apps
- Browser IDE (web VS Code) with coding agent (Vapr). GitHub/GitLab integration.
- Packaged as container image (plain name + lowercase tag; per Discord do not put a URL in the name).
- Published as Custom Transform or Custom Connector (Input/Output). Deploy on canvas: + Add Transform > Custom > app + version, input/output topics, env vars.
- Env vars panel (build + runtime), secrets masked. Optional HTTP(S)/TCP server toggle (app listens on configured port).
- Languages: "any language supported in IDE"; Python used in examples. Multi-topic in/out and state: not documented.
- Locked fields cannot be edited after deploy (delete and redeploy). Only Admin/Maintainer can deploy.
- Pages: /condense/v3.0.0/custom-application/write-code-in-the-browser-ide.md, /overview/build-your-first-pipeline.md

## Connectors (v2.6.0 list)
- Input: Data Simulator, HTTP, MQTT, Apache Kafka, PostgreSQL, MongoDB, MySQL, MS SQL Server, telematics devices (Teltonika, Jimi Concox, iTriangle, RIO, Volvo, Scania).
- Output: HTTP (POST/PUT/PATCH, JSON, auth options, batching, retry), MQTT, Kafka, PostgreSQL, MongoDB, Elasticsearch, ClickHouse, BigQuery, Snowflake, S3/GCS/Azure Blob, etc.
- Not found: Redis, WebSocket, SMS. Email only via SMTP alert config.
- Data Simulator telematics payload: deviceId, timestamp, latitude, longitude, speed, fuelLevel, engineTemperature, ignition. Min interval 1000 ms. No documented route logic, so unrealistic for street-level movement.

## No-code utilities (v2.6.0)
- Geofence: location-triggered enter/exit events.
- Alerts: condition held for a duration, group by key, AND/OR rules.
- Split: route messages to topics by rules.
- Merge: join two topics by key with grace period and timeout strategy.
- Data Utility: add/rename/remove/default JSON fields.
- ksqlDB available on managed Kafka.
- No dedicated window/aggregate utility.

## Reading output externally
- Not documented. Options: output connector to MongoDB/Postgres/HTTP webhook, or a custom app exposing an HTTP server.

## Open verifications (need workspace UI)
- Are v2.6 utilities (Geofence, Alerts, Split, Merge) present in our workspace?
- Does the custom-app HTTP server toggle give a public URL?
- Do connectors in our workspace target Kafka or NATS?
