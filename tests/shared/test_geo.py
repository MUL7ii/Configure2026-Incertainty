import pytest

from clm_shared.geo import (
    bearing_deg,
    distance_to_polyline_m,
    haversine_m,
    interpolate,
    polyline_length_m,
)

HUB = (13.0418, 80.2341)


def test_haversine_zero():
    assert haversine_m(*HUB, *HUB) == 0


def test_haversine_one_degree_latitude():
    assert haversine_m(13.0, 80.0, 14.0, 80.0) == pytest.approx(111_195, abs=50)


def test_haversine_hub_to_teynampet_matches_research_note():
    assert haversine_m(*HUB, 13.0443, 80.2498) == pytest.approx(1_700, abs=100)


def test_haversine_symmetric():
    assert haversine_m(*HUB, 13.05, 80.22) == pytest.approx(haversine_m(13.05, 80.22, *HUB))


@pytest.mark.parametrize(
    ("dest", "expected"),
    [((14.0, 80.0), 0), ((13.0, 81.0), 90), ((12.0, 80.0), 180), ((13.0, 79.0), 270)],
)
def test_bearing_cardinals(dest, expected):
    assert bearing_deg(13.0, 80.0, *dest) == pytest.approx(expected, abs=0.6)


LINE = [(13.0, 80.0), (13.0, 80.01), (13.01, 80.01)]


def test_polyline_length_sums_segments():
    expected = haversine_m(13.0, 80.0, 13.0, 80.01) + haversine_m(13.0, 80.01, 13.01, 80.01)
    assert polyline_length_m(LINE) == pytest.approx(expected)


def test_interpolate_endpoints_and_clamping():
    assert interpolate(LINE, 0) == LINE[0]
    assert interpolate(LINE, -5) == LINE[0]
    assert interpolate(LINE, 1e9) == LINE[-1]


def test_interpolate_midpoint_of_first_segment():
    first = haversine_m(*LINE[0], *LINE[1])
    lat, lon = interpolate(LINE, first / 2)
    assert lat == pytest.approx(13.0)
    assert lon == pytest.approx(80.005, abs=1e-6)


def test_interpolate_crosses_into_second_segment():
    first = haversine_m(*LINE[0], *LINE[1])
    second = haversine_m(*LINE[1], *LINE[2])
    lat, lon = interpolate(LINE, first + second / 4)
    assert lon == pytest.approx(80.01)
    assert lat == pytest.approx(13.0025, abs=1e-6)


def test_interpolate_single_point():
    assert interpolate([HUB], 100) == HUB


def test_interpolate_empty_rejected():
    with pytest.raises(ValueError):
        interpolate([], 1)


def test_distance_to_polyline_on_line_is_zero():
    assert distance_to_polyline_m(13.0, 80.005, LINE) == pytest.approx(0, abs=0.5)


def test_distance_to_polyline_perpendicular_offset():
    lat = 13.0 + 100 / 111_195
    assert distance_to_polyline_m(lat, 80.005, LINE) == pytest.approx(100, abs=1)


def test_distance_to_polyline_beyond_end_uses_endpoint():
    expected = haversine_m(13.0, 79.999, 13.0, 80.0)
    assert distance_to_polyline_m(13.0, 79.999, LINE) == pytest.approx(expected, rel=0.01)


def test_distance_to_single_point_polyline():
    assert distance_to_polyline_m(13.0, 80.001, [(13.0, 80.0)]) == pytest.approx(
        haversine_m(13.0, 80.001, 13.0, 80.0), rel=0.01
    )
