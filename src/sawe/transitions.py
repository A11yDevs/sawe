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


def examine(facts: Mapping[str, Any], transitions: Iterable[Mapping[str, Any]], *,
            guards: Mapping[str, bool] = GUARDS, human: Mapping[str, bool] | None = None,
            waived: Iterable[str] = (), held: Mapping[str, Any] | None = None,
            prevented: Mapping[str, Sequence[str]] | None = None, uncertain: Collection[str] = ()) -> list[dict[str, Any]]:
    """Declarative preconditions: each one must be positively proven.

    ``guards`` apply to every transition that does not state them itself.
    ``human`` are the conditions the domain demands of every ``human_only``
    transition: configuration can add to them, not remove or contradict them. Only
    the caller may waive some. ``held`` names transitions that the compliance of
    an operation does not allow. ``prevented`` gives the reasons the domain has
    against one transition that nothing else prevents, such as the same work being
    already under way: that it is needed stays a fact, that it can be started does not follow.
    ``uncertain`` are those reasons that only say that nobody knows whether something prevents it.

    What is in the way is told with its origin, since a fact and a reason may have the same name: ``unmet``
    are facts, with what was found of each, and ``because`` are reasons. ``admitted`` is None when nothing
    contrary is known, and something is not.
    """
    human, waived = dict(human or {}), set(waived)
    evaluated = []
    for transition in validate_transitions(list(transitions)):
        human_only = transition.get("human_only", False)
        requires = {**guards, **transition["requires"]}
        if human_only:
            if any(requires.get(name, expected) is not expected for name, expected in human.items()):
                raise ValueError(f"transition {transition['name']} contradicts what its human decision requires")
            requires.update({name: expected for name, expected in human.items() if name not in waived})
        unknown = sorted(set(requires) - set(facts) - set(guards))
        if unknown:
            raise ValueError(f"transition {transition['name']} requires unknown facts: {', '.join(unknown)}")
        unmet = [{"fact": name, "expected": expected, "found": found if type(found := facts.get(name)) is bool else None}
                 for name, expected in requires.items() if facts.get(name) is not expected]
        because = [{"reason": NOT_ACCEPTED, "certain": True}] if (held or {}).get(transition["name"]) else []
        if not unmet and not because:
            because = [{"reason": reason, "certain": reason not in uncertain}
                       for reason in (prevented or {}).get(transition["name"], ())]
        contrary = any(one["found"] is not None for one in unmet) or any(one["certain"] for one in because)
        evaluated.append({"action": transition["name"], "stage": transition.get("stage") or transition["name"],
                          "capability": transition.get("capability"), "human_only": human_only,
                          "admitted": False if contrary else None if unmet or because else True,
                          "unmet": unmet, "because": because})
    return evaluated


def in_brief(examined: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """What ``examine`` found, with only the names of what is in the way: the form that ``propose`` takes."""
    return [{"name": one["action"], "stage": one["stage"], "capability": one["capability"], "human_only": one["human_only"],
             "eligible": one["admitted"] is True,
             "unmet": [*(u["fact"] for u in one["unmet"]), *(b["reason"] for b in one["because"])]} for one in examined]


def evaluate(facts: Mapping[str, Any], transitions: Iterable[Mapping[str, Any]], *,
             guards: Mapping[str, bool] = GUARDS, human: Mapping[str, bool] | None = None,
             waived: Iterable[str] = (), held: Mapping[str, Any] | None = None,
             prevented: Mapping[str, Sequence[str]] | None = None) -> list[dict[str, Any]]:
    """``examine``, in brief."""
    return in_brief(examine(facts, transitions, guards=guards, human=human, waived=waived, held=held, prevented=prevented))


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
