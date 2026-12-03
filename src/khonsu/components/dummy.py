"""Stub components that prove the pipeline end to end. No real algorithms.

Toy rostering problem: n_nurses x n_days, each cell gets a shift index (0 = off).
"""
import json
from dataclasses import dataclass

from khonsu import Contract, Generator, Method, Writer, register

INSTANCE = "dummy.instance/v1"
SOLUTION = "dummy.solution/v1"


@register
class RandomInstance(Generator):
    """Random toy instance: demand per day and shift."""
    name = "dummy.random_instance"
    version = 1
    contract = Contract(provides={"instance": INSTANCE})

    @dataclass(frozen=True)
    class Params:
        n_nurses: int = 5
        n_days: int = 7
        n_shifts: int = 3

        def __post_init__(self):
            if min(self.n_nurses, self.n_days, self.n_shifts) < 1:
                raise ValueError("n_nurses, n_days and n_shifts must be >= 1")

    def run(self, ctx, inputs):
        rng = ctx.rng("demand")
        p = self.params
        demand = [[rng.randint(0, p.n_nurses // p.n_shifts) for _ in range(p.n_shifts)] for _ in range(p.n_days)]
        return {"instance": {"n_nurses": p.n_nurses, "n_days": p.n_days, "n_shifts": p.n_shifts, "demand": demand}}


@register
class RandomAssign(Method):
    """Dummy heuristic: random shift per nurse/day (mode='random') or always shift 1 (mode='fixed')."""
    name = "dummy.random_assign"
    version = 1
    contract = Contract(requires={"instance": INSTANCE}, provides={"solution": SOLUTION})

    @dataclass(frozen=True)
    class Params:
        mode: str = "random"
        off_probability: float = 0.3

        def __post_init__(self):
            if self.mode not in ("random", "fixed"):
                raise ValueError("mode must be 'random' or 'fixed'")
            if not 0 <= self.off_probability <= 1:
                raise ValueError("off_probability must be in [0, 1]")

    def run(self, ctx, inputs):
        inst = inputs["instance"]
        rng = ctx.rng("assign")
        roster = []
        for _ in range(inst["n_nurses"]):
            row = []
            for _ in range(inst["n_days"]):
                if self.params.mode == "fixed":
                    row.append(1)
                else:
                    row.append(0 if rng.random() < self.params.off_probability else rng.randint(1, inst["n_shifts"]))
            roster.append(row)
        # A placeholder "objective": total unmet demand.
        unmet = 0
        for d in range(inst["n_days"]):
            for s in range(inst["n_shifts"]):
                covered = sum(1 for r in roster if r[d] == s + 1)
                unmet += max(0, inst["demand"][d][s] - covered)
        ctx.loud_metric("unmet_demand", unmet)
        ctx.log.info("unmet demand = %d", unmet)
        return {"solution": {"roster": roster, "objective": unmet}}


@register
class JsonWriter(Writer):
    """Writes instance + solution to one JSON file."""
    name = "dummy.json_writer"
    version = 1
    contract = Contract(requires={"instance": INSTANCE, "solution": SOLUTION})

    @dataclass(frozen=True)
    class Params:
        filename: str = "result.json"

    def run(self, ctx, inputs):
        path = ctx.output_dir / self.params.filename
        path.write_text(json.dumps(inputs, indent=2), encoding="utf-8")
        return {}
