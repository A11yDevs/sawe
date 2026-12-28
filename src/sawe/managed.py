"""Assessment of an operation somebody else started: pure and never guessing.

Four answers are kept apart, because none implies another:

- worker: whether the process may still act, and what outcome was claimed;
- delivery: what was published, and how surely this operation published it;
- objective: whether every expected effect was observed and comes from it;
- compliance: whether it was done as asked, by whom was asked.

What the worker says about itself is a claim. It is recorded, never used here.
"""
from __future__ import annotations

from typing import Any, Collection, Iterable, Mapping, Sequence

COMPATIBLE, INCOMPATIBLE, CONDITIONAL, UNVERIFIED = "compatible", "incompatible", "conditional", "unverified"
PROVEN, UNMET, UNPROVEN, PENDING = "proven", "unmet", "unproven", "pending"
SATISFIED, VIOLATED = "satisfied", "violated"
# What a configuration says about one action; the absence of a rule is ``unknown``.
ALLOWED, DENIED, ASKS, UNKNOWN = "allowed", "denied", "conditional", "unknown"
OPEN_STATES = ("submitted", "uncertain", "worker_completed")


def compatibility(expected: Sequence[str], observed: Iterable[str] | None,
                  permissions: Mapping[str, str] | None, *, timely: bool) -> dict[str, Any]:
    """Whether the observed agent profile can act in the requested role.

    ``permissions`` maps each required action to what the configuration says about
    it. ``timely``: that configuration was read while the worker was running. One
    read later does not prove, either way, what applied to the operation.
    """
    observed = sorted(set(observed or ()))
    identity = "unknown" if not observed else "another" if set(observed) - set(expected) else "expected"
    effects = set((permissions or {}).values())
    if identity == "unknown":
        status, reason = UNVERIFIED, "profile_not_observed"
    elif identity == "another":
        status, reason = INCOMPATIBLE, "another_profile"
    elif permissions is None:
        status, reason = UNVERIFIED, "permissions_not_observed"
    elif not timely:
        status, reason = UNVERIFIED, "permissions_observed_later"
    elif DENIED in effects:
        status, reason = INCOMPATIBLE, "required_action_denied"
    elif effects - {ALLOWED, ASKS}:
        status, reason = UNVERIFIED, "permission_unknown"
    elif ASKS in effects:
        status, reason = CONDITIONAL, "required_action_conditional"
    else:
        status, reason = COMPATIBLE, None
    return {"status": status, "reason": reason, "identity": identity, "expected": sorted(expected),
            "observed": observed, "timely": timely,
            "permissions": None if permissions is None else dict(permissions)}


def comply(checks: Mapping[str, str]) -> dict[str, Any]:
    """One answer over ``checks``: positive only if every one of them is."""
    values = set(checks.values())
    status = "non_compliant" if VIOLATED in values else "compliant" if values == {SATISFIED} else "unknown"
    return {"status": status, "checks": dict(checks)}


def unaccepted(rules: Mapping[str, Mapping[str, Sequence[str]]], checks: Mapping[str, str], name: str) -> list[str]:
    """Checks whose answer the rules of the domain do not accept for transition ``name``.

    The rules of ``name`` come over those of ``*``; where none speaks, only
    ``satisfied`` will do. Accepting an answer does not change it.
    """
    accepted = {**rules.get("*", {}), **rules.get(name, {})}
    return [check for check, value in checks.items() if value not in accepted.get(check, (SATISFIED,))]


def assess(*, ended: bool | None, claimed: str | None, effects: Mapping[str, bool | None] | None = None,
           confirmed: Iterable[str], associated: Iterable[str], consistent: Iterable[str],
           evaluation: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Deliveries by strength of evidence; each is listed only under the strongest.

    ``confirmed``: the publication itself was observed inside this operation.
    ``associated``: something links it to this operation, not its publication.
    ``consistent``: nothing but its date and type.

    ``evaluation`` is the one of a versioned contract (``sawe.contracts``), which proves each
    effect by itself. Without one the operation is judged as before there were any: by
    ``effects``, and by a confirmed delivery whatever they are.
    """
    confirmed = sorted(set(confirmed))
    associated = sorted(set(associated) - set(confirmed))
    consistent = sorted(set(consistent) - set(confirmed) - set(associated))
    if evaluation is not None:
        effects = {leaf["id"]: leaf["satisfaction"] for leaf in evaluation["requirements"]}
        missing, value = evaluation["impeded_by"], evaluation["satisfaction"]
    else:
        effects = effects or {}
        missing = [name for name, value in effects.items() if value is not True]
        missing += [] if confirmed else ["confirmed_delivery"]
        value = True if effects and not missing else False if False in effects.values() else None
    if value is True:
        objective = PROVEN
    elif ended is not True:
        objective = PENDING
    else:
        objective = UNMET if value is False else UNPROVEN
    return {
        "worker": {"status": {True: "ended", False: "running"}.get(ended, "unknown"), "claimed": claimed},
        "delivery": {"status": "confirmed" if confirmed else "associated" if associated else
                     "consistent" if consistent else "none",
                     "confirmed": confirmed, "associated": associated, "consistent": consistent},
        "objective": {"status": objective, "effects": dict(effects), "missing": missing},
        **({"evaluation": dict(evaluation)} if evaluation is not None else {}),
    }


def next_state(state: str, assessment: Mapping[str, Any], accepted: bool) -> str:
    """Journal state the evidence supports; whatever is in doubt stays open.

    ``accepted``: the domain accepts its compliance for every transition. A proven
    operation that is not accepted has nothing left to prove, but is not settled.
    """
    if assessment["worker"]["status"] != "ended" or state not in OPEN_STATES:
        return state
    if assessment["objective"]["status"] == PROVEN:
        return "committed" if accepted else "worker_completed"
    claimed = assessment["worker"]["claimed"]
    if "evaluation" in assessment:
        # What was done and is not what was asked is not nothing, and whoever says nothing did not say it failed.
        effects = assessment["evaluation"]["requirements"]
        nothing, gave_up = bool(effects) and all(leaf["absent"] for leaf in effects), claimed == "failed"
    else:
        nothing, gave_up = set(assessment["objective"]["effects"].values()) == {False}, claimed != "succeeded"
    if nothing and assessment["delivery"]["status"] == "none" and gave_up:
        return "failed"  # it says so, and nothing observed contradicts it
    return "worker_completed"



def admitted(action: str, state: str, observation: Mapping[str, Any], *, accepted: bool = True,
             taken: Collection[str] = ()) -> tuple[str, str | None]:
    """The state an operation may be moved to now, and why not the one asked for: one decision for whoever records it.

    ``observation`` is an assessment with what its sources left out: ``integrity`` (an answer of
    something else, or in no form one has), ``unread`` ({list: why}) and ``calls``, each with
    ``unresolved`` if it may have done what nobody identified, and ``evaluation``, whose rules may have reached no answer
    (``rules_failed``): then nobody knows what it shows, and nothing is given up. Which facts an effect needs is not
    decided here; whether the record is still the one judged is the journal's.

    ``taken``: the calls whose risk a human takes, to give up an operation that they alone hold. They settle nothing else.
    """
    integrity = observation.get("integrity")
    pending = [f"{c['call_id']} ({c['unresolved']})" for c in observation.get("calls") or () if c.get("unresolved")]
    if action == "observe":
        if state not in OPEN_STATES:  # settled: what was proven then is not judged again
            return state, None
        wanted = next_state(state, observation, accepted)
        if wanted in ("committed", "failed") and integrity:  # what answered of something else settles nothing
            return "worker_completed", integrity
        if wanted == "failed" and pending:  # what may have been done is not shown to be absent
            return "worker_completed", f"a call may have published what nobody identified yet: {', '.join(pending)}"
        return wanted, None
    if action != "abandon":
        raise ValueError(f"unknown action: {action}")
    worker = observation["worker"]["status"]
    if state != "worker_completed" or worker != "ended":
        return state, f"it is {state} and its worker is {worker}"
    evaluation = observation.get("evaluation") or {}
    if evaluation.get("unsupported") == "rules_failed":  # nothing was judged now: what would settle it may be there
        detail = f": {evaluation['detail']}" if evaluation.get("detail") else ""
        return state, f"its evaluation is not available (rules_failed){detail}"
    if unread := observation.get("unread"):  # what would settle it may be there
        return state, f"not all was read: {'; '.join(f'{k}: {why}' for k, why in unread.items())}"
    pending = [f"{c['call_id']} ({c['unresolved']})" for c in observation.get("calls") or ()
               if c.get("unresolved") and c["call_id"] not in taken]
    if pending:  # whoever finds it settles it
        return state, f"a call may have published what nobody identified yet: {', '.join(pending)}"
    if integrity:
        return state, f"an answer was of something else, or in no form: {integrity}"
    return "abandoned", None
