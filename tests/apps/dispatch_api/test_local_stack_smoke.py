import importlib.util
from datetime import datetime

import pytest
from support import ROOT

from clm_shared.envelope import IST, make_event

pytestmark = pytest.mark.realdata


def load_stack_module():
    spec = importlib.util.spec_from_file_location(
        "run_local_stack", ROOT / "scripts" / "run_local_stack.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def stack(road_net):
    module = load_stack_module()
    built = module.LocalStack(road_net, seed=42, start=datetime(2026, 11, 29, 11, 30, tzinfo=IST))
    built.run(ticks=8 * 60, pace=False)
    return built


def test_stack_streams_the_whole_fleet_and_orders_into_the_snapshot(stack):
    snap = stack.state.to_dict()

    assert len(snap["riders"]) == 15
    assert snap["orders"] and snap["kpis"]["open_orders"] > 0
    assert snap["sim_ts"].startswith("2026-11-29T11:3")


def test_stack_runs_the_available_transforms_in_pipeline_order(stack):
    assert stack.loaded[:4] == ["geo-tracker", "stuck-detector", "load-guard", "eta-engine"]
    assert any(r["state"] != "idle" for r in stack.state.to_dict()["riders"])
    assert any(o["eta_ts"] for o in stack.state.to_dict()["orders"])


def test_submitted_commands_reach_the_state(road_net):
    module = load_stack_module()
    built = module.LocalStack(road_net, seed=1, start=datetime(2026, 11, 29, 11, 30, tzinfo=IST))
    built.submit(make_event("command.dispatch_mode", datetime.now(IST), data={"mode": "auto"}))
    built.run(ticks=5, pace=False)

    assert built.state.to_dict()["mode"] == "auto"


def test_stack_reports_its_configured_sim_speed(road_net):
    module = load_stack_module()
    built = module.LocalStack(
        road_net, seed=1, start=datetime(2026, 11, 29, 11, 30, tzinfo=IST), speed=10
    )
    built.run(ticks=3, pace=False)

    assert built.state.to_dict()["sim_speed"] == 10
