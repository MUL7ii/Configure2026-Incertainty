from __future__ import annotations

import logging
import os
import signal
import threading
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path

from simcore.adapters import BusSink, ThreadedCommandSource
from simcore.config import SimConfig
from simcore.runner import run
from simcore.world import World

from clm_shared.bus import make_bus, topic
from clm_shared.roads import RoadNetwork

log = logging.getLogger("clm.sim")

GRAPH_NAME = "tnagar_drive.json.gz"
CONSUMER_GROUP = "simulator"


def graph_candidates(env: Mapping[str, str], here: Path) -> list[Path]:
    candidates = [Path(env["GRAPH_PATH"])] if env.get("GRAPH_PATH") else []
    return candidates + [base / "data" / GRAPH_NAME for base in (here, *here.parents)]


def graph_path(env: Mapping[str, str]) -> Path:
    candidates = graph_candidates(env, Path(__file__).resolve().parent)
    for path in candidates:
        if path.exists():
            return path
    raise FileNotFoundError(f"road graph not found, tried {[str(p) for p in candidates]}")


def main(env: Mapping[str, str] = os.environ, *, ticks: int | None = None) -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    cfg = SimConfig.from_env(env, datetime.now(UTC))
    net = RoadNetwork.load(graph_path(env))
    world = World(
        net,
        seed=cfg.seed,
        start=cfg.start,
        speed=cfg.speed,
        rider_count=cfg.rider_count,
        open_at=cfg.open_at,
        close_at=cfg.close_at,
    )
    bus = make_bus(env)
    commands = ThreadedCommandSource(
        lambda: bus.consume(
            [topic("dispatch.commands", env), topic("ops.events", env)], CONSUMER_GROUP
        )
    )
    stop = threading.Event()
    if threading.current_thread() is threading.main_thread():
        for sig in (signal.SIGINT, signal.SIGTERM):
            signal.signal(sig, lambda *_: stop.set())
    log.info(
        "simulator start seed=%s speed=%sx start=%s riders=%s bus=%s",
        cfg.seed,
        cfg.speed,
        cfg.start.isoformat(),
        cfg.rider_count,
        env.get("BUS", "kafka"),
    )
    commands.start()
    try:
        run(world, BusSink(bus, env), commands, ticks=ticks, stop=stop)
    finally:
        commands.stop()
        bus.flush()
        bus.close()


if __name__ == "__main__":
    main()
