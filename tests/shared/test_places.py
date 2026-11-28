from pathlib import Path

import pytest

from clm_shared.geo import haversine_m
from clm_shared.places import (
    ANNA_SALAI_BUFFER_M,
    ANNA_SALAI_POLYLINE,
    HUB,
    LOCALITIES,
    in_anna_salai_corridor,
    locality_by_name,
)
from clm_shared.roads import RoadNetwork


def test_hub_is_tnagar_dark_store():
    assert HUB.id == "TNAGAR-01"
    assert (HUB.lat, HUB.lon) == (13.0418, 80.2341)


def test_localities_from_research_note():
    by_name = {loc.name: loc for loc in LOCALITIES}
    assert len(LOCALITIES) == 13
    assert (by_name["Teynampet"].lat, by_name["Teynampet"].lon) == (13.0443, 80.2498)
    assert (by_name["West Mambalam"].lat, by_name["West Mambalam"].lon) == (13.0409, 80.2200)
    assert (by_name["Kotturpuram"].lat, by_name["Kotturpuram"].lon) == (13.0194, 80.2436)


def test_localities_within_three_km_of_hub():
    assert all(haversine_m(HUB.lat, HUB.lon, loc.lat, loc.lon) < 3_000 for loc in LOCALITIES)


def test_locality_weights_positive_and_nearby_heavier():
    assert all(loc.weight > 0 for loc in LOCALITIES)
    assert locality_by_name("Kodambakkam").weight > locality_by_name("Kotturpuram").weight


def test_locality_lookup_unknown():
    with pytest.raises(KeyError):
        locality_by_name("Atlantis")


def test_corridor_buffer_is_150m():
    assert ANNA_SALAI_BUFFER_M == 150


def test_corridor_runs_between_teynampet_and_nandanam():
    lats = [p[0] for p in ANNA_SALAI_POLYLINE]
    assert min(lats) < 13.035 and max(lats) > 13.040


def test_points_on_polyline_are_in_corridor():
    assert all(in_anna_salai_corridor(*p) for p in ANNA_SALAI_POLYLINE)


def test_hub_is_outside_corridor_and_far_point_too():
    assert not in_anna_salai_corridor(HUB.lat, HUB.lon)
    assert not in_anna_salai_corridor(13.0526, 80.2127)


def test_point_just_inside_and_outside_buffer():
    lat, lon = ANNA_SALAI_POLYLINE[0]
    assert in_anna_salai_corridor(lat + 100 / 111_195, lon)
    assert not in_anna_salai_corridor(lat + 400 / 111_195, lon)


REAL_DATA = Path(__file__).resolve().parents[2] / "data" / "tnagar_drive.json.gz"


@pytest.mark.realdata
@pytest.mark.skipif(not REAL_DATA.exists(), reason="data/tnagar_drive.json.gz missing")
def test_corridor_captures_arterial_edges_of_real_graph():
    net = RoadNetwork.load(REAL_DATA)
    edges = net.edges_near_polyline(ANNA_SALAI_POLYLINE, ANNA_SALAI_BUFFER_M)
    classes = [net.graph[u][v]["hw"] for u, v in edges]
    assert 30 < len(edges) < 400
    assert classes.count("primary") >= 20
    assert sum(c in ("primary", "secondary") for c in classes) / len(classes) > 0.25
