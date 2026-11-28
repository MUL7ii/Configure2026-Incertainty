import pytest
from app import create_app
from fastapi.testclient import TestClient
from state import SnapshotState
from support import ev


@pytest.fixture
def state() -> SnapshotState:
    return SnapshotState()


@pytest.fixture
def client(state) -> TestClient:
    app = create_app(state, lambda topic, event: None, cors_origins=["*"], stream_interval_s=0.05)
    return TestClient(app)


def alert(i: int = 1):
    return ev(
        "alert",
        i,
        "R7",
        alert_id=f"A{i}",
        severity="critical",
        code="STUCK",
        message="stuck",
        refs={"rider_id": "R7"},
    )


def test_stream_opens_with_a_snapshot_then_repeats_it(client, state):
    state.apply(ev("rider.state", 1, "R1", state="moving"))
    with client.websocket_connect("/stream") as ws:
        first = ws.receive_json()
        second = ws.receive_json()

    assert first["kind"] == "snapshot" and second["kind"] == "snapshot"
    assert first["data"]["riders"][0]["rider_id"] == "R1"


def test_alert_is_pushed_immediately_as_an_envelope(state):
    app = create_app(state, lambda t, e: None, cors_origins=["*"], stream_interval_s=30)
    with TestClient(app).websocket_connect("/stream") as ws:
        assert ws.receive_json()["kind"] == "snapshot"
        state.apply(alert(3))

        msg = ws.receive_json()

    assert msg["kind"] == "event"
    assert msg["data"]["type"] == "alert" and msg["data"]["data"]["alert_id"] == "A3"
    assert msg["data"]["hub_id"] == "TNAGAR-01"


@pytest.mark.parametrize(
    "event_type,data",
    [
        (
            "dispatch.suggestion",
            {"suggestion_id": "S1", "kind": "reassign", "moves": [], "saves_s": 1, "explain": {}},
        ),
        ("dispatch.suggestion_closed", {"suggestion_id": "S1", "outcome": "expired"}),
        ("scenario.started", {"name": "rain", "params": {}}),
        ("scenario.ended", {"name": "rain"}),
    ],
)
def test_other_push_event_types_are_forwarded(state, event_type, data):
    app = create_app(state, lambda t, e: None, cors_origins=["*"], stream_interval_s=30)
    with TestClient(app).websocket_connect("/stream") as ws:
        ws.receive_json()
        state.apply(ev(event_type, 1, **data))

        assert ws.receive_json()["data"]["type"] == event_type


def test_noisy_events_are_not_pushed(state):
    app = create_app(state, lambda t, e: None, cors_origins=["*"], stream_interval_s=30)
    with TestClient(app).websocket_connect("/stream") as ws:
        ws.receive_json()
        state.apply(ev("rider.state", 1, "R1", state="moving"))
        state.apply(alert(2))

        assert ws.receive_json()["data"]["type"] == "alert"


def test_every_client_receives_pushes(state):
    app = create_app(state, lambda t, e: None, cors_origins=["*"], stream_interval_s=30)
    with TestClient(app) as client:
        with client.websocket_connect("/stream") as a, client.websocket_connect("/stream") as b:
            a.receive_json()
            b.receive_json()
            state.apply(alert(4))

            assert a.receive_json()["data"]["data"]["alert_id"] == "A4"
            assert b.receive_json()["data"]["data"]["alert_id"] == "A4"
