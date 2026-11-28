from datetime import datetime, timedelta

from sim_helpers import START, command, make_order, of_type, run

from clm_shared.envelope import IST
from clm_shared.places import in_anna_salai_corridor


def _world_with_order(make_world, net, locality, **kwargs):
    world = make_world(demand=False, base_not_home_rate=0.0, **kwargs)
    world.add_order(make_order(net, "O1", locality))
    return world


def _moving_speeds(events, rider="R1", where=lambda lat, lon: True):
    return [
        e.data["speed_kmh"]
        for e in of_type(events, "rider.position")
        if e.rider_id == rider and e.data["speed_kmh"] > 0 and where(e.data["lat"], e.data["lon"])
    ]


def _mean(values):
    return sum(values) / len(values)


def test_scenario_commands_are_announced_and_end_on_schedule(make_world):
    world = make_world(demand=False)
    world.handle(command("command.scenario", name="rain", params={}))
    events = run(world, 1805)
    (started,) = of_type(events, "scenario.started")
    (ended,) = of_type(events, "scenario.ended")
    assert started.data == {"name": "rain", "params": {}}
    assert ended.data == {"name": "rain"}
    assert started.sim_ts == START
    assert abs((ended.sim_ts - started.sim_ts).total_seconds() - 1800) <= 1


def test_rain_slows_riders_by_the_rain_multiplier(make_world, net):
    dry = run(_world_with_order(make_world, net, "West Mambalam"), 1200)
    wet_world = _world_with_order(make_world, net, "West Mambalam")
    wet_world.handle(command("command.scenario", name="rain", params={}))
    wet = run(wet_world, 1200)
    ratio = _mean(_moving_speeds(wet)) / _mean(_moving_speeds(dry))
    assert 0.62 <= ratio <= 0.78


def test_jam_slows_only_the_anna_salai_corridor(make_world, net):
    free = run(_world_with_order(make_world, net, "Nandanam"), 1500)
    jammed_world = _world_with_order(make_world, net, "Nandanam")
    jammed_world.handle(command("command.scenario", name="jam", params={}))
    jammed = run(jammed_world, 1500)

    def inside(lat, lon):
        return in_anna_salai_corridor(lat, lon)

    def outside(lat, lon):
        return not in_anna_salai_corridor(lat, lon)

    assert len(_moving_speeds(free, where=inside)) > 20
    inside_ratio = _mean(_moving_speeds(jammed, where=inside)) / _mean(
        _moving_speeds(free, where=inside)
    )
    outside_ratio = _mean(_moving_speeds(jammed, where=outside)) / _mean(
        _moving_speeds(free, where=outside)
    )
    assert inside_ratio < 0.5
    assert 0.9 <= outside_ratio <= 1.1


def test_puncture_stops_the_rider_for_twelve_minutes_while_still_reporting(make_world, net):
    world = _world_with_order(make_world, net, "Teynampet")
    run(world, 260)
    assert world.riders["R1"].speed_kmh > 0
    world.handle(command("command.scenario", name="puncture", params={"rider_id": "R1"}))
    events = run(world, 800)
    stuck = [
        e
        for e in of_type(events, "rider.position")
        if e.rider_id == "R1" and e.sim_ts < START + timedelta(seconds=260 + 715)
    ]
    assert {(e.data["lat"], e.data["lon"]) for e in stuck} == {
        (stuck[0].data["lat"], stuck[0].data["lon"])
    }
    assert {e.data["speed_kmh"] for e in stuck} == {0}
    assert len(stuck) >= 700
    (started,) = of_type(events, "scenario.started")
    assert started.rider_id == "R1" and started.data["params"] == {"rider_id": "R1"}
    (ended,) = of_type(events, "scenario.ended")
    assert abs((ended.sim_ts - started.sim_ts).total_seconds() - 720) <= 1
    assert _moving_speeds(run(world, 120))


def test_puncture_defaults_to_rider_seven(make_world):
    world = make_world(demand=False)
    world.handle(command("command.scenario", name="puncture", params={}))
    (started,) = of_type(run(world, 1), "scenario.started")
    assert started.rider_id == "R7" and started.data["params"] == {"rider_id": "R7"}


def test_lunch_surge_multiplies_arrivals_for_fifteen_minutes(make_world):
    noon = datetime(2026, 11, 29, 12, 30, tzinfo=IST)
    base = len(of_type(run(make_world(seed=2, start=noon), 900), "order.placed"))
    surge_world = make_world(seed=2, start=noon)
    surge_world.handle(command("command.scenario", name="lunch_surge", params={}))
    events = run(surge_world, 1800)
    first, second = (
        sum(
            1
            for e in of_type(events, "order.placed")
            if lo <= (e.sim_ts - noon).total_seconds() < hi
        )
        for lo, hi in ((0, 900), (900, 1800))
    )
    assert first > 1.8 * base
    assert second < 1.4 * base + 8
    assert len(of_type(events, "scenario.ended")) == 1


def test_not_home_fails_the_next_three_drops_then_orders_are_retried(make_world, net):
    world = make_world(demand=False, base_not_home_rate=0.0)
    localities = ["West Mambalam", "Teynampet", "Nandanam", "Nungambakkam"]
    for i, locality in enumerate(localities, start=1):
        world.add_order(make_order(net, f"O{i}", locality))
    world.handle(command("command.scenario", name="not_home", params={}))
    events = run(world, 4200)
    failed = of_type(events, "order.attempt_failed")
    assert len(failed) == 3
    assert {e.data["reason"] for e in failed} == {"customer_not_home"}
    assert len(of_type(events, "scenario.ended")) == 1
    assert {e.order_id for e in of_type(events, "order.delivered")} == {"O1", "O2", "O3", "O4"}
    for e in failed:
        assigned = [a for a in of_type(events, "order.assigned") if a.order_id == e.order_id]
        assert len(assigned) == 2


def test_sim_speed_command_changes_the_clock(make_world):
    world = make_world(demand=False, speed=5)
    world.handle(command("command.sim_speed", factor=20))
    assert world.clock.speed == 20


def test_a_rider_punctured_at_the_door_still_hands_over_the_order(make_world, net):
    from simcore.model import RiderState

    world = _world_with_order(make_world, net, "Teynampet")
    rider = world.riders["R1"]
    for _ in range(3600):
        run(world, 1)
        if rider.state is RiderState.SERVING:
            break
    assert rider.state is RiderState.SERVING
    world.handle(command("command.scenario", name="puncture", params={"rider_id": "R1"}))
    events = run(world, 200)
    assert [e.order_id for e in of_type(events, "order.delivered")] == ["O1"]
    assert rider.state is RiderState.RIDING and rider.speed_kmh == 0
