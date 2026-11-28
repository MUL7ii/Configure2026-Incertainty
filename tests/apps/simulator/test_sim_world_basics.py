from collections import Counter

from sim_helpers import START

from clm_shared.places import HUB


def _run(world, seconds):
    events = []
    for _ in range(seconds):
        events.extend(world.step())
    return events


def test_all_riders_register_at_start_and_every_minute(make_world):
    events = _run(make_world(), 121)
    registered = [e for e in events if e.type == "rider.registered"]
    assert len(registered) == 15 * 3
    first = {e.rider_id: e for e in registered[:15]}
    assert first["R1"].data == {"vehicle": "bike", "cap_kg": 12, "cap_l": 40}
    assert first["R12"].data["vehicle"] == "ev_scooter"
    assert first["R15"].data == {"vehicle": "cargo_3w", "cap_kg": 300, "cap_l": 800}
    assert {e.sim_ts for e in registered[:15]} == {START}


def test_each_rider_reports_position_every_simulated_second(make_world):
    events = _run(make_world(), 10)
    counts = Counter(e.rider_id for e in events if e.type == "rider.position")
    assert set(counts.values()) == {10} and len(counts) == 15
    pos = next(e for e in events if e.type == "rider.position" and e.rider_id == "R1")
    assert (pos.data["lat"], pos.data["lon"]) == (HUB.lat, HUB.lon)
    assert pos.data["speed_kmh"] == 0 and "battery_pct" not in pos.data


def test_only_ev_scooters_report_battery(make_world):
    events = _run(make_world(), 2)
    with_battery = {
        e.rider_id for e in events if e.type == "rider.position" and "battery_pct" in e.data
    }
    assert with_battery == {"R11", "R12", "R13"}


def test_events_carry_envelope_with_hub_and_sim_time(make_world):
    events = _run(make_world(), 3)
    assert {e.hub_id for e in events} == {"TNAGAR-01"}
    assert events[0].sim_ts == START
    assert max(e.sim_ts for e in events) == START.replace(second=2)


def test_orders_are_placed_at_the_demand_rate(make_world):
    from datetime import datetime

    from clm_shared.envelope import IST

    world = make_world(seed=4, start=datetime(2026, 11, 29, 12, 30, tzinfo=IST))
    placed = [e for e in _run(world, 3600) if e.type == "order.placed"]
    assert 40 <= len(placed) <= 80
    data = placed[0].data
    assert set(data) == {"drop", "locality", "promise_ts", "weight_kg", "volume_l", "bulk"}
    assert set(data["drop"]) == {"lat", "lon"}
    assert placed[0].order_id == "O0001"
