"""Bundle an app with its build context for upload to a Condense workspace."""

from __future__ import annotations

import argparse
import io
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHARED_PATHS = ("shared/clm_shared", "data", "pyproject.toml")
SKIP_PARTS = {"__pycache__", ".pytest_cache", ".ruff_cache"}


def app_names(root: Path = ROOT) -> list[str]:
    return sorted(p.name for p in (root / "apps").iterdir() if (p / "Dockerfile").is_file())


def bundle_members(app: str, root: Path = ROOT) -> list[Path]:
    app_dir = root / "apps" / app
    if not (app_dir / "Dockerfile").is_file():
        raise ValueError(f"unknown app: {app}")
    members: list[Path] = []
    for rel in (*SHARED_PATHS, f"apps/{app}"):
        path = root / rel
        if path.is_file():
            members.append(path)
        elif path.is_dir():
            members.extend(
                p for p in sorted(path.rglob("*")) if p.is_file() and not SKIP_PARTS & set(p.parts)
            )
    return members


def build_bundle(app: str, out_dir: Path, root: Path = ROOT) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / f"{app}.tar.gz"
    with tarfile.open(target, "w:gz") as tar:
        for path in bundle_members(app, root):
            tar.add(path, arcname=path.relative_to(root).as_posix())
        dockerfile = (root / "apps" / app / "Dockerfile").read_bytes()
        info = tarfile.TarInfo("Dockerfile")
        info.size = len(dockerfile)
        tar.addfile(info, io.BytesIO(dockerfile))
    return target


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("apps", nargs="*", help="app names (default: all)")
    parser.add_argument("--out", type=Path, default=ROOT / "dist")
    args = parser.parse_args()
    for app in args.apps or app_names():
        path = build_bundle(app, args.out)
        print(f"{app}: {path} ({path.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
