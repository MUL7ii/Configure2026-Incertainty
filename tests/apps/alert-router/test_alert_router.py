import pytest
from support import at, ev, load_app


@pytest.fixture
def router():
    return load_app("alert-router").AlertRouter()


def alert_of(events):
    assert len(events) == 1 and events[0].type == "alert"
    return events[0]


def test_stuck_is_critical_with_duration_and_refs(router):
    stuck = ev("rider.stuck", 190, "R7", since_ts=at(0).isoformat(), lat=13.0, lon=80.2)
    alert = alert_of(router.handle(stuck))
    assert alert.data["severity"] == "critical"
    assert alert.data["code"] == "STUCK"
    assert (
        alert.data["message"] == "Rider R7 has not moved for 3 min, away from the hub and any drop"
    )
    assert alert.data["refs"] == {"rider_id": "R7"}
    assert alert.rider_id == "R7"
    assert alert.sim_ts == stuck.sim_ts
    assert alert.data["alert_id"]


def test_at_risk_message_names_top_cause_and_lateness(router):
    causes = [{"cause": "stuck", "seconds": 312}, {"cause": "traffic", "seconds": 90}]
    event = ev("order.at_risk", 50, "R2", "O12", slack_s=-240, causes=causes)
    alert = alert_of(router.handle(event))
    assert (alert.data["severity"], alert.data["code"]) == ("critical", "AT_RISK")
    assert alert.data["message"] == "Order O12 will miss its promise by 4 min, mainly rider stuck"
    assert alert.data["refs"] == {"order_id": "O12", "rider_id": "R2"}


def test_at_risk_with_positive_slack_says_tight(router):
    event = ev(
        "order.at_risk", 50, "R2", "O12", slack_s=60, causes=[{"cause": "rain", "seconds": 40}]
    )
    msg = alert_of(router.handle(event)).data["message"]
    assert msg == "Order O12 is within 2 min of its promise, mainly rain"


def test_at_risk_without_causes_still_reads_well(router):
    event = ev("order.at_risk", 50, "R2", "O12", slack_s=-60, causes=[])
    assert (
        alert_of(router.handle(event)).data["message"] == "Order O12 will miss its promise by 1 min"
    )


@pytest.mark.parametrize(
    ("data", "text"),
    [
        ({"kg_over": 3.5, "l_over": 0, "orders": ["O1", "O2"]}, "by 3.5 kg"),
        ({"kg_over": 0, "l_over": 5, "orders": ["O1"]}, "by 5 L"),
        ({"kg_over": 0, "l_over": 0, "orders": ["B1"]}, "bulk order"),
    ],
)
def test_overload_message(router, data, text):
    alert = alert_of(router.handle(ev("rider.overloaded", 5, "R3", **data)))
    assert (alert.data["severity"], alert.data["code"]) == ("critical", "OVERLOAD")
    assert alert.data["message"].startswith("Rider R3 is overloaded")
    assert text in alert.data["message"]


def test_not_home_is_info(router):
    event = ev("order.attempt_failed", 5, "R2", "O5", reason="customer_not_home")
    alert = alert_of(router.handle(event))
    assert (alert.data["severity"], alert.data["code"]) == ("info", "NOT_HOME")
    assert alert.data["message"] == "Order O5: customer not home at the drop (rider R2)"


def test_suggestion_is_info_and_describes_moves(router):
    moves = [{"order_id": "O3", "from": "R2", "to": "R7", "saves_s": 300}]
    event = ev(
        "dispatch.suggestion",
        5,
        suggestion_id="S1",
        kind="reassign",
        moves=moves,
        saves_s=300,
        explain={},
    )
    alert = alert_of(router.handle(event))
    assert (alert.data["severity"], alert.data["code"]) == ("info", "SUGGESTION")
    assert (
        alert.data["message"] == "Suggestion: move Order O3 from Rider R2 to Rider R7, saves 5 min"
    )
    assert alert.data["refs"] == {"suggestion_id": "S1", "order_ids": ["O3"]}


def test_multi_move_suggestion_summarises(router):
    moves = [
        {"order_id": "O3", "from": "R2", "to": "R7", "saves_s": 120},
        {"order_id": "O4", "from": "R2", "to": "R7", "saves_s": 180},
    ]
    event = ev(
        "dispatch.suggestion", 5, suggestion_id="S2", kind="rescue", moves=moves, saves_s=300
    )
    assert alert_of(router.handle(event)).data["message"] == (
        "Suggestion: rescue 2 orders from Rider R2 to Rider R7, saves 5 min"
    )


def test_recovered_alerts_are_info(router):
    rider = alert_of(router.handle(ev("rider.recovered", 5, "R7", stuck_for_s=400)))
    assert (rider.data["severity"], rider.data["code"]) == ("info", "RECOVERED")
    assert rider.data["message"] == "Rider R7 is moving again after 7 min"
    order = alert_of(router.handle(ev("order.recovered", 6, "R7", "O1", slack_s=300)))
    assert order.data["message"] == "Order O1 is back within its promise"
    assert order.data["refs"] == {"order_id": "O1", "rider_id": "R7"}


def test_dedupes_same_code_and_ref_within_sixty_seconds(router):
    first = ev("rider.stuck", 190, "R7", since_ts=at(0).isoformat(), lat=13.0, lon=80.2)
    again = ev("rider.stuck", 240, "R7", since_ts=at(0).isoformat(), lat=13.0, lon=80.2)
    later = ev("rider.stuck", 251, "R7", since_ts=at(0).isoformat(), lat=13.0, lon=80.2)
    other = ev("rider.stuck", 240, "R8", since_ts=at(0).isoformat(), lat=13.0, lon=80.2)
    assert len(router.handle(first)) == 1
    assert router.handle(again) == []
    assert len(router.handle(other)) == 1
    assert len(router.handle(later)) == 1


def test_alert_ids_are_unique_and_stable_in_order(router):
    ids = []
    for i in range(3):
        ids += [
            e.data["alert_id"]
            for e in router.handle(ev("rider.recovered", i, f"R{i}", stuck_for_s=1))
        ]
    assert len(set(ids)) == 3


def test_ignores_unrelated_events(router):
    assert router.handle(ev("rider.position", 1, "R1", lat=1, lon=1)) == []


def test_split_that_saves_no_time_says_it_restores_capacity(router):
    data = {
        "suggestion_id": "S9",
        "kind": "split",
        "moves": [{"order_id": "O2", "from": "R1", "to": "R2", "saves_s": 0}],
        "saves_s": 0,
    }
    alert = alert_of(router.handle(ev("dispatch.suggestion", 5, **data)))
    assert alert.data["message"].endswith("brings the vehicle back within capacity")


def test_an_order_hovering_at_its_promise_raises_one_alert_not_a_stream(router):
    flaps = []
    for t in (0, 40, 80, 120, 160):
        flaps.append(ev("order.at_risk", t, "R1", "O1", slack_s=60, causes=[]))
        flaps.append(ev("order.recovered", t + 20, "R1", "O1", slack_s=170))
    codes = [a.data["code"] for e in flaps for a in router.handle(e)]
    assert codes == ["AT_RISK"]


def test_recovery_is_reported_once_the_order_has_settled(router):
    router.handle(ev("order.at_risk", 0, "R1", "O1", slack_s=60, causes=[]))
    out = router.handle(ev("order.recovered", 200, "R1", "O1", slack_s=300))
    assert [a.data["code"] for a in out] == ["RECOVERED"]


def test_stuck_at_a_drop_says_so(router):
    event = ev(
        "rider.stuck", 400, "R7", since_ts=at(0).isoformat(), lat=13.0, lon=80.2, where="drop"
    )
    msg = alert_of(router.handle(event)).data["message"]
    assert msg == "Rider R7 has not moved for 7 min at a drop"
