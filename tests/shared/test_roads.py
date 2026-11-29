import gzip
import json
import random
import time
from pathlib import Path

import networkx as nx
import pytest

from clm_shared.roads import RoadNetwork

REAL_DATA = Path(__file__).resolve().parents[2] / "data" / "tnagar_drive.json.gz"

#   1 --primary 1000m-- 2 --primary 1000m-- 3
#    \                  |                  /
#     +---residential 900m--- 4 ---residential 900m---+
SYNTHETIC = {
    "nodes": {
        "1": [13.000, 80.000],
        "2": [13.000, 80.010],
        "3": [13.000, 80.020],
        "4": [13.010, 80.010],
        "5": [13.050, 80.100],
    },
    "edges": [
        [1, 2, 1000.0, "primary"],
        [2, 1, 1000.0, "primary"],
        [2, 3, 1000.0, "primary"],
        [3, 2, 1000.0, "primary"],
        [1, 4, 900.0, "residential"],
        [4, 1, 900.0, "residential"],
        [4, 3, 900.0, "residential"],
        [3, 4, 900.0, "residential"],
        [3, 5, 500.0, "tertiary"],
    ],
}


@pytest.fixture
def net() -> RoadNetwork:
    return RoadNetwork.from_dict(SYNTHETIC)


def test_graph_is_directed_with_given_edges(net):
    assert isinstance(net.graph, nx.DiGraph)
    assert net.graph.number_of_nodes() == 5
    assert net.graph.has_edge(3, 5)
    assert not net.graph.has_edge(5, 3)


def test_load_reads_gzipped_json(tmp_path):
    path = tmp_path / "g.json.gz"
    path.write_bytes(gzip.compress(json.dumps(SYNTHETIC).encode()))
    assert RoadNetwork.load(path).graph.number_of_edges() == 9


def test_parallel_edges_keep_shortest():
    raw = {
        "nodes": {"1": [0, 0], "2": [0, 1]},
        "edges": [[1, 2, 50, "primary"], [1, 2, 30, "primary"]],
    }
    assert RoadNetwork.from_dict(raw).graph[1][2]["len_m"] == 30


def test_nearest_node_picks_closest(net):
    assert net.nearest_node(13.0002, 80.0101) == 2
    assert net.nearest_node(13.0099, 80.0098) == 4


def test_nearest_node_far_query_still_found(net):
    assert net.nearest_node(14.0, 81.0) == 5
    assert net.nearest_node(12.0, 79.0) == 1


def test_route_prefers_fast_primary_at_free_flow(net):
    r = net.route(1, 3, hour=3)
    assert r.nodes == [1, 2, 3]
    assert r.coords == [(13.0, 80.0), (13.0, 80.01), (13.0, 80.02)]
    assert [leg.road_class for leg in r.legs] == ["primary", "primary"]
    assert r.legs[0].len_m == 1000.0
    assert r.legs[0].seconds == pytest.approx(112.5)
    assert r.seconds == pytest.approx(225.0)
    assert r.distance_m == pytest.approx(2000.0)


def test_route_seconds_follow_hour_of_day(net):
    assert net.route(1, 3, hour=19).seconds == pytest.approx(375.0)


def test_rain_slows_everything(net):
    dry = net.route(1, 3, hour=3).seconds
    assert net.route(1, 3, hour=3, rain=True).seconds == pytest.approx(dry / 0.7)


def test_jam_edge_diverts_route(net):
    r = net.route(1, 3, hour=3, jam_edges={(1, 2): 0.1})
    assert r.nodes == [1, 4, 3]
    assert r.seconds == pytest.approx(1800 / 5.0)


def test_jam_applies_per_direction(net):
    assert net.route(3, 1, hour=3, jam_edges={(1, 2): 0.1}).nodes == [3, 2, 1]


def test_route_to_self_is_empty(net):
    r = net.route(2, 2, hour=3)
    assert r.nodes == [2]
    assert r.legs == []
    assert r.seconds == 0


def test_no_path_raises(net):
    with pytest.raises(nx.NetworkXNoPath):
        net.route(5, 1, hour=3)


def test_travel_seconds_matches_route(net):
    path = [1, 4, 3]
    assert net.travel_seconds([1, 2, 3], hour=3) == pytest.approx(net.route(1, 3, hour=3).seconds)
    assert net.travel_seconds(path, hour=3) == pytest.approx(360.0)
    assert net.travel_seconds(path, hour=3, rain=True, jam_edges={(4, 3): 0.5}) == pytest.approx(
        (900 / 5.0 + 900 / 2.5) / 0.7
    )


def test_edges_near_polyline(net):
    near = net.edges_near_polyline([(13.0, 79.999), (13.0, 80.021)], buffer_m=150)
    assert near == {(1, 2), (2, 1), (2, 3), (3, 2)}


@pytest.mark.realdata
@pytest.mark.skipif(not REAL_DATA.exists(), reason="data/tnagar_drive.json.gz missing")
class TestRealGraph:
    @pytest.fixture
    def real(self) -> RoadNetwork:
        return RoadNetwork.load(REAL_DATA)

    def test_loads_under_a_second(self):
        start = time.perf_counter()
        RoadNetwork.load(REAL_DATA)
        assert time.perf_counter() - start < 1.0

    def test_graph_size_plausible(self, real):
        assert 2_500 < real.graph.number_of_nodes() < 4_000
        assert 6_000 < real.graph.number_of_edges() < 9_000

    def test_graph_is_strongly_connected(self, real):
        assert nx.is_strongly_connected(real.graph)

    def test_hub_snaps_close(self, real):
        node = real.nearest_node(13.0418, 80.2341)
        lat, lon = real.graph.nodes[node]["lat"], real.graph.nodes[node]["lon"]
        assert abs(lat - 13.0418) < 0.002 and abs(lon - 80.2341) < 0.002

    def test_route_hub_to_teynampet_is_sane(self, real):
        a = real.nearest_node(13.0418, 80.2341)
        b = real.nearest_node(13.0443, 80.2498)
        r = real.route(a, b, hour=12)
        assert 1_700 < r.distance_m < 4_000
        assert 120 < r.seconds < 1_200

    def test_routing_is_fast(self, real):
        rng = random.Random(7)
        nodes = list(real.graph.nodes)
        pairs = [(rng.choice(nodes), rng.choice(nodes)) for _ in range(40)]
        timings = []
        for a, b in pairs:
            start = time.perf_counter()
            real.route(a, b, hour=9)
            timings.append(time.perf_counter() - start)
        timings.sort()
        assert timings[len(timings) // 2] < 0.05
        assert timings[-1] < 0.15


def test_travel_times_from_matches_individual_routes(net):
    times = net.travel_times_from(1, hour=12)
    for target in (2, 3, 4):
        assert times[target] == pytest.approx(net.route(1, target, 12).seconds)
    assert times[1] == 0
    assert 5 in times


def test_travel_times_from_respects_rain_and_unreachable(net):
    dry = net.travel_times_from(1, hour=12)
    wet = net.travel_times_from(1, hour=12, rain=True)
    assert wet[3] > dry[3]
    assert net.travel_times_from(5, hour=12) == {5: 0}


BENT = {
    "nodes": {"1": [13.000, 80.000], "2": [13.000, 80.010]},
    "edges": [
        [1, 2, 1300.0, "primary", [[13.005, 80.005]]],
        [2, 1, 1300.0, "primary", [[13.005, 80.005]]],
    ],
}


def test_route_legs_carry_the_road_shape_between_junctions():
    route = RoadNetwork.from_dict(BENT).route(1, 2, hour=12)
    assert route.legs[0].shape == ((13.005, 80.005),)


def test_edges_without_shape_are_straight():
    net = RoadNetwork.from_dict(SYNTHETIC)
    assert all(leg.shape == () for leg in net.route(1, 3, hour=12).legs)


def test_real_graph_keeps_curved_road_shapes():
    real = RoadNetwork.load(REAL_DATA)
    shaped = sum(1 for _, _, d in real.graph.edges(data=True) if d["shape"])
    assert shaped > real.graph.number_of_edges() // 4
