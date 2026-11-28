from sim_helpers import START, command, make_order, of_type, run

from clm_shared.envelope import make_event
from clm_shared.geo import haversine_m


def _ops(type_, **data):
    return make_event(type_, START, data=data)


def _assignment(order_id, rider_id):
    return _ops("dispatch.assignment", order_id=order_id, rider_id=rider_id, mode="auto")


def _suggestion(suggestion_id, moves, kind="reassign"):
    return _ops(
        "dispatch.suggestion", suggestion_id=suggestion_id, kind=kind, moves=moves, saves_s=120
    )


def _world(make_world, net, localities=("West Mambalam",), **kwargs):
    world = make_world(demand=False, base_not_home_rate=0.0, **kwargs)
    for i, locality in enumerate(localities, start=1):
        world.add_order(make_order(net, f"O{i}", locality))
    return world


def _assigned(events):
    return [(e.order_id, e.rider_id, e.data["by"]) for e in of_type(events, "order.assigned")]


def test_auto_mode_stops_naive_dispatch_and_obeys_ops_assignments(make_world, net):
    world = _world(make_world, net)
    world.handle(command("command.dispatch_mode", mode="auto"))
    assert _assigned(run(world, 400)) == []
    world.handle(_assignment("O1", "R3"))
    events = run(world, 1500)
    assert _assigned(events) == [("O1", "R3", "auto")]
    assert [e.rider_id for e in of_type(events, "order.delivered")] == ["R3"]


def test_assignments_are_ignored_in_suggest_mode(make_world, net):
    world = _world(make_world, net)
    world.handle(_assignment("O1", "R3"))
    assert _assigned(run(world, 5)) == []


def test_repeated_assignment_to_same_rider_is_not_reapplied(make_world, net):
    world = _world(make_world, net)
    world.handle(command("command.dispatch_mode", mode="auto"))
    world.handle(_assignment("O1", "R3"))
    run(world, 2)
    world.handle(_assignment("O1", "R3"))
    assert _assigned(run(world, 2)) == []


def test_hub_order_can_be_moved_to_another_rider_before_pickup(make_world, net):
    world = _world(make_world, net)
    world.handle(command("command.dispatch_mode", mode="auto"))
    world.handle(_assignment("O1", "R3"))
    run(world, 5)
    world.handle(_assignment("O1", "R4"))
    events = run(world, 1500)
    assert _assigned(events) == [("O1", "R4", "auto")]
    assert [e.rider_id for e in of_type(events, "order.picked_up")] == ["R4"]
    assert world.riders["R3"].state.value == "idle"


def test_carried_orders_are_not_moved_by_plain_assignments(make_world, net):
    world = _world(make_world, net)
    world.handle(command("command.dispatch_mode", mode="auto"))
    world.handle(_assignment("O1", "R3"))
    run(world, 200)
    world.handle(_assignment("O1", "R4"))
    assert _assigned(run(world, 5)) == []


def test_ev_scooter_battery_drains_while_riding(make_world, net):
    world = _world(make_world, net, ("Teynampet",))
    world.handle(command("command.dispatch_mode", mode="auto"))
    world.handle(_assignment("O1", "R11"))
    start = world.riders["R11"].battery_pct
    run(world, 900)
    assert start - world.riders["R11"].battery_pct > 0.5


def test_accepted_suggestion_applies_moves_by_suggestion(make_world, net):
    world = _world(make_world, net, ("West Mambalam", "Teynampet"))
    world.handle(_suggestion("S1", [{"order_id": "O1", "from": None, "to": "R5", "saves_s": 90}]))
    world.handle(command("command.accept_suggestion", suggestion_id="S1"))
    events = run(world, 3)
    assert _assigned(events) == [("O1", "R5", "suggestion")]


def test_dismissed_or_unknown_suggestions_do_nothing(make_world, net):
    world = _world(make_world, net)
    world.handle(_suggestion("S1", [{"order_id": "O1", "from": None, "to": "R5"}]))
    world.handle(command("command.dismiss_suggestion", suggestion_id="S1"))
    world.handle(command("command.accept_suggestion", suggestion_id="S1"))
    world.handle(command("command.accept_suggestion", suggestion_id="nope"))
    assert _assigned(run(world, 3)) == []


def test_rescue_sends_helper_to_stuck_rider_who_hands_over_carried_orders(make_world, net):
    world = _world(make_world, net, ("Teynampet",))
    run(world, 320)
    assert world.riders["R1"].state.value == "riding"
    world.handle(command("command.scenario", name="puncture", params={"rider_id": "R1"}))
    run(world, 5)
    world.handle(
        _suggestion(
            "S9",
            [{"order_id": "O1", "from": "R1", "to": "R2", "saves_s": 400}],
            kind="rescue",
        )
    )
    world.handle(command("command.accept_suggestion", suggestion_id="S9"))
    events = run(world, 900)
    transfer = [e for e in of_type(events, "order.assigned") if e.order_id == "O1"]
    assert [(e.rider_id, e.data["by"]) for e in transfer] == [("R2", "suggestion")]
    assert [(e.rider_id) for e in of_type(events, "order.picked_up") if e.order_id == "O1"] == [
        "R2"
    ]
    at_transfer = {
        e.rider_id: e.data
        for e in of_type(events, "rider.position")
        if e.sim_ts == transfer[0].sim_ts and e.rider_id in ("R1", "R2")
    }
    gap = haversine_m(
        at_transfer["R1"]["lat"],
        at_transfer["R1"]["lon"],
        at_transfer["R2"]["lat"],
        at_transfer["R2"]["lon"],
    )
    assert gap < 120
    events += run(world, 1200)
    assert [e.rider_id for e in of_type(events, "order.delivered")] == ["R2"]
    assert world.riders["R1"].orders == []
