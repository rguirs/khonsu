"""Components that exist only for tests: they fail on purpose or record what they receive.

Loaded by specs with `plugins = ["_fake_components"]`. The module is imported once per test
session, so the @register calls below run once (no "registered twice" error).
"""
import json
from dataclasses import dataclass

from khonsu import Component, Contract, register


class Testing(Component):
    category = "testing"


@register
class Crash(Testing):
    """Always raises: the runner must turn this into a ComponentError."""
    name = "test.crash"
    version = 1

    def run(self, ctx, inputs):
        raise RuntimeError("boom")


@register
class WrongOutput(Testing):
    """Declares 'x' in provides but returns nothing: breaks its own contract."""
    name = "test.wrong_output"
    version = 1
    contract = Contract(provides={"x": "test.x/v1"})

    def run(self, ctx, inputs):
        return {}


@register
class RecordInputs(Testing):
    """Requires only 'instance' and saves the names of the artifacts it received."""
    name = "test.record_inputs"
    version = 1
    contract = Contract(requires={"instance": "dummy.instance/v1"})

    @dataclass(frozen=True)
    class Params:
        filename: str = "inputs.json"

    def run(self, ctx, inputs):
        (ctx.output_dir / self.params.filename).write_text(json.dumps(sorted(inputs)))
        return {}
