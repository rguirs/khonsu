"""TOML experiment spec -> ExperimentSpec (structure only; components resolved in runner.plan)."""
import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from .errors import SpecError
from .project import Project, find_project

_ALLOWED = {
    "": {"schema", "plugins", "experiment", "run", "output", "steps"},
    "experiment": {"name", "purpose", "description", "tags"},
    "run": {"seed"},
    "output": {"root", "run_id", "on_exists"},
    "steps": {"category", "component", "label", "params"},
}
_NAME_RE = re.compile(r"^[A-Za-z0-9_.-]+$")


@dataclass(frozen=True)
class StepSpec:
    label: str
    category: str
    component: str  # always "name@version" (pinning is mandatory)
    params: dict


@dataclass(frozen=True)
class ExperimentSpec:
    path: Path
    text: str
    name: str
    purpose: str
    seed: int
    steps: tuple[StepSpec, ...]
    output_root: Path
    run_id: str | None = None
    on_exists: str = "error"
    description: str = ""
    tags: list = field(default_factory=list)
    plugins: list = field(default_factory=list)
    project: Project | None = None  # always set once load_spec succeeds


def _check_keys(table: dict, section: str, where: str, problems: list):
    for key in table:
        if key not in _ALLOWED[section]:
            problems.append(f"{where or '<top>'}: unknown key '{key}' (allowed: {', '.join(sorted(_ALLOWED[section]))})")


def _get(table, key, typ, where, problems, default=..., required=False):
    if key not in table:
        if required:
            problems.append(f"{where}.{key}: required")
        return None if default is ... else default
    val = table[key]
    if not isinstance(val, typ) or (typ is int and isinstance(val, bool)):
        problems.append(f"{where}.{key}: expected {typ.__name__}, got {type(val).__name__}")
        return None if default is ... else default
    return val


# ---------------------------------------------------------------------------
# Format "khonsu_std": the current experiment spec layout.
# A new format = a new _parse_<name> function + one entry in SUPPORTED_SCHEMAS.
# ---------------------------------------------------------------------------
def _parse_khonsu_std(data: dict, path: Path, text: str) -> ExperimentSpec:
    p: list[str] = []
    _check_keys(data, "", "", p)

    exp = _get(data, "experiment", dict, "", p, {}, required=True) or {}
    run = _get(data, "run", dict, "", p, {}, required=True) or {}
    out = _get(data, "output", dict, "", p, {}) or {}
    _check_keys(exp, "experiment", "experiment", p)
    _check_keys(run, "run", "run", p)
    _check_keys(out, "output", "output", p)

    name = _get(exp, "name", str, "experiment", p, "", required=True)
    if name and not _NAME_RE.match(name):
        p.append("experiment.name: use only letters, digits, '_', '.', '-'")
    purpose = _get(exp, "purpose", str, "experiment", p, "", required=True)
    seed = _get(run, "seed", int, "run", p, 0, required=True)
    if seed is not None and seed < 0:
        p.append("run.seed: must be >= 0")
    on_exists = _get(out, "on_exists", str, "output", p, "error")
    if on_exists not in ("error", "overwrite"):
        p.append("output.on_exists: must be 'error' or 'overwrite'")
    run_id = _get(out, "run_id", str, "output", p, None)
    if run_id and not _NAME_RE.match(run_id):
        p.append("output.run_id: use only letters, digits, '_', '.', '-'")
    # Relative paths are resolved against the project root (folder of <name>.khonsu), never
    # against the working directory or the experiment file's own folder.
    project, project_problems = find_project(path.parent)
    p += project_problems
    base = project.root if project else path.parent  # fallback only matters for error output
    root = (base / _get(out, "root", str, "output", p, "results")).resolve()

    steps = []
    raw_steps = _get(data, "steps", list, "", p, [], required=True) or []
    if not raw_steps:
        p.append("steps: at least one [[steps]] entry is required")
    labels = set()
    for i, s in enumerate(raw_steps):
        w = f"steps[{i}]"
        if not isinstance(s, dict):
            p.append(f"{w}: must be a table")
            continue
        _check_keys(s, "steps", w, p)
        cat = _get(s, "category", str, w, p, "", required=True)
        comp = _get(s, "component", str, w, p, "", required=True)
        if comp and not re.fullmatch(r"[^@\s]+@\d+", comp):
            p.append(
                f"{w}.component: '{comp}' must pin a version, e.g. "
                f"'{comp.partition('@')[0]}@1'"
            )
        label = _get(s, "label", str, w, p, None) or cat or f"step{i}"
        if label in labels:
            p.append(f"{w}.label: '{label}' is used twice; set a distinct `label`")
        labels.add(label)
        params = _get(s, "params", dict, w, p, {})
        steps.append(StepSpec(label, cat, comp, params))

    # Metadata and plugin names: a str, and lists whose entries are all str.
    description = _get(exp, "description", str, "experiment", p, "")
    tags = _get(exp, "tags", list, "experiment", p, [])
    plugins = _get(data, "plugins", list, "", p, [])
    for where, items in (("experiment.tags", tags), ("plugins", plugins)):
        for i, item in enumerate(items):
            if not isinstance(item, str):
                p.append(f"{where}[{i}]: expected str, got {type(item).__name__}")
    if p:
        raise SpecError(p)
    return ExperimentSpec(
        path=path, text=text, name=name, purpose=purpose, seed=seed, steps=tuple(steps),
        output_root=root, run_id=run_id, on_exists=on_exists,
        description=description, tags=tags, plugins=plugins, project=project,
    )


# Schema name -> parser. The name is checked before anything else in the file is read.
SUPPORTED_SCHEMAS = {
    "khonsu_std": _parse_khonsu_std,
}


def load_spec(path: str | Path) -> ExperimentSpec:
    path = Path(path).resolve()
    try:
        text = path.read_text(encoding="utf-8")
        data = tomllib.loads(text)
    except FileNotFoundError:
        raise SpecError([f"file not found: {path}"])
    except tomllib.TOMLDecodeError as exc:
        raise SpecError([f"TOML syntax error: {exc}"])

    # 1) Decide the format first, so a file in another format is never judged by these rules.
    supported = ", ".join(f'"{name}"' for name in sorted(SUPPORTED_SCHEMAS))
    if "schema" not in data:
        raise SpecError([f"schema: required (supported: {supported})"])
    schema = data["schema"]
    if not isinstance(schema, str) or schema not in SUPPORTED_SCHEMAS:
        raise SpecError([f"schema: unsupported {schema!r} (supported: {supported})"])

    # 2) Hand the whole file to the parser for that format.
    return SUPPORTED_SCHEMAS[schema](data, path, text)
