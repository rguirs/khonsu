"""core/spec.py: reading and checking the TOML experiment file (structure only)."""
import pytest

from khonsu.core.errors import SpecError
from khonsu.core.spec import load_spec

from conftest import VALID_SPEC


def problems_of(write_spec, text):
    """Load a spec that must be invalid and return its list of problems."""
    with pytest.raises(SpecError) as exc:
        load_spec(write_spec(text))
    return exc.value.problems


def test_valid_spec_is_parsed(write_spec, tmp_path):
    spec = load_spec(write_spec())
    assert spec.name == "smoke" and spec.seed == 42 and spec.run_id == "r1"
    assert [s.label for s in spec.steps] == ["generator", "method", "writer"]  # default = category
    assert spec.steps[0].component == "dummy.random_instance@1"
    assert spec.on_exists == "error" and spec.tags == [] and spec.plugins == []


def test_output_root_is_relative_to_the_project_root(write_spec, tmp_path):
    # the spec sits two folders below the marker; results still go to <project root>/results
    spec = load_spec(write_spec(name="sub/dir/spec.toml"))
    assert spec.output_root == (tmp_path / "results").resolve()


def test_spec_knows_its_project(write_spec, tmp_path):
    spec = load_spec(write_spec())
    assert spec.project.name == "test" and spec.project.root == tmp_path.resolve()


def test_missing_marker_is_reported_with_the_other_problems(tmp_path):
    path = tmp_path / "spec.toml"  # no write_spec: this folder has no *.khonsu
    path.write_text(VALID_SPEC.replace("seed = 42", "seed = -1"))
    with pytest.raises(SpecError) as exc:
        load_spec(path)
    problems = exc.value.problems
    assert any("no '*.khonsu' file found" in p for p in problems)
    assert "run.seed: must be >= 0" in problems


def test_missing_file(tmp_path):
    with pytest.raises(SpecError, match="file not found"):
        load_spec(tmp_path / "nope.toml")


def test_toml_syntax_error(write_spec):
    assert problems_of(write_spec, "schema = ")[0].startswith("TOML syntax error")


def test_schema_is_required(write_spec):
    text = VALID_SPEC.replace('schema = "khonsu_std"', "")
    assert problems_of(write_spec, text)[0].startswith("schema: required")


def test_unsupported_schema(write_spec):
    text = VALID_SPEC.replace('"khonsu_std"', '"other"')
    assert "unsupported 'other'" in problems_of(write_spec, text)[0]


def test_unknown_keys_are_reported_with_allowed_list(write_spec):
    text = VALID_SPEC.replace("seed = 42", "seed = 42\nseeds = 1")
    assert problems_of(write_spec, text) == ["run: unknown key 'seeds' (allowed: seed)"]


def test_required_sections_and_fields(write_spec):
    text = 'schema = "khonsu_std"\n'
    problems = problems_of(write_spec, text)
    assert any(p.endswith("experiment: required") for p in problems)
    assert any(p.endswith("run: required") for p in problems)
    assert any(p.endswith("steps: required") for p in problems)


@pytest.mark.parametrize("seed, msg", [("-1", "run.seed: must be >= 0"),
                                       ("true", "run.seed: expected int, got bool"),
                                       ('"42"', "run.seed: expected int, got str")])
def test_seed_validation(write_spec, seed, msg):
    assert msg in problems_of(write_spec, VALID_SPEC.replace("seed = 42", f"seed = {seed}"))


def test_component_must_pin_a_version(write_spec):
    text = VALID_SPEC.replace("dummy.random_assign@1", "dummy.random_assign")
    problems = problems_of(write_spec, text)
    assert problems == ["steps[1].component: 'dummy.random_assign' must pin a version, "
                        "e.g. 'dummy.random_assign@1'"]


def test_duplicate_labels(write_spec):
    text = VALID_SPEC + '\n[[steps]]\ncategory = "writer"\ncomponent = "dummy.json_writer@1"\n'
    assert "steps[3].label: 'writer' is used twice; set a distinct `label`" in problems_of(write_spec, text)


@pytest.mark.parametrize("old, new, msg", [
    ('name = "smoke"', 'name = "has space"', "experiment.name: use only"),
    ('run_id = "r1"', 'run_id = "a/b"', "output.run_id: use only"),
    ("[output]", '[output]\non_exists = "skip"', "output.on_exists: must be 'error' or 'overwrite'"),
])
def test_names_and_choices(write_spec, old, new, msg):
    assert any(p.startswith(msg) for p in problems_of(write_spec, VALID_SPEC.replace(old, new)))


def test_tags_and_plugins_must_be_strings(write_spec):
    text = VALID_SPEC.replace('purpose = "test"', 'purpose = "test"\ntags = ["a", 1]')
    text = text.replace('schema = "khonsu_std"', 'schema = "khonsu_std"\nplugins = [2]')
    problems = problems_of(write_spec, text)
    assert "experiment.tags[1]: expected str, got int" in problems
    assert "plugins[0]: expected str, got int" in problems


def test_empty_steps_list(write_spec):
    text = VALID_SPEC.split("[[steps]]")[0] + "steps = []\n"
    assert "steps: at least one [[steps]] entry is required" in problems_of(write_spec, text)


def test_several_problems_are_reported_together(write_spec):
    text = VALID_SPEC.replace("seed = 42", "seed = -1").replace("dummy.random_assign@1", "x")
    assert len(problems_of(write_spec, text)) == 2
