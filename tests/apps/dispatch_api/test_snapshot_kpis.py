from state import SnapshotState
from support import at, ev


def order_flow(state, oid, rider, by, delivered_at, promise_at=1800, assigned_at=1):
    state.apply(
        ev(
            "order.placed",
            0,
            order=oid,
            drop={"lat": 13.0, "lon": 80.2},
            locality="X",
            promise_ts=at(promise_at).isoformat(),
            weight_kg=1,
            volume_l=1,
            bulk=False,
        )
    )
    state.apply(ev("order.assigned", assigned_at, rider, oid, rider_id=rider, by=by))
    if delivered_at is not None:
        state.apply(ev("order.delivered", delivered_at, rider, oid, rider_id=rider))


def kpis(state):
    return state.to_dict()["kpis"]


def test_empty_state_has_zeroed_kpis():
    assert kpis(SnapshotState()) == {
        "on_time_pct": 100.0,
        "delivered": 0,
        "late": 0,
        "open_orders": 0,
        "at_risk": 0,
        "riders_active": 0,
        "riders_idle": 0,
        "riders_stuck": 0,
        "overloaded": 0,
    }


def test_on_time_pct_counts_deliveries_after_promise_as_late():
    state = SnapshotState()
    order_flow(state, "O1", "R1", "naive", delivered_at=1000)
    order_flow(state, "O2", "R1", "naive", delivered_at=1800)
    order_flow(state, "O3", "R2", "naive", delivered_at=1801)
    order_flow(state, "O4", "R2", "naive", delivered_at=2400)

    k = kpis(state)
    assert (k["delivered"], k["late"], k["on_time_pct"]) == (4, 2, 50.0)


def test_kpi_totals_survive_pruning_of_old_delivered_orders():
    state = SnapshotState()
    order_flow(state, "O1", "R1", "naive", delivered_at=1000)
    state.apply(ev("rider.state", 1000 + 40 * 60, "R1", state="idle"))

    assert state.to_dict()["orders"] == []
    assert kpis(state)["delivered"] == 1


def test_open_and_at_risk_counts():
    state = SnapshotState()
    order_flow(state, "O1", "R1", "naive", delivered_at=None)
    order_flow(state, "O2", "R1", "naive", delivered_at=None)
    order_flow(state, "O3", "R2", "naive", delivered_at=500)
    state.apply(ev("order.at_risk", 100, "R1", "O2", slack_s=-60, causes=[]))

    k = kpis(state)
    assert (k["open_orders"], k["at_risk"], k["delivered"]) == (2, 1, 1)


def test_rider_activity_buckets_sum_to_fleet():
    state = SnapshotState()
    for rid in ("R1", "R2", "R3", "R4"):
        state.apply(ev("rider.registered", 0, rid, vehicle="bike", cap_kg=12, cap_l=40))
    order_flow(state, "O1", "R1", "naive", delivered_at=None)
    state.apply(ev("rider.stuck", 5, "R2", since_ts=at(5).isoformat(), lat=1, lon=1))
    state.apply(ev("rider.load", 6, "R3", kg=20, l=10, cap_kg=12, cap_l=40, overloaded=True))

    k = kpis(state)
    assert (k["riders_active"], k["riders_idle"], k["riders_stuck"], k["overloaded"]) == (
        1,
        2,
        1,
        1,
    )


def test_naive_vs_auto_splits_on_time_by_assigner():
    state = SnapshotState()
    order_flow(state, "O1", "R1", "naive", delivered_at=1000)
    order_flow(state, "O2", "R1", "naive", delivered_at=2000)
    order_flow(state, "O3", "R2", "suggestion", delivered_at=1000)
    order_flow(state, "O4", "R2", "auto", delivered_at=1100)
    order_flow(state, "O5", "R2", "auto", delivered_at=2500)

    assert state.to_dict()["naive_vs_auto"] == {
        "naive_on_time_pct": 50.0,
        "auto_on_time_pct": 66.7,
    }


def test_naive_vs_auto_is_null_until_both_sides_have_deliveries():
    state = SnapshotState()
    order_flow(state, "O1", "R1", "naive", delivered_at=1000)

    assert state.to_dict()["naive_vs_auto"] is None
