import random
from collections import Counter
from datetime import timedelta

from sim_helpers import START
from simcore.demand import new_order

from clm_shared.fleet import BIKE
from clm_shared.geo import haversine_m
from clm_shared.places import HUB, LOCALITIES, locality_by_name


def _orders(net, n, seed=5):
    rng = random.Random(seed)
    return [new_order(net, rng, START, seq) for seq in range(1, n + 1)]


def test_drops_are_road_nodes_within_3km_of_hub(net):
    for order in _orders(net, 300):
        assert order.drop_node in net.graph
        assert net.latlon(order.drop_node) == (order.drop_lat, order.drop_lon)
        assert haversine_m(HUB.lat, HUB.lon, order.drop_lat, order.drop_lon) <= 3000


def test_drops_cluster_near_their_locality(net):
    near = 0
    orders = _orders(net, 300)
    for order in orders:
        loc = locality_by_name(order.locality)
        if haversine_m(loc.lat, loc.lon, order.drop_lat, order.drop_lon) <= 600:
            near += 1
    assert near / len(orders) > 0.9


def test_heavier_localities_get_more_orders(net):
    counts = Counter(o.locality for o in _orders(net, 1500))
    assert set(counts) <= {loc.name for loc in LOCALITIES}
    assert counts["West Mambalam"] > counts["Kotturpuram"]
    assert counts["Teynampet"] > counts["Gopalapuram"]


def test_promise_is_thirty_minutes_after_placement(net):
    order = _orders(net, 1)[0]
    assert order.placed_at == START
    assert order.promise_at == START + timedelta(minutes=30)
    assert order.order_id == "O0001"


def test_about_ten_percent_are_bulk_and_only_bulk_exceeds_a_bike(net):
    orders = _orders(net, 2000)
    bulk = [o for o in orders if o.bulk]
    assert 0.07 <= len(bulk) / len(orders) <= 0.13
    assert all(15 <= o.weight_kg <= 40 for o in bulk)
    for o in orders:
        if not o.bulk:
            assert 0.4 <= o.weight_kg <= BIKE.cap_kg and o.volume_l <= BIKE.cap_l
