import signal

from support import ev

from clm_shared.bus import MemoryBus
from clm_shared.runner import main_from_env, run_transform


class Echo:
    def handle(self, event):
        if event.type != "rider.position":
            return []
        return [ev("rider.state", 0, event.rider_id, state="idle")]


class Boom:
    def handle(self, event):
        raise RuntimeError("bad event")


class SpyBus(MemoryBus):
    def __init__(self):
        super().__init__()
        self.flushes = 0

    def flush(self):
        self.flushes += 1


def test_passes_input_through_then_appends_derived():
    bus = MemoryBus()
    pos, placed = ev("rider.position", 0, "R1"), ev("order.placed", 1, order="O1")
    bus.publish("in", pos)
    bus.publish("in", placed)
    run_transform(Echo(), bus, ["in"], "out", "g")
    out = bus.published("out")
    assert [e.type for e in out] == ["rider.position", "rider.state", "order.placed"]
    assert out[0] == pos
    assert out[2] == placed


def test_handler_failure_still_forwards_input(caplog):
    bus = MemoryBus()
    pos = ev("rider.position", 0, "R1")
    bus.publish("in", pos)
    run_transform(Boom(), bus, ["in"], "out", "g")
    assert bus.published("out") == [pos]
    assert "bad event" in caplog.text


def test_flushes_periodically_and_at_end():
    bus = SpyBus()
    for i in range(5):
        bus.publish("in", ev("order.placed", i, order=f"O{i}"))
    run_transform(Echo(), bus, ["in"], "out", "g", flush_every=2)
    assert bus.flushes >= 3


def test_main_from_env_resolves_logical_topics_with_prefix():
    bus = MemoryBus()
    bus.publish("p_field.events", ev("rider.position", 0, "R1"))
    bus.publish("p_dispatch.commands", ev("command.dispatch_mode", 1, mode="auto"))
    env = {
        "IN_TOPICS": "field.events, dispatch.commands",
        "OUT_TOPIC": "geo",
        "GROUP": "geo-tracker",
        "TOPIC_PREFIX": "p_",
    }
    main_from_env(lambda: Echo(), env=env, bus=bus)
    assert [e.type for e in bus.published("p_geo")] == [
        "rider.position",
        "rider.state",
        "command.dispatch_mode",
    ]


def test_main_from_env_restores_signal_handler():
    before = signal.getsignal(signal.SIGTERM)
    main_from_env(
        lambda: Echo(),
        env={"IN_TOPICS": "a", "OUT_TOPIC": "b", "GROUP": "g"},
        bus=MemoryBus(),
    )
    assert signal.getsignal(signal.SIGTERM) == before


class Counter:
    built = 0

    def __init__(self):
        Counter.built += 1
        self.seen = 0

    def handle(self, event):
        self.seen += 1
        return [ev("rider.state", 0, event.rider_id, state=f"seen-{self.seen}")]


def test_a_simulator_restart_rebuilds_the_transform_state():
    Counter.built = 0
    bus = MemoryBus()
    for t in (7200, 7201, 10):
        bus.publish("in", ev("rider.position", t, "R1"))
    run_transform(Counter(), bus, ["in"], "out", "g", rebuild=Counter)
    states = [e.data["state"] for e in bus.published("out") if e.type == "rider.state"]
    assert states == ["seen-1", "seen-2", "seen-1"]
    assert Counter.built == 2


def test_a_command_stamped_ahead_of_the_simulator_is_not_a_restart():
    Counter.built = 0
    bus = MemoryBus()
    bus.publish("in", ev("rider.position", 10, "R1"))
    bus.publish("in", ev("command.dispatch_mode", 7200, mode="auto"))
    bus.publish("in", ev("rider.position", 11, "R1"))
    run_transform(Counter(), bus, ["in"], "out", "g", rebuild=Counter)
    assert Counter.built == 1
