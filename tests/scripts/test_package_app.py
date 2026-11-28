import importlib.util
import tarfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("package_app", ROOT / "scripts" / "package_app.py")
package_app = importlib.util.module_from_spec(spec)
spec.loader.exec_module(package_app)


def test_lists_every_app_with_a_dockerfile():
    assert {"simulator", "geo-tracker", "dispatch-optimizer"} <= set(package_app.app_names())


def test_bundle_has_root_dockerfile_shared_code_and_only_its_own_app(tmp_path):
    bundle = package_app.build_bundle("geo-tracker", tmp_path)
    with tarfile.open(bundle) as tar:
        names = set(tar.getnames())
    assert "Dockerfile" in names
    assert "apps/geo-tracker/main.py" in names
    assert "data/tnagar_drive.json.gz" in names
    assert any(n.startswith("shared/clm_shared/") for n in names)
    assert not any(n.startswith("apps/simulator/") for n in names)
    assert not any("__pycache__" in n for n in names)


def test_transform_env_spec_wires_its_topics_and_takes_secrets_from_env():
    raw = package_app.env_spec("stuck-detector", {"KAFKA_PASSWORD": "s"})
    spec = {v["env_name"]: v for v in raw}
    assert spec["IN_TOPICS"]["default_value"] == "geo"
    assert spec["OUT_TOPIC"]["default_value"] == "stuck"
    assert spec["KAFKA_PASSWORD"]["variable_type"] == "Password"
    assert spec["KAFKA_PASSWORD"]["default_value"] == "s"


def test_chain_topics_connect_end_to_end():
    outs = [out for _, out in package_app.TRANSFORM_TOPICS.values()]
    ins = [i for ins, _ in package_app.TRANSFORM_TOPICS.values() for i in ins.split(",")]
    assert outs[-1] == "ops.events"
    assert all(out in ins for out in outs[:-1])


def test_unknown_app_is_rejected():
    with pytest.raises(ValueError):
        package_app.bundle_members("nope")


def test_runtime_bundle_carries_every_app_and_the_role_runner(tmp_path):
    bundle = package_app.build_bundle("runtime", tmp_path)
    with tarfile.open(bundle) as tar:
        names = set(tar.getnames())
        dockerfile = tar.extractfile("Dockerfile").read().decode()
    assert {"apps/simulator/main.py", "apps/dispatch-api/main.py", "runtime/run_role.py"} <= names
    assert "run_role.py" in dockerfile


def test_runtime_env_spec_leads_with_role():
    spec = package_app.env_spec("runtime", {})
    assert spec[0]["env_name"] == "ROLE"
    assert {"IN_TOPICS", "PORT", "SIM_SEED"} <= {v["env_name"] for v in spec}
