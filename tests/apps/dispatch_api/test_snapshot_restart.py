from state import SnapshotState
from support import at, ev


def test_a_simulator_restart_starts_a_fresh_picture():
    state = SnapshotState()
    state.apply(ev("rider.registered", 0, "R1", vehicle="bike", cap_kg=12, cap_l=40))
    state.apply(
        ev(
            "order.placed",
            7200,
            order="O1",
            drop={"lat": 13.04, "lon": 80.24},
            promise_ts=at(9000).isoformat(),
            weight_kg=2,
            volume_l=5,
            bulk=False,
        )
    )
    state.apply(ev("rider.registered", 60, "R2", vehicle="bike", cap_kg=12, cap_l=40))
    snap = state.to_dict()
    assert snap["sim_ts"] == at(60).isoformat()
    assert [r["rider_id"] for r in snap["riders"]] == ["R2"]
    assert snap["orders"] == []


def test_events_a_few_seconds_late_do_not_reset_anything():
    state = SnapshotState()
    state.apply(ev("rider.registered", 100, "R1", vehicle="bike", cap_kg=12, cap_l=40))
    state.apply(ev("rider.registered", 95, "R2", vehicle="bike", cap_kg=12, cap_l=40))
    assert {r["rider_id"] for r in state.to_dict()["riders"]} == {"R1", "R2"}


def test_a_command_stamped_ahead_of_the_simulator_does_not_reset_anything():
    state = SnapshotState()
    state.apply(ev("command.dispatch_mode", 7200, mode="auto"))
    state.apply(ev("rider.registered", 0, "R1", vehicle="bike", cap_kg=12, cap_l=40))
    snap = state.to_dict()
    assert snap["mode"] == "auto"
    assert snap["sim_ts"] == at(0).isoformat()
