"""cli.py: commands and exit codes (0 ok, 1 invalid spec, 2 run failed)."""
from khonsu.cli import main

from conftest import VALID_SPEC
from test_runner import PLUGIN_SPEC, add_step


def test_list_shows_components(capsys):
    assert main(["list"]) == 0
    out = capsys.readouterr().out
    assert "dummy.greedy_assign@1" in out and "requires [" in out


def test_validate_ok(write_spec, capsys):
    assert main(["validate", str(write_spec())]) == 0
    assert capsys.readouterr().out.startswith("OK")


def test_validate_invalid_returns_1(write_spec, capsys):
    assert main(["validate", str(write_spec(VALID_SPEC.replace("seed = 42", "seed = -1")))]) == 1
    assert "INVALID" in capsys.readouterr().err


def test_validate_does_not_run_anything(write_spec, tmp_path):
    main(["validate", str(write_spec())])
    assert not (tmp_path / "results").exists()


def test_run_ok(write_spec, capsys, tmp_path):
    assert main(["run", str(write_spec())]) == 0
    assert "DONE" in capsys.readouterr().out
    assert (tmp_path / "results" / "smoke" / "r1" / "manifest.json").exists()


def test_run_failure_returns_2(write_spec, capsys):
    assert main(["run", str(write_spec(add_step(PLUGIN_SPEC, "testing", "test.crash@1")))]) == 2
    assert "FAILED" in capsys.readouterr().err


def test_rerun_without_overwrite_returns_1_and_with_overwrite_returns_0(write_spec):
    path = str(write_spec())
    assert main(["run", path]) == 0
    assert main(["run", path]) == 1
    assert main(["run", "--overwrite", path]) == 0


def test_several_specs_return_the_worst_code(write_spec):
    good = str(write_spec(name="good.toml"))
    bad = str(write_spec(VALID_SPEC.replace("@1", ""), name="bad.toml"))
    assert main(["validate", good, bad]) == 1
