from __future__ import annotations

import logging
import threading
import time

from .ports import CommandSource, Sink
from .world import World

log = logging.getLogger("clm.sim")

FIELD_TOPIC = "field.events"
STATUS_EVERY_S = 30


def run(
    world: World,
    sink: Sink,
    commands: CommandSource,
    *,
    ticks: int | None = None,
    stop: threading.Event | None = None,
    pace: bool = True,
) -> None:
    stop = stop or threading.Event()
    done = 0
    deadline = time.monotonic()
    while not stop.is_set() and (ticks is None or done < ticks):
        for command in commands.poll():
            world.handle(command)
        if world.elapsed_s % STATUS_EVERY_S == 0:
            log.info(world.summary())
        for event in world.step():
            sink.publish(FIELD_TOPIC, event)
        done += 1
        if pace:
            deadline += world.clock.wall_sleep_s
            delay = deadline - time.monotonic()
            if delay > 0:
                stop.wait(delay)
            else:
                deadline = time.monotonic()
