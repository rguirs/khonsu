"""Dummy methods beyond random assignment: a constructive heuristic and an improvement step.

Registered components:
    dummy.greedy_assign@1  constructive: fills each day's demand shift by shift
    dummy.local_search@1   improvement: requires a solution and provides a better one
                           (the linear pipeline replaces the earlier 'solution')

Both are toys. They exist to show the shape of real methods: parameters, seeded random
streams, metrics (loud_metric for the summary, log_metric for progress series).
"""
from dataclasses import dataclass

from khonsu import Contract, Method, register

from .dummy import INSTANCE, SOLUTION


def unmet_demand(instance: dict, roster: list[list[int]]) -> int:
    """Total demand not covered by the roster (same objective as dummy.random_assign)."""
    unmet = 0
    for d in range(instance["n_days"]):
        for s in range(instance["n_shifts"]):
            covered = sum(1 for row in roster if row[d] == s + 1)
            unmet += max(0, instance["demand"][d][s] - covered)
    return unmet


@register
class GreedyAssign(Method):
    """Greedy: per day, assigns free nurses to each shift until its demand is met."""
    name = "dummy.greedy_assign"
    version = 1
    contract = Contract(requires={"instance": INSTANCE}, provides={"solution": SOLUTION})

    @dataclass(frozen=True)
    class Params:
        max_working_days: int = 0  # 0 = no limit; otherwise a nurse works at most this many days

        def __post_init__(self):
            if self.max_working_days < 0:
                raise ValueError("max_working_days must be >= 0 (0 = no limit)")

    def run(self, ctx, inputs):
        inst = inputs["instance"]
        n, limit = inst["n_nurses"], self.params.max_working_days
        roster = [[0] * inst["n_days"] for _ in range(n)]
        worked = [0] * n
        for d in range(inst["n_days"]):
            # Least-worked nurses first, so the workload is spread (ties by index: deterministic).
            free = sorted(range(n), key=lambda i: (worked[i], i))
            free = [i for i in free if limit == 0 or worked[i] < limit]
            for s in range(inst["n_shifts"]):
                for _ in range(inst["demand"][d][s]):
                    if not free:
                        break
                    nurse = free.pop(0)
                    roster[nurse][d] = s + 1
                    worked[nurse] += 1
        unmet = unmet_demand(inst, roster)
        ctx.loud_metric("unmet_demand", unmet)
        ctx.log.info("greedy: unmet demand = %d", unmet)
        return {"solution": {"roster": roster, "objective": unmet}}


@register
class LocalSearch(Method):
    """Random local search: change one nurse/day cell, keep the change if unmet demand does not grow."""
    name = "dummy.local_search"
    version = 1
    contract = Contract(
        requires={"instance": INSTANCE, "solution": SOLUTION},
        provides={"solution": SOLUTION},
    )

    @dataclass(frozen=True)
    class Params:
        iterations: int = 200
        log_every: int = 20  # one log_metric record every N iterations

        def __post_init__(self):
            if self.iterations < 0:
                raise ValueError("iterations must be >= 0")
            if self.log_every < 1:
                raise ValueError("log_every must be >= 1")

    def run(self, ctx, inputs):
        inst = inputs["instance"]
        roster = [row[:] for row in inputs["solution"]["roster"]]  # never mutate an input
        rng = ctx.rng("moves")
        current = unmet_demand(inst, roster)
        ctx.loud_metric("objective_start", current)
        accepted = 0
        for it in range(1, self.params.iterations + 1):
            nurse = rng.randrange(inst["n_nurses"])
            day = rng.randrange(inst["n_days"])
            old = roster[nurse][day]
            roster[nurse][day] = rng.randint(0, inst["n_shifts"])
            new = unmet_demand(inst, roster)
            if new <= current:
                current = new
                accepted += 1
            else:
                roster[nurse][day] = old  # undo
            if it % self.params.log_every == 0:
                ctx.log_metric("objective", current)
        ctx.loud_metric("objective_end", current)
        ctx.loud_metric("accepted_moves", accepted)
        return {"solution": {"roster": roster, "objective": current}}
