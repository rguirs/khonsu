import sys

# KHONSU reads TOML with `tomllib` (standard library since Python 3.11). Without this check an
# older Python fails later with a confusing "No module named 'tomllib'".
if sys.version_info < (3, 11):
    raise ImportError(
        f"KHONSU needs Python >= 3.11, but this is Python {sys.version.split()[0]} "
        f"({sys.executable}). On a cluster, load a newer Python module first."
    )

from khonsu._version import __version__
from khonsu.categories import Generator, Method, Reader, Writer
from khonsu.core.component import Component
from khonsu.core.context import RunContext
from khonsu.core.contracts import Contract
from khonsu.core.registry import REGISTRY, register

__all__ = ["__version__", "Component", "Contract", "RunContext", "REGISTRY", "register",
           "Generator", "Reader", "Method", "Writer"]
