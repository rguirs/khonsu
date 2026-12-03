"""examples/dummy: every example spec stays valid and produces the documented results.

The example folder is copied to tmp_path first, so running it never writes into the repo.
"""
import json
import runpy
import shutil

import pytest

from khonsu.core.errors import SpecError
from khonsu.core.runner import plan, run
from khonsu.core.spec import load_spec

from conftest import EXAMPLES_DIR

GOOD_SPECS = sorted(p.name for p in (EXAMPLES_DIR / "experiments").glob("*.toml")
                    if not p.name.startswith("99_"))


@pytest.fixture
def example(tmp_path, monkeypatch):
    """A private copy of examples/dummy (without old results).

    The working directory is set to an unrelated folder on purpose: paths in the specs start
    at dummy.khonsu, so the examples must work from anywhere.
    """
    dest = tmp_path / "dummy"
    shutil.copytree(EXAMPLES_DIR, dest, ignore=shutil.ignore_patterns("results"))
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)
    return dest


def test_example_is_a_project():
    assert (EXAMPLES_DIR / "dummy.khonsu").is_file()


def metric(run_dir, key):
    return json.loads((run_dir / "metrics.json").read_text())[key]["value"]


@pytest.mark.parametrize("name", GOOD_SPECS)
def test_example_spec_is_valid(example, name, recwarn):
    # recwarn swallows the expected overwrite warning of spec 03 (plan() forces "always",
    # so warnings.simplefilter("ignore") would not silence it).
    plan(load_spec(example / "experiments" / name))


def test_broken_example_is_invalid(example):
    with pytest.raises(SpecError) as exc:
        plan(load_spec(example / "experiments" / "99_broken_on_purpose.toml"))
    assert len(exc.value.problems) == 3  # pass 1: 'sead', missing seed, unpinned component


@pytest.mark.parametrize("spec, instance", [("00a_generate_small.toml", "toy_small.json"),
                                            ("00b_generate_medium.toml", "toy_medium.json")])
def test_generators_reproduce_the_committed_instances(example, spec, instance):
    # If this fails, the generator (or Python's random) changed and the instances are stale.
    run_dir = run(example / "experiments" / spec)
    produced = (run_dir / "outputs" / instance).read_text()
    assert produced == (example / "instances" / instance).read_text()


def test_random_baseline(example):
    run_dir = run(example / "experiments" / "01_random_baseline.toml")
    assert {p.name for p in (run_dir / "outputs").iterdir()} == {"result.json", "roster.csv"}


def test_greedy_covers_the_small_instance(example):
    run_dir = run(example / "experiments" / "02_greedy_with_stats.toml")
    assert metric(run_dir, "solve.unmet_demand") == 0
    assert (run_dir / "outputs" / "stats.json").exists()


def test_local_search_improves_the_random_solution(example):
    with pytest.warns(UserWarning, match="overwrites 'solution'"):
        run_dir = run(example / "experiments" / "03_random_plus_local_search.toml")
    start, end = metric(run_dir, "improve.objective_start"), metric(run_dir, "improve.objective_end")
    assert start == metric(run_dir, "construct.unmet_demand")
    assert end < start
    series = [line for line in (run_dir / "run.log").read_text().splitlines() if " @{" in line]
    assert len(series) == 10  # 500 iterations, one record every 50


def test_tight_instance_leaves_unmet_demand(example):
    run_dir = run(example / "experiments" / "04_tight_greedy.toml")
    assert metric(run_dir, "solve.unmet_demand") == 3


def test_run_all_script(example, capsys, recwarn):
    assert runpy.run_path(str(example / "run_all.py"))["main"]() == 0
    assert "all good" in capsys.readouterr().out
    assert len(list((example / "results").glob("*/*/manifest.json"))) == 4
