import threading

from main import build_service, command_sink_for, consume_into
from state import SnapshotState
from support import ev

from clm_shared.bus import MemoryBus


def test_consume_into_folds_ops_events_and_ignores_other_topics():
    bus = MemoryBus()
    bus.publish("ops.events", ev("rider.state", 1, "R1", state="moving"))
    bus.publish("field.events", ev("rider.state", 2, "R2", state="moving"))
    state = SnapshotState()

    consume_into(bus, state, {})

    assert [r["rider_id"] for r in state.to_dict()["riders"]] == ["R1"]


def test_consume_into_honours_topic_prefix():
    bus = MemoryBus()
    bus.publish("incertainty_ops.events", ev("rider.state", 1, "R1", state="idle"))
    state = SnapshotState()

    consume_into(bus, state, {"TOPIC_PREFIX": "incertainty_"})

    assert state.health()["events_seen"] == 1


def test_consume_into_uses_dispatch_api_consumer_group():
    seen: list[str] = []

    class Spy(MemoryBus):
        def consume(self, topics, group):
            seen.append(group)
            return super().consume(topics, group)

    consume_into(Spy(), SnapshotState(), {})

    assert seen == ["dispatch-api"]


def test_consume_into_lets_a_second_instance_pick_its_own_group():
    seen: list[str] = []

    class Spy(MemoryBus):
        def consume(self, topics, group):
            seen.append(group)
            return super().consume(topics, group)

    consume_into(Spy(), SnapshotState(), {"GROUP": "dispatch-api-local"})

    assert seen == ["dispatch-api-local"]


def test_command_sink_publishes_to_prefixed_command_topic():
    bus = MemoryBus()
    sink = command_sink_for(bus, {"TOPIC_PREFIX": "incertainty_"})
    event = ev("command.dispatch_mode", 1, mode="auto")

    sink("dispatch.commands", event)

    assert bus.published("incertainty_dispatch.commands") == [event]


def test_build_service_wires_state_bus_and_http_app():
    bus = MemoryBus()
    bus.publish("ops.events", ev("rider.state", 1, "R1", state="moving"))
    stop = threading.Event()

    app, state, thread = build_service({"BUS": "memory"}, bus=bus, stop=stop)
    thread.start()
    thread.join(timeout=2)

    assert state.health()["events_seen"] == 1
    assert app.title == "dispatch-api"
