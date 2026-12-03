"""Compatibility contracts.

Steps exchange named *artifacts* ("instance", "solution", "stats", ...). Each artifact
carries a *schema id* string such as "nrp.instance/v1": the format and version of the data.

A component declares:
  requires = {"instance": {"nrp.instance/v1", "nrp.instance/v2"}}   # any of these schemas
  provides = {"solution": "nrp.solution/v1"}

Schema ids are plain strings, so a reader and a solver in different modules can agree on a
format without importing each other. `check_chain` walks the steps in order and reports
every mismatch before anything runs.

Strategy: the chain is a LINEAR PIPELINE. Each artifact has one current value, and a
later step that provides an existing artifact replaces it from that point on.
"""
import warnings
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Contract:
    requires: dict = field(default_factory=dict)  # artifact -> set of accepted schema ids
    provides: dict = field(default_factory=dict)  # artifact -> schema id

    def __post_init__(self):
        # Allow requires={"instance": "x/v1"} as shorthand for {"instance": {"x/v1"}}.
        norm = {k: frozenset([v] if isinstance(v, str) else v) for k, v in self.requires.items()}
        object.__setattr__(self, "requires", norm)

    def describe(self) -> str:
        req = ", ".join(f"{k} in {sorted(v)}" for k, v in self.requires.items()) or "-"
        prov = ", ".join(f"{k}: {v}" for k, v in self.provides.items()) or "-"
        return f"requires [{req}]  provides [{prov}]"


def check_chain(steps: list[tuple[str, Contract]]) -> list[str]:
    """Check that every artifact a step requires is provided by an earlier step.

    Strategy: KHONSU assumes a LINEAR PIPELINE. Steps run one after another in the
    given order, and each artifact name has one current value. When a later step
    provides an artifact that an earlier step already provided, the later one
    replaces it for every step after that point. Only the most recent provider is
    checked. Each overwrite emits a UserWarning (it does not appear in the returned
    list, so it never blocks a run). Branches, parallel steps, or several providers
    meant to coexist are not modelled.

    Args:
        steps: (label, contract) pairs in execution order.

    Returns:
        A list of human-readable problem messages. An empty list means the chain is valid.
    """
    problems = []

    # Linear-pipeline strategy (see docstring): one current entry per artifact name.
    # Maps each artifact name to (schema_id, label_of_providing_step) for the most recent
    # step that provided it. A later provider overwrites an earlier one.
    provided_by_earlier_steps: dict[str, tuple[str, str]] = {}

    for step_label, step_contract in steps:
        # 1) Check what this step needs, against what earlier steps have provided so far.
        for artifact_name, accepted_schema_ids in step_contract.requires.items():
            if artifact_name not in provided_by_earlier_steps:
                # Nobody has produced this artifact yet.
                problems.append(
                    f"step '{step_label}' requires '{artifact_name}', but no earlier step provides it"
                )
                continue

            # Someone provided it, but the schema may not be one this step accepts.
            provided_schema_id, provider_label = provided_by_earlier_steps[artifact_name]
            if provided_schema_id not in accepted_schema_ids:
                problems.append(
                    f"step '{step_label}' requires '{artifact_name}' with schema "
                    f"{sorted(accepted_schema_ids)}, but step '{provider_label}' "
                    f"provides '{provided_schema_id}'"
                )

        # 2) Record what this step provides, so that later steps can see it.
        for artifact_name, schema_id in step_contract.provides.items():
            # 3) Warn if this overwrites an artifact an earlier step already provided.
            if artifact_name in provided_by_earlier_steps:
                previous_schema_id, previous_label = provided_by_earlier_steps[artifact_name]
                if previous_schema_id == schema_id:
                    detail = f"same schema '{schema_id}'"
                else:
                    detail = f"schema changes from '{previous_schema_id}' to '{schema_id}'"
                warnings.warn(
                    f"linear pipeline: step '{step_label}' overwrites '{artifact_name}' "
                    f"provided by step '{previous_label}' ({detail}); later steps will "
                    f"receive the new value",
                    UserWarning,
                    stacklevel=2,
                )
            provided_by_earlier_steps[artifact_name] = (schema_id, step_label)

    return problems
