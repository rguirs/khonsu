"""Dummy I/O: read fake instances from files and write fake instances/solutions to files.

Registered components:
    dummy.json_instance_reader@1  reads a dummy.instance/v1 JSON file (instances/*.json)
    dummy.instance_writer@1       writes the current instance as JSON (to create instance files)
    dummy.roster_csv_writer@1     writes the roster as a CSV table (nurse x day)
    dummy.stats_writer@1          writes the 'stats' artifact (from dummy.roster_summary) as JSON

Instance format (dummy.instance/v1):
    {"n_nurses": 5, "n_days": 7, "n_shifts": 3,
     "demand": [[d0s0, d0s1, d0s2], ...]}     # n_days rows, n_shifts ints >= 0 per row

Paths given to the reader are relative to the PROJECT ROOT, the folder that holds the
`<name>.khonsu` marker (see core/project.py); for the example that is examples/dummy/.
"""
import csv
import json
from dataclasses import dataclass

from khonsu import Contract, Reader, Writer, register

from .dummy import INSTANCE, SOLUTION

STATS = "dummy.stats/v1"


def _is_int(value) -> bool:
    """True for real ints only (JSON `true` is parsed as a bool, which is an int subclass)."""
    return isinstance(value, int) and not isinstance(value, bool)


def check_instance(data) -> list[str]:
    """Return every problem found in a dummy.instance/v1 dict (empty list = valid)."""
    if not isinstance(data, dict):
        return [f"instance must be a JSON object, got {type(data).__name__}"]
    problems = []
    for key in ("n_nurses", "n_days", "n_shifts"):
        if key not in data:
            problems.append(f"'{key}' is missing")
        elif not _is_int(data[key]) or data[key] < 1:
            problems.append(f"'{key}' must be an int >= 1, got {data[key]!r}")
    if "demand" not in data:
        problems.append("'demand' is missing")
    if problems:
        return problems  # the shape checks below need the sizes above

    demand = data["demand"]
    if not isinstance(demand, list) or len(demand) != data["n_days"]:
        return [f"'demand' must be a list with n_days={data['n_days']} rows"]
    for d, row in enumerate(demand):
        if not isinstance(row, list) or len(row) != data["n_shifts"]:
            problems.append(f"demand[{d}] must be a list with n_shifts={data['n_shifts']} values")
            continue
        for s, value in enumerate(row):
            if not _is_int(value) or value < 0:
                problems.append(f"demand[{d}][{s}] must be an int >= 0, got {value!r}")
    unknown = set(data) - {"n_nurses", "n_days", "n_shifts", "demand"}
    if unknown:
        problems.append(f"unknown keys: {sorted(unknown)}")
    return problems


@register
class JsonInstanceReader(Reader):
    """Reads a fake instance (dummy.instance/v1) from a JSON file."""
    name = "dummy.json_instance_reader"
    version = 1
    contract = Contract(provides={"instance": INSTANCE})

    @dataclass(frozen=True)
    class Params:
        path: str  # required; relative to the project root (folder of <name>.khonsu)

        def __post_init__(self):
            if not self.path.lower().endswith(".json"):
                raise ValueError(f"path must point to a .json file, got '{self.path}'")

    def run(self, ctx, inputs):
        path = ctx.resolve_path(self.params.path)  # never Path(...): see RunContext.resolve_path
        if not path.is_file():
            raise FileNotFoundError(f"instance file not found: {path}")
        data = json.loads(path.read_text(encoding="utf-8"))
        problems = check_instance(data)
        if problems:
            raise ValueError(f"{path}: invalid dummy instance: " + "; ".join(problems))
        ctx.log.info("read %s: %d nurses, %d days, %d shifts",
                     path.name, data["n_nurses"], data["n_days"], data["n_shifts"])
        ctx.loud_metric("total_demand", sum(sum(row) for row in data["demand"]))
        return {"instance": data}


@register
class InstanceWriter(Writer):
    """Writes the current instance to a JSON file readable by dummy.json_instance_reader."""
    name = "dummy.instance_writer"
    version = 1
    contract = Contract(requires={"instance": INSTANCE})

    @dataclass(frozen=True)
    class Params:
        filename: str = "instance.json"

    def run(self, ctx, inputs):
        path = ctx.output_dir / self.params.filename
        path.write_text(json.dumps(inputs["instance"], indent=2), encoding="utf-8")
        return {}


@register
class RosterCsvWriter(Writer):
    """Writes the roster as CSV: one row per nurse, one column per day, cell = shift (0 = off)."""
    name = "dummy.roster_csv_writer"
    version = 1
    contract = Contract(requires={"solution": SOLUTION})

    @dataclass(frozen=True)
    class Params:
        filename: str = "roster.csv"

    def run(self, ctx, inputs):
        roster = inputs["solution"]["roster"]
        n_days = len(roster[0]) if roster else 0
        path = ctx.output_dir / self.params.filename
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["nurse"] + [f"day{d}" for d in range(n_days)])
            for n, row in enumerate(roster):
                w.writerow([f"nurse{n}"] + row)
        return {}


@register
class StatsWriter(Writer):
    """Writes the 'stats' artifact produced by dummy.roster_summary to a JSON file."""
    name = "dummy.stats_writer"
    version = 1
    contract = Contract(requires={"stats": STATS})

    @dataclass(frozen=True)
    class Params:
        filename: str = "stats.json"

    def run(self, ctx, inputs):
        path = ctx.output_dir / self.params.filename
        path.write_text(json.dumps(inputs["stats"], indent=2), encoding="utf-8")
        return {}
