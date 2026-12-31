from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any, Mapping, Protocol


@dataclass(frozen=True)
class Action:
    name: str
    target: str
    parameters: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self):
        object.__setattr__(self, "parameters", MappingProxyType(dict(self.parameters)))


@dataclass(frozen=True)
class Decision:
    allowed: bool
    reasons: tuple[str, ...] = ()


class DecisionEngine(Protocol):
    def evaluate(self, action: Action, facts: Mapping[str, Any]) -> Decision: ...
