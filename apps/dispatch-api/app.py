from __future__ import annotations

import os
from collections.abc import Callable, Mapping
from typing import Annotated, Any, Literal

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from state import SnapshotState

from clm_shared.envelope import Event, make_event

COMMAND_TOPIC = "dispatch.commands"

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
) -> FastAPI:
    app = FastAPI(title="dispatch-api")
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
        event = make_event(
            command.type, state.sim_now(), data=command.data.model_dump(mode="json")
        )
        command_sink(COMMAND_TOPIC, event)
        state.apply_local(event)
        return {"accepted": True}

    return app
