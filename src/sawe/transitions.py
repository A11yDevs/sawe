"""Declared transitions evaluated over observed facts, the same way for every domain.

Facts are tri-state: True (proven), False (its negation is proven) or None
(unknown). A precondition is met only by a proven fact. What the facts mean, and
what a human has to see proven before deciding, belongs to the domain.

Eligible means that nothing observed prevents it. It is not an authorization.
"""
from __future__ import annotations

from typing import Any, Collection, Iterable, Mapping, Sequence

NOT_ACCEPTED = "operation_not_accepted"

# What may still be acting, or ended without a proven result, comes first. A
# domain may replace these guards; by default they protect every transition, and
# a fact nobody supplied protects it too.
GUARDS: Mapping[str, bool] = {
    "conflicting_operation_pending": False,
    "operation_outcome_unproven": False,
}


def validate_transitions(transitions: Any) -> tuple[Mapping[str, Any], ...]:
    """Reject configurations that would be eligible by omission."""
    if not isinstance(transitions, (list, tuple)):
        raise ValueError("transitions must be a list")
    names = set()
    for transition in transitions:
        if not isinstance(transition, Mapping):
            raise ValueError("a transition must be an object")
        name, requires = transition.get("name"), transition.get("requires")
        if not isinstance(name, str) or not name or name in names:
            raise ValueError(f"transition needs a unique name: {name!r}")
        names.add(name)
        if not isinstance(requires, Mapping) or not requires:
            raise ValueError(f"transition {name} needs explicit preconditions")
        if any(type(expected) is not bool for expected in requires.values()):
            raise ValueError(f"transition {name}: preconditions must be true or false")
        if type(transition.get("human_only", False)) is not bool:
            raise ValueError(f"transition {name}: human_only must be true or false")
        if "purpose" in transition and not (isinstance(transition["purpose"], str) and transition["purpose"]
                                            and transition.get("capability")):
            raise ValueError(f"transition {name}: a purpose is a name, of a capability")
    return tuple(transitions)


def _required(transition: Mapping[str, Any], guards: Mapping[str, bool], human: Mapping[str, bool], waived: Collection[str]) -> dict[str, bool]:
    """Everything that has to be proven for one transition, whoever asks for it."""
    requires = {**guards, **transition["requires"]}
    if transition.get("human_only", False):
        if any(requires.get(name, expected) is not expected for name, expected in human.items()):
            raise ValueError(f"transition {transition['name']} contradicts what its human decision requires")
        requires.update({name: expected for name, expected in human.items() if name not in waived})
    return requires


def evaluate(facts: Mapping[str, Any], transitions: Iterable[Mapping[str, Any]], *,
             guards: Mapping[str, bool] = GUARDS, human: Mapping[str, bool] | None = None,
             waived: Iterable[str] = (), held: Mapping[str, Any] | None = None,
             prevented: Mapping[str, Sequence[str]] | None = None) -> list[dict]:
    """Declarative preconditions: each one must be positively proven.

    ``guards`` apply to every transition that does not state them itself.
    ``human`` are the conditions the domain demands of every ``human_only``
    transition: configuration can add to them, not remove or contradict them. Only
    the caller may waive some. ``held`` names transitions that the compliance of
    an operation does not allow. ``prevented`` gives the reasons the domain has
    against one transition that nothing else prevents, such as the same work being
    already under way: that it is needed stays a fact, that it can be started does not follow.
    """
    human, waived = dict(human or {}), set(waived)
    evaluated = []
    for transition in validate_transitions(list(transitions)):
        requires = _required(transition, guards, human, waived)
        unknown = sorted(set(requires) - set(facts) - set(guards))
        if unknown:
            raise ValueError(f"transition {transition['name']} requires unknown facts: {', '.join(unknown)}")
        unmet = [name for name, expected in requires.items() if facts.get(name) is not expected]
        if (held or {}).get(transition["name"]):
            unmet.append(NOT_ACCEPTED)
        unmet = unmet or list((prevented or {}).get(transition["name"], ()))
        evaluated.append({"name": transition["name"], "stage": transition.get("stage") or transition["name"],
                          "capability": transition.get("capability"), "human_only": transition.get("human_only", False),
                          "eligible": not unmet, "unmet": unmet})
    return evaluated


def explained(evaluated: Iterable[Mapping[str, Any]], facts: Mapping[str, Any], transitions: Iterable[Mapping[str, Any]], *,
              guards: Mapping[str, bool] = GUARDS, human: Mapping[str, bool] | None = None, waived: Iterable[str] = (),
              uncertain: Collection[str] = ()) -> list[dict[str, Any]]:
    """What ``evaluate`` answered, told for whoever shows it. The other arguments are the ones that it was given.

    ``admitted`` is None when nothing is contrary and something is not known. ``unmet``: each fact that is not as it has
    to be, and what it was found to be. ``because``: the reasons that are not facts. ``uncertain`` are those, of the
    domain, that only say that nobody knows whether something prevents it.
    """
    declared, waived, told = {t["name"]: t for t in transitions}, set(waived), []
    for one in evaluated:
        requires = _required(declared[one["name"]], guards, human or {}, waived)
        known = {name: value if type(value := facts.get(name)) is bool else None for name in requires}
        unmet = [{"fact": name, "expected": requires[name], "found": known[name]}
                 for name in one["unmet"] if name in requires and known[name] is not requires[name]]
        facts_unmet = {u["fact"] for u in unmet}
        because = [reason for reason in one["unmet"] if reason not in facts_unmet]
        contrary = any(u["found"] is not None for u in unmet) or any(reason not in uncertain for reason in because)
        told.append({"action": one["name"], "stage": one["stage"], "capability": one["capability"], "human_only": one["human_only"],
                     "admitted": True if one["eligible"] else False if contrary else None, "unmet": unmet, "because": because})
    return told


def propose(evaluated: Sequence[Mapping[str, Any]], facts: Mapping[str, Any], *, uncertain: bool = False,
            held: bool = False, pending_stage: str | None = None, undecided: bool = False) -> tuple[str, str]:
    """(label, kind): the first eligible transition, else why there is none.

    Only ``action`` is a recommendation. A ``pending_stage`` names what was not
    observed yet: its transition already had the chance to be eligible.
    ``uncertain``: the evidence conflicts or could not be read. ``undecided``:
    whether the stage is needed is for somebody else to say.
    """
    for transition in evaluated:
        if transition["eligible"]:
            return transition["stage"], "action"
    if uncertain:
        return "reconciliation", "reconciliation"
    if facts.get("conflicting_operation_pending") is not False:
        return "await_operation", "waiting"
    if (facts.get("operation_outcome_unproven") is not False or held or undecided
            or any(t["unmet"] == [NOT_ACCEPTED] for t in evaluated)):
        return "reconciliation", "reconciliation"
    if pending_stage:  # concrete, whatever was concluded before it was observed
        return pending_stage, "pending_stage"
    return "gates_pending", "waiting"
