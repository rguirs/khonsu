"""core/runner.py: plan() (all checks before running) and run() (execute + persist)."""
import hashlib
import json
import shutil
import subprocess

import pytest

from khonsu.core.errors import CompatibilityError, ComponentError, KhonsuError, SpecError
from khonsu.core.runner import plan, run
from khonsu.core.spec import load_spec

from conftest import VALID_SPEC

# Same as VALID_SPEC but loads the test-only components of _fake_components.py.
PLUGIN_SPEC = VALID_SPEC.replace('schema = "khonsu_std"', 'schema = "khonsu_std"\nplugins = ["_fake_components"]')


def add_step(text, category, component, label=None):
    extra = f'\n[[steps]]\ncategory = "{category}"\ncomponent = "{component}"\n'
    if label:
        extra += f'label = "{label}"\n'
    return text + extra


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


# --- plan --------------------------------------------------------------------------------

def test_plan_resolves_classes_and_params(write_spec):
    steps = plan(load_spec(write_spec()))
    assert [s.cls.name for s in steps] == ["dummy.random_instance", "dummy.random_assign", "dummy.json_writer"]
    assert steps[0].params.n_nurses == 5  # default value filled in


def test_plan_reports_registry_and_param_problems_together(write_spec):
    text = VALID_SPEC.replace("dummy.random_assign@1", "dummy.random_assign@9")
    text = text.replace('component = "dummy.random_instance@1"',
                        'component = "dummy.random_instance@1"\n[steps.params]\nn_nurse = 3')
    with pytest.raises(SpecError) as exc:
        plan(load_spec(write_spec(text)))
    problems = exc.value.problems
    assert any("has no version '9'" in p for p in problems)
    assert any("did you mean 'n_nurses'" in p for p in problems)
    # the solver did not resolve, so the writer now misses 'solution': reported in the same pass
    assert any(p.startswith("compatibility:") for p in problems)


def test_plan_compatibility_only_raises_compatibility_error(write_spec):
    text = add_step(VALID_SPEC, "writer", "dummy.stats_writer@1", label="stats_out")
    with pytest.raises(CompatibilityError, match="requires 'stats'"):
        plan(load_spec(write_spec(text)))


def test_plan_reports_missing_plugin(write_spec):
    text = VALID_SPEC.replace('schema = "khonsu_std"', 'schema = "khonsu_std"\nplugins = ["no_such_module"]')
    with pytest.raises(SpecError, match="cannot import 'no_such_module'"):
        plan(load_spec(write_spec(text)))


# --- run: happy path -----------------------------------------------------------------------

def test_run_creates_the_documented_layout(write_spec, tmp_path):
    run_dir = run(write_spec())
    assert run_dir == (tmp_path / "results" / "smoke" / "r1").resolve()
    for name in ("spec.toml", "manifest.json", "metrics.json", "run.log", "outputs/result.json"):
        assert (run_dir / name).is_file(), name
    assert (run_dir / "spec.toml").read_text() == VALID_SPEC  # byte-for-byte copy


def test_manifest_content(write_spec):
    run_dir = run(write_spec())
    m = read_json(run_dir / "manifest.json")
    assert m["status"] == "ok" and m["seed"] == 42 and "error" not in m
    assert [s["component"] for s in m["steps"]] == [
        "dummy.random_instance@1", "dummy.random_assign@1", "dummy.json_writer@1"]
    assert all("seconds" in s for s in m["steps"])
    assert m["steps"][1]["params"] == {"mode": "random", "off_probability": 0.3}


def test_manifest_output_hashes_match_the_files(write_spec):
    run_dir = run(write_spec())
    outputs = read_json(run_dir / "manifest.json")["outputs"]
    assert list(outputs) == ["outputs/result.json"]
    actual = hashlib.sha256((run_dir / "outputs/result.json").read_bytes()).hexdigest()
    assert outputs["outputs/result.json"] == actual


def test_metrics_are_saved_with_step_label(write_spec):
    metrics = read_json(run(write_spec()) / "metrics.json")
    assert set(metrics) == {"method.unmet_demand"}
    assert metrics["method.unmet_demand"]["iter"] == 0


def test_component_receives_only_declared_inputs(write_spec):
    # 'instance' and 'solution' both exist when this step runs; it declared only 'instance'.
    text = add_step(PLUGIN_SPEC, "testing", "test.record_inputs@1")
    run_dir = run(write_spec(text))
    assert read_json(run_dir / "outputs" / "inputs.json") == ["instance"]


# --- run: reproducibility ------------------------------------------------------------------

def test_same_spec_gives_identical_outputs(write_spec, make_project):
    make_project("a"), make_project("b")  # two projects, so the two runs do not collide
    a = run(write_spec(name="a/spec.toml"))
    b = run(write_spec(name="b/spec.toml"))
    ma, mb = read_json(a / "manifest.json"), read_json(b / "manifest.json")
    assert ma["identity_sha256"] == mb["identity_sha256"]
    assert ma["outputs"] == mb["outputs"]


def test_default_run_id_depends_on_seed_and_params_only(write_spec, make_project):
    for folder in "abc":
        make_project(folder)
    base = VALID_SPEC.replace('run_id = "r1"\n', "")
    d1 = run(write_spec(base, name="a/spec.toml"))
    meta = base.replace('purpose = "test"', 'purpose = "other text"\ntags = ["x"]')
    d2 = run(write_spec(meta, name="b/spec.toml"))
    d3 = run(write_spec(base.replace("seed = 42", "seed = 43"), name="c/spec.toml"))
    assert d1.name == d2.name            # metadata does not change the identity
    assert d1.name != d3.name            # the seed does
    assert d1.name.startswith("s42-")


# --- run: existing folder ------------------------------------------------------------------

def test_rerun_is_refused_without_overwrite(write_spec):
    path = write_spec()
    run(path)
    with pytest.raises(KhonsuError, match="already exists"):
        run(path)


def test_overwrite_argument_replaces_the_folder(write_spec):
    path = write_spec()
    run_dir = run(path)
    (run_dir / "outputs" / "stale.txt").write_text("old")
    assert run(path, overwrite=True) == run_dir
    assert not (run_dir / "outputs" / "stale.txt").exists()


def test_on_exists_overwrite_in_spec(write_spec):
    path = write_spec(VALID_SPEC.replace("[output]", '[output]\non_exists = "overwrite"'))
    run(path)
    run(path)  # no error


# --- run: failures -------------------------------------------------------------------------

def test_crashing_component_becomes_component_error(write_spec):
    text = add_step(PLUGIN_SPEC, "testing", "test.crash@1")
    with pytest.raises(ComponentError, match="RuntimeError: boom"):
        run(write_spec(text))


def test_failed_run_is_recorded_in_the_manifest(write_spec, tmp_path):
    text = add_step(PLUGIN_SPEC, "testing", "test.crash@1")
    with pytest.raises(ComponentError):
        run(write_spec(text))
    m = read_json(tmp_path / "results" / "smoke" / "r1" / "manifest.json")
    assert m["status"] == "failed" and "boom" in m["error"] and "finished" in m
    # steps before the crash still wrote their outputs, and they are hashed
    assert "outputs/result.json" in m["outputs"]


def test_component_breaking_its_contract(write_spec):
    text = add_step(PLUGIN_SPEC, "testing", "test.wrong_output@1")
    with pytest.raises(ComponentError, match=r"returned \[\] but its contract provides \['x'\]"):
        run(write_spec(text))


def test_invalid_spec_creates_no_folder(write_spec, tmp_path):
    with pytest.raises(SpecError):
        run(write_spec(VALID_SPEC.replace("@1", "@7")))
    assert not (tmp_path / "results").exists()


# --- run: provenance (which code produced this result?) -------------------------------------

def test_manifest_records_khonsu_version(write_spec):
    from khonsu import __version__
    m = read_json(run(write_spec()) / "manifest.json")
    assert m["environment"]["khonsu"] == __version__


def test_git_is_null_outside_a_repository(write_spec):
    m = read_json(run(write_spec()) / "manifest.json")
    assert m["git"] is None


@pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")
def test_git_commit_and_dirty_flag_are_recorded(write_spec, tmp_path):
    def git(*args):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args],
                       cwd=tmp_path, check=True, capture_output=True)

    path = write_spec(VALID_SPEC.replace("[output]", '[output]\non_exists = "overwrite"'))
    git("init")
    git("add", "spec.toml")
    git("commit", "-m", "spec")
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=tmp_path,
                            capture_output=True, text=True).stdout.strip()

    m = read_json(run(path) / "manifest.json")
    assert m["git"] == {"commit": commit, "dirty": False}  # results/ is untracked: still clean

    path.write_text(path.read_text() + "\n# edited after the commit\n")
    assert read_json(run(path) / "manifest.json")["git"]["dirty"] is True


# --- run: project root -----------------------------------------------------------------------

READER_SPEC = """\
schema = "khonsu_std"

[experiment]
name = "reads"
purpose = "test"

[run]
seed = 1

[[steps]]
category = "reader"
component = "dummy.json_instance_reader@1"
[steps.params]
path = "data/inst.json"

[[steps]]
category = "writer"
component = "dummy.instance_writer@1"
"""


def test_paths_start_at_the_marker_whatever_the_working_directory(
        write_spec, tmp_path, monkeypatch, small_instance):
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "inst.json").write_text(json.dumps(small_instance))
    spec = write_spec(READER_SPEC, name="experiments/deep/spec.toml")
    elsewhere = tmp_path / "somewhere_else"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)  # the terminal is NOT in the project

    run_dir = run(spec)
    assert run_dir.parent.parent == (tmp_path / "results").resolve()
    assert read_json(run_dir / "outputs" / "instance.json") == small_instance


def test_manifest_records_the_project(write_spec, tmp_path):
    m = read_json(run(write_spec()) / "manifest.json")
    assert m["project"] == {"name": "test", "root": str(tmp_path.resolve())}
