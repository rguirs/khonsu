"""khonsu validate|run|list. The only module that prints. Exit codes: 0 ok, 1 invalid spec, 2 run failed."""
import argparse
import logging
import sys

from khonsu.core.errors import ComponentError, KhonsuError
from khonsu.core.registry import REGISTRY, load_builtin_components
from khonsu.core.runner import plan, run
from khonsu.core.spec import load_spec


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="khonsu")
    sub = ap.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("validate", help="parse + resolve + compatibility check; runs nothing")
    v.add_argument("specs", nargs="+")
    r = sub.add_parser("run", help="run one or more experiment specs")
    r.add_argument("specs", nargs="+")
    r.add_argument("--overwrite", action="store_true")
    sub.add_parser("list", help="list registered components")
    args = ap.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

    if args.cmd == "list":
        load_builtin_components()
        for cat, name, ver, cls in REGISTRY.all():
            doc = (cls.__doc__ or "").strip().splitlines()[0] if cls.__doc__ else ""
            print(f"{cat:<10} {name}@{ver:<3} {doc}\n{'':<11}{cls.contract.describe()}")
        return 0

    code = 0
    for path in args.specs:
        try:
            if args.cmd == "validate":
                plan(load_spec(path))
                print(f"OK      {path}")
            else:
                print(f"DONE    {path} -> {run(path, overwrite=args.overwrite)}")
        except ComponentError as exc:
            print(f"FAILED  {path}\n{exc}", file=sys.stderr)
            code = max(code, 2)
        except KhonsuError as exc:
            print(f"INVALID {path}\n{exc}", file=sys.stderr)
            code = max(code, 1)
    return code
