from sim_helpers import make_order, of_type, run


def _world(make_world, orders, net, **kwargs):
    world = make_world(demand=False, **kwargs)
    for order in orders:
        world.add_order(order)
    return world


def _assigned(events):
    return {e.order_id: e for e in of_type(events, "order.assigned")}


def test_lone_order_waits_two_minutes_for_a_batch_then_goes_to_nearest_idle_rider(make_world, net):
    world = _world(make_world, [make_order(net, "O1")], net)
    assert _assigned(run(world, 119)) == {}
    assigned = _assigned(run(world, 3))["O1"]
    assert assigned.rider_id == "R1"
    assert assigned.data == {"rider_id": "R1", "by": "naive"}


def test_two_same_direction_orders_batch_immediately_on_one_rider(make_world, net):
    orders = [make_order(net, "O1"), make_order(net, "O2", "Kodambakkam")]
    assigned = _assigned(run(_world(make_world, orders, net), 5))
    assert {a.rider_id for a in assigned.values()} == {"R1"}
    assert set(assigned) == {"O1", "O2"}


def test_opposite_direction_orders_do_not_batch(make_world, net):
    orders = [make_order(net, "O1"), make_order(net, "O2", "Teynampet")]
    world = _world(make_world, orders, net)
    assert _assigned(run(world, 100)) == {}
    assigned = _assigned(run(world, 30))
    assert {assigned["O1"].rider_id, assigned["O2"].rider_id} == {"R1", "R2"}


def test_batches_hold_at_most_two_orders(make_world, net):
    orders = [make_order(net, f"O{i}") for i in (1, 2, 3)]
    world = _world(make_world, orders, net)
    assigned = _assigned(run(world, 5))
    assert assigned["O1"].rider_id == assigned["O2"].rider_id == "R1"
    assert "O3" not in assigned
    assert _assigned(run(world, 130))["O3"].rider_id == "R2"


def test_capacity_is_not_checked_so_a_bike_can_be_overloaded(make_world, net):
    orders = [make_order(net, "O1", kg=9), make_order(net, "O2", kg=9)]
    world = _world(make_world, orders, net)
    run(world, 5)
    rider = world.riders["R1"]
    assert sum(o.weight_kg for o in rider.orders) == 18 > rider.spec.vehicle.cap_kg


def test_bulk_order_goes_straight_to_an_idle_cargo_rider(make_world, net):
    world = _world(make_world, [make_order(net, "O1", kg=25, litres=30, bulk=True)], net)
    assert _assigned(run(world, 3))["O1"].rider_id == "R14"


def test_bulk_waits_five_minutes_without_cargo_then_goes_to_any_rider(make_world, net):
    order = make_order(net, "O1", kg=25, litres=30, bulk=True)
    world = _world(make_world, [order], net, rider_count=13)
    assert _assigned(run(world, 299)) == {}
    assert _assigned(run(world, 3))["O1"].rider_id == "R1"


def test_unassigned_orders_stay_unassigned_when_no_rider_is_idle(make_world, net):
    orders = [
        make_order(net, f"O{i}", locality)
        for i, locality in enumerate(["West Mambalam", "Teynampet", "Nandanam"], start=1)
    ]
    world = _world(make_world, orders, net, rider_count=1)
    assigned = _assigned(run(world, 200))
    assert len(assigned) == 1
