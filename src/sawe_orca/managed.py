"""Operations dispatched by someone else (the Coordinator), registered and followed.

Nothing here starts, stops or authorizes a worker: it reads what the executor and
the agent runtimes recorded. What an operation has to achieve is the domain's.
"""
from __future__ import annotations

from typing import Any, Callable, Mapping, Sequence

from sawe.coordination import Problem
from sawe.managed import ALLOWED, ASKS, CONDITIONAL, DENIED, SATISFIED, UNKNOWN, VIOLATED

from . import acp
from .orca import shown_text
from .transcript import Session


def _made(value: Any, of: Callable[[Problem], str]) -> Any:
    """The same value in the form JSON has it, with ``of`` each text that may be of somebody else."""
    if isinstance(value, Problem):
        return of(value)
    if isinstance(value, Mapping):
        return {key: _made(value[key], of) for key in sorted(value)}
    return [_made(item, of) for item in value] if isinstance(value, (list, tuple)) else value


def recordable(value: Any) -> Any:
    """An observation as the journal keeps it: of a text of somebody else, only what may be recorded (D-120-12)."""
    return _made(value, lambda text: text.recorded)


def answered(value: Any) -> Any:
    """The same observation for whoever asked: such a text is there, as it may be shown."""
    return _made(value, lambda text: Problem(shown_text(text) or text.recorded, text.recorded))


def evidence(publication: Mapping[str, Any], session: Session, repository: str, pr: int) -> dict[str, Any] | None:
    """What shows that the dispatch published this content; None if nothing does.

    ``unedited``: GitHub still shows what was published. ``snapshot``: GitHub ties
    the publication to the commit the report names, which it does for reviews only.
    """
    artifact = publication["artifact"]
    known = acp.publication(artifact)
    receipt = session.receipt(str(known[1]), publication["at"], repository, pr) if known else None
    if receipt is None:
        return None
    found = {**receipt, "unedited": None if artifact.get("edited") is None else artifact["edited"] is False}
    if artifact.get("channel") == "review":
        if acp.submitted(artifact) is None:
            found["submitted"] = None
        found["snapshot"] = None if artifact.get("commit") is None else artifact["commit"] == publication["head"]
    return found


def divergences(execution: Mapping[str, Any], session: Mapping[str, Any] | None,
                compatibility: Mapping[str, Any], *, effort: str | None = None) -> list[dict[str, Any]]:
    """Requested, launched and observed values that differ, field by field.

    ``effort``: the one Orca launched with. It takes it out of the name of a model that was asked for as
    ``model-effort``, and that is the same model, asked for and launched.
    """
    found = []
    for field, seen in (("runtime", []), ("model", (session or {}).get("models") or [])):
        asked, launched = execution[field]["requested"], execution[field]["launched"]
        same = {f"{launched}-{effort}": launched} if field == "model" and launched and effort else {}
        if len({same.get(v, v) for v in (asked, launched, *seen) if v}) > 1:
            found.append({"field": field, "requested": asked, "launched": launched, "observed": list(seen)})
    if compatibility["identity"] == "another":
        found.append({"field": "profile", "requested": compatibility["expected"], "launched": None,
                      "observed": compatibility["observed"]})
    return found


def checks(expectation: Mapping[str, Any], session: Mapping[str, Any] | None, compatibility: Mapping[str, Any],
           found: Sequence[Mapping[str, Any]]) -> dict[str, str]:
    """Whether the operation was done as asked. Nothing is satisfied for lack of contrary evidence."""
    differs = {d["field"] for d in found}
    said = set((compatibility["permissions"] or {}).values()) if compatibility["timely"] else set()
    authority = expectation["authority"]
    through = authority.get("association") == "declared"
    models = (session or {}).get("models")
    return {
        "profile": {"expected": SATISFIED, "another": VIOLATED}.get(compatibility["identity"], UNKNOWN),
        "permissions": (VIOLATED if DENIED in said else UNKNOWN if not said or said - {ALLOWED, ASKS} else
                        CONDITIONAL if ASKS in said else SATISFIED),
        "runtime": VIOLATED if "runtime" in differs else SATISFIED if session else UNKNOWN,
        "model": VIOLATED if "model" in differs else SATISFIED if models else UNKNOWN,
        "authorization": {"covered": CONDITIONAL if through else SATISFIED,
                          "not_covered": VIOLATED}.get(authority["status"], UNKNOWN),
    }
