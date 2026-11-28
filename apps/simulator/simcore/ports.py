from __future__ import annotations

from typing import Protocol

from clm_shared.envelope import Event


class Sink(Protocol):
    def publish(self, topic_logical_name: str, event: Event) -> None: ...


class CommandSource(Protocol):
    def poll(self) -> list[Event]: ...
