"""Operations dispatched by someone else (the Coordinator), registered and followed.

Nothing here starts, stops or authorizes a worker: it reads what the executor and
the agent runtimes recorded. What an operation has to achieve is the domain's.
"""
from __future__ import annotations

import re
from typing import Any, Mapping, Sequence

from sawe.managed import ALLOWED, ASKS, CONDITIONAL, DENIED, SATISFIED, UNKNOWN, VIOLATED

from .transcript import Session


def evidence(publication: Mapping[str, Any], session: Session, repository: str, pr: int, *,
             contract: bool = True) -> dict[str, Any] | None:
    """What shows that the dispatch published this content; None if nothing does.

    ``unedited``: GitHub still shows what was published. ``snapshot``: GitHub ties
    the publication to the commit the report names, which it does for reviews only.
    ``contract``: whether the operation has one; without it, the rule is that of version 0.3.0.
    """
    artifact = publication["artifact"]
    remote = re.search(r"#(issuecomment|pullrequestreview)-(\d+)$", str(artifact.get("url") or ""))
    receipt = None if remote is None else (
        session.receipt(remote[2], publication["at"], repository, pr, remote[1]) if contract else
        session.answered(remote[2], publication["at"], repository, pr))
    if receipt is None:
        return None
    found = {**receipt, "unedited": None if artifact.get("edited") is None else artifact["edited"] is False}
    if artifact.get("channel") == "review":
        found["snapshot"] = None if artifact.get("commit") is None else artifact["commit"] == publication["head"]
    return found


def divergences(execution: Mapping[str, Any], session: Mapping[str, Any] | None,
                compatibility: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Requested, launched and observed values that differ, field by field."""
    found = []
    for field, seen in (("runtime", []), ("model", (session or {}).get("models") or [])):
        asked, launched = execution[field]["requested"], execution[field]["launched"]
        if len({v for v in (asked, launched, *seen) if v}) > 1:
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
