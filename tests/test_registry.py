"""core/registry.py: registration rules and lookups.

Every test uses its own Registry(), never the global REGISTRY: registering a test class there
would leak into other tests (and a second registration of the same name fails).
"""
from dataclasses import dataclass

import pytest

from khonsu.core.component import Component
from khonsu.core.contracts import Contract
from khonsu.core.errors import RegistryError
from khonsu.core.registry import REGISTRY, Registry, load_builtin_components, load_plugins


class Cat(Component):
    category = "cat"


def make(name="c", version=1, **extra):
    """Create a concrete component class on the fly."""
    attrs = {"name": name, "version": version, "run": lambda self, ctx, inputs: {}, **extra}
    return type(f"C_{name}_{version}", (Cat,), attrs)


def test_register_and_get():
    reg = Registry()
    cls = reg.register(make("a", 1))
    assert reg.get("cat", "a@1") is cls
    assert reg.categories() == ["cat"]


def test_register_returns_the_class_so_it_works_as_a_decorator():
    reg = Registry()
    cls = make()
    assert reg.register(cls) is cls


def test_rejects_non_component():
    with pytest.raises(RegistryError, match="not a Component subclass"):
        Registry().register(object)


@pytest.mark.parametrize("version", [0, -1, True, "1", None])
def test_rejects_bad_version(version):
    with pytest.raises(RegistryError, match="'version' must be an int >= 1"):
        Registry().register(make(version=version))


def test_rejects_missing_name():
    cls = type("NoName", (Cat,), {"version": 1, "run": lambda self, ctx, inputs: {}})
    with pytest.raises(RegistryError, match="missing class attribute 'name'"):
        Registry().register(cls)


def test_rejects_contract_that_is_not_a_contract():
    with pytest.raises(RegistryError, match="'contract' must be a Contract"):
        Registry().register(make(contract={"provides": {}}))


def test_rejects_abstract_class_without_run():
    cls = type("NoRun", (Cat,), {"name": "x", "version": 1})
    with pytest.raises(RegistryError, match="abstract"):
        Registry().register(cls)


def test_reports_all_problems_together():
    cls = type("Bad", (Cat,), {"version": 0, "contract": None})
    with pytest.raises(RegistryError) as exc:
        Registry().register(cls)
    msg = str(exc.value)
    assert "'name'" in msg and "'version'" in msg and "'contract'" in msg and "abstract" in msg


def test_same_name_and_version_twice_is_rejected():
    reg = Registry()
    reg.register(make("a", 1))
    with pytest.raises(RegistryError, match="registered twice"):
        reg.register(make("a", 1))


def test_registering_the_same_class_again_is_harmless():
    # Happens when a module is imported twice; it must not fail.
    reg = Registry()
    cls = make("a", 1)
    reg.register(cls)
    reg.register(cls)


def test_two_versions_of_the_same_name_coexist():
    reg = Registry()
    v1, v2 = reg.register(make("a", 1)), reg.register(make("a", 2))
    assert reg.get("cat", "a@1") is v1 and reg.get("cat", "a@2") is v2


def test_get_requires_a_pinned_version():
    reg = Registry()
    reg.register(make("a", 1))
    with pytest.raises(RegistryError, match="must pin a version, e.g. 'a@1'"):
        reg.get("cat", "a")


def test_get_unknown_category():
    reg = Registry()
    reg.register(make())
    with pytest.raises(RegistryError, match="unknown category 'nope'"):
        reg.get("nope", "c@1")


def test_get_unknown_name_lists_available():
    reg = Registry()
    reg.register(make("a"))
    with pytest.raises(RegistryError, match=r"no cat named 'b' \(available: a\)"):
        reg.get("cat", "b@1")


@pytest.mark.parametrize("ref", ["a@2", "a@x", "a@"])
def test_get_unknown_version(ref):
    reg = Registry()
    reg.register(make("a", 1))
    with pytest.raises(RegistryError):
        reg.get("cat", ref)


def test_all_is_sorted():
    reg = Registry()
    reg.register(make("b", 1))
    reg.register(make("a", 2))
    reg.register(make("a", 1))
    assert [(n, v) for _, n, v, _ in reg.all()] == [("a", 1), ("a", 2), ("b", 1)]


def test_builtin_components_are_loaded():
    load_builtin_components()
    names = {f"{n}@{v}" for _, n, v, _ in REGISTRY.all()}
    assert {"dummy.random_instance@1", "dummy.json_instance_reader@1", "dummy.greedy_assign@1",
            "dummy.local_search@1", "dummy.roster_summary@1"} <= names


def test_load_plugins_reports_missing_modules():
    problems = load_plugins(["this_module_does_not_exist"])
    assert len(problems) == 1 and "cannot import 'this_module_does_not_exist'" in problems[0]
