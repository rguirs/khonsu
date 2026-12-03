"""core/params.py: building a component's Params dataclass from TOML values."""
from dataclasses import dataclass, field

from khonsu.core.params import build_params, params_to_dict


@dataclass(frozen=True)
class P:
    n: int                      # required (no default)
    rate: float = 0.5
    name: str = "x"
    items: list = field(default_factory=list)

    def __post_init__(self):
        if self.n < 0:
            raise ValueError("n must be >= 0")


def test_valid_params_are_built():
    params, problems = build_params(P, {"n": 3, "name": "abc"}, "w")
    assert problems == []
    assert params == P(n=3, rate=0.5, name="abc", items=[])


def test_missing_required_parameter():
    params, problems = build_params(P, {}, "w")
    assert params is None
    assert problems == ["w.n: required parameter is missing"]


def test_bool_is_not_accepted_as_int():
    # In Python, True is an int subclass. KHONSU rejects it on purpose: `n = true` is a typo.
    _, problems = build_params(P, {"n": True}, "w")
    assert len(problems) == 1 and problems[0].startswith("w.n: expected")


def test_int_is_accepted_where_float_is_expected():
    # `rate = 1` in TOML is an int; requiring `1.0` would only annoy the user.
    params, problems = build_params(P, {"n": 1, "rate": 1}, "w")
    assert problems == [] and params.rate == 1


def test_bool_is_not_accepted_as_float():
    _, problems = build_params(P, {"n": 1, "rate": False}, "w")
    assert "w.rate: expected" in problems[0]


def test_wrong_outer_type_is_reported():
    _, problems = build_params(P, {"n": 1, "items": "a,b"}, "w")
    assert "w.items: expected" in problems[0]


def test_unknown_key_suggests_the_close_name():
    _, problems = build_params(P, {"n": 1, "rte": 0.1}, "w")
    assert problems == ["w.rte: unknown parameter (did you mean 'rate'?)"]


def test_unknown_key_without_close_match_has_no_hint():
    _, problems = build_params(P, {"n": 1, "zzzzzz": 0}, "w")
    assert problems == ["w.zzzzzz: unknown parameter"]


def test_all_problems_are_reported_together():
    # unknown key + missing required key + wrong type: three problems in one call
    _, problems = build_params(P, {"rte": 0.1, "name": 5}, "w")
    assert len(problems) == 3


def test_post_init_value_error_becomes_a_problem():
    params, problems = build_params(P, {"n": -1}, "w")
    assert params is None
    assert problems == ["w: n must be >= 0"]


def test_params_to_dict_roundtrip():
    params, _ = build_params(P, {"n": 2}, "w")
    assert params_to_dict(params) == {"n": 2, "rate": 0.5, "name": "x", "items": []}
