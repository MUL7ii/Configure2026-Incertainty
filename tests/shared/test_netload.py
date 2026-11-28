from support import ROOT

from clm_shared.netload import load_default_network


def test_loads_bundled_graph_by_default():
    assert load_default_network({}).graph.number_of_nodes() > 1000


def test_graph_path_env_overrides(tmp_path):
    import shutil

    copy = tmp_path / "g.json.gz"
    shutil.copy(ROOT / "data" / "tnagar_drive.json.gz", copy)
    assert load_default_network({"GRAPH_PATH": str(copy)}).graph.number_of_nodes() > 1000
