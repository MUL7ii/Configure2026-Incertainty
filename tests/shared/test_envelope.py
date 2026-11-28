import json
from datetime import UTC, datetime, timedelta

import pytest

from clm_shared.envelope import EVENT_TYPES, IST, Event, make_event

SIM = datetime(2026, 11, 29, 12, 41, 5, tzinfo=IST)
WALL = datetime(2026, 11, 29, 3, 12, 44, tzinfo=UTC)


def test_json_matches_contract_example():
    event = make_event(
        "rider.position", SIM, rider_id="R7", wall_ts=WALL, data={"lat": 13.04, "lon": 80.23}
    )
    assert json.loads(event.to_json()) == {
        "v": 1,
        "type": "rider.position",
        "sim_ts": "2026-11-29T12:41:05+05:30",
        "wall_ts": "2026-11-29T03:12:44Z",
        "hub_id": "TNAGAR-01",
        "rider_id": "R7",
        "order_id": None,
        "data": {"lat": 13.04, "lon": 80.23},
    }


def test_round_trip_preserves_event():
    event = make_event("order.placed", SIM, order_id="O1", wall_ts=WALL, data={"bulk": False})
    assert Event.from_json(event.to_json()) == event


def test_from_json_accepts_bytes():
    event = make_event("scenario.ended", SIM, wall_ts=WALL, data={"name": "rain"})
    assert Event.from_json(event.to_json().encode()) == event


def test_sim_ts_from_other_zone_serialises_as_ist():
    utc_sim = SIM.astimezone(UTC)
    event = make_event("scenario.ended", utc_sim, wall_ts=WALL)
    assert json.loads(event.to_json())["sim_ts"] == "2026-11-29T12:41:05+05:30"


def test_wall_ts_defaults_to_now_utc():
    before = datetime.now(UTC)
    event = make_event("scenario.ended", SIM)
    assert before <= event.wall_ts <= datetime.now(UTC) + timedelta(seconds=1)
    assert json.loads(event.to_json())["wall_ts"].endswith("Z")


def test_unknown_type_rejected():
    with pytest.raises(ValueError, match="unknown event type"):
        make_event("rider.teleport", SIM)


def test_from_json_unknown_type_rejected():
    raw = make_event("scenario.ended", SIM, wall_ts=WALL).to_json().replace("scenario.ended", "x.y")
    with pytest.raises(ValueError):
        Event.from_json(raw)


def test_naive_timestamp_rejected():
    with pytest.raises(ValueError, match="timezone"):
        make_event("scenario.ended", SIM.replace(tzinfo=None))


def test_all_contract_types_known():
    expected = {
        "rider.position", "rider.registered", "order.placed", "order.assigned",
        "order.picked_up", "order.delivered", "order.attempt_failed",
        "scenario.started", "scenario.ended",
        "command.accept_suggestion", "command.dismiss_suggestion", "command.scenario",
        "command.sim_speed", "command.dispatch_mode",
        "rider.geo", "rider.state", "rider.stuck", "rider.recovered", "rider.load",
        "rider.overloaded", "order.eta", "order.at_risk", "order.recovered", "speed.learned",
        "dispatch.suggestion", "dispatch.assignment", "dispatch.suggestion_closed", "alert",
    }  # fmt: skip
    assert EVENT_TYPES == expected


@pytest.mark.parametrize(
    ("kwargs", "expected"),
    [
        ({"rider_id": "R1", "order_id": "O1"}, "R1"),
        ({"order_id": "O1"}, "O1"),
        ({}, "TNAGAR-01"),
    ],
)
def test_key_prefers_rider_then_order_then_hub(kwargs, expected):
    assert make_event("alert", SIM, **kwargs).key() == expected


def test_event_is_frozen():
    event = make_event("alert", SIM)
    with pytest.raises(AttributeError):
        event.type = "rider.stuck"  # type: ignore[misc]
