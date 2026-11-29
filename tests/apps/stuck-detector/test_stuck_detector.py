import pytest
from support import at, ev, load_app, offset

from clm_shared.places import HUB

SPOT = offset(HUB.lat, HUB.lon, north_m=800)


@pytest.fixture
def detector():
    return load_app("stuck-detector").StuckDetector()


def pos(t, north=0.0, rider="R1", speed=0.0):
    lat, lon = offset(*SPOT, north_m=north)
    return ev("rider.position", t, rider, lat=lat, lon=lon, speed_kmh=speed, road_class="primary")


def feed(detector, events):
    out = []
    for event in events:
        out += detector.handle(event)
    return out


def test_flags_rider_after_three_stationary_minutes_once(detector):
    out = feed(detector, [pos(t) for t in range(0, 181, 10)])
    assert [e.type for e in out] == ["rider.stuck"]
    stuck = out[0]
    assert stuck.rider_id == "R1"
    assert stuck.sim_ts == at(180)
    assert stuck.data["since_ts"] == at(0).isoformat()
    assert stuck.data["lat"] == pytest.approx(SPOT[0])
    assert stuck.data["where"] == "road"
    assert feed(detector, [pos(t) for t in range(190, 400, 10)]) == []


def test_not_stuck_before_threshold(detector):
    assert feed(detector, [pos(t) for t in range(0, 180, 10)]) == []


def test_jitter_under_25_m_still_counts_as_stationary(detector):
    events = [pos(t, north=10 if t % 20 else 0) for t in range(0, 191, 10)]
    assert [e.type for e in feed(detector, events)] == ["rider.stuck"]


def test_movement_resets_the_clock(detector):
    events = [pos(t) for t in range(0, 120, 10)] + [pos(120, north=60)]
    events += [pos(t, north=60) for t in range(130, 290, 10)]
    assert feed(detector, events) == []


def test_never_flagged_waiting_at_the_hub(detector):
    detector.handle(ev("rider.state", 0, "R1", state="at_hub"))
    assert feed(detector, [pos(t) for t in range(0, 1200, 10)]) == []


def test_a_normal_handover_at_a_drop_is_not_stuck(detector):
    detector.handle(ev("rider.state", 0, "R1", state="at_drop"))
    assert feed(detector, [pos(t) for t in range(0, 360, 10)]) == []


def test_stranded_at_a_drop_for_six_minutes_is_stuck(detector):
    detector.handle(ev("rider.state", 0, "R1", state="at_drop"))
    out = feed(detector, [pos(t) for t in range(0, 371, 10)])
    assert [e.type for e in out] == ["rider.stuck"]
    assert out[0].sim_ts == at(360)
    assert out[0].data["since_ts"] == at(0).isoformat()
    assert out[0].data["where"] == "drop"


def test_recovered_when_moving_again_reports_duration(detector):
    feed(detector, [pos(t) for t in range(0, 201, 10)])
    out = detector.handle(pos(210, north=40, speed=15))
    assert [e.type for e in out] == ["rider.recovered"]
    assert out[0].data == {"stuck_for_s": 210}
    assert detector.handle(pos(220, north=80, speed=15)) == []


def test_riders_tracked_independently(detector):
    events = [pos(t, rider="R1") for t in range(0, 181, 10)]
    events += [pos(t, north=t * 5, rider="R2", speed=18) for t in range(0, 181, 10)]
    out = feed(detector, events)
    assert [(e.type, e.rider_id) for e in out] == [("rider.stuck", "R1")]


def test_leaving_the_drop_state_restarts_the_clock(detector):
    detector.handle(ev("rider.state", 0, "R1", state="at_drop"))
    assert feed(detector, [pos(t) for t in range(0, 301, 10)]) == []
    detector.handle(ev("rider.state", 300, "R1", state="idle"))
    assert feed(detector, [pos(t) for t in range(310, 471, 10)]) == []
    assert [e.type for e in feed(detector, [pos(480)])] == ["rider.stuck"]
