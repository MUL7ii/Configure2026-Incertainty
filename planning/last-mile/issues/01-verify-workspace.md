# Verify Condense workspace capabilities

Type: task
Status: resolved
Blocked by:

## Question

What does our actual Condense workspace support? HITL checklist for the builder, in the Condense console and Kafka portal:

1. Team topic prefix (from team thread).
2. SASL mechanism and bootstrap server shown in the Kafka portal (do not paste secrets here; record only mechanism and host).
3. Library > utilities: are Geofence, Alerts, Split, Merge present? Note exact names.
4. Custom app: does the HTTP server toggle give a public URL reachable from a browser outside Condense?
5. Do connectors and custom apps target Kafka or the NATS broker by default?
6. Does a custom app get broker settings injected automatically, or must SASL credentials be set as env vars?
7. Your role in the workspace (Admin/Maintainer needed to deploy) and whether judges can be invited read-only.
8. In the IDE terminal: `pip install ortools -i https://pypi.tuna.tsinghua.edu.cn/simple` succeeds?

## Answer

Checked live in the console and Kafka portal on 28 Nov.

1. **Topic prefix**: `incertainty_` (ACL is prefixed on `incertainty_`). Topics: WRITE, READ, DESCRIBE, DELETE, DESCRIBE_CONFIGS. Consumer groups: ALL on `incertainty_`. No CREATE ACL for clients, so topics are created in the portal UI ("Create Topic" / "Bulk create"). No topics exist yet.
2. **Kafka**: cluster "Hackathon", bootstrap `20.219.168.118:9093`, security protocol `SASL_PLAINTEXT`, mechanism `SCRAM-SHA-512`, username shown in the portal. Password stays in the portal.
3. **Utilities**: workspace runs Condense Core v3.0.0 (region centralindia). Library has no prebuilt transforms. Geofence, Alerts, Split, Merge are absent. Library holds only 5 connectors: Scania (input), Apache Kafka to NATS (input), NATS to Apache Kafka (output), NATS to MongoDB (output), Data Simulator (input).
4. **HTTP server public URL**: not verifiable without creating an app. Verify on the first draft app during build.
5. **Broker**: v3 pipelines run on the embedded NATS JetStream broker. Kafka is reached through "Apache Kafka to NATS" and "NATS to Apache Kafka" connectors. Settings > Broker Connections lists: Embedded NATS JetStream, Condense Kafka Broker, Confluent Cloud, self-managed NATS, Apache Kafka. No broker connection is configured yet; the hackathon Kafka must be added as an "Apache Kafka" broker connection with the SASL details.
6. **Broker settings for apps**: undetermined until a broker connection and a draft app exist; plan for env vars.
7. **Role**: workspace "Incertainty", 6 members, created by an organizer. Role not displayed; verify by deploying the first app.
8. **OR-Tools install in IDE**: not tested (needs a draft app). Research ticket 03 confirmed the mirror serves ortools wheels for Linux x86_64.

**Custom app languages**: Python, JavaScript, Java, Go, Rust.

**Impact**: the charting decision to use Geofence/Alerts/Split utilities is void. All processing stages become custom apps on the canvas; ticket 04 must redesign around NATS subjects inside Condense and Kafka topics at the edges.
