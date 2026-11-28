import importlib.util
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location(
    "run_local_stack", ROOT / "scripts" / "run_local_stack.py"
)
run_local_stack = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run_local_stack)

NOW = datetime(2026, 1, 1, 12, 0)


def stack(promises, delivered, solve_ms=()):
    state = SimpleNamespace(sim_now=lambda: NOW)
    return SimpleNamespace(
        state=state,
        promises={k: NOW + timedelta(seconds=v) for k, v in promises.items()},
        delivered_at={k: NOW + timedelta(seconds=v) for k, v in delivered.items()},
        solve_ms=list(solve_ms),
        stages=[],
    )


def test_report_counts_late_deliveries_and_overdue_open_orders():
    s = stack(
        {"A": -600, "B": -600, "C": -600, "D": 900},
        {"A": -700, "B": -300},
        [120.0, 340.5],
    )
    report = run_local_stack.delivery_report(s)
    assert report["judged"] == 3
    assert report["late"] == 2
    assert report["on_time_pct"] == 33.3
    assert report["mean_late_min"] == 7.5
    assert report["max_solve_ms"] == 340.5


def test_report_ignores_orders_not_yet_due():
    report = run_local_stack.delivery_report(stack({"A": 600}, {}))
    assert report["judged"] == 0
    assert report["on_time_pct"] == 100.0
