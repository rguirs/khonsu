"""Shared fixtures.

pytest puts this folder (tests/) on sys.path, so a spec can load the fake components in
_fake_components.py with `plugins = ["_fake_components"]`.
"""
from pathlib import Path

import pytest

from khonsu.core.context import RunContext

EXAMPLES_DIR = Path(__file__).resolve().parents[1] / "examples" / "dummy"

# Smallest complete pipeline: generate -> solve -> write. Tests tweak it with str.replace.
VALID_SPEC = """\
schema = "khonsu_std"

[experiment]
name = "smoke"
purpose = "test"

[run]
seed = 42

[output]
root = "results"
run_id = "r1"

[[steps]]
category = "generator"
component = "dummy.random_instance@1"

[[steps]]
category = "method"
component = "dummy.random_assign@1"

[[steps]]
category = "writer"
component = "dummy.json_writer@1"
"""


MARKER_TEXT = "# test project marker\n"


@pytest.fixture
def make_project(tmp_path):
    """Create tmp_path/<folder>/<name>.khonsu and return that folder (the project root)."""
    def _make(folder: str = "", name: str = "test") -> Path:
        root = tmp_path / folder
        root.mkdir(parents=True, exist_ok=True)
        (root / f"{name}.khonsu").write_text(MARKER_TEXT, encoding="utf-8")
        return root
    return _make


@pytest.fixture
def write_spec(tmp_path, make_project):
    """Write TOML text to tmp_path/<name> and return the path.

    tmp_path is made a project (tmp_path/test.khonsu), so output.root = "results" puts the
    results in tmp_path/results: the repository is never touched by a test.
    """
    make_project()

    def _write(text: str = VALID_SPEC, name: str = "spec.toml") -> Path:
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path
    return _write


@pytest.fixture
def make_ctx(tmp_path):
    """Build a RunContext the way the runner does, for calling a component directly."""
    def _make(seed: int = 1, step: str = "step", metrics: dict | None = None,
              project_root=None) -> RunContext:
        out = tmp_path / "outputs"
        out.mkdir(exist_ok=True)
        return RunContext(seed, step, out, {} if metrics is None else metrics, project_root)
    return _make


@pytest.fixture
def small_instance():
    """A valid dummy.instance/v1: 3 nurses, 2 days, 2 shifts."""
    return {"n_nurses": 3, "n_days": 2, "n_shifts": 2, "demand": [[1, 1], [2, 0]]}
