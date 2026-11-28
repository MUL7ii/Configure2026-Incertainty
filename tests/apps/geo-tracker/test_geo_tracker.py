import pytest
from support import at, ev, load_app, offset

from clm_shared.places import HUB

DROP = offset(HUB.lat, HUB.lon, north_m=1500)


@pytest.fixture
def tracker():
    return load_app("geo-tracker").GeoTracker()


def pos(t, lat, lon, speed=0.0, rider="R1"):
    return ev("rider.position", t, rider, lat=lat, lon=lon, speed_kmh=speed, road_class="primary")


def at_hub(t, speed=0.0, north=0.0, east=0.0, rider="R1"):
    lat, lon = offset(HUB.lat, HUB.lon, north, east)
    return pos(t, lat, lon, speed, rider)


def kinds(events):
    return [
        (e.type, e.data.get("event") or e.data.get("state"), e.data.get("zone")) for e in events
    ]


def assign(tracker, order="O1", rider="R1", drop=DROP):
    tracker.handle(ev("order.placed", 0, order=order, drop={"lat": drop[0], "lon": drop[1]}))
    tracker.handle(ev("order.assigned", 1, order=order, rider_id=rider, by="naive"))


def test_first_fix_at_hub_enters_zone_and_sets_state(tracker):
    out = tracker.handle(at_hub(10))
    assert kinds(out) == [("rider.geo", "enter", "hub"), ("rider.state", "at_hub", None)]
    assert all(e.rider_id == "R1" and e.sim_ts == at(10) for e in out)


def test_unchanged_state_emits_nothing(tracker):
    tracker.handle(at_hub(10))
    assert tracker.handle(at_hub(11)) == []


def test_exit_needs_ninety_metres_not_sixty(tracker):
    tracker.handle(at_hub(10))
    assert tracker.handle(at_hub(11, speed=10, north=75)) == []
    out = tracker.handle(at_hub(12, speed=10, north=95))
    assert kinds(out) == [("rider.geo", "exit", "hub"), ("rider.state", "moving", None)]


def test_reentry_requires_sixty_metres(tracker):
    tracker.handle(at_hub(10))
    tracker.handle(at_hub(11, speed=10, north=95))
    assert tracker.handle(at_hub(12, speed=10, north=75)) == []
    out = tracker.handle(at_hub(13, speed=10, north=50))
    assert kinds(out)[0] == ("rider.geo", "enter", "hub")


def test_idle_below_two_kmh_away_from_zones(tracker):
    tracker.handle(at_hub(10, speed=10, north=500))
    out = tracker.handle(at_hub(11, speed=1.5, north=500))
    assert kinds(out) == [("rider.state", "idle", None)]
    out = tracker.handle(at_hub(12, speed=12, north=520))
    assert kinds(out) == [("rider.state", "moving", None)]


def test_assigned_drop_geofence_enter_and_exit(tracker):
    assign(tracker)
    tracker.handle(pos(10, *offset(*DROP, north_m=300), speed=15))
    out = tracker.handle(pos(11, *offset(*DROP, north_m=40), speed=3))
    assert kinds(out) == [("rider.geo", "enter", "drop"), ("rider.state", "at_drop", None)]
    assert out[0].order_id == "O1"
    assert out[0].data["order_id"] == "O1"
    out = tracker.handle(pos(12, *offset(*DROP, north_m=-110), speed=15))
    assert kinds(out) == [("rider.geo", "exit", "drop"), ("rider.state", "moving", None)]
    assert out[0].order_id == "O1"


def test_unassigned_order_has_no_geofence(tracker):
    tracker.handle(ev("order.placed", 0, order="O1", drop={"lat": DROP[0], "lon": DROP[1]}))
    out = tracker.handle(pos(10, *DROP, speed=0.5))
    assert kinds(out) == [("rider.state", "idle", None)]


def test_delivered_order_drops_its_geofence(tracker):
    assign(tracker)
    tracker.handle(ev("order.delivered", 5, "R1", "O1"))
    out = tracker.handle(pos(10, *DROP, speed=0))
    assert kinds(out) == [("rider.state", "idle", None)]


def test_reassignment_moves_geofence_to_new_rider(tracker):
    assign(tracker)
    tracker.handle(ev("order.assigned", 3, order="O1", rider_id="R2", by="suggestion"))
    assert kinds(tracker.handle(pos(10, *DROP, speed=0, rider="R1"))) == [
        ("rider.state", "idle", None)
    ]
    out = tracker.handle(pos(12, *DROP, speed=0, rider="R2"))
    assert ("rider.geo", "enter", "drop") in kinds(out)
