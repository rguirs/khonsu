"""Example of a NEW CATEGORY ("stats") added without touching any existing file.

The category base and its first component live together here; in your own work the base
would go in khonsu/categories/stats.py (or in your plugin package). The registry learns the
category the moment the component registers.
"""
from dataclasses import dataclass

from khonsu import Component, Contract, register


class Stats(Component):
    category = "stats"


@register
class RosterSummary(Stats):
    """Counts of working shifts per nurse; provides a 'stats' artifact a writer could save."""
    name = "dummy.roster_summary"
    version = 1
    contract = Contract(requires={"solution": "dummy.solution/v1"}, provides={"stats": "dummy.stats/v1"})

    @dataclass(frozen=True)
    class Params:
        pass

    def run(self, ctx, inputs):
        roster = inputs["solution"]["roster"]
        per_nurse = [sum(1 for s in row if s) for row in roster]
        ctx.loud_metric("mean_shifts_per_nurse", sum(per_nurse) / len(per_nurse))
        return {"stats": {"shifts_per_nurse": per_nurse}}
