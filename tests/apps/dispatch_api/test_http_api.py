import pytest
from app import create_app
from fastapi.testclient import TestClient
from state import SnapshotState
from support import ev

from clm_shared.envelope import Event


class Sink:
    def __init__(self) -> None:
        self.sent: list[tuple[str, Event]] = []

    def __call__(self, topic: str, event: Event) -> None:
        self.sent.append((topic, event))


@pytest.fixture
def state() -> SnapshotState:
    return SnapshotState()


@pytest.fixture
def sink() -> Sink:
    return Sink()


@pytest.fixture
def client(state, sink) -> TestClient:
    return TestClient(create_app(state, sink, cors_origins=["http://dash.test"]))


def test_health_reports_events_seen_and_last_event_ts(client, state):
    assert client.get("/health").json() == {"ok": True, "last_event_ts": None, "events_seen": 0}

    state.apply(ev("rider.state", 65, "R1", state="idle"))
    assert client.get("/health").json() == {
        "ok": True,
        "last_event_ts": "2026-11-29T12:01:05+05:30",
        "events_seen": 1,
    }


def test_snapshot_endpoint_returns_state(client, state):
    state.apply(ev("rider.state", 1, "R1", state="moving"))

    body = client.get("/snapshot").json()
    assert body["riders"][0]["rider_id"] == "R1" and body["mode"] == "suggest"


def test_accept_suggestion_publishes_command_and_drops_suggestion(client, state, sink):
    state.apply(
        ev(
            "dispatch.suggestion",
            1,
            suggestion_id="S1",
            kind="reassign",
            moves=[],
            saves_s=1,
            explain={
                "late_before_s": 0,
                "late_after_s": 0,
                "constraints_ok": [],
                "alternatives": 0,
            },
        )
    )

    res = client.post(
        "/commands", json={"type": "command.accept_suggestion", "data": {"suggestion_id": "S1"}}
    )

    assert res.status_code == 202 and res.json() == {"accepted": True}
    topic, event = sink.sent[0]
    assert topic == "dispatch.commands"
    assert event.type == "command.accept_suggestion" and event.data == {"suggestion_id": "S1"}
    assert client.get("/snapshot").json()["suggestions"] == []


def test_dispatch_mode_and_sim_speed_update_state_optimistically(client, sink):
    client.post("/commands", json={"type": "command.dispatch_mode", "data": {"mode": "auto"}})
    client.post("/commands", json={"type": "command.sim_speed", "data": {"factor": 10}})

    snap = client.get("/snapshot").json()
    assert (snap["mode"], snap["sim_speed"]) == ("auto", 10)
    assert [e.type for _, e in sink.sent] == ["command.dispatch_mode", "command.sim_speed"]


def test_scenario_command_defaults_params_and_is_published(client, sink):
    res = client.post("/commands", json={"type": "command.scenario", "data": {"name": "rain"}})

    assert res.status_code == 202
    assert sink.sent[0][1].data == {"name": "rain", "params": {}}


@pytest.mark.parametrize(
    "body",
    [
        {"type": "command.scenario", "data": {"name": "tsunami"}},
        {"type": "command.dispatch_mode", "data": {"mode": "manual"}},
        {"type": "command.sim_speed", "data": {"factor": 0}},
        {"type": "command.sim_speed", "data": {}},
        {"type": "command.accept_suggestion", "data": {}},
        {"type": "command.unknown", "data": {}},
        {"data": {}},
    ],
)
def test_invalid_commands_are_rejected_and_not_published(client, sink, body):
    assert client.post("/commands", json=body).status_code == 422
    assert sink.sent == []


def test_cors_allows_configured_origin(client):
    res = client.get("/health", headers={"Origin": "http://dash.test"})
    assert res.headers["access-control-allow-origin"] == "http://dash.test"
