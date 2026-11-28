from __future__ import annotations

import argparse
import importlib
import logging
import queue
import sys
import threading
import time
from collections import Counter
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
for path in (ROOT / "shared", ROOT / "apps" / "simulator", ROOT / "apps" / "dispatch-api"):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from simcore.config import SimConfig  # noqa: E402
from simcore.runner import run  # noqa: E402
from simcore.world import World  # noqa: E402
from state import SnapshotState  # noqa: E402

from clm_shared.envelope import Event, make_event  # noqa: E402
from clm_shared.roads import RoadNetwork  # noqa: E402

log = logging.getLogger("clm.local")

STAGES: tuple[tuple[str, str, bool], ...] = (
    ("geo-tracker", "GeoTracker", False),
    ("stuck-detector", "StuckDetector", False),
    ("load-guard", "LoadGuard", False),
    ("eta-engine", "EtaEngine", True),
    ("dispatch-optimizer", "DispatchOptimizer", True),
    ("alert-router", "AlertRouter", False),
)
SIM_FEEDBACK = frozenset({"dispatch.assignment", "dispatch.suggestion"})
COMMAND_PREFIX = "command."
PRIVATE_MODULES = ("transform", "solver")
SOLVE_BUDGET_MS = 400.0


def load_stage(folder: str, class_name: str, net: RoadNetwork | None) -> Any:
    app_dir = ROOT / "apps" / folder
    if not (app_dir / "transform.py").exists():
        raise FileNotFoundError(f"apps/{folder}/transform.py not found")
    sys.path.insert(0, str(app_dir))
    try:
        for name in PRIVATE_MODULES:
            sys.modules.pop(name, None)
        module = importlib.import_module("transform")
        factory = getattr(module, class_name)
        return factory(net) if net is not None else factory()
    finally:
        sys.path.remove(str(app_dir))
        for name in PRIVATE_MODULES:
            sys.modules.pop(name, None)


class LocalStack:
    def __init__(
        self,
        net: RoadNetwork,
        *,
        seed: int = 42,
        start: datetime | None = None,
        speed: float = 5.0,
        rider_count: int = 15,
    ) -> None:
        default_start = SimConfig.from_env({}, datetime.now(UTC)).start
        self.world = World(
            net, seed=seed, start=start or default_start, speed=speed, rider_count=rider_count
        )
        self.state = SnapshotState()
        self.stages: list[Any] = []
        self.loaded: list[str] = []
        self.skipped: list[str] = []
        for folder, class_name, needs_net in STAGES:
            try:
                self.stages.append(load_stage(folder, class_name, net if needs_net else None))
                self.loaded.append(folder)
            except Exception as exc:
                self.skipped.append(f"{folder} ({type(exc).__name__}: {exc})")
        self.type_counts: Counter[str] = Counter()
        self.promises: dict[str, datetime] = {}
        self.delivered_at: dict[str, datetime] = {}
        self.solve_ms: list[float] = []
        self._commands: queue.Queue[Event] = queue.Queue()
        self._feedback: queue.Queue[Event] = queue.Queue()
        self.submit(make_event("command.sim_speed", self.world.clock.now, data={"factor": speed}))

    def submit(self, event: Event) -> None:
        self._commands.put(event)

    def sink_for_api(self) -> Callable[[str, Event], None]:
        return lambda _topic, event: self.submit(event)

    def _pipe(self, events: list[Event]) -> list[Event]:
        for stage in self.stages:
            out: list[Event] = []
            for event in events:
                out.append(event)
                try:
                    out.extend(stage.handle(event))
                except Exception:
                    log.exception("%s failed on %s", type(stage).__name__, event.type)
                self._note_solve(stage)
            events = out
        return events

    def _note_solve(self, stage: Any) -> None:
        elapsed = getattr(stage, "last_solve_ms", 0.0)
        if elapsed and elapsed != getattr(stage, "_noted_ms", None):
            stage._noted_ms = elapsed
            self.solve_ms.append(elapsed)

    def _ingest(self, events: list[Event]) -> None:
        for event in self._pipe(events):
            self.type_counts[event.type] += 1
            if event.type == "order.placed":
                self.promises[event.order_id] = datetime.fromisoformat(event.data["promise_ts"])
            elif event.type == "order.delivered":
                self.delivered_at[event.order_id] = event.sim_ts
            self.state.apply(event)
            if event.type in SIM_FEEDBACK:
                self._feedback.put(event)

    def _drain(self) -> list[Event]:
        drained: list[Event] = []
        for inbox in (self._commands, self._feedback):
            while True:
                try:
                    drained.append(inbox.get_nowait())
                except queue.Empty:
                    break
        return drained

    def run(self, ticks: int | None, pace: bool, stop: threading.Event | None = None) -> None:
        stack = self

        class Source:
            def poll(self) -> list[Event]:
                polled = stack._drain()
                commands = [e for e in polled if e.type.startswith(COMMAND_PREFIX)]
                if commands:
                    stack._ingest(commands)
                return polled

        class Sink:
            def publish(self, _topic: str, event: Event) -> None:
                stack._ingest([event])

        run(self.world, Sink(), Source(), ticks=ticks, stop=stop, pace=pace)

    def summary(self) -> dict[str, Any]:
        snap = self.state.to_dict()
        return {
            "sim_ts": snap["sim_ts"],
            "kpis": snap["kpis"],
            "naive_vs_auto": snap["naive_vs_auto"],
            "open_suggestions": len(snap["suggestions"]),
            "suggestions_emitted": self.type_counts["dispatch.suggestion"],
            "alerts_emitted": self.type_counts["alert"],
            "alerts_kept": len(snap["alerts"]),
            "scenarios_active": snap["scenarios_active"],
            "mode": snap["mode"],
        }


def delivery_report(stack: LocalStack) -> dict[str, Any]:
    now = stack.state.sim_now()
    due = {oid: p for oid, p in stack.promises.items() if p <= now}
    judged = [
        max(0.0, ((stack.delivered_at.get(oid) or now) - promise).total_seconds())
        for oid, promise in due.items()
    ]
    late = [x for x in judged if x > 0]
    solves = stack.solve_ms
    optimizer = next((s for s in stack.stages if hasattr(s, "fallbacks")), None)
    return {
        "placed": len(stack.promises),
        "delivered": len(stack.delivered_at),
        "judged": len(judged),
        "on_time_pct": round(100.0 * (len(judged) - len(late)) / len(judged), 1)
        if judged
        else 100.0,
        "late": len(late),
        "mean_late_min": round(sum(late) / len(late) / 60.0, 2) if late else 0.0,
        "mean_over_judged_min": round(sum(judged) / len(judged) / 60.0, 2) if judged else 0.0,
        "solves": len(solves),
        "fallbacks": getattr(optimizer, "fallbacks", 0),
        "max_solve_ms": round(max(solves), 1) if solves else 0.0,
    }


def parse_scenarios(items: list[str]) -> list[tuple[int, str]]:
    plan: list[tuple[int, str]] = []
    for item in items:
        name, _, minute = item.partition("@")
        plan.append((int(minute or 0), name))
    return sorted(plan)


def scenario_event(name: str, ts: datetime) -> Event:
    return make_event("command.scenario", ts, data={"name": name, "params": {}})


def serve_api(stack: LocalStack, host: str, port: int) -> None:
    import uvicorn
    from app import create_app

    app = create_app(stack.state, stack.sink_for_api(), cors_origins=["*"])
    server = uvicorn.Server(uvicorn.Config(app, host=host, port=port, log_level="warning"))
    threading.Thread(target=server.run, daemon=True, name="api").start()
    log.info("api on http://%s:%s", host, port)


def print_summary(stack: LocalStack) -> None:
    summary = stack.summary()
    print(f"sim_ts        : {summary['sim_ts']}  mode={summary['mode']}")
    for key, value in summary["kpis"].items():
        print(f"  {key:14s}{value}")
    print("naive_vs_auto :", summary["naive_vs_auto"])
    print(
        f"suggestions   : {summary['suggestions_emitted']} emitted, "
        f"{summary['open_suggestions']} open"
    )
    print(f"alerts        : {summary['alerts_emitted']} emitted, {summary['alerts_kept']} kept")
    print("scenarios     :", summary["scenarios_active"])
    print("deliveries    :", delivery_report(stack))


def run_batch(net: RoadNetwork, args: argparse.Namespace, mode: str) -> LocalStack:
    start = SimConfig.from_env({"SIM_START": args.start}, datetime.now(UTC)).start
    stack = LocalStack(net, seed=args.seed, start=start, speed=args.speed)
    if mode != "suggest":
        stack.submit(make_event("command.dispatch_mode", start, data={"mode": mode}))
    elapsed = 0
    for minute, name in [*parse_scenarios(args.scenario), (args.minutes, "")]:
        stack.run(ticks=max(0, minute - elapsed) * 60, pace=False)
        elapsed = max(elapsed, minute)
        if name:
            stack.submit(scenario_event(name, stack.state.sim_now()))
    return stack


def compare(net: RoadNetwork, args: argparse.Namespace) -> dict[str, dict[str, Any]]:
    reports = {}
    for label, mode in (("naive", "suggest"), ("auto", "auto")):
        started = time.monotonic()
        reports[label] = delivery_report(run_batch(net, args, mode))
        reports[label]["wall_s"] = round(time.monotonic() - started, 1)
    print(
        f"{'':6s}{'on_time%':>9s}{'late':>6s}{'mean_late_min':>15s}{'judged':>8s}{'max_solve_ms':>14s}"
    )
    for label, r in reports.items():
        print(
            f"{label:6s}{r['on_time_pct']:9.1f}{r['late']:6d}{r['mean_late_min']:15.2f}"
            f"{r['judged']:8d}{r['max_solve_ms']:14.1f}"
        )
    return reports


def main() -> None:
    parser = argparse.ArgumentParser(description="Run simulator, transforms and dispatch-api state")
    parser.add_argument("--minutes", type=int, default=30, help="simulated minutes (batch mode)")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--start", default="11:30")
    parser.add_argument("--speed", type=float, default=5.0)
    parser.add_argument("--scenario", action="append", default=[], help="name or name@minute")
    parser.add_argument("--mode", choices=("suggest", "auto"), default="suggest")
    parser.add_argument("--compare", action="store_true", help="run naive then auto, same seed")
    parser.add_argument("--serve", action="store_true", help="serve the API while running")
    parser.add_argument("--port", type=int, default=8090)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")

    net = RoadNetwork.load(ROOT / "data" / "tnagar_drive.json.gz")
    if args.compare:
        compare(net, args)
        return
    start = SimConfig.from_env({"SIM_START": args.start}, datetime.now(UTC)).start
    stack = LocalStack(net, seed=args.seed, start=start, speed=args.speed)
    print("stages loaded :", ", ".join(stack.loaded) or "none")
    if stack.skipped:
        print("stages skipped:", "; ".join(stack.skipped))

    plan = parse_scenarios(args.scenario)
    if args.mode != "suggest":
        stack.submit(make_event("command.dispatch_mode", start, data={"mode": args.mode}))
    if args.serve:
        serve_api(stack, "127.0.0.1", args.port)
        for minute, name in plan:
            if minute == 0:
                stack.submit(scenario_event(name, start))
        try:
            stack.run(ticks=None, pace=True)
        except KeyboardInterrupt:
            pass
    else:
        started = time.monotonic()
        elapsed = 0
        for minute, name in [*plan, (args.minutes, "")]:
            stack.run(ticks=max(0, minute - elapsed) * 60, pace=False)
            elapsed = max(elapsed, minute)
            if name:
                stack.submit(scenario_event(name, stack.state.sim_now()))
        print(f"ran {args.minutes} sim min in {time.monotonic() - started:.1f}s wall")
    print_summary(stack)


if __name__ == "__main__":
    main()
