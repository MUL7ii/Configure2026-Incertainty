from datetime import datetime

import pytest
from support import at, ev, load_app

from clm_shared.places import HUB, locality_by_name
from clm_shared.speed import free_flow_kmh, speed_kmh

TEYNAMPET = locality_by_name("Teynampet")
NANDANAM = locality_by_name("Nandanam")
HOUR = 12


class Spot:
    def __init__(self, lat, lon):
        self.lat, self.lon = lat, lon


@pytest.fixture
def engine(road_net):
    return load_app("eta-engine").EtaEngine(road_net)


@pytest.fixture
def fresh(road_net):
    return lambda: load_app("eta-engine").EtaEngine(road_net)


def secs(net, a, b, hour=HOUR, rain=False):
    src, dst = net.nearest_node(*a), net.nearest_node(*b)
    return net.route(src, dst, hour, rain=rain).seconds


def eta_s(event):
    return (datetime.fromisoformat(event.data["eta_ts"]) - at(0)).total_seconds()


def hub():
    return (HUB.lat, HUB.lon)


def drop_of(loc):
    return (loc.lat, loc.lon)


def run(engine, events):
    out = []
    for event in events:
        out += engine.handle(event)
    return out


def place(order, loc, promise_s, t=0):
    return ev(
        "order.placed",
        t,
        order=order,
        drop={"lat": loc.lat, "lon": loc.lon},
        promise_ts=at(promise_s).isoformat(),
        weight_kg=2,
        volume_l=5,
        bulk=False,
    )


def assign(order, rider="R1", t=1):
    return ev("order.assigned", t, order=order, rider_id=rider, by="naive")


def pick(order, rider="R1", t=2):
    return ev("order.picked_up", t, rider, order, rider_id=rider)


def pos(t, rider="R1", where=None, speed=0.0, road_class="primary"):
    lat, lon = where or hub()
    return ev("rider.position", t, rider, lat=lat, lon=lon, speed_kmh=speed, road_class=road_class)


def etas(events, order="O1"):
    return [e for e in events if e.type == "order.eta" and e.order_id == order]


def carried(order="O1", loc=TEYNAMPET, promise_s=1800, rider="R1"):
    return [place(order, loc, promise_s), assign(order, rider), pick(order, rider)]


def test_eta_for_picked_up_order_is_now_plus_remaining_route(engine, road_net):
    out = run(engine, carried() + [pos(10)])
    (eta,) = etas(out)
    travel = secs(road_net, hub(), drop_of(TEYNAMPET))
    assert eta_s(eta) == pytest.approx(10 + travel, abs=1)
    assert eta.data["promise_ts"] == at(1800).isoformat()
    assert eta.data["slack_s"] == pytest.approx(1800 - 10 - travel, abs=1)
    assert eta.data["at_risk"] is False
    assert eta.rider_id == "R1"


def test_unpicked_order_routes_via_hub(engine, road_net):
    rider_at = (13.0300, 80.2250)
    out = run(engine, [place("O1", TEYNAMPET, 1800), assign("O1"), pos(10, where=rider_at)])
    (eta,) = etas(out)
    via_hub = secs(road_net, rider_at, hub()) + secs(road_net, hub(), drop_of(TEYNAMPET))
    assert eta_s(eta) == pytest.approx(10 + via_hub, abs=1)


def test_second_drop_adds_service_time_and_continues_from_first_drop(engine, road_net):
    events = carried("O1", TEYNAMPET) + carried("O2", NANDANAM)
    out = run(engine, events + [pos(10)])
    expected = (
        secs(road_net, hub(), drop_of(TEYNAMPET))
        + 120
        + secs(road_net, drop_of(TEYNAMPET), drop_of(NANDANAM))
    )
    assert eta_s(etas(out, "O2")[0]) == pytest.approx(10 + expected, abs=1)


def test_order_without_known_rider_position_has_no_eta(engine):
    assert etas(run(engine, carried())) == []


def test_at_risk_edge_is_emitted_once_with_causes(engine, road_net):
    travel = secs(road_net, hub(), drop_of(TEYNAMPET))
    out = run(engine, carried(promise_s=10 + travel + 60) + [pos(10), pos(20), pos(30)])
    risk = [e for e in out if e.type == "order.at_risk"]
    assert len(risk) == 1
    assert risk[0].order_id == "O1" and risk[0].rider_id == "R1"
    assert risk[0].data["slack_s"] < 120
    assert etas(out)[0].data["at_risk"] is True
    assert isinstance(risk[0].data["causes"], list)


def test_at_risk_uses_two_minute_margin(engine, road_net, fresh):
    travel = secs(road_net, hub(), drop_of(TEYNAMPET))
    safe = run(engine, carried(promise_s=10 + travel + 130) + [pos(10)])
    assert [e for e in safe if e.type == "order.at_risk"] == []
    tight = run(fresh(), carried(promise_s=10 + travel + 110) + [pos(10)])
    assert [e for e in tight if e.type == "order.at_risk"]


def test_stuck_rider_pushes_order_at_risk_then_recovers(engine, road_net):
    travel = secs(road_net, hub(), drop_of(TEYNAMPET))
    run(engine, carried(promise_s=10 + travel + 200) + [pos(10)])
    out = engine.handle(
        ev("rider.stuck", 12, "R1", since_ts=at(0).isoformat(), lat=HUB.lat, lon=HUB.lon)
    )
    risk = [e for e in out if e.type == "order.at_risk"]
    assert risk and risk[0].data["causes"][0]["cause"] == "stuck"
    assert risk[0].data["causes"][0]["seconds"] >= 300
    out = engine.handle(ev("rider.recovered", 20, "R1", stuck_for_s=20))
    assert [e.type for e in out if e.type == "order.recovered"] == ["order.recovered"]


def test_eta_throttled_unless_it_moves_or_thirty_seconds_pass(engine):
    out = run(engine, carried() + [pos(t) for t in range(10, 36, 5)])
    assert len(etas(out)) == 1
    assert len(etas(engine.handle(pos(40)))) == 1


def test_eta_emitted_at_once_when_change_exceeds_thirty_seconds(engine):
    run(engine, carried() + [pos(10)])
    out = engine.handle(ev("scenario.started", 12, name="rain", params={}))
    assert len(etas(out)) == 1


def test_rain_slows_eta_and_is_a_cause(engine, road_net, fresh):
    base = run(engine, carried(promise_s=2400) + [pos(10)])
    rainy_engine = fresh()
    run(rainy_engine, [ev("scenario.started", 0, name="rain", params={})])
    rainy = run(rainy_engine, carried(promise_s=2400) + [pos(10)])
    travel = secs(road_net, hub(), drop_of(TEYNAMPET))
    rain_travel = secs(road_net, hub(), drop_of(TEYNAMPET), rain=True)
    assert eta_s(etas(rainy)[0]) == pytest.approx(10 + rain_travel, abs=1)
    assert eta_s(etas(base)[0]) == pytest.approx(10 + travel, abs=1)
    causes = {c["cause"]: c["seconds"] for c in etas(rainy)[0].data["causes"]}
    assert causes["rain"] == pytest.approx(rain_travel - travel, abs=2)


def test_jam_slows_only_legs_in_the_anna_salai_corridor(fresh):
    trips = {
        "in": ((13.0395, 80.2470), Spot(13.0290, 80.2364)),
        "out": ((13.0409, 80.2200), Spot(13.0492, 80.2243)),
    }
    eta = {}
    for name, (start, target) in trips.items():
        for jam in (False, True):
            e = fresh()
            if jam:
                e.handle(ev("scenario.started", 0, name="jam", params={"factor": 0.4}))
            out = run(e, carried(loc=target, promise_s=3000) + [pos(10, where=start)])
            eta[(name, jam)] = etas(out)[0]
    assert eta[("in", True)].data["eta_ts"] > eta[("in", False)].data["eta_ts"]
    assert "traffic" in {c["cause"] for c in eta[("in", True)].data["causes"]}
    assert eta[("out", True)].data["eta_ts"] == eta[("out", False)].data["eta_ts"]


def test_traffic_cause_is_gap_to_free_flow(engine, road_net):
    out = run(engine, carried(promise_s=3000) + [pos(10)])
    causes = {c["cause"]: c["seconds"] for c in etas(out)[0].data["causes"]}
    route = road_net.route(
        road_net.nearest_node(*hub()), road_net.nearest_node(*drop_of(TEYNAMPET)), HOUR
    )
    free = sum(leg.len_m / (free_flow_kmh(leg.road_class) / 3.6) for leg in route.legs)
    assert causes["traffic"] == pytest.approx(route.seconds - free, abs=2)


def test_overload_adds_wait_for_unpicked_orders(engine, fresh):
    events = [place("O1", TEYNAMPET, 3000), assign("O1"), pos(10)]
    base = etas(run(engine, events))[0]
    over = fresh()
    run(over, events)
    out = over.handle(ev("rider.load", 11, "R1", kg=20, l=10, cap_kg=12, cap_l=40, overloaded=True))
    changed = etas(out)[0]
    assert changed.data["causes"][0] == {"cause": "overload", "seconds": 240}
    assert changed.data["eta_ts"] > base.data["eta_ts"]


def test_backlog_is_hub_wait_beyond_packing_time(engine):
    events = [place("O1", TEYNAMPET, 3000, t=0), assign("O1", t=1), pick("O1", t=400), pos(410)]
    out = run(engine, events)
    causes = {c["cause"]: c["seconds"] for c in etas(out)[0].data["causes"]}
    assert causes["backlog"] == 280


def test_not_home_scenario_adds_dwell_per_stop(engine, fresh):
    base = etas(run(engine, carried(promise_s=3000) + [pos(10)]))[0]
    e2 = fresh()
    run(e2, [ev("scenario.started", 0, name="not_home", params={})])
    out = etas(run(e2, carried(promise_s=3000) + [pos(10)]))[0]
    causes = {c["cause"]: c["seconds"] for c in out.data["causes"]}
    assert causes["not_home"] == 90
    assert out.data["eta_ts"] > base.data["eta_ts"]


def test_causes_sorted_largest_first_and_zero_causes_omitted(engine):
    out = run(engine, carried(promise_s=3000) + [pos(10)])
    causes = etas(out)[0].data["causes"]
    assert [c["seconds"] for c in causes] == sorted((c["seconds"] for c in causes), reverse=True)
    assert all(c["seconds"] > 0 for c in causes)


def test_delivered_order_stops_producing_eta(engine):
    run(engine, carried() + [pos(10)])
    engine.handle(ev("order.delivered", 20, "R1", "O1"))
    assert etas(run(engine, [pos(60), pos(100)])) == []


def test_reassignment_recomputes_for_new_rider(engine):
    run(engine, carried() + [pos(10, "R1"), pos(10, "R2", where=(13.0300, 80.2250))])
    out = engine.handle(assign("O1", "R2", t=20))
    (eta,) = etas(out)
    assert eta.rider_id == "R2"


def test_learns_speed_per_class_and_hour_with_ewma(engine):
    seed = speed_kmh("primary", HOUR)
    out = run(engine, [pos(10, speed=10.0)])
    learned = [e for e in out if e.type == "speed.learned"]
    assert len(learned) == 1
    assert learned[0].data["road_class"] == "primary"
    assert learned[0].data["hour"] == HOUR
    assert learned[0].data["samples"] == 1
    assert learned[0].data["kmh"] == pytest.approx(0.8 * seed + 0.2 * 10.0, abs=0.06)


def test_speed_learned_throttled_per_class_per_sim_minute(engine):
    out = run(engine, [pos(t, speed=10.0) for t in range(10, 70, 5)])
    assert len([e for e in out if e.type == "speed.learned"]) == 1
    out = run(engine, [pos(75, speed=10.0)])
    assert len([e for e in out if e.type == "speed.learned"]) == 1


def test_standing_samples_are_not_learned(engine):
    out = run(engine, [pos(10, speed=0.5), pos(11, speed=0.0)])
    assert [e for e in out if e.type == "speed.learned"] == []


def test_slow_observations_lengthen_eta(engine):
    first = etas(run(engine, carried(promise_s=5000) + [pos(10)]))[0]
    run(engine, [pos(11 + i, speed=3.0) for i in range(60)])
    later = etas(run(engine, [pos(200)]))
    assert later and later[0].data["eta_ts"] > first.data["eta_ts"]


def _jam_eta(fresh, params):
    e = fresh()
    e.handle(ev("scenario.started", 0, name="jam", params=params))
    target = Spot(13.0290, 80.2364)
    out = run(e, carried(loc=target, promise_s=3000) + [pos(10, where=(13.0395, 80.2470))])
    return etas(out)[0].data["eta_ts"]


def test_jam_without_params_uses_the_simulator_factor(fresh):
    assert _jam_eta(fresh, {}) == _jam_eta(fresh, {"factor": 0.35})
    assert _jam_eta(fresh, {}) != _jam_eta(fresh, {"factor": 0.4})


def test_jam_factor_param_overrides_the_default(fresh):
    assert _jam_eta(fresh, {"jam_factor": 0.2}) == _jam_eta(fresh, {"factor": 0.2})
    assert _jam_eta(fresh, {"factor": 0.2}) > _jam_eta(fresh, {"factor": 0.35})


def test_recovery_needs_clear_slack_so_alerts_do_not_flap(engine, road_net):
    travel = secs(road_net, hub(), drop_of(TEYNAMPET))
    run(engine, carried(promise_s=10 + travel + 140) + [pos(10)])
    engine.handle(ev("rider.stuck", 12, "R1", since_ts=at(0).isoformat(), lat=HUB.lat, lon=HUB.lon))
    out = engine.handle(ev("rider.recovered", 20, "R1", stuck_for_s=20))
    assert [e for e in out if e.type == "order.recovered"] == []
    assert etas(out) == [] or etas(out)[-1].data["at_risk"] is True
