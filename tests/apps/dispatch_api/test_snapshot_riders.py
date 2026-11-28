from state import SnapshotState
from support import ev


def rider_of(state: SnapshotState, rider_id: str) -> dict:
    return next(r for r in state.to_dict()["riders"] if r["rider_id"] == rider_id)


def test_registered_rider_appears_with_vehicle_and_capacity():
    state = SnapshotState()
    state.apply(ev("rider.registered", 0, "R7", vehicle="ev_scooter", cap_kg=15, cap_l=50))

    rider = rider_of(state, "R7")
    assert (rider["vehicle"], rider["cap_kg"], rider["cap_l"]) == ("ev_scooter", 15, 50)
    assert rider["stuck"] is False and rider["orders"] == []


def test_position_updates_movement_fields_and_battery():
    state = SnapshotState()
    state.apply(ev("rider.registered", 0, "R7", vehicle="bike", cap_kg=12, cap_l=40))
    state.apply(
        ev(
            "rider.position",
            5,
            "R7",
            lat=13.04,
            lon=80.23,
            speed_kmh=18.2,
            heading=92,
            road_class="secondary",
            battery_pct=71.0,
        )
    )

    rider = rider_of(state, "R7")
    assert (rider["lat"], rider["lon"], rider["speed_kmh"], rider["heading"]) == (
        13.04,
        80.23,
        18.2,
        92,
    )
    assert rider["road_class"] == "secondary" and rider["battery_pct"] == 71.0
    assert rider["vehicle"] == "bike"


def test_position_for_unregistered_rider_still_creates_it():
    state = SnapshotState()
    state.apply(
        ev(
            "rider.position",
            5,
            "R9",
            lat=13.0,
            lon=80.2,
            speed_kmh=0,
            heading=0,
            road_class="local",
        )
    )

    assert rider_of(state, "R9")["lat"] == 13.0


def test_rider_state_stuck_and_recovered():
    state = SnapshotState()
    state.apply(ev("rider.state", 1, "R7", state="moving"))
    assert rider_of(state, "R7")["state"] == "moving"

    state.apply(
        ev("rider.stuck", 2, "R7", since_ts="2026-11-29T12:00:00+05:30", lat=13.0, lon=80.2)
    )
    stuck = rider_of(state, "R7")
    assert stuck["stuck"] is True and stuck["stuck_since"] == "2026-11-29T12:00:00+05:30"

    state.apply(ev("rider.recovered", 3, "R7", stuck_for_s=240))
    recovered = rider_of(state, "R7")
    assert recovered["stuck"] is False and recovered["stuck_since"] is None


def test_load_and_overload_flags():
    state = SnapshotState()
    state.apply(ev("rider.load", 1, "R7", kg=14.0, l=30.0, cap_kg=12, cap_l=40, overloaded=True))
    assert rider_of(state, "R7")["overloaded"] is True
    assert (rider_of(state, "R7")["load_kg"], rider_of(state, "R7")["load_l"]) == (14.0, 30.0)

    state.apply(ev("rider.load", 2, "R7", kg=8.0, l=20.0, cap_kg=12, cap_l=40, overloaded=False))
    assert rider_of(state, "R7")["overloaded"] is False


def test_snapshot_sim_ts_follows_latest_event_and_hub_is_present():
    state = SnapshotState()
    state.apply(ev("rider.state", 65, "R1", state="idle"))

    snap = state.to_dict()
    assert snap["sim_ts"] == "2026-11-29T12:01:05+05:30"
    assert snap["hub"] == {
        "hub_id": "TNAGAR-01",
        "lat": 13.0418,
        "lon": 80.2341,
        "name": "T. Nagar",
    }
    assert snap["mode"] == "suggest"
