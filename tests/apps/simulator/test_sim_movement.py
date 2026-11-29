import random

from simcore.movement import Path

from clm_shared.geo import distance_to_polyline_m
from clm_shared.roads import RoadNetwork

ROAD = [(13.000, 80.000), (13.005, 80.005), (13.000, 80.010)]
BENT = RoadNetwork.from_dict(
    {
        "nodes": {"1": [13.000, 80.000], "2": [13.000, 80.010], "3": [12.995, 80.010]},
        "edges": [
            [1, 2, 1530.0, "primary", [[13.005, 80.005]]],
            [2, 3, 556.0, "primary"],
        ],
    }
)


def _path() -> Path:
    return Path.from_route(BENT.route(1, 3, hour=12), random.Random(1))


def test_rider_stays_on_the_curved_road_not_the_straight_chord():
    path = _path()
    for _ in range(60):
        path.advance(1.0, lambda leg: 50.0)
        lat, lon = path.position()
        assert distance_to_polyline_m(lat, lon, ROAD + [(12.995, 80.010)]) < 1.0


def test_road_length_and_travel_time_are_unchanged_by_shape():
    path = _path()
    total = 0.0
    seconds = 0
    while not path.done:
        total += path.advance(1.0, lambda leg: 36.0)
        seconds += 1
    assert abs(total - 2086.0) < 1e-6
    assert seconds == 209


def test_one_noise_draw_per_road_segment_keeps_runs_repeatable():
    rng = random.Random(1)
    Path.from_route(BENT.route(1, 3, hour=12), rng)
    assert rng.random() == _after_two_draws()


def _after_two_draws() -> float:
    rng = random.Random(1)
    rng.uniform(0, 1)
    rng.uniform(0, 1)
    return rng.random()


def test_reroute_mid_curve_finishes_the_current_road_along_its_shape():
    path = _path()
    moved = path.advance(10.0, lambda leg: 100.0)
    here = path.position()
    rest = path.rest_of_edge(here)
    assert rest.coords[0] == here
    assert rest.coords[-1] == (13.000, 80.010)
    assert (13.005, 80.005) in rest.coords
    assert abs(sum(leg.len_m for leg in rest.legs) - (1530.0 - moved)) < 1e-6


def test_then_joins_paths_end_to_start():
    path = _path()
    path.advance(10.0, lambda leg: 100.0)
    head = path.rest_of_edge(path.position())
    tail = Path.from_route(BENT.route(2, 3, hour=12), random.Random(2))
    joined = head.then(tail)
    assert joined.coords == [*head.coords, (12.995, 80.010)]
    assert len(joined.legs) == len(head.legs) + 1
