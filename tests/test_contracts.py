"""core/contracts.py: Contract normalisation and the linear-pipeline chain check."""
import warnings

import pytest

from khonsu.core.contracts import Contract, check_chain

GEN = Contract(provides={"instance": "inst/v1"})
SOLVER = Contract(requires={"instance": "inst/v1"}, provides={"solution": "sol/v1"})


def test_string_requirement_is_normalised_to_a_frozenset():
    c = Contract(requires={"instance": "inst/v1"})
    assert c.requires == {"instance": frozenset({"inst/v1"})}


def test_set_requirement_accepts_any_listed_schema():
    c = Contract(requires={"instance": {"inst/v1", "inst/v2"}})
    assert check_chain([("gen", Contract(provides={"instance": "inst/v2"})), ("s", c)]) == []


def test_describe_lists_requires_and_provides():
    assert SOLVER.describe() == "requires [instance in ['inst/v1']]  provides [solution: sol/v1]"
    assert Contract().describe() == "requires [-]  provides [-]"


def test_valid_chain_has_no_problems():
    assert check_chain([("gen", GEN), ("solve", SOLVER)]) == []


def test_missing_artifact_is_reported():
    problems = check_chain([("solve", SOLVER)])
    assert problems == ["step 'solve' requires 'instance', but no earlier step provides it"]


def test_order_matters():
    # The provider must come BEFORE the consumer.
    assert check_chain([("solve", SOLVER), ("gen", GEN)]) != []


def test_wrong_schema_names_the_provider():
    problems = check_chain([("gen", Contract(provides={"instance": "inst/v9"})), ("solve", SOLVER)])
    assert len(problems) == 1
    assert "step 'gen' provides 'inst/v9'" in problems[0]


def test_every_problem_is_reported_not_just_the_first():
    writer = Contract(requires={"instance": "inst/v1", "solution": "sol/v1", "stats": "st/v1"})
    assert len(check_chain([("w", writer)])) == 3


def test_overwrite_warns_but_is_not_a_problem():
    improve = Contract(requires={"solution": "sol/v1"}, provides={"solution": "sol/v1"})
    with pytest.warns(UserWarning, match="overwrites 'solution'"):
        problems = check_chain([("gen", GEN), ("solve", SOLVER), ("improve", improve)])
    assert problems == []


def test_later_steps_see_the_most_recent_provider():
    convert = Contract(requires={"instance": "inst/v1"}, provides={"instance": "inst/v2"})
    needs_v2 = Contract(requires={"instance": "inst/v2"})
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        assert check_chain([("gen", GEN), ("convert", convert), ("use", needs_v2)]) == []
