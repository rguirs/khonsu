"""core/project.py: finding the project root (the folder of <name>.khonsu)."""
from khonsu.core.project import find_project


def marker(folder, name="p", text="# marker\n"):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{name}.khonsu").write_text(text, encoding="utf-8")


def test_marker_in_the_same_folder(tmp_path):
    marker(tmp_path, "nrp")
    project, problems = find_project(tmp_path)
    assert problems == []
    assert project.name == "nrp" and project.root == tmp_path.resolve()


def test_marker_found_by_walking_up(tmp_path):
    marker(tmp_path, "nrp")
    deep = tmp_path / "experiments" / "2026" / "batch1"
    deep.mkdir(parents=True)
    assert find_project(deep)[0].root == tmp_path.resolve()


def test_sibling_projects_find_their_own_marker(tmp_path):
    # masters_codes/nrp/nrp.khonsu and masters_codes/nrpfairness/nrpfairness.khonsu
    marker(tmp_path / "nrp", "nrp")
    marker(tmp_path / "nrpfairness", "nrpfairness")
    (tmp_path / "nrpfairness" / "experiments").mkdir()
    assert find_project(tmp_path / "nrp")[0].name == "nrp"
    assert find_project(tmp_path / "nrpfairness" / "experiments")[0].name == "nrpfairness"


def test_nearest_marker_wins_when_projects_are_nested(tmp_path):
    marker(tmp_path, "outer")
    marker(tmp_path / "inner", "inner")
    assert find_project(tmp_path / "inner")[0].name == "inner"
    assert find_project(tmp_path)[0].name == "outer"


def test_no_marker(tmp_path):
    project, problems = find_project(tmp_path)
    assert project is None
    assert "no '*.khonsu' file found" in problems[0] and "create '<project name>.khonsu'" in problems[0]


def test_two_markers_in_one_folder_is_an_error(tmp_path):
    marker(tmp_path, "a")
    marker(tmp_path, "b")
    project, problems = find_project(tmp_path)
    assert project is None and "several marker files (a.khonsu, b.khonsu)" in problems[0]


def test_marker_needs_a_name(tmp_path):
    marker(tmp_path, "")  # a file called just ".khonsu"
    project, problems = find_project(tmp_path)
    assert project is None and "needs a name" in problems[0]


def test_marker_must_be_valid_toml(tmp_path):
    marker(tmp_path, text="this is not toml")
    assert "TOML syntax error" in find_project(tmp_path)[1][0]


def test_marker_settings_are_not_supported_yet(tmp_path):
    marker(tmp_path, text='plugins = ["x"]\n')
    assert "unknown key 'plugins'" in find_project(tmp_path)[1][0]


def test_a_folder_named_like_a_marker_is_ignored(tmp_path):
    (tmp_path / "weird.khonsu").mkdir()  # a directory, not a file
    marker(tmp_path.parent / tmp_path.name, "real")
    assert find_project(tmp_path)[0].name == "real"
