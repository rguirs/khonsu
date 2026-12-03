"""Run every dummy experiment and print a comparison table.

Usage (from any folder: paths in the specs are relative to dummy.khonsu, not to your terminal):
    python examples/dummy/run_all.py

What it does:
  1. validates every spec in experiments/ (99_broken_on_purpose.toml must FAIL validation);
  2. runs 01..04 with --overwrite (00a/00b only regenerate instances/, so they are skipped);
  3. reads each run's metrics.json and manifest.json and prints one line per run.
Exit code: 0 if everything behaved as expected, 1 otherwise.
"""
import json
import sys
from pathlib import Path

from khonsu.cli import main as khonsu

HERE = Path(__file__).resolve().parent
EXPERIMENTS = HERE / "experiments"
RESULTS = HERE / "results"

TO_RUN = [
    "01_random_baseline.toml",
    "02_greedy_with_stats.toml",
    "03_random_plus_local_search.toml",
    "04_tight_greedy.toml",
]
MUST_FAIL = "99_broken_on_purpose.toml"


def summary_rows():
    """One row per finished run: experiment, run_id, status, objective-like metrics."""
    rows = []
    for manifest_path in sorted(RESULTS.glob("*/*/manifest.json")):
        run_dir = manifest_path.parent
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        metrics = json.loads((run_dir / "metrics.json").read_text(encoding="utf-8"))
        shown = {k: v["value"] for k, v in metrics.items()
                 if k.endswith(("unmet_demand", "objective_end", "objective_start"))}
        rows.append((manifest["experiment"]["name"], run_dir.name, manifest["status"], shown))
    return rows


def main() -> int:
    ok = True

    print("== 1. validate ==")
    if khonsu(["validate", *[str(EXPERIMENTS / name) for name in TO_RUN]]) != 0:
        ok = False
    if khonsu(["validate", str(EXPERIMENTS / MUST_FAIL)]) != 1:
        print(f"!! {MUST_FAIL} was expected to be INVALID")
        ok = False

    print("\n== 2. run ==")
    if khonsu(["run", "--overwrite", *[str(EXPERIMENTS / name) for name in TO_RUN]]) != 0:
        ok = False

    print("\n== 3. summary ==")
    for name, run_id, status, shown in summary_rows():
        values = ", ".join(f"{k}={v}" for k, v in shown.items()) or "-"
        print(f"{name:<30} {run_id:<8} {status:<7} {values}")

    print("\nall good" if ok else "\nSOMETHING UNEXPECTED HAPPENED (see above)")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
