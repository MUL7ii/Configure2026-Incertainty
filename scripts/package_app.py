"""Bundle an app with its build context for upload to a Condense workspace."""

from __future__ import annotations

import argparse
import io
import json
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHARED_PATHS = ("shared/clm_shared", "data", "pyproject.toml")
SKIP_PARTS = {"__pycache__", ".pytest_cache", ".ruff_cache"}


def app_names(root: Path = ROOT) -> list[str]:
    return sorted(p.name for p in (root / "apps").iterdir() if (p / "Dockerfile").is_file())


RUNTIME = "runtime"


def dockerfile_for(app: str, root: Path = ROOT) -> Path:
    return root / RUNTIME / "Dockerfile" if app == RUNTIME else root / "apps" / app / "Dockerfile"


def bundle_members(app: str, root: Path = ROOT) -> list[Path]:
    if not dockerfile_for(app, root).is_file():
        raise ValueError(f"unknown app: {app}")
    own = ("apps", RUNTIME) if app == RUNTIME else (f"apps/{app}",)
    members: list[Path] = []
    for rel in (*SHARED_PATHS, *own):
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
        dockerfile = dockerfile_for(app, root).read_bytes()
        info = tarfile.TarInfo("Dockerfile")
        info.size = len(dockerfile)
        tar.addfile(info, io.BytesIO(dockerfile))
    return target


TRANSFORM_TOPICS = {
    "geo-tracker": ("field.events,dispatch.commands", "geo"),
    "stuck-detector": ("geo", "stuck"),
    "load-guard": ("stuck", "load"),
    "eta-engine": ("load", "eta"),
    "dispatch-optimizer": ("eta", "plan"),
    "alert-router": ("plan", "ops.events"),
}


def _var(name: str, value: object, about: str, kind: str = "String", mandatory: bool = True):
    return {
        "env_name": name,
        "variable_type": kind,
        "mandatory": mandatory,
        "default_value": value,
        "about_variable": about,
    }


def env_spec(app: str, env: dict[str, str]) -> list[dict]:
    spec = [
        _var("BUS", "kafka", "Broker adapter: kafka, nats or memory"),
        _var("KAFKA_BOOTSTRAP", env.get("KAFKA_BOOTSTRAP", ""), "Kafka bootstrap servers"),
        _var("KAFKA_USERNAME", env.get("KAFKA_USERNAME", ""), "SASL username"),
        _var("KAFKA_PASSWORD", env.get("KAFKA_PASSWORD", ""), "SASL password", "Password"),
        _var("KAFKA_SECURITY_PROTOCOL", "SASL_PLAINTEXT", "Kafka security protocol"),
        _var("KAFKA_SASL_MECHANISM", "SCRAM-SHA-512", "SASL mechanism"),
        _var("TOPIC_PREFIX", env.get("TOPIC_PREFIX", "incertainty_"), "Team topic prefix"),
    ]
    if app == RUNTIME:
        optional = [
            _var("IN_TOPICS", "", "Transforms: logical input topics", mandatory=False),
            _var("OUT_TOPIC", "", "Transforms: logical output topic", mandatory=False),
            _var("GROUP", "", "Transforms: consumer group", mandatory=False),
            _var("SIM_SEED", 42, "Simulator seed", "Integer", mandatory=False),
            _var("SIM_SPEED", 5.0, "Simulator speed", "Float", mandatory=False),
            _var("PORT", 8080, "Dispatch API port", "Integer", mandatory=False),
            _var("CORS_ORIGIN", "*", "Dispatch API allowed origins", mandatory=False),
        ]
        return [_var("ROLE", "alert-router", "App to run: an apps/ folder name"), *spec, *optional]
    if app in TRANSFORM_TOPICS:
        in_topics, out_topic = TRANSFORM_TOPICS[app]
        spec += [
            _var("IN_TOPICS", in_topics, "Logical input topics, comma separated"),
            _var("OUT_TOPIC", out_topic, "Logical output topic"),
            _var("GROUP", app, "Consumer group (prefixed automatically)"),
        ]
    elif app == "simulator":
        spec += [
            _var("SIM_SEED", 42, "Random seed for repeatable runs", "Integer"),
            _var("SIM_SPEED", 5.0, "Simulated seconds per wall second", "Float"),
            _var("SIM_START", "11:30", "Simulated start time (HH:MM IST)"),
        ]
    elif app == "dispatch-api":
        spec += [
            _var("PORT", 8080, "HTTP port", "Integer"),
            _var("CORS_ORIGIN", "*", "Allowed dashboard origins, comma separated"),
        ]
    return spec


def read_env_file(path: Path) -> dict[str, str]:
    if not path.is_file():
        return {}
    pairs = (line.split("=", 1) for line in path.read_text().splitlines() if "=" in line)
    return {k.strip(): v.strip() for k, v in pairs if not k.strip().startswith("#")}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("apps", nargs="*", help="app names (default: all)")
    parser.add_argument("--out", type=Path, default=ROOT / "dist")
    args = parser.parse_args()
    env = read_env_file(ROOT / ".env")
    for app in args.apps or [*app_names(), RUNTIME]:
        path = build_bundle(app, args.out)
        (args.out / f"{app}.env.json").write_text(json.dumps(env_spec(app, env), indent=2))
        print(f"{app}: {path} ({path.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
