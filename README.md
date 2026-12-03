# KHONSU

A small framework for reproducible computational experiments. One TOML file is one experiment.
It uses only the standard library and needs Python >= 3.11.

```bash
pip install -e .                      # or: export PYTHONPATH=src and use `python -m khonsu`
khonsu list                           # registered components, by category, with contracts

cd examples/dummy                     # the runnable example (any folder works; see section 3.1)
khonsu validate experiments/*.toml    # parse + resolve + compatibility check, runs nothing
khonsu run experiments/01_random_baseline.toml
khonsu run --overwrite experiments/01_random_baseline.toml  # replace an existing run folder
python run_all.py                     # validate + run all examples + comparison table
```

**Requirements.** Python >= 3.11 (for `tomllib`) and nothing else. On an older Python,
`import khonsu` stops with a message saying so. On a cluster, check `python3 --version` on
the node that will run the job (often after `module load python/3.11` or similar), not only on
the login node.

Real experiment specs live in the projects that use KHONSU (e.g. `nrp/experiments/`). Each
project marks its root folder with a `<project name>.khonsu` file, and every relative path in
its specs starts there (section 3.1). A complete runnable example ships with the package in
`examples/dummy/` (fake instances -> fake methods -> fake solutions); see its README.

Exit codes: 0 = ok, 1 = invalid spec or incompatible combination, 2 = a component failed while running.

## 1. Folder structure

```
src/khonsu/
  core/                 the engine; knows no category by name
    component.py        Component ABC: category, name, version, contract, Params, run()
    contracts.py        Contract(requires, provides) + check_chain()
    registry.py         Registry keyed by (category, name, version); plugin loading
    params.py           strict Params construction from TOML (unknown/missing/wrong type)
    spec.py             TOML -> ExperimentSpec; `schema` picks the parser (SUPPORTED_SCHEMAS)
    project.py          finds the project root: the nearest `<name>.khonsu` above a spec
    context.py          RunContext: seeded rng streams, output dir, resolve_path, logger, metrics
    runner.py           plan() = all checks before running; run() = execute + persist
    errors.py           exceptions that carry every problem found, not just the first
  categories/           one tiny file per category: Generator, Reader, Method, Writer
  components/           built-in components; every module here is imported automatically
    dummy.py            stub generator, heuristic and JSON writer
    dummy_io.py         stub JSON instance reader + instance/CSV/stats writers
    dummy_methods.py    stub greedy heuristic + local search (an improvement step)
    dummy_stats.py      a NEW category ("stats") defined entirely in this one file
  cli.py                the only module that prints

examples/dummy/         runnable example project (instances/, experiments/, results/, run_all.py)
tests/                  pytest suite (see "Tests" below)

(in a project using KHONSU)
experiments/            *.toml specs
results/<name>/<run_id>/  created by runs
```

**Why the structure supports new categories.** The core never lists categories. A category
is a string on a base class (`category = "stats"`). The registry learns it when the first
component of that category registers. The spec refers to it by name (`category = "stats"`).
The runner treats every step the same way: give it the artifacts it requires, take the
artifacts it provides. So adding a category means adding one new file and editing none.
`components/dummy_stats.py` shows this: `examples/dummy/experiments/02_greedy_with_stats.toml`
uses it and no file in `core/` mentions "stats".

**Why the pipeline is a list of steps instead of fixed slots.** Fixed slots
(reader → solver → writer) would force a change to the core for every new category. With
`[[steps]]`, a validator, a converter or a second improvement method is simply another entry,
and contracts decide whether the order makes sense.

## 2. Core abstractions

```python
from dataclasses import dataclass
from khonsu import Method, Contract, register

@register
class Tabu(Method):                      # category comes from the base class
    """One-line description shown in `khonsu list`."""
    name = "thesis.tabu"
    version = 1                          # required, int >= 1; bump when behaviour changes; specs MUST pin @1
    contract = Contract(
        requires={"instance": {"nrp.instance/v1", "nrp.instance/v2"}},   # any of these
        provides={"solution": "nrp.solution/v1"},
    )

    @dataclass(frozen=True)
    class Params:
        iterations: int = 1000           # no default = required in the spec
        def __post_init__(self):
            if self.iterations < 1: raise ValueError("iterations must be >= 1")

    def run(self, ctx, inputs):          # inputs holds ONLY the declared requirements
        rng = ctx.rng("search")          # never the global `random`
        ctx.loud_metric("best", 0)       # latest value -> metrics.json
        ctx.log_metric("best", 0)        # every value -> '@{json}' line in run.log
        return {"solution": ...}         # must match `provides` exactly
```

**Contracts.** Steps exchange named artifacts (`instance`, `solution`, `stats`, ...). Each
artifact carries a schema id string (`name/vN`) that stands for its format and version. Before
anything runs, `check_chain` walks the steps in order and reports every requirement that is
missing or has the wrong schema:

```
step 'method' requires 'instance' with schema ['nrp.instance/v2'],
but step 'generator' provides 'nrp.instance/v1'
```

Schema ids are strings rather than Python classes, so a reader and a solver in different
modules agree on a format without importing each other. If you add a new input format, give it
a new schema id. Solvers that can't handle it then fail at validation instead of producing
wrong output silently. You can either add the id to a solver's `requires` or add a converter
step.

**Linear pipeline.** Steps run in the given order and each artifact name has one current value.
If a later step provides an artifact that an earlier step already provided (e.g. construct →
improve), the later value replaces it for every following step, and only the most recent
provider is checked. Each such overwrite emits a `UserWarning` (shown, but it never blocks the
run). Branches or parallel providers of the same artifact are not modelled.

The runner also enforces two things at run time: a component receives only the artifacts it
declared, and it must return exactly the artifacts it declared.

## 3. Experiment spec (schema "khonsu_std")

```toml
schema = "khonsu_std"              # required, checked first; selects the spec format
plugins = ["thesis.components"]     # optional: your modules that register components

[experiment]                        # metadata; not part of the run identity
name = "dummy-baseline"             # letters, digits, _ . -
purpose = "Why this run exists"     # required
description = ""
tags = []

[run]
seed = 42                           # required, int >= 0

[output]
root = "results"                    # relative to the project root (default "results")
run_id = "baseline"                 # optional; default s<seed>-<hash>
on_exists = "error"                 # error | overwrite

[[steps]]                           # instance source: generator or reader
category = "generator"
component = "dummy.random_instance@1"   # version is mandatory: "name@N"
label = "instance"                  # optional; default = category (must be unique)
[steps.params]
n_nurses = 6

[[steps]]
category = "method"
component = "dummy.random_assign@1"

[[steps]]                           # output format = writer step(s)
category = "writer"
component = "dummy.json_writer@1"
```

Validation reports everything it finds together: missing/unsupported `schema`, unknown keys,
missing required values, unpinned components (no `@N`), unknown categories/components/versions,
bad params ("did you mean"), incompatible chains, and a missing or invalid project marker. See
`examples/dummy/experiments/99_broken_on_purpose.toml`. Validation runs in two passes: file
structure first (spec.py), then components, params and contracts (runner.plan); the second
pass only runs once the first is clean.

### 3.1 Projects and paths

A **project** is a folder with one marker file named `<project name>.khonsu` (for example
`nrp/nrp.khonsu`). Every relative path in the project's specs starts at that folder:

* `output.root` (results), resolved by KHONSU;
* input files named in params (`path`, `read_model`, ...), resolved by the component with
  `ctx.resolve_path(...)`.

```
masters_codes/
  khonsu/                      the framework (installed with pip; its location does not matter)
  nrp/
    nrp.khonsu                 marker: root of project "nrp"
    instances/curtois/txt/Instance1.txt
    experiments/00.0_local_validation/
      01_build_lp.toml         path = "instances/curtois/txt/Instance1.txt"
                               root = "experiments/00.0_local_validation/results"
      results/01_build_lp/build/   the run folder: <root>/<experiment.name>/<run_id>/
  nrpfairness/
    nrpfairness.khonsu         another project, with its own instances/ and results/
```

**How a spec finds its marker.** KHONSU starts at the folder of the experiment file and walks
up; the first folder with a `*.khonsu` file is the project root. Python code is not involved,
so a project that uses components from another one (`plugins = ["nrp.components"]` inside
`nrpfairness`) still resolves paths against its *own* root. Consequences:

* the command can run from any folder, and a spec can move anywhere inside its project;
* sibling projects never see each other's marker, and in nested projects the nearest wins;
* two markers in one folder, no marker at all, or an invalid marker stop validation.

**Where results go is written in each spec.** `output.root` names the parent folder (relative
to the project root, like every other path); inside it each run gets
`<experiment.name>/<run_id>/`. Two layouts work well:

* one results folder per campaign, `root = "experiments/<campaign>/results"` (used by `nrp`):
  results sit next to the specs that produced them, and experiment names only need to be
  unique inside the campaign;
* one folder for the whole project, `root = "results"`: then `experiment.name` must be unique
  in the whole project, because two experiments with the same name and `run_id` share a run
  folder (and `on_exists = "overwrite"` would delete the other one's results).

Write `root` in every spec even when it equals the default, so nobody has to know the default.

The marker is a TOML file. For now it holds only comments (any key is rejected); project
settings can be added to it later without a new file:

```toml
# Marks the root of the KHONSU project "nrp".
# Every relative path in this project's experiment files starts from THIS folder.
# Do not move, rename or delete this file.
```

The project name and root are recorded in `manifest.json`. **Never put absolute paths in a
spec:** params enter the identity hash, so `C:\Users\...` would give the same experiment a
different run folder on every machine.

Every spec field is type-checked, including `description` (str) and the entries of `tags` and
`plugins` (str). Params type checks are deliberately shallow: only the outer type is checked
(`int`, `float`, `str`, `bool`, `list`, `dict`), so `list[str]` accepts any list. Anything finer
is optional and left to a component's own `__post_init__`.

## 4. What a run produces

```
results/<name>/<run_id>/
  spec.toml        byte-for-byte copy of the experiment file
  manifest.json    status (running/ok/failed + error), seed, identity hash, exact
                   name@version + resolved params + contract per step, timings,
                   environment (KHONSU version, Python, platform), git commit of the
                   spec's repository ({"commit", "dirty"} or null), SHA-256 of every
                   output file
  metrics.json     latest value per "<label>.<key>" from ctx.loud_metric,
                   stored as {"value": ..., "iter": n} (deterministic)
  run.log          messages + one line per step with duration and metrics;
                   ctx.log_metric records are lines starting with "@" followed by
                   JSON {t, s(step), k(key), i(iter), v(value)}
  outputs/         whatever writers produce
```

**Reproducibility.** Random streams come from `SHA-256(seed, step label, stream name)`, so
changing one step's randomness leaves the others unchanged. The default `run_id` hashes only
what determines the computation (seed, plugins, and per step: label, category, name, version, params), so the same
computation always lands in the same folder and reruns are refused unless you overwrite.
Equal output hashes in two manifests mean bit-identical results.

**Which code produced a result.** `environment.khonsu` is the KHONSU version and `git.commit`
the commit of the repository that holds the spec (normally your project, e.g. `nrp`).
`git.dirty = true` means tracked files had uncommitted changes when the run started, so the
commit alone does not describe the code that ran: commit before runs you intend to report.
Neither field enters the identity hash, so upgrading KHONSU does not move old run folders.

What this does not cover: Python's `random` may change between Python versions, and external
solvers (such as Gurobi with threads) can be non-deterministic. Pin those versions for results
you report.

## 5. Adding things

* **A new component** goes in a new module, decorated with `@register`. It must set
  `name`, an int `version >= 1` and a `contract`, and implement `run()`; otherwise
  registration fails at import time. Put it under
  `components/` (auto-imported) or in your own package, listed in `plugins = [...]`.
* **A new category:**
  ```python
  # categories/validator.py   (or inside your own package)
  from khonsu.core.component import Component
  class Validator(Component):
      category = "validator"
  ```
  Then write components that subclass it and use `category = "validator"` in a step. No
  existing file changes. (The re-export in `categories/__init__.py` is only for convenience.)
* **A new I/O format** is a `Reader` or `Writer` with its own schema id.
* **A component that reads a file named in its params** must open
  `ctx.resolve_path(self.params.path)`, never `Path(self.params.path)`: the first starts at the
  project root, the second at whatever folder the terminal happens to be in.
* **A new spec format:** write `_parse_<name>(data, path, text)` in `core/spec.py` and add it
  to `SUPPORTED_SCHEMAS`; specs select it with `schema = "<name>"`.

## 6. Adding component-level checks later (only a note, nothing to do now)

Right now the checks cover structure (spec, params, contract chain) plus the "returned what
it declared" check. If you later want checks on the *content* of artifacts, there are three
natural hooks. None needs changes to existing components:

1. **Optional `check(self, inputs)` method** on `Component`, with a no-op default. the runner
   would call it before `run()` for each step. Components that care override it.
2. **Validators as steps.** The new-category mechanism already supports this:
   `category = "validator"` steps that require an artifact, raise on bad content and provide
   nothing.
3. **Schema-level checks.** A small dict `{schema_id: check_function}` that the runner
   applies to every artifact it receives. A rule like "every `nrp.solution/v1` has one shift
   per nurse per day" would then live in one place.

## 7. Tests

```powershell
pip install -e ".[test]"      # once: installs pytest
python -m pytest              # whole suite (about 1 s)
python -m pytest tests/test_spec.py -v          # one file, one line per test
python -m pytest -k "local_search"              # only tests whose name matches
```

| File | Covers |
|---|---|
| `test_params.py` | strict Params building: types, unknown/missing keys, "did you mean" |
| `test_contracts.py` | Contract normalisation, `check_chain`, overwrite warnings |
| `test_registry.py` | registration rules, pinned lookups (each test uses its own `Registry()`) |
| `test_project.py` | finding the project root: walking up, sibling and nested projects, marker errors |
| `test_spec.py` | TOML structure checks, defaults, `output.root` relative to the project root |
| `test_context.py` | seeded rng streams (a fixed `derive_seed` value guards reproducibility), metrics, `resolve_path` |
| `test_runner.py` | `plan()` + `run()`: run folder layout, manifest, hashes, reruns, failures |
| `test_cli.py` | commands and exit codes 0 / 1 / 2 |
| `test_dummy_components.py` | each dummy component called directly |
| `test_examples.py` | every spec in `examples/dummy` stays valid and gives the documented results |

`tests/_fake_components.py` holds components that exist only for tests (one that crashes, one
that breaks its contract, one that records its inputs); specs load it with
`plugins = ["_fake_components"]`. Every test writes into pytest's temporary folder, never into
the repository.

## 8. Versioning rules

KHONSU is used by several people, so a result must always say which code produced it. Two
kinds of versions exist, and each has one rule:

* **Component version (`name@N`).** Bump `version` whenever the component's *results* can
  change: new algorithm logic, a changed default param, a different random stream, a fixed
  bug that alters output. Keep the old class if old specs must still run (`@1` and `@2` can
  coexist). Pure refactoring, comments and log messages do not need a bump.
* **KHONSU version (`src/khonsu/_version.py`, `MAJOR.MINOR.PATCH`).**
  PATCH for bug fixes that change no spec and no result; MINOR for additions that keep
  every existing spec valid (new components, new optional fields); MAJOR for changes that
  can break existing specs or change results. While the version is `0.x`, MINOR may break
  things: say so in `CHANGELOG.md`.

Every version change gets one entry in `CHANGELOG.md`, and `python -m pytest` must pass
before it is shared.

## 9. Sharing and updating

The KHONSU folder is meant to be its own git repository (`.gitignore` included). Lab members
install it once in their environment with `pip install -e <path to khonsu>`; `-e` means that a
`git pull` updates their installation without reinstalling. Projects such as `nrp` do not copy
KHONSU's code: they list their own components in `plugins = [...]`.

A project whose specs use `plugins = ["<package>.components"]` must be importable from any
folder too, otherwise `import` depends on the terminal's folder again. Install it once with
`pip install -e <path to the project>` in the same environment as KHONSU.
