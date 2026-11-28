import importlib.util
from pathlib import Path

MAIN = Path(__file__).resolve().parents[3] / "apps" / "simulator" / "main.py"
spec = importlib.util.spec_from_file_location("simulator_main", MAIN)
sim_main = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sim_main)


def test_graph_candidates_work_when_app_sits_directly_under_root():
    candidates = sim_main.graph_candidates({}, Path("/app"))
    assert Path("/app/data/tnagar_drive.json.gz") in candidates
    assert Path("/data/tnagar_drive.json.gz") in candidates


def test_graph_path_env_override_comes_first():
    candidates = sim_main.graph_candidates({"GRAPH_PATH": "/x/g.json.gz"}, Path("/app"))
    assert candidates[0] == Path("/x/g.json.gz")
