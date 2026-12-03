"""core/context.py: seeded random streams and metrics."""
import json
import logging
from pathlib import Path

from khonsu.core.context import SERIES_MARKER, derive_seed


def test_derive_seed_is_stable():
    # Hard-coded value: if this test breaks, every random number of every past run changes,
    # so old results can no longer be reproduced. Only update it on purpose.
    assert derive_seed(42, "solve", "default") == 11253852554695628545


def test_derive_seed_depends_on_every_part():
    base = derive_seed(42, "solve", "a")
    assert base != derive_seed(43, "solve", "a")
    assert base != derive_seed(42, "other", "a")
    assert base != derive_seed(42, "solve", "b")


def test_same_stream_gives_same_numbers(make_ctx):
    a = [make_ctx(seed=7).rng("x").random() for _ in range(2)]
    assert a[0] == a[1]


def test_streams_are_independent(make_ctx):
    ctx = make_ctx(seed=7)
    assert ctx.rng("x").random() != ctx.rng("y").random()


def test_steps_with_same_seed_get_different_numbers(make_ctx):
    assert make_ctx(seed=7, step="a").rng().random() != make_ctx(seed=7, step="b").rng().random()


def test_loud_metric_keeps_latest_value_and_counts_iterations(make_ctx):
    metrics = {}
    ctx = make_ctx(step="solve", metrics=metrics)
    ctx.loud_metric("best", 10)
    ctx.loud_metric("best", 7)
    ctx.loud_metric("other", 1)
    assert metrics == {"solve.best": {"value": 7, "iter": 1}, "solve.other": {"value": 1, "iter": 0}}


def test_log_metric_writes_marked_json_lines(make_ctx, caplog):
    ctx = make_ctx(step="solve")
    with caplog.at_level(logging.INFO, logger="khonsu.solve"):
        ctx.log_metric("best", 5)
        ctx.log_metric("best", 3)
    lines = [r.getMessage() for r in caplog.records]
    assert all(line.startswith(SERIES_MARKER) for line in lines)
    records = [json.loads(line[len(SERIES_MARKER):]) for line in lines]
    assert [(r["s"], r["k"], r["i"], r["v"]) for r in records] == [("solve", "best", 0, 5), ("solve", "best", 1, 3)]


def test_loud_and_log_metric_have_separate_counters(make_ctx, caplog):
    metrics = {}
    ctx = make_ctx(metrics=metrics)
    ctx.loud_metric("k", 1)
    ctx.loud_metric("k", 2)
    with caplog.at_level(logging.INFO):
        ctx.log_metric("k", 1)
    assert json.loads(caplog.records[0].getMessage()[1:])["i"] == 0


def test_resolve_path_is_relative_to_the_project_root(make_ctx, tmp_path):
    ctx = make_ctx(project_root=tmp_path)
    assert ctx.resolve_path("data/x.json") == (tmp_path / "data" / "x.json").resolve()


def test_resolve_path_keeps_absolute_paths(make_ctx, tmp_path):
    absolute = (tmp_path / "abs.json").resolve()
    assert make_ctx(project_root=tmp_path / "other").resolve_path(str(absolute)) == absolute


def test_resolve_path_without_project_uses_the_working_directory(make_ctx, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert make_ctx().resolve_path("x.json") == Path.cwd().resolve() / "x.json"
