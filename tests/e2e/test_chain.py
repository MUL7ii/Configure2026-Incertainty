import pytest
from support import at, ev, load_app, offset

from clm_shared.bus import MemoryBus
from clm_shared.places import HUB, locality_by_name
from clm_shared.runner import run_transform

DROP = locality_by_name("Teynampet")
HOUR = 12
STOP_NORTH_M = 400


def secs(net, a, b):
    return net.route(net.nearest_node(*a), net.nearest_node(*b), HOUR).seconds


def pos(t, rider, north, speed):
    lat, lon = offset(HUB.lat, HUB.lon, north_m=north)
    return ev("rider.position", t, rider, lat=lat, lon=lon, speed_kmh=speed, road_class="primary")


def script(road_net):
    stop_at = offset(HUB.lat, HUB.lon, north_m=STOP_NORTH_M)
    remaining = secs(road_net, stop_at, (DROP.lat, DROP.lon))
    promise = at(100 + remaining + 400)
    events = [
        ev("rider.registered", 0, "R1", vehicle="bike", cap_kg=12, cap_l=40),
        ev("rider.registered", 0, "R2", vehicle="bike", cap_kg=12, cap_l=40),
        ev(
            "order.placed",
            0,
            order="O1",
            drop={"lat": DROP.lat, "lon": DROP.lon},
            promise_ts=promise.isoformat(),
            weight_kg=3,
            volume_l=8,
            bulk=False,
        ),
        ev("order.assigned", 1, order="O1", rider_id="R1", by="naive"),
        ev("order.picked_up", 5, "R1", "O1", rider_id="R1"),
    ]
    for t in range(10, 341, 10):
        north = 0 if t < 40 else min(STOP_NORTH_M, (t - 30) * 6.7)
        events.append(pos(t, "R1", north, 24 if north < STOP_NORTH_M else 0))
        events.append(pos(t, "R2", 0, 0))
    return sorted(events, key=lambda e: e.sim_ts)


def run_chain(road_net, events):
    mods = {
        name: load_app(name)
        for name in (
            "geo-tracker",
            "stuck-detector",
            "load-guard",
            "eta-engine",
            "dispatch-optimizer",
            "alert-router",
        )
    }
    stages = [
        (mods["geo-tracker"].GeoTracker(), ["field.events", "dispatch.commands"], "geo"),
        (mods["stuck-detector"].StuckDetector(), ["geo"], "stuck"),
        (mods["load-guard"].LoadGuard(), ["stuck"], "load"),
        (mods["eta-engine"].EtaEngine(road_net), ["load"], "eta"),
        (mods["dispatch-optimizer"].DispatchOptimizer(road_net), ["eta"], "plan"),
        (mods["alert-router"].AlertRouter(), ["plan"], "ops.events"),
    ]
    bus = MemoryBus()
    for event in events:
        bus.publish("field.events", event)
    for transform, inputs, output in stages:
        run_transform(transform, bus, inputs, output, group=output)
    return bus.published("ops.events")


@pytest.fixture(scope="module")
def ops(road_net):
    return run_chain(road_net, script(road_net))


def first(ops, type_, **match):
    for i, e in enumerate(ops):
        if e.type == type_ and all(e.data.get(k) == v for k, v in match.items()):
            return i
    raise AssertionError(f"{type_} {match} not in ops stream")


def test_input_events_pass_through_every_stage(ops):
    assert len([e for e in ops if e.type == "rider.position"]) == 68


def test_each_stage_contributes_its_derived_events(ops):
    types = {e.type for e in ops}
    assert {"rider.geo", "rider.state", "rider.load", "order.eta", "speed.learned"} <= types


def test_stuck_leads_to_at_risk_suggestion_and_alerts(ops):
    stuck = first(ops, "rider.stuck")
    at_risk = first(ops, "order.at_risk")
    suggestion = first(ops, "dispatch.suggestion")
    assert stuck < at_risk < suggestion
    alerts = {e.data["code"]: i for i, e in enumerate(ops) if e.type == "alert"}
    assert {"STUCK", "AT_RISK", "SUGGESTION"} <= set(alerts)
    assert alerts["STUCK"] < alerts["AT_RISK"] < alerts["SUGGESTION"]


def test_suggestion_rescues_the_order_to_the_idle_rider(ops):
    suggestion = ops[first(ops, "dispatch.suggestion")]
    assert suggestion.data["kind"] == "rescue"
    move = suggestion.data["moves"][0]
    assert (move["order_id"], move["from"], move["to"]) == ("O1", "R1", "R2")
    assert suggestion.data["saves_s"] >= 120


def test_at_risk_alert_explains_the_cause(ops):
    alert = next(e for e in ops if e.type == "alert" and e.data["code"] == "AT_RISK")
    assert "mainly rider stuck" in alert.data["message"]
