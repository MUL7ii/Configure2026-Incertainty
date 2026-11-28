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


def test_unknown_app_is_rejected():
    with pytest.raises(ValueError):
        package_app.bundle_members("nope")
