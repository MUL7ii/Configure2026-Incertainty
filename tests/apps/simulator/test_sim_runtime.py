import logging
import threading
from datetime import datetime, time

import pytest
from sim_helpers import FakeSink, command, make_order
from simcore.adapters import BusSink, ThreadedCommandSource
from simcore.config import SimConfig
from simcore.runner import run

from clm_shared.bus import MemoryBus, topic
from clm_shared.envelope import IST, make_event


class ScriptedCommands:
    def __init__(self, batches):
        self.batches = list(batches)

    def poll(self):
        return self.batches.pop(0) if self.batches else []


def test_config_defaults_start_at_half_past_eleven_ist_today():
    now = datetime(2026, 11, 29, 3, 0, tzinfo=IST)
    cfg = SimConfig.from_env({}, now)
    assert cfg.start == datetime(2026, 11, 29, 11, 30, tzinfo=IST)
    assert (cfg.seed, cfg.speed, cfg.rider_count) == (42, 5.0, 15)
    assert (cfg.open_at, cfg.close_at) == (time(11, 30), time(23, 0))


def test_config_reads_store_hours_and_can_switch_them_off():
    now = datetime(2026, 11, 29, 3, 0, tzinfo=IST)
    cfg = SimConfig.from_env({"SIM_START": "09:00", "SIM_CLOSE": "21:15"}, now)
    assert (cfg.open_at, cfg.close_at) == (time(9, 0), time(21, 15))
    assert SimConfig.from_env({"SIM_CLOSE": "off"}, now).close_at is None


def test_config_reads_environment():
    now = datetime(2026, 11, 29, 3, 0, tzinfo=IST)
    env = {"SIM_SEED": "7", "SIM_SPEED": "20", "SIM_START": "19:05", "RIDER_COUNT": "8"}
    cfg = SimConfig.from_env(env, now)
    assert cfg.start == datetime(2026, 11, 29, 19, 5, tzinfo=IST)
    assert (cfg.seed, cfg.speed, cfg.rider_count) == (7, 20.0, 8)
    full = SimConfig.from_env({"SIM_START": "2026-12-01T12:00:00+05:30"}, now)
    assert full.start == datetime(2026, 12, 1, 12, 0, tzinfo=IST)


def test_bus_sink_publishes_on_prefixed_logical_topic():
    bus = MemoryBus()
    env = {"TOPIC_PREFIX": "incertainty_"}
    event = make_event("rider.position", datetime(2026, 11, 29, 12, 0, tzinfo=IST), rider_id="R1")
    BusSink(bus, env).publish("field.events", event)
    assert bus.published(topic("field.events", env)) == [event]


def test_command_source_queues_only_relevant_events_from_a_background_consumer():
    ts = datetime(2026, 11, 29, 12, 0, tzinfo=IST)
    wanted = [
        make_event("command.sim_speed", ts, data={"factor": 9}),
        make_event("dispatch.assignment", ts, order_id="O1", data={"rider_id": "R1"}),
        make_event("dispatch.suggestion", ts, data={"suggestion_id": "S1"}),
    ]
    ignored = [make_event("order.eta", ts), make_event("rider.position", ts, rider_id="R1")]
    delivered = threading.Event()

    def consume():
        yield from [*ignored, *wanted]
        delivered.set()
        threading.Event().wait(0.05)

    source = ThreadedCommandSource(consume, retry_s=0.01)
    source.start()
    try:
        assert delivered.wait(2)
        got = []
        for _ in range(100):
            got += source.poll()
            if len(got) >= 3:
                break
            threading.Event().wait(0.01)
        assert got[:3] == wanted
        assert all(e.type != "order.eta" for e in got)
        assert source.poll() == []
    finally:
        source.stop()


def test_command_source_reconnects_after_the_consumer_fails():
    ts = datetime(2026, 11, 29, 12, 0, tzinfo=IST)
    calls = []

    def consume():
        calls.append(1)
        if len(calls) == 1:
            raise ConnectionError("broker down")
        yield make_event("command.sim_speed", ts, data={"factor": 3})
        threading.Event().wait(0.2)

    source = ThreadedCommandSource(consume, retry_s=0.01)
    source.start()
    try:
        got = []
        for _ in range(200):
            got += source.poll()
            if got:
                break
            threading.Event().wait(0.01)
        assert len(got) == 1 and len(calls) >= 2
    finally:
        source.stop()


def test_run_loop_publishes_field_events_applies_commands_and_logs_status(make_world, net, caplog):
    world = make_world(demand=False)
    world.add_order(make_order(net, "O1"))
    sink, commands = FakeSink(), ScriptedCommands([[], [command("command.sim_speed", factor=50)]])
    with caplog.at_level(logging.INFO, logger="clm.sim"):
        run(world, sink, commands, ticks=61, pace=False)
    assert {e.type for e in sink.events} >= {"rider.registered", "rider.position", "order.placed"}
    assert world.clock.speed == 50
    assert len(sink.events) > 61 * 15
    status = [r.message for r in caplog.records if r.name == "clm.sim"]
    assert len(status) == 3
    assert "orders" in status[0] and "riders" in status[0]


def test_run_loop_stops_when_asked(make_world):
    world = make_world(demand=False)
    stop = threading.Event()
    stop.set()
    sink = FakeSink()
    run(world, sink, ScriptedCommands([]), stop=stop, pace=False)
    assert sink.events == []


@pytest.mark.parametrize("bad", ["abc", "25:00"])
def test_config_rejects_bad_start(bad):
    with pytest.raises(ValueError):
        SimConfig.from_env({"SIM_START": bad}, datetime(2026, 11, 29, tzinfo=IST))


def test_main_runs_end_to_end_on_the_memory_bus():
    import importlib.util
    from pathlib import Path

    spec = importlib.util.spec_from_file_location(
        "simulator_main", Path(__file__).resolve().parents[3] / "apps" / "simulator" / "main.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    env = {"BUS": "memory", "TOPIC_PREFIX": "t_", "SIM_SPEED": "1000", "RIDER_COUNT": "4"}
    module.main(env, ticks=3)
