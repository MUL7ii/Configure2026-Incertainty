from state import SnapshotState
from support import at, ev

EXPLAIN = {
    "late_before_s": 600,
    "late_after_s": 120,
    "constraints_ok": ["capacity", "vehicle_type", "promise"],
    "alternatives": 12,
}


def suggest(state: SnapshotState, sid: str = "S4", t: float = 10) -> None:
    state.apply(
        ev(
            "dispatch.suggestion",
            t,
            suggestion_id=sid,
            kind="reassign",
            moves=[{"order_id": "O30", "from": "R6", "to": "R15", "saves_s": 480}],
            saves_s=480,
            reason="R6 is stuck",
            explain=EXPLAIN,
        )
    )


def ids(state: SnapshotState) -> list[str]:
    return [s["suggestion_id"] for s in state.to_dict()["suggestions"]]


def test_suggestion_is_listed_with_contract_fields():
    state = SnapshotState()
    suggest(state)

    only = state.to_dict()["suggestions"][0]
    assert only == {
        "suggestion_id": "S4",
        "kind": "reassign",
        "saves_s": 480,
        "reason": "R6 is stuck",
        "moves": [{"order_id": "O30", "from": "R6", "to": "R15", "saves_s": 480}],
        "explain": EXPLAIN,
        "created_ts": at(10).isoformat(),
    }


def test_suggestion_closed_event_removes_it():
    state = SnapshotState()
    suggest(state, "S4")
    suggest(state, "S5")
    state.apply(ev("dispatch.suggestion_closed", 20, suggestion_id="S4", outcome="accepted"))

    assert ids(state) == ["S5"]


def test_accept_and_dismiss_commands_remove_suggestion_immediately():
    state = SnapshotState()
    for sid in ("S1", "S2", "S3"):
        suggest(state, sid)
    state.apply(ev("command.accept_suggestion", 20, suggestion_id="S1"))
    state.apply(ev("command.dismiss_suggestion", 21, suggestion_id="S2"))

    assert ids(state) == ["S3"]


def test_alerts_keep_the_last_fifty_oldest_first():
    state = SnapshotState()
    for i in range(55):
        state.apply(
            ev(
                "alert",
                i,
                "R7",
                alert_id=f"A{i}",
                severity="critical",
                code="STUCK",
                message="stuck",
                refs={"rider_id": "R7"},
            )
        )

    alerts = state.to_dict()["alerts"]
    assert len(alerts) == 50
    assert alerts[0]["alert_id"] == "A5" and alerts[-1]["alert_id"] == "A54"
    assert alerts[-1] == {
        "alert_id": "A54",
        "severity": "critical",
        "code": "STUCK",
        "message": "stuck",
        "refs": {"rider_id": "R7"},
        "sim_ts": at(54).isoformat(),
    }


def test_scenarios_start_and_end():
    state = SnapshotState()
    state.apply(ev("scenario.started", 1, name="rain", params={}))
    state.apply(ev("scenario.started", 2, name="jam", params={}))
    state.apply(ev("scenario.ended", 3, name="rain"))

    assert state.to_dict()["scenarios_active"] == ["jam"]


def test_learned_speeds_nested_by_class_and_hour():
    state = SnapshotState()
    state.apply(ev("speed.learned", 1, road_class="primary", hour=12, kmh=21.5, samples=9))
    state.apply(ev("speed.learned", 2, road_class="secondary", hour=12, kmh=18.0, samples=9))
    state.apply(ev("speed.learned", 3, road_class="primary", hour=12, kmh=20.0, samples=12))

    assert state.to_dict()["learned_speeds"] == {
        "primary": {"12": 20.0},
        "secondary": {"12": 18.0},
    }


def test_mode_and_sim_speed_follow_commands_and_auto_assignments():
    state = SnapshotState()
    assert (state.to_dict()["mode"], state.to_dict()["sim_speed"]) == ("suggest", 5)

    state.apply(ev("command.dispatch_mode", 1, mode="auto"))
    state.apply(ev("command.sim_speed", 2, factor=10))
    snap = state.to_dict()
    assert (snap["mode"], snap["sim_speed"]) == ("auto", 10)

    state.apply(ev("command.dispatch_mode", 3, mode="suggest"))
    assert state.to_dict()["mode"] == "suggest"

    state.apply(ev("dispatch.assignment", 4, order_id="O1", rider_id="R2", mode="auto"))
    assert state.to_dict()["mode"] == "auto"


def test_failed_order_that_is_reassigned_is_not_pruned_while_open():
    state = SnapshotState()
    state.apply(ev("order.attempt_failed", 10, "R1", "O1", rider_id="R1"))
    state.apply(ev("order.assigned", 20, "R2", "O1", rider_id="R2", by="auto"))
    state.apply(ev("rider.state", 60 * 40, "R2", state="moving"))

    assert [o["order_id"] for o in state.to_dict()["orders"]] == ["O1"]
