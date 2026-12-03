"""Exceptions. Validation errors carry *all* problems found, not just the first."""


class KhonsuError(Exception):
    """Base class: the CLI catches this and prints it without a traceback."""


class _ProblemList(KhonsuError):
    title = "Problems"

    def __init__(self, problems: list[str]):
        self.problems = problems
        super().__init__(self.title + ":\n" + "\n".join(f"  - {p}" for p in problems))


class SpecError(_ProblemList):
    title = "Invalid experiment spec"


class CompatibilityError(_ProblemList):
    title = "Incompatible component combination"


class RegistryError(KhonsuError):
    pass


class ComponentError(KhonsuError):
    """A component failed or broke its contract at run time."""
