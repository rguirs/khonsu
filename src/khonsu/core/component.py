"""The single base class every component derives from, whatever its category."""
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import ClassVar

from .contracts import Contract


class Component(ABC):
    """Subclass via a *category base* (see khonsu/categories/), then set:

    name      unique within its category, e.g. "dummy.random_assign"
    version   int >= 1, required; bump whenever behaviour changes; specs must reference "name@version"
    contract  what the component requires / provides
    Params    a dataclass with its parameters (defaults = optional params);
              validate ranges in __post_init__ by raising ValueError
    run()     receives ONLY the artifacts it declared in `requires`,
              returns a dict with EXACTLY the artifacts declared in `provides`
    """

    category: ClassVar[str]  # set once, by the category base class
    name: ClassVar[str]
    version: ClassVar[int]
    contract: ClassVar[Contract] = Contract()

    @dataclass(frozen=True)
    class Params:
        pass

    def __init__(self, params):
        self.params = params

    @abstractmethod
    def run(self, ctx, inputs: dict) -> dict:
        ...
