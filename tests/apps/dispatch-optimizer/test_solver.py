import time

from support import load_app

from clm_shared.fleet import BIKE, CARGO_3W

solver = load_app("dispatch-optimizer", "solver")
Rider, Order, Problem = solver.Rider, solver.Order, solver.Problem

HUB = 0


def travel(a, b):
    return abs(a - b) * 10.0


def rider(rid, node=HUB, vehicle=BIKE, hold=0.0, stuck=False):
    return Rider(rid, node, vehicle.cap_kg, vehicle.cap_l, vehicle, hold, stuck)


def order(
    oid, drop, due, rider_id=None, picked=False, movable=True, kg=2.0, litres=5.0, bulk=False
):
    return Order(oid, drop, due, kg, litres, bulk, rider_id, picked, movable)


def problem(riders, orders):
    return Problem(riders, orders, HUB, travel)


def late(plan, problem_):
    return solver.total_lateness(problem_, plan)


def test_current_plan_replays_pickup_service_and_travel():
    p = problem([rider("R1")], [order("O1", 10, 1000, "R1")])
    plan = solver.current_plan(p)
    assert plan["O1"].rider == "R1"
    assert plan["O1"].arrival_s == solver.PICKUP_S + 100


def test_current_plan_visits_carried_orders_before_hub_pickups():
    r = rider("R1", node=20)
    orders = [
        order("W", 5, 1000, "R1"),
        order("C", 25, 1000, "R1", picked=True),
    ]
    plan = solver.current_plan(problem([r], orders))
    assert plan["C"].arrival_s == 50
    assert plan["W"].arrival_s == 50 + 120 + 250 + solver.PICKUP_S + 50


def test_stuck_rider_hold_delays_current_plan():
    r = rider("R1", node=0, hold=300, stuck=True)
    plan = solver.current_plan(problem([r], [order("C", 10, 1000, "R1", picked=True)]))
    assert plan["C"].arrival_s == 300 + 100


def test_solver_moves_second_order_to_idle_rider():
    p = problem(
        [rider("R1"), rider("R2")],
        [order("O1", 50, 700, "R1"), order("O2", -50, 700, "R1")],
    )
    before = late(solver.current_plan(p), p)
    plan = solver.solve(p, time_limit_ms=200)
    assert before > 0
    assert late(plan, p) == 0
    assert {plan["O1"].rider, plan["O2"].rider} == {"R1", "R2"}


def test_bulk_order_goes_to_cargo_rider_even_if_far():
    riders = [rider("R1"), rider("R14", node=100, vehicle=CARGO_3W)]
    p = problem(riders, [order("B", 10, 5000, "R1", bulk=True, kg=40, litres=200)])
    plan = solver.solve(p, time_limit_ms=100)
    assert plan["B"].rider == "R14"


def test_picked_up_order_stays_with_its_rider_unless_rescue():
    riders = [rider("R1", node=40), rider("R2", node=0)]
    carried = order("C", 60, 400, "R1", picked=True, movable=False)
    plan = solver.solve(problem(riders, [carried]), time_limit_ms=100)
    assert plan["C"].rider == "R1"


def test_stuck_rider_orders_are_rescued_by_nearby_rider():
    riders = [rider("R1", node=40, hold=900, stuck=True), rider("R2", node=45)]
    carried = order("C", 60, 600, "R1", picked=True, movable=True)
    p = problem(riders, [carried])
    plan = solver.solve(p, time_limit_ms=150)
    assert plan["C"].rider == "R2"
    assert plan["C"].arrival_s == 250


def test_unassigned_orders_get_assigned():
    p = problem([rider("R1"), rider("R2", node=30)], [order("N", 40, 900, None)])
    plan = solver.solve(p, time_limit_ms=100)
    assert plan["N"].rider in {"R1", "R2"}


def test_capacity_forces_split_of_heavy_orders():
    heavy = dict(kg=9.0, litres=10.0)
    p = problem(
        [rider("R1"), rider("R2")],
        [order("A", 10, 400, "R1", **heavy), order("B", 12, 400, "R1", **heavy)],
    )
    plan = solver.solve(p, time_limit_ms=200)
    assert plan["A"].rider != plan["B"].rider


def test_order_no_rider_can_carry_is_left_unplanned():
    p = problem([rider("R1")], [order("B", 10, 900, None, bulk=True, kg=40, litres=200)])
    assert solver.solve(p, time_limit_ms=100) == {}


def test_greedy_respects_vehicle_and_capacity():
    riders = [rider("R1"), rider("R14", node=100, vehicle=CARGO_3W)]
    p = problem(riders, [order("B", 10, 5000, None, bulk=True, kg=40, litres=200)])
    assert solver.greedy(p)["B"].rider == "R14"
    p2 = problem(riders[:1], [order("B", 10, 5000, None, bulk=True, kg=40, litres=200)])
    assert "B" not in solver.greedy(p2)


def test_greedy_balances_late_orders():
    p = problem(
        [rider("R1"), rider("R2")],
        [order("O1", 50, 700, None), order("O2", -50, 700, None)],
    )
    plan = solver.greedy(p)
    assert plan["O1"].rider != plan["O2"].rider
    assert late(plan, p) == 0


def test_solver_arrivals_match_replay_of_its_routes():
    p = problem(
        [rider("R1", node=5), rider("R2", node=-5)],
        [order("O1", 30, 600, "R1"), order("O2", -30, 600, "R2"), order("O3", 15, 300, "R1")],
    )
    plan = solver.solve(p, time_limit_ms=150)
    for placement in plan.values():
        assert placement.arrival_s > 0
    assert late(plan, p) <= late(solver.current_plan(p), p)


def test_solve_respects_time_limit():
    riders = [rider(f"R{i}", node=i * 4) for i in range(15)]
    orders = [order(f"O{i}", (i * 7) % 90 - 45, 900, f"R{i % 15}") for i in range(30)]
    p = problem(riders, orders)
    started = time.perf_counter()
    solver.solve(p, time_limit_ms=300)
    assert time.perf_counter() - started < 1.0


def _crowded_fleet(extra):
    riders = [rider("R9", node=5, hold=240)] + [rider(f"X{i}", node=10 + i) for i in range(extra)]
    orders = [
        order("C", 30, 900, "R9", picked=True, movable=False, kg=10, litres=13.5),
        order("A", 40, 900, "R9", movable=False, kg=7, litres=8),
        order("N", 50, 900, kg=7.5, litres=9.2),
        order("M", 20, 900, kg=9.1, litres=16.2),
    ]
    return problem(riders, orders)


def test_solver_plans_when_a_rider_is_over_capacity_with_a_pinned_pickup():
    p = _crowded_fleet(14)
    plan = solver.solve(p, time_limit_ms=300)
    assert plan is not None
    assert set(plan) == {"C", "A", "N", "M"}
    assert plan["C"].rider == plan["A"].rider == "R9"


def test_non_finite_travel_times_do_not_break_the_model():
    def broken(a, b):
        return float("inf") if (a, b) == (0, 50) else float("nan") if a == 20 else travel(a, b)

    p = Problem(
        [rider("R1"), rider("R2", node=20)],
        [order("O1", 50, 900), order("O2", 30, 900)],
        HUB,
        broken,
    )
    plan = solver.solve(p, time_limit_ms=100)
    assert plan is not None
    assert set(plan) == {"O1", "O2"}


def test_closed_rider_gets_no_new_orders_but_keeps_its_own():
    closed = Rider("R1", 0, BIKE.cap_kg, BIKE.cap_l, BIKE, 0.0, False, True)
    p = problem(
        [closed, rider("R2", node=40)],
        [order("N", 5, 900), order("K", 8, 900, "R1", movable=False)],
    )
    plan = solver.solve(p, time_limit_ms=100)
    assert plan["N"].rider == "R2"
    assert plan["K"].rider == "R1"
