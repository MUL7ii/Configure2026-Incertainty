from __future__ import annotations

import asyncio
import os
from collections.abc import Callable, Mapping
from typing import Annotated, Any, Literal

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from hub import BroadcastHub
from pydantic import BaseModel, Field
from state import SnapshotState

from clm_shared.envelope import Event, make_event

COMMAND_TOPIC = "dispatch.commands"
PUSHED_TYPES = frozenset(
    {
        "alert",
        "dispatch.suggestion",
        "dispatch.suggestion_closed",
        "scenario.started",
        "scenario.ended",
    }
)

CommandSink = Callable[[str, Event], None]


class SuggestionRef(BaseModel):
    suggestion_id: str = Field(min_length=1)


class AcceptSuggestion(BaseModel):
    type: Literal["command.accept_suggestion"]
    data: SuggestionRef


class DismissSuggestion(BaseModel):
    type: Literal["command.dismiss_suggestion"]
    data: SuggestionRef


class ScenarioData(BaseModel):
    name: Literal["rain", "jam", "puncture", "lunch_surge", "not_home"]
    params: dict[str, Any] = Field(default_factory=dict)


class StartScenario(BaseModel):
    type: Literal["command.scenario"]
    data: ScenarioData


class SimSpeedData(BaseModel):
    factor: float = Field(gt=0, le=100)


class SetSimSpeed(BaseModel):
    type: Literal["command.sim_speed"]
    data: SimSpeedData


class DispatchModeData(BaseModel):
    mode: Literal["suggest", "auto"]


class SetDispatchMode(BaseModel):
    type: Literal["command.dispatch_mode"]
    data: DispatchModeData


Command = Annotated[
    AcceptSuggestion | DismissSuggestion | StartScenario | SetSimSpeed | SetDispatchMode,
    Field(discriminator="type"),
]


def cors_origins_from(env: Mapping[str, str]) -> list[str]:
    raw = env.get("CORS_ORIGIN", "")
    return [part.strip() for part in raw.split(",") if part.strip()] or ["*"]


def create_app(
    state: SnapshotState,
    command_sink: CommandSink,
    *,
    cors_origins: list[str] | None = None,
    stream_interval_s: float = 1.0,
) -> FastAPI:
    app = FastAPI(title="dispatch-api")
    hub = BroadcastHub()
    state.add_listener(
        lambda event: (
            hub.publish({"kind": "event", "data": event.to_dict()})
            if event.type in PUSHED_TYPES
            else None
        )
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins or cors_origins_from(os.environ),
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/health")
    def health() -> dict[str, Any]:
        return state.health()

    @app.get("/snapshot")
    def snapshot() -> dict[str, Any]:
        return state.to_dict()

    @app.post("/commands", status_code=202)
    def post_command(command: Command) -> dict[str, bool]:
        event = make_event(command.type, state.sim_now(), data=command.data.model_dump(mode="json"))
        command_sink(COMMAND_TOPIC, event)
        state.apply_local(event)
        return {"accepted": True}

    @app.websocket("/stream")
    async def stream(ws: WebSocket) -> None:
        await ws.accept()
        sub = hub.subscribe()
        loop = asyncio.get_running_loop()
        try:
            await ws.send_json({"kind": "snapshot", "data": state.to_dict()})
            next_snapshot = loop.time() + stream_interval_s
            while True:
                try:
                    message = await asyncio.wait_for(
                        sub.queue.get(), max(0.0, next_snapshot - loop.time())
                    )
                except TimeoutError:
                    message = {"kind": "snapshot", "data": state.to_dict()}
                    next_snapshot = loop.time() + stream_interval_s
                await ws.send_json(message)
        except (WebSocketDisconnect, RuntimeError):
            pass
        finally:
            hub.unsubscribe(sub)

    return app
