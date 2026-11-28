from __future__ import annotations

import logging
import os
import threading
from collections.abc import Mapping

import uvicorn
from app import CommandSink, cors_origins_from, create_app
from fastapi import FastAPI
from state import SnapshotState

from clm_shared.bus import Bus, make_bus, topic
from clm_shared.envelope import Event

log = logging.getLogger("clm.dispatch_api")

CONSUMER_GROUP = "dispatch-api"
RETRY_S = 2.0


def consume_into(bus: Bus, state: SnapshotState, env: Mapping[str, str]) -> None:
    for event in bus.consume([topic("ops.events", env)], env.get("GROUP") or CONSUMER_GROUP):
        state.apply(event)


def command_sink_for(bus: Bus, env: Mapping[str, str]) -> CommandSink:
    def sink(logical_topic: str, event: Event) -> None:
        bus.publish(topic(logical_topic, env), event)
        bus.flush()

    return sink


def _consume_forever(
    bus: Bus, state: SnapshotState, env: Mapping[str, str], stop: threading.Event
) -> None:
    while not stop.is_set():
        try:
            consume_into(bus, state, env)
            return
        except Exception as exc:
            log.warning("consumer failed, retrying: %s", exc)
            stop.wait(RETRY_S)


def build_service(
    env: Mapping[str, str], bus: Bus | None = None, stop: threading.Event | None = None
) -> tuple[FastAPI, SnapshotState, threading.Thread]:
    bus = bus or make_bus(env)
    stop = stop or threading.Event()
    state = SnapshotState()
    app = create_app(state, command_sink_for(bus, env), cors_origins=cors_origins_from(env))
    thread = threading.Thread(
        target=_consume_forever, args=(bus, state, env, stop), daemon=True, name="ops-consumer"
    )
    return app, state, thread


def _load_dotenv() -> None:
    try:
        from dotenv import load_dotenv
    except ImportError:
        return
    load_dotenv()


def main(env: Mapping[str, str] = os.environ) -> None:
    _load_dotenv()
    logging.basicConfig(
        level=env.get("LOG_LEVEL", "INFO"), format="%(asctime)s %(name)s %(message)s"
    )
    bus = make_bus(env)
    stop = threading.Event()
    app, _state, consumer = build_service(env, bus=bus, stop=stop)
    consumer.start()
    port = int(env.get("PORT", 8080))
    log.info("dispatch-api on :%s bus=%s", port, env.get("BUS", "kafka"))
    server = uvicorn.Server(uvicorn.Config(app, host="0.0.0.0", port=port, log_level="info"))
    try:
        server.run()
    finally:
        stop.set()
        bus.close()


if __name__ == "__main__":
    main()
