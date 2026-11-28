import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("run_role", ROOT / "runtime" / "run_role.py")
run_role = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run_role)


def test_resolves_every_app_role_from_repo_root():
    for role in ("simulator", "geo-tracker", "eta-engine", "dispatch-optimizer", "dispatch-api"):
        assert run_role.app_dir(role, ROOT).name == role


def test_unknown_role_fails_with_the_known_roles_listed():
    with pytest.raises(SystemExit, match="geo-tracker"):
        run_role.app_dir("nope", ROOT)


def test_missing_role_is_refused(monkeypatch):
    monkeypatch.delenv("ROLE", raising=False)
    with pytest.raises(SystemExit, match="ROLE is required"):
        run_role.main()
