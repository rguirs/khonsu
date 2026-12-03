"""Project root: the folder that holds a `<project name>.khonsu` marker file.

Every relative path in an experiment file is resolved against the project root: output.root
(by spec.py) and input files read by components (through ctx.resolve_path). A run therefore
behaves the same whatever folder the command is started from, and moving an experiment file
to another folder inside the project changes nothing.

How the root is found: start at the experiment file's folder and walk UP; the first folder
that contains a `*.khonsu` file is the root. So several projects can live side by side
(nrp/nrp.khonsu, nrpfairness/nrpfairness.khonsu) and each experiment belongs to the nearest
marker above it. Python code never looks for markers; the runner does it once per run.

The marker is a TOML file. It holds only comments for now; settings can be added later
(they go in _ALLOWED_KEYS and get documented in the README).
"""
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

MARKER_SUFFIX = ".khonsu"
_ALLOWED_KEYS: set[str] = set()
_NAME_RE = re.compile(r"^[A-Za-z0-9_.-]+$")


@dataclass(frozen=True)
class Project:
    name: str     # file name without ".khonsu", e.g. "nrp"
    root: Path    # folder that contains the marker (absolute)
    marker: Path  # the marker file itself (absolute)


def _markers_in(folder: Path) -> list[Path]:
    try:
        return sorted(p for p in folder.iterdir() if p.name.endswith(MARKER_SUFFIX) and p.is_file())
    except OSError:  # folder we may not list (e.g. a system folder high up): skip it
        return []


def find_project(start: Path) -> tuple[Project | None, list[str]]:
    """Return (project, problems). `project` is None when problems is not empty."""
    start = Path(start).resolve()
    for folder in (start, *start.parents):
        markers = _markers_in(folder)
        if not markers:
            continue
        if len(markers) > 1:
            names = ", ".join(m.name for m in markers)
            return None, [f"project: {folder} has several marker files ({names}); keep exactly one"]
        return _read_marker(markers[0])
    return None, [
        f"project: no '*{MARKER_SUFFIX}' file found in {start} or any folder above it; "
        f"create '<project name>{MARKER_SUFFIX}' in the project's root folder"
    ]


def _read_marker(marker: Path) -> tuple[Project | None, list[str]]:
    problems = []
    name = marker.name[: -len(MARKER_SUFFIX)]
    if not _NAME_RE.match(name):
        problems.append(f"project: marker '{marker}' needs a name before '{MARKER_SUFFIX}' "
                        f"using only letters, digits, '_', '.', '-' (e.g. 'nrp{MARKER_SUFFIX}')")
    try:
        data = tomllib.loads(marker.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as exc:
        return None, problems + [f"project: {marker}: TOML syntax error: {exc}"]
    for key in data:
        if key not in _ALLOWED_KEYS:
            problems.append(f"project: {marker}: unknown key '{key}' (no settings are supported yet)")
    if problems:
        return None, problems
    return Project(name=name, root=marker.parent, marker=marker), []
