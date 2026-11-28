from __future__ import annotations

import argparse
import sys
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "shared"))
sys.path.insert(0, str(ROOT / "apps" / "simulator"))

from simcore.config import SimConfig  # noqa: E402
from simcore.runner import run  # noqa: E402
from simcore.world import World  # noqa: E402

from clm_shared.envelope import Event, make_event  # noqa: E402
from clm_shared.roads import RoadNetwork  # noqa: E402

QUIET = {"rider.position", "rider.registered"}


class PrintSink:
    def __init__(self, verbose: bool) -> None:
        self.counts: Counter[str] = Counter()
        self.verbose = verbose

    def publish(self, topic_logical_name: str, event: Event) -> None:
        self.counts[event.type] += 1
        if self.verbose and event.type not in QUIET:
            print(
                event.sim_ts.strftime("%H:%M:%S"),
                event.type,
                event.rider_id,
                event.order_id,
                event.data,
            )


class ScriptedCommands:
    def __init__(self, scenarios: list[str]) -> None:
        self.pending = [
            make_event("command.scenario", datetime.now(UTC), data={"name": n, "params": {}})
            for n in scenarios
        ]

    def poll(self) -> list[Event]:
        out, self.pending = self.pending, []
        return out


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the simulator against an in-memory sink")
    parser.add_argument("--minutes", type=int, default=30)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--start", default="11:30")
    parser.add_argument("--scenario", action="append", default=[])
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()

    cfg = SimConfig.from_env(
        {"SIM_SEED": str(args.seed), "SIM_START": args.start}, datetime.now(UTC)
    )
    world = World(
        RoadNetwork.load(ROOT / "data" / "tnagar_drive.json.gz"), seed=cfg.seed, start=cfg.start
    )
    sink = PrintSink(args.verbose)
    run(world, sink, ScriptedCommands(args.scenario), ticks=args.minutes * 60, pace=False)
    print(world.summary())
    for type_, count in sorted(sink.counts.items()):
        print(f"{type_:24s}{count}")


if __name__ == "__main__":
    main()
