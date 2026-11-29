from sim_helpers import make_order, of_type, run

from clm_shared.geo import distance_to_polyline_m, haversine_m
from clm_shared.places import HUB


def _single_order_world(make_world, net, locality="West Mambalam", **kwargs):
    world = make_world(demand=False, base_not_home_rate=0.0, **kwargs)
    world.add_order(make_order(net, "O1", locality))
    return world


def _for_order(events, type_):
    return [e for e in events if e.type == type_ and e.order_id == "O1"]


def test_order_goes_placed_assigned_picked_up_delivered_in_order(make_world, net):
    events = run(_single_order_world(make_world, net), 1800)
    stamps = {}
    for type_ in ("order.placed", "order.assigned", "order.picked_up", "order.delivered"):
        (event,) = _for_order(events, type_)
        stamps[type_] = event.sim_ts
        if type_ in ("order.picked_up", "order.delivered"):
            assert event.rider_id == "R1" and event.data == {"rider_id": "R1"}
    times = list(stamps.values())
    assert times == sorted(times) and len(set(times)) == 4


def test_rider_preps_one_to_two_minutes_before_pickup(make_world, net):
    events = run(_single_order_world(make_world, net), 600)
    (assigned,) = _for_order(events, "order.assigned")
    (picked,) = _for_order(events, "order.picked_up")
    assert 60 <= (picked.sim_ts - assigned.sim_ts).total_seconds() <= 121


def test_rider_spends_one_to_three_minutes_at_the_drop(make_world, net):
    world = _single_order_world(make_world, net)
    events = run(world, 1800)
    (delivered,) = _for_order(events, "order.delivered")
    arrival = next(
        e
        for e in of_type(events, "rider.position")
        if e.rider_id == "R1"
        and e.sim_ts > _for_order(events, "order.picked_up")[0].sim_ts
        and (e.data["lat"], e.data["lon"])
        == (world.orders["O1"].drop_lat, world.orders["O1"].drop_lon)
    )
    assert 60 <= (delivered.sim_ts - arrival.sim_ts).total_seconds() <= 181


def test_rider_follows_the_route_with_monotonic_progress(make_world, net):
    world = _single_order_world(make_world, net)
    events = run(world, 1800)
    order = world.orders["O1"]
    hub_node = net.nearest_node(HUB.lat, HUB.lon)
    route = net.route(hub_node, order.drop_node, 11)
    picked = _for_order(events, "order.picked_up")[0].sim_ts
    delivered = _for_order(events, "order.delivered")[0].sim_ts
    ride = [
        e.data
        for e in of_type(events, "rider.position")
        if e.rider_id == "R1" and picked <= e.sim_ts < delivered and e.data["speed_kmh"] > 0
    ]
    ride = ride[: next(i for i, d in enumerate(ride) if (d["lat"], d["lon"]) == route.coords[-1])]
    points = [(d["lat"], d["lon"]) for d in ride]
    road = [route.coords[0]]
    for leg, end in zip(route.legs, route.coords[1:], strict=True):
        road += [*leg.shape, end]
    segments = list(zip(road, road[1:], strict=False))
    current = 0
    for point in points:
        gaps = [distance_to_polyline_m(*point, seg) for seg in segments[current:]]
        assert min(gaps) < 3
        current += gaps.index(min(gaps))
    assert all(0 < d["speed_kmh"] < 45 for d in ride)
    travelled = sum(haversine_m(*a, *b) for a, b in zip(points, points[1:], strict=False))
    assert travelled > 0.9 * route.distance_m


def test_rider_returns_to_hub_and_is_idle_again(make_world, net):
    world = _single_order_world(make_world, net)
    events = run(world, 2400)
    last = [e for e in of_type(events, "rider.position") if e.rider_id == "R1"][-1].data
    assert haversine_m(last["lat"], last["lon"], HUB.lat, HUB.lon) < 150
    assert last["speed_kmh"] == 0
    assert world.riders["R1"].orders == []


def test_overloaded_rider_loses_time_securing_the_load_before_leaving(make_world, net):
    from clm_shared.policy import OVERLOAD_WAIT_S

    world = make_world(demand=False, base_not_home_rate=0.0)
    world.add_order(make_order(net, "O1", kg=20.0))
    events = run(world, 1200)
    (assigned,) = _for_order(events, "order.assigned")
    (picked,) = _for_order(events, "order.picked_up")
    rider = world.riders[assigned.rider_id]
    assert rider.spec.vehicle.cap_kg < 20
    waited = (picked.sim_ts - assigned.sim_ts).total_seconds()
    assert 60 + OVERLOAD_WAIT_S <= waited <= 121 + OVERLOAD_WAIT_S
