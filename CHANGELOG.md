# Changelog

One entry per KHONSU version (see "Versioning rules" in README.md). Newest first.

## 0.2.0 (2026-12-03): paths start at the project root

**Breaks existing specs** (see "Projects and paths" in README.md):

- A project is a folder with a `<project name>.khonsu` marker file (TOML, comments only for
  now). KHONSU finds it by walking up from the experiment file; specs without one are invalid.
- `output.root` is now relative to the project root (was: relative to the spec file).
- New `ctx.resolve_path(...)`: components open files named in their params relative to the
  project root (was: relative to the working directory). `dummy.json_instance_reader@1` uses it.
- `manifest.json` records the project name and root.

To update a project: add `<name>.khonsu` at its root, rewrite input paths and `output.root`
relative to that folder, and use `ctx.resolve_path` in readers.

## 0.1.0 (2026-12-03): first version shared with the lab

- Core: TOML experiment specs (`schema = "khonsu_std"`), component registry with pinned
  versions (`name@N`), contracts checked before running, strict params, seeded random
  streams, run folders with `spec.toml`, `manifest.json`, `metrics.json`, `run.log`.
- Manifest records the KHONSU version and the git commit (`dirty` flag) of the spec's repository.
- `import khonsu` on Python < 3.11 stops with a clear message.
- Dummy components: generator, JSON instance reader, random / greedy / local-search methods,
  roster statistics, JSON / CSV / instance / stats writers.
- `examples/dummy/`: runnable example project (instances, experiments, results, `run_all.py`).
- `tests/`: pytest suite for the core, the CLI, the dummy components and the examples.
