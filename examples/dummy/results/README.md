# results/

Created by the runs (`output.root = "results"` in every spec, relative to dummy.khonsu). Layout:

```
results/<experiment name>/<run_id>/
  spec.toml       exact copy of the spec that ran
  manifest.json   status, seed, identity hash, components + params, timings, output hashes
  metrics.json    latest value of every ctx.loud_metric, as "<step label>.<key>"
  run.log         messages; ctx.log_metric series are lines with "@{json}"
  outputs/        files written by the writer steps (result.json, roster.csv, stats.json, ...)
```

Everything here can be regenerated with `python run_all.py`; it does not need to be versioned.
