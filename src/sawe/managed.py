"""Assessment of an operation somebody else started: pure and tri-state.

Three answers are kept apart, because none implies the next:

- worker: whether the process may still act, and what outcome was claimed;
- delivery: what was published that the operation may, or verifiably did, produce;
- objective: whether every expected effect was observed and comes from it.

What the worker says about itself is a claim. It is recorded, never used here.
"""
from __future__ import annotations

from typing import Any, Iterable, Mapping, Sequence

COMPATIBLE, INCOMPATIBLE, UNVERIFIED = "compatible", "incompatible", "unverified"
PROVEN, UNMET, UNPROVEN, PENDING = "proven", "unmet", "unproven", "pending"


def compatibility(expected: Sequence[str], observed: Iterable[str] | None,
                  denied: Sequence[Any] | None) -> dict[str, Any]:
    """Whether the observed agent profile can act in the requested role.

    ``observed`` and ``denied`` (required actions the profile refuses) come from
    the runtime; None means that it did not answer.
    """
    observed = sorted(set(observed or ()))
    if not observed:
        status, reason = UNVERIFIED, "profile_not_observed"
    elif set(observed) - set(expected):
        status, reason = INCOMPATIBLE, "another_profile"
    elif denied:
        status, reason = INCOMPATIBLE, "required_action_denied"
    elif denied is None:
        status, reason = UNVERIFIED, "permissions_not_observed"
    else:
        status, reason = COMPATIBLE, None
    return {"status": status, "reason": reason, "expected": sorted(expected), "observed": observed,
            "denied": None if denied is None else list(denied)}


def assess(*, ended: bool | None, claimed: str | None, effects: Mapping[str, bool | None],
           consistent: Iterable[str], attributed: Iterable[str], profile: str) -> dict[str, Any]:
    """``attributed`` deliveries verifiably come from this operation; ``consistent`` may."""
    consistent, attributed = sorted(set(consistent)), sorted(set(attributed))
    values = set(effects.values())
    if effects and values == {True} and attributed and profile == COMPATIBLE:
        objective = PROVEN
    elif ended is not True:
        objective = PENDING
    elif False in values:
        objective = UNMET
    else:
        objective = UNPROVEN
    return {
        "worker": {"status": {True: "ended", False: "running"}.get(ended, "unknown"), "claimed": claimed},
        "delivery": {"status": "attributed" if attributed else "consistent" if consistent else "none",
                     "attributed": attributed, "consistent": consistent},
        "objective": {"status": objective, "effects": dict(effects)},
    }


def next_state(state: str, assessment: Mapping[str, Any]) -> str:
    """Journal state the evidence supports; whatever is in doubt waits for a human."""
    if assessment["worker"]["status"] != "ended" or state not in ("submitted", "uncertain", "worker_completed"):
        return state
    if assessment["objective"]["status"] == PROVEN:
        return "committed"
    nothing = set(assessment["objective"]["effects"].values()) == {False}
    if nothing and assessment["delivery"]["status"] == "none" and assessment["worker"]["claimed"] != "succeeded":
        return "failed"  # it says so, and nothing observed contradicts it
    return "worker_completed"
