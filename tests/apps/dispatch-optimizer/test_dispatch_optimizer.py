import pytest
from support import at, ev, load_app, offset

from clm_shared.places import HUB, locality_by_name

TEYNAMPET = locality_by_name("Teynampet")
NANDANAM = locality_by_name("Nandanam")
WEST_MAMBALAM = locality_by_name("West Mambalam")
HOUR = 12


@pytest.fixture
def make(road_net):
    def build(**kwargs):
        return load_app("dispatch-optimizer").DispatchOptimizer(road_net, **kwargs)

    return build


@pytest.fixture
def opt(make):
    return make()


def secs(net, a, b):
    return net.route(net.nearest_node(*a), net.nearest_node(*b), HOUR).seconds


def feed(opt, events):
    out = []
    for event in events:
        out += opt.handle(event)
    return out


def kinds(events, type_):
    return [e for e in events if e.type == type_]


def register(rider, vehicle="bike", cap_kg=12, cap_l=40):
    return ev("rider.registered", 0, rider, vehicle=vehicle, cap_kg=cap_kg, cap_l=cap_l)


def place(order, loc, promise_s, kg=2.0, litres=5.0, bulk=False, t=0):
    return ev(
        "order.placed",
        t,
        order=order,
        drop={"lat": loc.lat, "lon": loc.lon},
        promise_ts=at(promise_s).isoformat(),
        weight_kg=kg,
        volume_l=litres,
        bulk=bulk,
    )


def assign(order, rider, t=1):
    return ev("order.assigned", t, order=order, rider_id=rider, by="naive")


def pick(order, rider, t=2):
    return ev("order.picked_up", t, rider, order, rider_id=rider)


def pos(t, rider, north=0.0, east=0.0):
    lat, lon = offset(HUB.lat, HUB.lon, north, east)
    return ev("rider.position", t, rider, lat=lat, lon=lon, speed_kmh=0.0, road_class="primary")


def positions(times, riders):
    return [pos(t, r) for t in times for r in riders]


def travel_to(net, loc):
    return secs(net, (HUB.lat, HUB.lon), (loc.lat, loc.lon))


def test_rescue_suggested_after_debounce_for_stuck_rider(opt, road_net):
    promise = 20 + travel_to(road_net, TEYNAMPET) + 100
    setup = [register("R1"), register("R2"), place("O1", TEYNAMPET, promise)]
    setup += [assign("O1", "R1"), pick("O1", "R1"), *positions([10], ["R1", "R2"])]
    feed(opt, setup)
    stuck = ev("rider.stuck", 20, "R1", since_ts=at(0).isoformat(), lat=HUB.lat, lon=HUB.lon)
    assert kinds(opt.handle(stuck), "dispatch.suggestion") == []
    assert kinds(feed(opt, positions([25], ["R1", "R2"])), "dispatch.suggestion") == []
    out = kinds(feed(opt, positions([31], ["R1", "R2"])), "dispatch.suggestion")
    assert len(out) == 1
    data = out[0].data
    assert data["kind"] == "rescue"
    assert data["moves"][0]["order_id"] == "O1"
    assert (data["moves"][0]["from"], data["moves"][0]["to"]) == ("R1", "R2")
    assert data["saves_s"] >= 120
    assert data["saves_s"] == sum(m["saves_s"] for m in data["moves"])
    explain = data["explain"]
    assert explain["late_before_s"] - explain["late_after_s"] == pytest.approx(
        data["saves_s"], abs=1
    )
    assert "vehicle_type" in explain["constraints_ok"] and "capacity" in explain["constraints_ok"]
    assert isinstance(explain["alternatives"], int)
    assert data["suggestion_id"]


def test_reassign_unpicked_order_from_busy_rider_on_at_risk(opt, road_net):
    t_far = travel_to(road_net, TEYNAMPET)
    promise = 40 + t_far + 400
    events = [register("R1"), register("R2")]
    events += [place("O1", TEYNAMPET, promise), place("O2", WEST_MAMBALAM, promise)]
    events += [assign("O1", "R1"), assign("O2", "R1"), *positions([10], ["R1", "R2"])]
    feed(opt, events)
    risk = ev("order.at_risk", 12, "R1", "O2", slack_s=-100, causes=[])
    opt.handle(risk)
    out = kinds(feed(opt, positions([23], ["R1", "R2"])), "dispatch.suggestion")
    assert len(out) == 1
    data = out[0].data
    assert data["kind"] == "reassign"
    assert {(m["from"], m["to"]) for m in data["moves"]} == {("R1", "R2")}


def test_no_suggestion_when_saving_below_two_minutes(opt, road_net):
    promise = 3000
    events = [register("R1"), register("R2"), place("O1", TEYNAMPET, promise)]
    events += [assign("O1", "R1"), pick("O1", "R1"), *positions([10], ["R1", "R2"])]
    feed(opt, events)
    opt.handle(ev("order.at_risk", 12, "R1", "O1", slack_s=60, causes=[]))
    assert kinds(feed(opt, positions([30], ["R1", "R2"])), "dispatch.suggestion") == []


def test_overloaded_rider_gets_split_suggestion(opt, road_net):
    t_far = travel_to(road_net, TEYNAMPET)
    promise = 40 + t_far + 400
    events = [register("R1"), register("R2")]
    events += [place("O1", TEYNAMPET, promise, kg=8), place("O2", WEST_MAMBALAM, promise, kg=7)]
    events += [assign("O1", "R1"), assign("O2", "R1"), *positions([10], ["R1", "R2"])]
    feed(opt, events)
    opt.handle(ev("rider.overloaded", 12, "R1", kg_over=3, l_over=0, orders=["O1", "O2"]))
    out = kinds(feed(opt, positions([23], ["R1", "R2"])), "dispatch.suggestion")
    assert [e.data["kind"] for e in out] == ["split"]


def test_overload_gets_split_even_when_every_promise_is_safe(opt, road_net):
    events = [register("R1"), register("R2")]
    events += [place("O1", TEYNAMPET, 3000, kg=8), place("O2", WEST_MAMBALAM, 3000, kg=7)]
    events += [assign("O1", "R1"), assign("O2", "R1"), *positions([10], ["R1", "R2"])]
    feed(opt, events)
    opt.handle(ev("rider.overloaded", 12, "R1", kg_over=3, l_over=0, orders=["O1", "O2"]))
    out = kinds(feed(opt, positions([23], ["R1", "R2"])), "dispatch.suggestion")
    assert [e.data["kind"] for e in out] == ["split"]
    assert {m["from"] for m in out[0].data["moves"]} == {"R1"}
    assert out[0].data["explain"]["late_after_s"] <= out[0].data["explain"]["late_before_s"]


def test_bulk_order_on_a_bike_is_moved_to_a_cargo_rider(opt, road_net):
    promise = 40 + travel_to(road_net, TEYNAMPET) + 100
    events = [register("R1"), register("R14", "cargo_3w", 300, 800)]
    events += [place("B1", TEYNAMPET, promise, kg=40, litres=200, bulk=True)]
    events += [assign("B1", "R1"), *positions([10], ["R1", "R14"])]
    feed(opt, events)
    opt.handle(ev("rider.overloaded", 12, "R1", kg_over=28, l_over=160, orders=["B1"]))
    out = kinds(feed(opt, positions([23], ["R1", "R14"])), "dispatch.suggestion")
    assert [(m["from"], m["to"]) for m in out[0].data["moves"]] == [("R1", "R14")]
    assert out[0].data["kind"] == "split"


def rescue_setup(opt, road_net):
    promise = 20 + travel_to(road_net, TEYNAMPET) + 100
    setup = [register("R1"), register("R2"), place("O1", TEYNAMPET, promise)]
    setup += [assign("O1", "R1"), pick("O1", "R1"), *positions([10], ["R1", "R2"])]
    feed(opt, setup)
    opt.handle(ev("rider.stuck", 20, "R1", since_ts=at(0).isoformat(), lat=HUB.lat, lon=HUB.lon))
    out = kinds(feed(opt, positions([31], ["R1", "R2"])), "dispatch.suggestion")
    return out[0]


def test_accept_and_dismiss_close_the_suggestion(make, road_net):
    for command, outcome in (
        ("command.accept_suggestion", "accepted"),
        ("command.dismiss_suggestion", "dismissed"),
    ):
        opt = make()
        sid = rescue_setup(opt, road_net).data["suggestion_id"]
        out = opt.handle(ev(command, 35, suggestion_id=sid))
        assert [(e.type, e.data) for e in out] == [
            ("dispatch.suggestion_closed", {"suggestion_id": sid, "outcome": outcome})
        ]
        assert opt.handle(ev(command, 36, suggestion_id=sid)) == []


def test_suggestion_expires_after_two_simulated_minutes(opt, road_net):
    sid = rescue_setup(opt, road_net).data["suggestion_id"]
    assert kinds(feed(opt, positions([140], ["R1"])), "dispatch.suggestion_closed") == []
    closed = kinds(feed(opt, positions([152], ["R1"])), "dispatch.suggestion_closed")
    assert [(e.data["suggestion_id"], e.data["outcome"]) for e in closed] == [(sid, "expired")]


def test_open_suggestion_is_not_repeated(opt, road_net):
    rescue_setup(opt, road_net)
    opt.handle(ev("order.at_risk", 40, "R1", "O1", slack_s=-100, causes=[]))
    again = kinds(feed(opt, positions([55, 80], ["R1", "R2"])), "dispatch.suggestion")
    assert again == []


def auto_world(opt):
    events = [register("R1"), register("R2"), register("R14", "cargo_3w", 300, 800)]
    events += [command_mode("auto")]
    events += positions([10], ["R1", "R2", "R14"])
    feed(opt, events)


def command_mode(mode, t=5):
    return ev("command.dispatch_mode", t, mode=mode)


def test_auto_mode_assigns_unassigned_orders_every_fifteen_seconds(opt):
    auto_world(opt)
    feed(opt, [place("O1", TEYNAMPET, 1800, t=10), place("B1", NANDANAM, 2400, 40, 200, True, 10)])
    out = kinds(feed(opt, positions([12, 20, 26], ["R1", "R2", "R14"])), "dispatch.assignment")
    assert len(out) == 2
    by_order = {e.data["order_id"]: e.data for e in out}
    assert by_order["B1"]["rider_id"] == "R14"
    assert by_order["O1"]["rider_id"] in {"R1", "R2", "R14"}
    assert all(d["mode"] == "auto" for d in by_order.values())
    assert all(e.order_id == e.data["order_id"] for e in out)


def test_auto_mode_does_not_reassign_already_assigned_orders(opt):
    auto_world(opt)
    feed(opt, [place("O1", TEYNAMPET, 1800, t=10)])
    feed(opt, positions([12, 26], ["R1", "R2", "R14"]))
    assert kinds(feed(opt, positions([45, 70], ["R1", "R2", "R14"])), "dispatch.assignment") == []


def test_auto_mode_assigns_new_orders_in_next_batch(opt):
    auto_world(opt)
    feed(opt, [place("O1", TEYNAMPET, 1800, t=10)])
    feed(opt, positions([12, 26], ["R1", "R2", "R14"]))
    feed(opt, [place("O2", NANDANAM, 1800, t=30)])
    early = kinds(feed(opt, positions([35], ["R1", "R2", "R14"])), "dispatch.assignment")
    late = kinds(feed(opt, positions([42], ["R1", "R2", "R14"])), "dispatch.assignment")
    assert early == []
    assert [e.data["order_id"] for e in late] == ["O2"]


def test_auto_mode_emits_no_suggestions(opt, road_net):
    auto_world(opt)
    feed(opt, [place("O1", TEYNAMPET, 100, t=10), assign("O1", "R1"), pick("O1", "R1")])
    opt.handle(ev("order.at_risk", 12, "R1", "O1", slack_s=-100, causes=[]))
    assert kinds(feed(opt, positions([30, 60], ["R1", "R2", "R14"])), "dispatch.suggestion") == []


def test_greedy_fallback_when_solver_gives_up(make):
    opt = make(solve_fn=lambda problem, time_limit_ms=300: None)
    auto_world(opt)
    feed(opt, [place("B1", NANDANAM, 2400, 40, 200, True, 10)])
    out = kinds(feed(opt, positions([12, 26], ["R1", "R2", "R14"])), "dispatch.assignment")
    assert [e.data["rider_id"] for e in out] == ["R14"]


def test_solve_time_is_recorded(opt, road_net):
    rescue_setup(opt, road_net)
    assert 0 < opt.last_solve_ms < 1500


def test_auto_mode_requeues_an_order_after_a_failed_attempt(opt):
    auto_world(opt)
    feed(opt, [place("O1", TEYNAMPET, 1800, t=10), assign("O1", "R1", 11), pick("O1", "R1", 12)])
    feed(opt, positions([14, 30], ["R1", "R2", "R14"]))
    feed(
        opt, [ev("order.attempt_failed", 40, "R1", "O1", rider_id="R1", reason="customer_not_home")]
    )
    out = kinds(feed(opt, positions([300, 330], ["R1", "R2", "R14"])), "dispatch.assignment")
    assert [e.data["order_id"] for e in out] == ["O1"]


def test_auto_mode_retries_an_assignment_the_simulator_never_confirmed(opt):
    auto_world(opt)
    feed(opt, [place("O1", TEYNAMPET, 1800, t=10)])
    first = kinds(feed(opt, positions([12, 26], ["R1", "R2", "R14"])), "dispatch.assignment")
    assert len(first) == 1
    retry = kinds(feed(opt, positions([100, 130], ["R1", "R2", "R14"])), "dispatch.assignment")
    assert [e.data["order_id"] for e in retry] == ["O1"]


def carry_all(opt, riders=("R1", "R2", "R14")):
    events = []
    for i, rider in enumerate(riders):
        events += [place(f"C{i}", TEYNAMPET, 3000, t=6), assign(f"C{i}", rider, 7)]
        events += [pick(f"C{i}", rider, 8)]
    feed(opt, events)


def test_auto_mode_holds_orders_while_every_rider_is_carrying(opt):
    auto_world(opt)
    carry_all(opt)
    feed(opt, [place("O1", NANDANAM, 1800, t=10)])
    assert (
        kinds(feed(opt, positions([12, 26, 40], ["R1", "R2", "R14"])), "dispatch.assignment") == []
    )


def test_auto_mode_assigns_a_held_order_once_a_rider_is_free(opt):
    auto_world(opt)
    carry_all(opt)
    feed(opt, [place("O1", NANDANAM, 1800, t=10)])
    feed(opt, positions([12, 26], ["R1", "R2", "R14"]))
    feed(opt, [ev("order.delivered", 30, "R2", "C1", rider_id="R2")])
    out = kinds(feed(opt, positions([45, 60], ["R1", "R2", "R14"])), "dispatch.assignment")
    assert [(e.data["order_id"], e.data["rider_id"]) for e in out] == [("O1", "R2")]


def corridor_travel(opt, road_net, jam_params=None):
    from clm_shared.places import ANNA_SALAI_POLYLINE

    feed(opt, [register("R1"), pos(1, "R1")])
    if jam_params is not None:
        feed(opt, [ev("scenario.started", 2, name="jam", params=jam_params)])
    feed(opt, [place("O1", TEYNAMPET, 3000, t=3), assign("O1", "R1", 4)])
    problem = opt._problem(at(10), auto=False)
    a = road_net.nearest_node(*ANNA_SALAI_POLYLINE[0])
    b = road_net.nearest_node(*ANNA_SALAI_POLYLINE[-1])
    return problem.travel(a, b)


def test_travel_times_slow_down_on_the_corridor_while_a_jam_is_active(make, road_net):
    free = corridor_travel(make(), road_net)
    jammed = corridor_travel(make(), road_net, {})
    assert jammed > free * 1.1


def test_jam_factor_param_changes_the_slowdown(make, road_net):
    mild = corridor_travel(make(), road_net, {"factor": 0.8})
    heavy = corridor_travel(make(), road_net, {"factor": 0.2})
    assert heavy > mild


def test_jam_end_restores_free_travel_times(make, road_net):
    opt = make()
    free = corridor_travel(make(), road_net)
    corridor_travel(opt, road_net, {})
    feed(opt, [ev("scenario.ended", 20, name="jam")])
    from clm_shared.places import ANNA_SALAI_POLYLINE

    a = road_net.nearest_node(*ANNA_SALAI_POLYLINE[0])
    b = road_net.nearest_node(*ANNA_SALAI_POLYLINE[-1])
    assert opt._problem(at(30), auto=False).travel(a, b) == pytest.approx(free)


def test_auto_mode_caps_orders_per_rider_in_one_batch(make):
    opt = make()
    events = [register("R1"), command_mode("auto"), pos(10, "R1")]
    events += [place(f"O{i}", TEYNAMPET, 3000, t=10) for i in range(8)]
    feed(opt, events)
    feed(opt, [pos(12, "R1")])
    out = kinds(feed(opt, [pos(26, "R1")]), "dispatch.assignment")
    assert 0 < len(out) <= 3
    assert {e.data["rider_id"] for e in out} == {"R1"}


def puncture(kind, t, rider):
    return ev(kind, t, rider, name="puncture", params={"rider_id": rider})


def test_auto_mode_skips_a_punctured_rider_even_at_the_hub(opt):
    auto_world(opt)
    feed(opt, [puncture("scenario.started", 8, "R1"), puncture("scenario.started", 8, "R2")])
    feed(opt, [place("O1", TEYNAMPET, 1800, t=10)])
    out = kinds(feed(opt, positions([12, 26], ["R1", "R2", "R14"])), "dispatch.assignment")
    assert [e.data["rider_id"] for e in out] in ([], ["R14"])


def test_auto_mode_uses_a_rider_again_once_the_puncture_is_fixed(opt):
    auto_world(opt)
    feed(opt, [puncture("scenario.started", 8, "R1"), puncture("scenario.started", 8, "R2")])
    feed(opt, [puncture("scenario.ended", 9, "R1"), puncture("scenario.ended", 9, "R2")])
    feed(opt, [place("O1", TEYNAMPET, 1800, t=10)])
    out = kinds(feed(opt, positions([12, 26], ["R1", "R2", "R14"])), "dispatch.assignment")
    assert [e.data["rider_id"] for e in out] in (["R1"], ["R2"])


def test_rescue_leaves_behind_orders_the_move_would_not_speed_up(make, road_net):
    placement = load_app("dispatch-optimizer", "solver").Placement
    calls = []

    def everything_to_r2(problem, time_limit_ms=300):
        calls.append(problem)
        return {o.id: placement("R2" if o.movable else o.rider, 60.0) for o in problem.orders}

    opt = make(solve_fn=everything_to_r2)
    tight = 20 + travel_to(road_net, TEYNAMPET) + 100
    setup = [register("R1"), register("R2")]
    setup += [place("O1", TEYNAMPET, tight), place("O2", NANDANAM, 3500)]
    setup += [assign("O1", "R1"), pick("O1", "R1"), assign("O2", "R1"), pick("O2", "R1")]
    feed(opt, [*setup, *positions([10], ["R1", "R2"])])
    opt.handle(ev("rider.stuck", 20, "R1", since_ts=at(0).isoformat(), lat=HUB.lat, lon=HUB.lon))
    out = kinds(feed(opt, positions([31], ["R1", "R2"])), "dispatch.suggestion")
    assert [m["order_id"] for m in out[0].data["moves"]] == ["O1"]
    assert all(m["saves_s"] > 0 for m in out[0].data["moves"])


def test_auto_mode_plans_a_carrying_riders_next_trip_from_the_hub(opt, road_net):
    auto_world(opt)
    feed(opt, [place("C1", TEYNAMPET, 3000, t=6), assign("C1", "R1", 7), pick("C1", "R1", 8)])
    feed(opt, [place("O1", NANDANAM, 1800, t=10)])
    problem = opt._problem(at(12), auto=True)
    r1 = problem.rider("R1")
    assert not r1.closed and r1.node == problem.hub
    back = travel_to(road_net, TEYNAMPET) * 2
    assert r1.hold_s == pytest.approx(back + 120, rel=0.4)
    assert [o.id for o in problem.orders] == ["O1"]


def test_auto_mode_waits_to_commit_until_the_rider_is_near_the_hub(opt):
    feed(opt, [register("R1"), command_mode("auto"), pos(10, "R1", north=2500)])
    feed(opt, [place("O1", TEYNAMPET, 3000, t=10)])
    far = kinds(feed(opt, [pos(t, "R1", north=2500) for t in (12, 26, 41)]), "dispatch.assignment")
    near = kinds(feed(opt, [pos(t, "R1", north=50) for t in (56, 71)]), "dispatch.assignment")
    assert far == []
    assert [(e.data["order_id"], e.data["rider_id"]) for e in near] == [("O1", "R1")]


def test_auto_mode_never_commits_more_than_a_rider_can_carry_in_one_trip(make):
    placement = load_app("dispatch-optimizer", "solver").Placement

    def two_trips_on_r1(problem, time_limit_ms=300):
        return {o.id: placement("R1", 600.0) for o in problem.orders}

    opt = make(solve_fn=two_trips_on_r1)
    feed(opt, [register("R1"), command_mode("auto"), pos(10, "R1")])
    feed(opt, [place("O1", TEYNAMPET, 3000, kg=8, t=10), place("O2", NANDANAM, 3000, kg=8, t=10)])
    out = kinds(feed(opt, [pos(12, "R1"), pos(26, "R1")]), "dispatch.assignment")
    assert [e.data["order_id"] for e in out] == ["O1"]


def test_overloaded_rider_takes_no_new_orders_in_suggestions(opt):
    events = [register("R1"), register("R2")]
    events += [place("O1", TEYNAMPET, 3000, kg=8), place("O2", WEST_MAMBALAM, 3000, kg=7)]
    events += [assign("O1", "R1"), assign("O2", "R1"), *positions([10], ["R1", "R2"])]
    feed(opt, events)
    opt.handle(ev("rider.overloaded", 12, "R1", kg_over=3, l_over=0, orders=["O1", "O2"]))
    problem = opt._problem(at(20), auto=False)
    r1 = problem.rider("R1")
    assert r1.closed
    o1 = next(o for o in problem.orders if o.id == "O1")
    assert "R1" in {r.id for r in problem.allowed(o1)}


def test_capacity_only_split_moves_nothing_but_the_overloaded_riders_orders(opt):
    spots = [TEYNAMPET, WEST_MAMBALAM, NANDANAM]
    riders = [f"R{i}" for i in range(1, 9)]
    events = [register(r) for r in riders]
    events += [place("O1", TEYNAMPET, 3000, kg=8), place("O2", WEST_MAMBALAM, 3000, kg=7)]
    events += [assign("O1", "R1"), assign("O2", "R1")]
    for i, r in enumerate(riders[1:6], start=3):
        events += [place(f"O{i}", spots[i % 3], 2400 + 60 * i, kg=5), assign(f"O{i}", r)]
    events += positions([10], riders)
    feed(opt, events)
    opt.handle(ev("rider.overloaded", 12, "R1", kg_over=3, l_over=0, orders=["O1", "O2"]))
    out = kinds(feed(opt, positions([23], riders)), "dispatch.suggestion")
    assert [e.data["kind"] for e in out] == ["split"]
    assert {m["from"] for m in out[0].data["moves"]} == {"R1"}
    assert len(out[0].data["moves"]) == 1
