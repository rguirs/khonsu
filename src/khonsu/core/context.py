"""What a component receives at run time."""
import hashlib
import json
import logging
import random
from datetime import datetime, timezone
from pathlib import Path

def derive_seed(seed: int, *names: str) -> int:
    """Stable, independent sub-seed (does not depend on Python's hash randomisation)."""
    data = ":".join([str(seed), *names]).encode()
    return int.from_bytes(hashlib.sha256(data).digest()[:8], "big")


# Reserved prefix for structured series records in run.log.
SERIES_MARKER = "@"


class RunContext:
    def __init__(self, seed: int, step: str, output_dir: Path, metrics: dict,
                 project_root: Path | None = None):
        self.seed = seed
        self.step = step
        self.output_dir = output_dir
        self.project_root = project_root  # set by the runner; None when a component is used alone
        self.log = logging.getLogger(f"khonsu.{step}")
        self._metrics = metrics
        # key -> last iter used in this step, one counter per method: loud_metric and
        # log_metric write to different places (metrics.json vs run.log), so each numbers
        # its own calls and a key recorded with both starts at 0 in each.
        self._loud_iters: dict[str, int] = {}
        self._log_iters: dict[str, int] = {}

    def resolve_path(self, path: str | Path) -> Path:
        """Absolute path for a file named in the experiment (e.g. a reader's `path` param).

        Relative paths are relative to the project root (the folder of `<name>.khonsu`);
        absolute paths are returned unchanged. Components must use this instead of
        Path(param), so that a run does not depend on the folder the command started from.
        Outside a run (project_root is None) relative paths use the working directory.
        """
        p = Path(path)
        if p.is_absolute():
            return p
        base = self.project_root if self.project_root is not None else Path.cwd()
        return (base / p).resolve()

    def rng(self, stream: str = "default") -> random.Random:
        """Never use the global `random`; streams per (step, name) keep runs reproducible
        and make changes in one step leave the random numbers of others untouched."""
        return random.Random(derive_seed(self.seed, self.step, stream))

    @staticmethod
    def _next_iter(counters: dict[str, int], key: str) -> int:
        """First call for a key in `counters` returns 0; each later call adds 1."""
        last = counters.get(key)
        current = 0 if last is None else last + 1
        counters[key] = current
        return current

    def loud_metric(self, key: str, value):
        """Store the latest value for the run summary (metrics.json), with its iter."""
        self._metrics[f"{self.step}.{key}"] = {"value": value, "iter": self._next_iter(self._loud_iters, key)}

    def log_metric(self, key: str, value):
        """Write one timestamped, numbered record to run.log as SERIES_MARKER + JSON (one line).
        Unlike loud_metric, every call is kept, so it suits progress series."""
        record = {
            "t": datetime.now(timezone.utc).isoformat(), #timestamp
            "s": self.step, #step
            "k": key, #key
            "i": self._next_iter(self._log_iters, key), #iter
            "v": value, #value
        }
        # SERIES_MARKER tags structured lines so a reader can tell them from plain messages.
        self.log.info(SERIES_MARKER + json.dumps(record, default=str))
