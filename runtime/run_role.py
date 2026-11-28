"""Start one Certain Last Mile app inside the shared runtime image, chosen by ROLE."""

from __future__ import annotations

import os
import runpy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def app_dir(role: str, root: Path = ROOT) -> Path:
    path = root / "apps" / role
    if not (path / "main.py").is_file():
        known = sorted(p.name for p in (root / "apps").iterdir() if (p / "main.py").is_file())
        raise SystemExit(f"unknown ROLE {role!r}; expected one of {known}")
    return path


def main() -> None:
    role = os.environ.get("ROLE", "").strip()
    if not role:
        raise SystemExit("ROLE is required")
    target = app_dir(role)
    sys.path[:0] = [str(target), str(ROOT)]
    os.chdir(target)
    runpy.run_path(str(target / "main.py"), run_name="__main__")


if __name__ == "__main__":
    main()
