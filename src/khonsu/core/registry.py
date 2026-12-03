"""Component registry.

Components are keyed by (category, name, version). Categories are NOT a fixed list in
this file: a category exists as soon as a component with that `category` is registered.
Adding a new category ("stats", "validator", ...) therefore means writing a new base class
and components in a new module; nothing here changes.
"""
import importlib
import inspect
import pkgutil

from .component import Component
from .contracts import Contract
from .errors import RegistryError


class Registry:
    def __init__(self):
        self._items: dict[tuple[str, str], dict[int, type]] = {}

    def register(self, cls):
        """Class decorator. Fails at import time if the class is incomplete."""
        problems = []
        if not (inspect.isclass(cls) and issubclass(cls, Component)):
            raise RegistryError(f"{cls!r} is not a Component subclass")

        for attr in ("category", "name"):
            if not isinstance(getattr(cls, attr, None), str):
                problems.append(f"missing class attribute '{attr}'")

        version = getattr(cls, "version", None)
        if not isinstance(version, int) or isinstance(version, bool) or version < 1:
            problems.append("'version' must be an int >= 1")

        if not isinstance(cls.contract, Contract):
            problems.append("'contract' must be a Contract")
        
        if inspect.isabstract(cls):
            problems.append("class is abstract (is run() implemented?)")
        
        if problems:
            raise RegistryError(f"cannot register {cls.__qualname__}: " + "; ".join(problems))

        versions = self._items.setdefault((cls.category, cls.name), {})
        existing = versions.get(cls.version)
        if existing is not None and existing is not cls:
            raise RegistryError(f"{cls.category}:{cls.name}@{cls.version} is registered twice")
        versions[cls.version] = cls
        return cls

    def categories(self) -> list[str]:
        return sorted({cat for cat, _ in self._items})

    def get(self, category: str, ref: str):
        """ref must be "name@N" (pinned). A bare "name" is rejected with the available versions."""
        name, _, ver = ref.partition("@")
        if category not in self.categories():
            raise RegistryError(f"unknown category '{category}' (known: {', '.join(self.categories())})")
        versions = self._items.get((category, name))
        if not versions:
            names = sorted(n for c, n in self._items if c == category)
            raise RegistryError(f"no {category} named '{name}' (available: {', '.join(names)})")
        if not ver:
            raise RegistryError(
                f"{category} '{name}' must pin a version, e.g. '{name}@{max(versions)}' "
                f"(available: {sorted(versions)})"
            )
        if not ver.isdecimal() or int(ver) not in versions:
            raise RegistryError(f"{category} '{name}' has no version '{ver}' (available: {sorted(versions)})")
        return versions[int(ver)]

    def all(self):
        for (cat, name), versions in sorted(self._items.items()):
            for ver, cls in sorted(versions.items()):
                yield cat, name, ver, cls


REGISTRY = Registry()
register = REGISTRY.register


def load_builtin_components():
    """Import every module in khonsu.components so its @register decorators run."""
    import khonsu.components as pkg
    for mod in pkgutil.iter_modules(pkg.__path__):
        importlib.import_module(f"{pkg.__name__}.{mod.name}")


def load_plugins(modules: list[str]) -> list[str]:
    problems = []
    for mod in modules:
        try:
            importlib.import_module(mod)
        except ImportError as exc:
            problems.append(f"plugins: cannot import '{mod}': {exc}")
    return problems
