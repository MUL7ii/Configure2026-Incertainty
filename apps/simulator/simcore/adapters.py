from __future__ import annotations

import logging
import queue
import threading
from collections.abc import Callable, Iterable, Mapping

from clm_shared.bus import Bus, topic
from clm_shared.envelope import Event

log = logging.getLogger("clm.sim")

WANTED_TYPES = frozenset(
    {
        "command.accept_suggestion",
        "command.dismiss_suggestion",
        "command.scenario",
        "command.sim_speed",
        "command.dispatch_mode",
        "dispatch.assignment",
        "dispatch.suggestion",
    }
)


class BusSink:
    def __init__(self, bus: Bus, env: Mapping[str, str]) -> None:
        self._bus = bus
        self._env = env

    def publish(self, topic_logical_name: str, event: Event) -> None:
        self._bus.publish(topic(topic_logical_name, self._env), event)


class ThreadedCommandSource:
    def __init__(self, consume: Callable[[], Iterable[Event]], retry_s: float = 2.0) -> None:
        self._consume = consume
        self._retry_s = retry_s
        self._queue: queue.Queue[Event] = queue.Queue()
        self._stopped = threading.Event()
        self._thread = threading.Thread(target=self._loop, daemon=True, name="command-consumer")

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stopped.set()

    def poll(self) -> list[Event]:
        events = []
        while True:
            try:
                events.append(self._queue.get_nowait())
            except queue.Empty:
                return events

    def _loop(self) -> None:
        while not self._stopped.is_set():
            try:
                for event in self._consume():
                    if event.type in WANTED_TYPES:
                        self._queue.put(event)
                    if self._stopped.is_set():
                        return
            except Exception as exc:
                log.warning("command consumer failed, retrying: %s", exc)
            self._stopped.wait(self._retry_s)
