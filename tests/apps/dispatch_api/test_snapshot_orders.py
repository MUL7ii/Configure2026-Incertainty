from state import SnapshotState
from support import at, ev

PROMISE = at(1800).isoformat()


def place(state: SnapshotState, order_id: str = "O1", t: float = 0, **over) -> None:
    data = dict(
        drop={"lat": 13.05, "lon": 80.22},
        locality="Kodambakkam",
        promise_ts=PROMISE,
        weight_kg=3.2,
        volume_l=9,
        bulk=False,
    )
    state.apply(ev("order.placed", t, order=order_id, **{**data, **over}))


def order_of(state: SnapshotState, order_id: str = "O1") -> dict:
    return next(o for o in state.to_dict()["orders"] if o["order_id"] == order_id)


def test_placed_order_has_contract_fields():
    state = SnapshotState()
    place(state)

    order = order_of(state)
    assert order["status"] == "placed" and order["rider_id"] is None
    assert order["locality"] == "Kodambakkam" and order["drop"] == {"lat": 13.05, "lon": 80.22}
    assert order["placed_ts"] == at(0).isoformat() and order["promise_ts"] == PROMISE
    assert (order["weight_kg"], order["volume_l"], order["bulk"]) == (3.2, 9, False)
    assert order["eta_ts"] is None and order["slack_s"] is None
    assert order["at_risk"] is False and order["causes"] == []
    assert order["assigned_by"] is None


def test_lifecycle_assigned_picked_up_delivered_and_rider_orders_list():
    state = SnapshotState()
    place(state)
    state.apply(ev("order.assigned", 10, "R7", "O1", rider_id="R7", by="naive"))
    assert order_of(state)["status"] == "assigned"
    assert order_of(state)["rider_id"] == "R7" and order_of(state)["assigned_by"] == "naive"
    assert state.to_dict()["riders"][0]["orders"] == ["O1"]

    state.apply(ev("order.picked_up", 60, "R7", "O1", rider_id="R7"))
    assert order_of(state)["status"] == "picked_up"

    state.apply(ev("order.delivered", 600, "R7", "O1", rider_id="R7"))
    assert order_of(state)["status"] == "delivered"
    assert state.to_dict()["riders"][0]["orders"] == []


def test_reassignment_moves_order_between_riders_and_updates_assigner():
    state = SnapshotState()
    place(state)
    state.apply(ev("order.assigned", 10, "R6", "O1", rider_id="R6", by="naive"))
    state.apply(ev("order.assigned", 20, "R15", "O1", rider_id="R15", by="suggestion"))

    riders = {r["rider_id"]: r["orders"] for r in state.to_dict()["riders"]}
    assert riders == {"R6": [], "R15": ["O1"]}
    assert order_of(state)["assigned_by"] == "suggestion"


def test_failed_attempt_marks_order_failed():
    state = SnapshotState()
    place(state)
    state.apply(ev("order.assigned", 10, "R7", "O1", rider_id="R7", by="naive"))
    state.apply(
        ev("order.attempt_failed", 300, "R7", "O1", rider_id="R7", reason="customer_not_home")
    )

    assert order_of(state)["status"] == "failed"
    assert state.to_dict()["riders"][0]["orders"] == []


def test_eta_event_sets_eta_slack_risk_and_causes():
    state = SnapshotState()
    place(state)
    causes = [{"cause": "traffic", "seconds": 180}]
    state.apply(
        ev(
            "order.eta",
            30,
            "R7",
            "O1",
            eta_ts=at(2000).isoformat(),
            promise_ts=PROMISE,
            slack_s=-200,
            at_risk=True,
            causes=causes,
        )
    )

    order = order_of(state)
    assert order["eta_ts"] == at(2000).isoformat() and order["slack_s"] == -200
    assert order["at_risk"] is True and order["causes"] == causes


def test_at_risk_and_recovered_events_toggle_flag():
    state = SnapshotState()
    place(state)
    state.apply(
        ev("order.at_risk", 30, "R7", "O1", slack_s=-90, causes=[{"cause": "stuck", "seconds": 90}])
    )
    assert order_of(state)["at_risk"] is True
    assert order_of(state)["causes"] == [{"cause": "stuck", "seconds": 90}]

    state.apply(ev("order.recovered", 90, "R7", "O1", slack_s=40))
    assert order_of(state)["at_risk"] is False and order_of(state)["slack_s"] == 40


def test_eta_for_unseen_order_creates_a_stub():
    state = SnapshotState()
    state.apply(
        ev(
            "order.eta",
            30,
            "R7",
            "O9",
            eta_ts=at(900).isoformat(),
            promise_ts=PROMISE,
            slack_s=900,
            at_risk=False,
            causes=[],
        )
    )

    assert order_of(state, "O9")["promise_ts"] == PROMISE


def test_delivered_orders_prune_after_30_simulated_minutes_but_keep_open_ones():
    state = SnapshotState()
    place(state, "O1")
    place(state, "O2")
    state.apply(ev("order.assigned", 5, "R7", "O1", rider_id="R7", by="naive"))
    state.apply(ev("order.delivered", 600, "R7", "O1", rider_id="R7"))

    state.apply(ev("rider.state", 600 + 29 * 60, "R7", state="idle"))
    assert {o["order_id"] for o in state.to_dict()["orders"]} == {"O1", "O2"}

    state.apply(ev("rider.state", 600 + 31 * 60, "R7", state="idle"))
    assert {o["order_id"] for o in state.to_dict()["orders"]} == {"O2"}
