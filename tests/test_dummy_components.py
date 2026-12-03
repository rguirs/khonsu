"""The dummy components, called directly (without the runner)."""
import re

import csv
import json

import pytest

from khonsu.components.dummy import JsonWriter, RandomAssign, RandomInstance
from khonsu.components.dummy_io import (InstanceWriter, JsonInstanceReader, RosterCsvWriter,
                                        StatsWriter, check_instance)
from khonsu.components.dummy_methods import GreedyAssign, LocalSearch, unmet_demand
from khonsu.components.dummy_stats import RosterSummary
from khonsu.core.params import build_params


def solve(cls, ctx, inputs, **params):
    """Instantiate a component with params (validated like the runner does) and run it."""
    p, problems = build_params(cls.Params, params, "test")
    assert problems == []
    return cls(p).run(ctx, inputs)


# --- check_instance ------------------------------------------------------------------------

def test_check_instance_accepts_a_valid_instance(small_instance):
    assert check_instance(small_instance) == []


@pytest.mark.parametrize("change, expected", [
    ({"n_days": 0}, "'n_days' must be an int >= 1"),
    ({"n_nurses": True}, "'n_nurses' must be an int >= 1"),
    ({"demand": [[1, 1]]}, "'demand' must be a list with n_days=2 rows"),
    ({"demand": [[1, 1], [1]]}, "demand[1] must be a list with n_shifts=2 values"),
    ({"demand": [[1, -1], [0, 0]]}, "demand[0][1] must be an int >= 0"),
    ({"extra": 1}, "unknown keys: ['extra']"),
])
def test_check_instance_problems(small_instance, change, expected):
    problems = check_instance({**small_instance, **change})
    assert any(p.startswith(expected) for p in problems), problems


def test_check_instance_reports_all_missing_keys():
    assert len(check_instance({})) == 4


def test_check_instance_rejects_non_object():
    assert check_instance([1, 2]) == ["instance must be a JSON object, got list"]


# --- reader --------------------------------------------------------------------------------

def test_reader_reads_a_file(make_ctx, tmp_path, small_instance):
    (tmp_path / "inst.json").write_text(json.dumps(small_instance))
    metrics = {}
    ctx = make_ctx(step="read", metrics=metrics, project_root=tmp_path)  # paths start here
    out = solve(JsonInstanceReader, ctx, {}, path="inst.json")
    assert out == {"instance": small_instance}
    assert metrics["read.total_demand"]["value"] == 4


def test_reader_missing_file_shows_absolute_path(make_ctx, tmp_path):
    with pytest.raises(FileNotFoundError, match=re.escape(str(tmp_path))):
        solve(JsonInstanceReader, make_ctx(project_root=tmp_path), {}, path="nope.json")


def test_reader_invalid_content(make_ctx, tmp_path):
    (tmp_path / "bad.json").write_text('{"n_nurses": 0}')
    with pytest.raises(ValueError, match="invalid dummy instance"):
        solve(JsonInstanceReader, make_ctx(project_root=tmp_path), {}, path="bad.json")


def test_reader_params_require_json_extension():
    _, problems = build_params(JsonInstanceReader.Params, {"path": "x.txt"}, "p")
    assert problems == ["p: path must point to a .json file, got 'x.txt'"]


def test_reader_path_is_required():
    _, problems = build_params(JsonInstanceReader.Params, {}, "p")
    assert problems == ["p.path: required parameter is missing"]


# --- generator + instance writer + reader: a full roundtrip ---------------------------------

def test_generated_instance_is_valid_and_roundtrips(make_ctx, tmp_path):
    ctx = make_ctx(seed=3, project_root=tmp_path)
    inst = solve(RandomInstance, ctx, {}, n_nurses=4, n_days=5)["instance"]
    assert check_instance(inst) == []
    solve(InstanceWriter, ctx, {"instance": inst}, filename="i.json")  # -> tmp_path/outputs/
    assert solve(JsonInstanceReader, ctx, {}, path="outputs/i.json")["instance"] == inst


# --- methods -------------------------------------------------------------------------------

def test_random_assign_is_reproducible(make_ctx, small_instance):
    a = solve(RandomAssign, make_ctx(seed=5), {"instance": small_instance})
    b = solve(RandomAssign, make_ctx(seed=5), {"instance": small_instance})
    assert a == b


def test_random_assign_fixed_mode(make_ctx, small_instance):
    roster = solve(RandomAssign, make_ctx(), {"instance": small_instance}, mode="fixed")["solution"]["roster"]
    assert roster == [[1, 1]] * 3


def test_greedy_covers_demand_when_possible(make_ctx, small_instance):
    sol = solve(GreedyAssign, make_ctx(), {"instance": small_instance})["solution"]
    assert sol["objective"] == 0 == unmet_demand(small_instance, sol["roster"])


def test_greedy_respects_max_working_days(make_ctx, small_instance):
    sol = solve(GreedyAssign, make_ctx(), {"instance": small_instance}, max_working_days=1)["solution"]
    assert all(sum(1 for s in row if s) <= 1 for row in sol["roster"])
    assert sol["objective"] == 1  # 4 demanded, 3 nurses x 1 day


def test_greedy_rejects_negative_limit():
    _, problems = build_params(GreedyAssign.Params, {"max_working_days": -1}, "p")
    assert len(problems) == 1


def test_local_search_never_gets_worse(make_ctx, small_instance):
    start = {"roster": [[0, 0]] * 3, "objective": 4}
    metrics = {}
    sol = solve(LocalSearch, make_ctx(step="ls", metrics=metrics),
                {"instance": small_instance, "solution": start}, iterations=100)["solution"]
    assert sol["objective"] <= 4
    assert sol["objective"] == unmet_demand(small_instance, sol["roster"])
    assert metrics["ls.objective_end"]["value"] == sol["objective"]


def test_local_search_never_leaves_an_optimal_solution(make_ctx, small_instance):
    # Starting at objective 0, any accepted worsening move would show up here.
    # (Starting from an empty roster cannot catch that bug: from there no move makes it worse.)
    start = {"roster": [[1, 2], [2, 1], [0, 1]], "objective": 0}
    assert unmet_demand(small_instance, start["roster"]) == 0
    sol = solve(LocalSearch, make_ctx(), {"instance": small_instance, "solution": start}, iterations=200)
    assert sol["solution"]["objective"] == 0


def test_local_search_does_not_modify_its_input(make_ctx, small_instance):
    start = {"roster": [[0, 0], [0, 0], [0, 0]], "objective": 4}
    solve(LocalSearch, make_ctx(), {"instance": small_instance, "solution": start}, iterations=50)
    assert start["roster"] == [[0, 0], [0, 0], [0, 0]]


def test_local_search_with_zero_iterations_keeps_the_solution(make_ctx, small_instance):
    start = {"roster": [[1, 0], [2, 1], [0, 1]], "objective": 0}
    sol = solve(LocalSearch, make_ctx(), {"instance": small_instance, "solution": start}, iterations=0)
    assert sol["solution"]["roster"] == start["roster"]


# --- stats and writers ---------------------------------------------------------------------

def test_roster_summary(make_ctx):
    out = solve(RosterSummary, make_ctx(), {"solution": {"roster": [[1, 0, 2], [0, 0, 0]]}})
    assert out == {"stats": {"shifts_per_nurse": [2, 0]}}


def test_writers_create_their_files(make_ctx, small_instance):
    ctx = make_ctx()
    solution = {"roster": [[1, 0], [2, 1], [0, 1]], "objective": 0}
    assert solve(JsonWriter, ctx, {"instance": small_instance, "solution": solution}) == {}
    solve(RosterCsvWriter, ctx, {"solution": solution})
    solve(StatsWriter, ctx, {"stats": {"shifts_per_nurse": [1, 2, 1]}})

    assert json.loads((ctx.output_dir / "result.json").read_text())["solution"] == solution
    rows = list(csv.reader((ctx.output_dir / "roster.csv").open()))
    assert rows[0] == ["nurse", "day0", "day1"] and rows[2] == ["nurse1", "2", "1"]
    assert json.loads((ctx.output_dir / "stats.json").read_text()) == {"shifts_per_nurse": [1, 2, 1]}
