"""spec -> plan (resolve + params + compatibility) -> run -> persisted run directory."""
import hashlib
import warnings
import json
import logging
import platform
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from khonsu._version import __version__

from .context import RunContext
from .contracts import check_chain
from .errors import CompatibilityError, ComponentError, KhonsuError, RegistryError, SpecError
from .params import build_params, params_to_dict
from .registry import REGISTRY, load_builtin_components, load_plugins
from .spec import ExperimentSpec, load_spec

log = logging.getLogger("khonsu")


@dataclass(frozen=True)
class PlannedStep:
    label: str
    cls: type
    params: object


def plan(spec: ExperimentSpec, registry=REGISTRY) -> list[PlannedStep]:
    """Everything that can be checked without running. Raises with ALL problems at once."""
    load_builtin_components()
    problems = load_plugins(spec.plugins)
    planned = []
    for i, s in enumerate(spec.steps):
        try:
            cls = registry.get(s.category, s.component)
        except RegistryError as exc:
            problems.append(f"steps[{i}] ('{s.label}'): {exc}")
            continue
        params, p = build_params(cls.Params, s.params, f"steps[{i}].params")
        problems += p
        planned.append(PlannedStep(s.label, cls, params))
    # Check compatibility of whatever resolved, so all problems show up in one pass.
    # Show every overwrite warning from check_chain, not just the first one per location.
    with warnings.catch_warnings():
        warnings.simplefilter("always", UserWarning)
        issues = check_chain([(p.label, p.cls.contract) for p in planned])
    if problems:
        raise SpecError(problems + [f"compatibility: {i}" for i in issues])
    if issues:
        raise CompatibilityError(issues)
    return planned


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def _identity(spec: ExperimentSpec, steps: list[PlannedStep]) -> str:
    """Hash of what determines the computation (not metadata or output location)."""
    ident = {
        "seed": spec.seed,
        "plugins": spec.plugins,
        "steps": [[p.label, p.cls.category, p.cls.name, p.cls.version, params_to_dict(p.params)] for p in steps],
    }
    return hashlib.sha256(json.dumps(ident, sort_keys=True, default=str).encode()).hexdigest()


def _git_info(folder: Path) -> dict | None:
    """Commit of the git repository that contains `folder`, or None (not a repo / no git).

    `dirty` is True when TRACKED files differ from that commit, i.e. the code that ran is not
    exactly the committed code. Untracked files (such as old results/) do not count.
    """
    def git(*args):
        return subprocess.run(["git", "-C", str(folder), *args],
                              capture_output=True, text=True, timeout=10)
    try:
        head = git("rev-parse", "HEAD")
        if head.returncode != 0:
            return None
        status = git("status", "--porcelain", "--untracked-files=no")
        return {"commit": head.stdout.strip(), "dirty": bool(status.stdout.strip())}
    except (OSError, subprocess.SubprocessError):  # git not installed, timeout, ...
        return None


def _write_json(path: Path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, default=str), encoding="utf-8")
    tmp.replace(path)  # atomic: a crash never leaves a half-written manifest


def run(spec_path, overwrite: bool = False) -> Path:
    spec = load_spec(spec_path)
    steps = plan(spec)
    git = _git_info(spec.path.parent)  # before any output is written
    ident = _identity(spec, steps)
    run_dir = spec.output_root / spec.name / (spec.run_id or f"s{spec.seed}-{ident[:8]}")

    if run_dir.exists():
        if spec.on_exists == "overwrite" or overwrite:
            shutil.rmtree(run_dir)
        else:
            raise KhonsuError(f"run directory already exists: {run_dir}\n"
                              "  (set output.on_exists = 'overwrite' or pass --overwrite)")
    out_dir = run_dir / "outputs"
    out_dir.mkdir(parents=True)
    shutil.copyfile(spec.path, run_dir / "spec.toml")

    manifest = {
        "status": "running",
        "experiment": {"name": spec.name, "purpose": spec.purpose,
                       "description": spec.description, "tags": spec.tags},
        "project": {"name": spec.project.name, "root": str(spec.project.root)},
        "seed": spec.seed,
        "identity_sha256": ident,
        "started": datetime.now(timezone.utc).isoformat(),
        "environment": {"khonsu": __version__, "python": sys.version, "platform": platform.platform()},
        "git": git,
        "steps": [{"label": p.label, "category": p.cls.category, "component": f"{p.cls.name}@{p.cls.version}",
                   "params": params_to_dict(p.params), "contract": p.cls.contract.describe()} for p in steps],
    }
    _write_json(run_dir / "manifest.json", manifest)

    handler = logging.FileHandler(run_dir / "run.log", encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root_logger = logging.getLogger("khonsu")
    root_logger.addHandler(handler)
    root_logger.setLevel(logging.INFO)

    metrics: dict = {}
    artifacts: dict = {}
    try:
        for p, rec in zip(steps, manifest["steps"]):
            log.info("step '%s': %s %s@%s", p.label, p.cls.category, p.cls.name, p.cls.version)
            ctx = RunContext(spec.seed, p.label, out_dir, metrics, spec.project.root)
            inputs = {k: artifacts[k] for k in p.cls.contract.requires}  # only what it declared
            t0 = time.perf_counter()
            try:
                produced = p.cls(p.params).run(ctx, inputs) or {}
            except Exception as exc:
                raise ComponentError(f"step '{p.label}' ({p.cls.name}@{p.cls.version}) failed: "
                                     f"{type(exc).__name__}: {exc}") from exc
            rec["seconds"] = round(time.perf_counter() - t0, 6)
            if set(produced) != set(p.cls.contract.provides):
                raise ComponentError(f"step '{p.label}' returned {sorted(produced)} "
                                     f"but its contract provides {sorted(p.cls.contract.provides)}")
            artifacts.update(produced)
            # One readable line per finished step: its duration and the metrics it recorded.
            own = [f"{k}={v['value']}" for k, v in metrics.items() if k.startswith(f"{p.label}.")]
            log.info("step '%s' finished in %.3fs; metrics: %s",
                     p.label, rec["seconds"], ", ".join(own) or "none")
        manifest["status"] = "ok"
    except Exception as exc:
        manifest["status"] = "failed"
        manifest["error"] = str(exc)
        log.error("%s", exc)
        raise
    finally:
        _write_json(run_dir / "metrics.json", metrics)
        manifest["finished"] = datetime.now(timezone.utc).isoformat()
        manifest["outputs"] = {str(f.relative_to(run_dir)).replace("\\", "/"): _sha256(f)
                               for f in sorted(out_dir.rglob("*")) if f.is_file()}
        _write_json(run_dir / "manifest.json", manifest)
        root_logger.removeHandler(handler)
        handler.close()
    return run_dir
