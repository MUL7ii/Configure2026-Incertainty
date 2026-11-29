from __future__ import annotations

import logging
import os
import signal
import threading
import time
from collections.abc import Callable, Mapping
from datetime import datetime, timedelta
from typing import Protocol

from .bus import Bus, make_bus, topic
from .envelope import Event

log = logging.getLogger("clm.runner")

FLUSH_EVERY = 200
FLUSH_INTERVAL_S = 0.5
RESTART_GAP = timedelta(hours=1)


class Transform(Protocol):
    def handle(self, event: Event) -> list[Event]: ...


def run_transform(
    transform: Transform,
    bus: Bus,
    in_topics: list[str],
    out_topic: str,
    group: str,
    *,
    flush_every: int = FLUSH_EVERY,
    stop: threading.Event | None = None,
    rebuild: Callable[[], Transform] | None = None,
) -> None:
    pending = 0
    last_flush = time.monotonic()
    latest: datetime | None = None
    try:
        for event in bus.consume(in_topics, group):
            if not event.type.startswith("command."):
                if latest is not None and event.sim_ts < latest - RESTART_GAP and rebuild:
                    log.info("simulated clock jumped back to %s; starting fresh", event.sim_ts)
                    transform, latest = rebuild(), None
                latest = event.sim_ts if latest is None else max(latest, event.sim_ts)
            bus.publish(out_topic, event)
            try:
                derived = transform.handle(event)
            except Exception:
                log.exception("transform failed on %s", event.type)
                derived = []
            for item in derived:
                bus.publish(out_topic, item)
            pending += 1 + len(derived)
            if pending >= flush_every or time.monotonic() - last_flush >= FLUSH_INTERVAL_S:
                bus.flush()
                pending, last_flush = 0, time.monotonic()
            if stop is not None and stop.is_set():
                break
    finally:
        bus.flush()


def _load_dotenv() -> None:
    try:
        from dotenv import load_dotenv
    except ImportError:
        return
    load_dotenv()


def _split(value: str) -> list[str]:
    return [part.strip() for part in value.split(",") if part.strip()]


def main_from_env(
    transform_factory: Callable[[], Transform],
    env: Mapping[str, str] | None = None,
    bus: Bus | None = None,
) -> None:
    if env is None:
        _load_dotenv()
        env = os.environ
    logging.basicConfig(
        level=env.get("LOG_LEVEL", "INFO"), format="%(asctime)s %(name)s %(message)s"
    )
    in_topics = [topic(name, env) for name in _split(env["IN_TOPICS"])]
    out_topic = topic(env["OUT_TOPIC"], env)
    group = env.get("GROUP", out_topic)
    bus = bus or make_bus(env)
    stop = threading.Event()

    def on_term(signum: int, _frame: object) -> None:
        log.info("signal %s received, shutting down", signum)
        stop.set()
        bus.close()

    previous = {sig: signal.signal(sig, on_term) for sig in (signal.SIGTERM, signal.SIGINT)}
    try:
        log.info("transform %s: %s -> %s", group, in_topics, out_topic)
        run_transform(
            transform_factory(),
            bus,
            in_topics,
            out_topic,
            group,
            stop=stop,
            rebuild=transform_factory,
        )
    finally:
        bus.close()
        for sig, handler in previous.items():
            signal.signal(sig, handler)
