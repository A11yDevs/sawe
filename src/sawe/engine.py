from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any, Callable, Mapping, Protocol, Sequence


@dataclass(frozen=True)
class Action:
    name: str
    target: str
    parameters: Mapping[str, Any] = field(default_factory=dict)
    basis: Mapping[str, Any] | None = None

    def __post_init__(self):
        object.__setattr__(self, "parameters", MappingProxyType(dict(self.parameters)))
        if self.basis is not None:
            object.__setattr__(self, "basis", MappingProxyType(dict(self.basis)))


@dataclass(frozen=True)
class Decision:
    allowed: bool
    reasons: tuple[str, ...] = ()


class DecisionEngine(Protocol):
    def evaluate(self, action: Action, facts: Mapping[str, Any]) -> Decision: ...


@dataclass(frozen=True)
class Capability:
    observe: Callable[[Action], Mapping[str, Any]]
    execute: Callable[[Action], Mapping[str, Any]]
    # What the last check has to tell whoever asked, each ``{"stage", "text"}``: that of ``observe`` (``observation``), or the
    # one that ``execute`` made right before its effect (``start``). It decides nothing: the facts do.
    notes: Callable[[], Sequence[Mapping[str, str]]] | None = None


class Engine:
    """Observe then authorize then invoke. Host supplies transaction/locking boundary.

    No predicted effects are applied to observed state. No retries on failure.
    """
    def __init__(self, decision: DecisionEngine, capabilities: Mapping[str, Capability]):
        self.decision = decision
        self.capabilities = dict(capabilities)

    def _check(self, action: Action) -> Decision:
        if action.name not in self.capabilities:
            return Decision(False, ("UNKNOWN_CAPABILITY",))
        try:
            decision = self.decision.evaluate(action, self.capabilities[action.name].observe(action))
            if type(decision.allowed) is not bool or (decision.allowed and decision.reasons):
                raise ValueError("inconsistent decision")
            return decision
        except Exception:
            return Decision(False, ("OBSERVATION_OR_POLICY_UNAVAILABLE",))

    def check(self, action: Action) -> Decision:
        return self._check(action)

    def run(self, action: Action, *, execute: bool = False) -> dict:
        decision = self._check(action)
        if not decision.allowed:
            return {"status": "denied", "reasons": list(decision.reasons), **self._notes(action)}
        if not execute:
            return {"status": "observed", "allowed": True, **self._notes(action)}
        # A failed side effect can be ambiguous. The caller must reconcile, not retry.
        try:
            receipt = dict(self.capabilities[action.name].execute(action))
        except Exception as exc:
            exc.notes = self._notes(action, "start").get("notes", [])
            raise
        return {"status": "submitted", "receipt": receipt, **self._notes(action, "start")}

    def _notes(self, action: Action, stage: str = "observation") -> dict:
        """Asked once everything is decided and done, so that failing to tell it changes nothing."""
        tell = self.capabilities[action.name].notes if action.name in self.capabilities else None
        try:
            told = [{"stage": str(n["stage"]), "text": str(n["text"])} for n in tell()] if tell is not None else []
        except Exception:
            told = [{"stage": stage, "text": "the notes of this check could not be read"}]
        return {"notes": told} if told else {}
