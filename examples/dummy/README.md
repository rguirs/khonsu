# Dummy example: fake instances -> fake methods -> fake solutions

A complete, tiny KHONSU project that uses only the built-in `dummy.*` components. It mirrors
the layout a real project (e.g. `nrp/`) should have, so you can copy it as a template.

```
examples/dummy/
  dummy.khonsu    project marker: every relative path in the specs starts here
  instances/      fake instance files (dummy.instance/v1 JSON)
    toy_small.json    5 nurses x 7 days x 3 shifts  (made by 00a_generate_small.toml)
    toy_medium.json  12 nurses x 14 days x 3 shifts (made by 00b_generate_medium.toml)
    toy_tight.json    4 nurses x 7 days x 2 shifts, written by hand: demand is high
  experiments/    one TOML file = one experiment
  results/        created by the runs (one folder per experiment / run_id)
  run_all.py      validate + run everything + print a comparison table
```

## Run it

```powershell
cd khonsu\examples\dummy                                # optional: any folder works
python run_all.py                                       # everything
khonsu validate experiments\99_broken_on_purpose.toml   # see the error messages
khonsu run --overwrite experiments\02_greedy_with_stats.toml
```

**Paths start at `dummy.khonsu`.** `path = "instances/toy_small.json"` and `root = "results"`
are relative to the folder holding the marker file, whatever folder the command runs from and
wherever the spec sits inside the project. If a file is not found, the error shows the absolute
path that was tried.

## The experiments

| Spec | Pipeline | What it shows |
|---|---|---|
| `00a/00b_generate_*` | generator -> instance_writer | how the instance files were created (regenerates them in `results/`) |
| `01_random_baseline` | reader -> random_assign -> json + csv writers | the basic read -> solve -> write chain |
| `02_greedy_with_stats` | reader -> greedy -> roster_summary -> 3 writers | a constructive heuristic, a `stats` step (category defined outside the core), several writers |
| `03_random_plus_local_search` | reader -> random_assign -> local_search -> writers | an improvement step replacing `solution` (expected UserWarning), a progress series in `run.log` |
| `04_tight_greedy` | reader -> greedy(max_working_days=5) -> csv writer | a non-zero objective |
| `99_broken_on_purpose` | - | validation messages, in two passes; nothing runs |

## Components used (all in `src/khonsu/components/`)

| Component | Category | File |
|---|---|---|
| `dummy.random_instance@1` | generator | `dummy.py` |
| `dummy.json_instance_reader@1` | reader | `dummy_io.py` |
| `dummy.random_assign@1` | method | `dummy.py` |
| `dummy.greedy_assign@1` | method | `dummy_methods.py` |
| `dummy.local_search@1` | method (improvement) | `dummy_methods.py` |
| `dummy.roster_summary@1` | stats | `dummy_stats.py` |
| `dummy.json_writer@1` | writer | `dummy.py` |
| `dummy.instance_writer@1`, `dummy.roster_csv_writer@1`, `dummy.stats_writer@1` | writer | `dummy_io.py` |
