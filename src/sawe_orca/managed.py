"""Operations dispatched by someone else (the Coordinator), registered and followed.

Nothing here starts, stops or authorizes a worker. Roles, the profiles that may
serve them and the effects of each purpose belong to the project profile.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any, Mapping, Sequence

from sawe.managed import ALLOWED, ASKS, CONDITIONAL, DENIED, SATISFIED, UNKNOWN, VIOLATED

from . import acp
from .transcript import Session

EFFECTS = ("head_advanced", "report_published", "findings_answered")


def _names(value: Any) -> bool:
    return isinstance(value, list) and bool(value) and all(isinstance(v, str) and v for v in value)


def purpose(config: Mapping[str, Any], name: str) -> dict[str, Any]:
    """What ``name`` means in this project: role, capability, reports and effects."""
    rules = config.get("operations")
    if not isinstance(rules, Mapping) or not isinstance(rules.get("roles"), Mapping) \
            or not isinstance(rules.get("purposes"), Mapping):
        raise ValueError("profile config requires operations with roles and purposes")
    spec = rules["purposes"].get(name)
    if not isinstance(spec, Mapping):
        raise ValueError(f"unknown purpose {name}; configured: {', '.join(sorted(rules['purposes']))}")
    role = rules["roles"].get(spec.get("role"))
    if not isinstance(role, Mapping) or not isinstance(role.get("capability"), str) or not _names(role.get("profiles")):
        raise ValueError(f"purpose {name} needs a role with a capability and profiles")
    requires = role.get("requires", [])
    if not isinstance(requires, list) or not all(
            isinstance(r, Mapping) and set(r) == {"action", "resource"}
            and all(isinstance(v, str) for v in r.values()) for r in requires):
        raise ValueError(f"role {spec['role']}: requires must list {{action, resource}}")
    if not _names(spec.get("reports")) or not _names(spec.get("effects")) or not set(spec["effects"]) <= set(EFFECTS):
        raise ValueError(f"purpose {name} needs reports and effects ({', '.join(EFFECTS)})")
    return {"purpose": name, "role": spec["role"], "capability": role["capability"],
            "profiles": list(role["profiles"]), "requires": [dict(r) for r in requires],
            "writes": role.get("writes") is True, "reports": list(spec["reports"]), "effects": list(spec["effects"])}


def directory(worktree: str) -> str:
    """Path inside ``<repo>::<path>`` or, for a folder, ``<repo>::<path>::workspace:<id>``."""
    return worktree.partition("::")[2].partition("::workspace:")[0]


def moment(value: Any) -> float | None:
    """Epoch of an ISO date; Orca writes some of them in UTC without saying so."""
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return (parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)).timestamp()


def deliveries(expectation: Mapping[str, Any], accepted: Sequence[Mapping[str, Any]]) -> dict[str, dict[str, Any]]:
    """Verified reports this operation may have published: {report id: what was published}."""
    found = {}
    for report in accepted:
        if report.get("unverified") or report["report_type"] not in expectation["reports"]:
            continue
        delivery = report["content"].get("delivery")
        if report["role"] == "developer" and not (
                isinstance(delivery, Mapping) and delivery.get("state") == "PUBLISHED"):
            continue
        dated = sorted((at, n) for n, a in enumerate(report["artifacts"])
                       if (at := moment(a.get("snapshot"))) is not None)
        if dated and dated[0][0] >= int(expectation["started_at"]):
            at, first = dated[0]
            found[report["report_id"]] = {
                "at": at, "artifact": report["artifacts"][first], "head": report["head_sha"],
                "base": (report["content"].get("base") or {}).get("sha")}
    return found


def evidence(publication: Mapping[str, Any], session: Session, repository: str, pr: int) -> dict[str, Any] | None:
    """What shows that the dispatch published this content; None if nothing does.

    ``unedited``: GitHub still shows what was published. ``snapshot``: GitHub ties
    the publication to the commit the report names, which it does for reviews only.
    """
    artifact = publication["artifact"]
    remote = re.search(r"#(?:issuecomment|pullrequestreview)-(\d+)$", str(artifact.get("url") or ""))
    receipt = session.receipt(remote[1], publication["at"], repository, pr) if remote else None
    if receipt is None:
        return None
    found = {**receipt, "unedited": None if artifact.get("edited") is None else artifact["edited"] is False}
    if artifact.get("channel") == "review":
        found["snapshot"] = None if artifact.get("commit") is None else artifact["commit"] == publication["head"]
    return found


def effects(expectation: Mapping[str, Any], *, current: str | None, delivered: str | None,
            published: Mapping[str, Any], proven: set[str], doubtful: bool,
            normalized: acp.Normalized) -> dict[str, bool | None]:
    """Expected effects as far as this operation is known to have produced them.

    None when the evidence cannot tell, which includes an effect that exists but
    may come from another attempt.
    """
    start = expectation["snapshot"].get("head")
    answers = {c.report_id: set(c.answers) for c in normalized.corrections if c.report_id in published}
    targets = set(expectation["findings"])
    answered = lambda reports: targets <= {k for r in reports for k in answers.get(r, ())}  # noqa: E731
    values: dict[str, bool | None] = {
        "head_advanced": True if delivered else False if start and current == start else None,
        "report_published": True if proven else None if published or doubtful else False,
        "findings_answered": (True if answered(proven) else None if answered(published) or doubtful else False),
    }
    return {name: values[name] for name in expectation["effects"]}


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


CHECKS = ("profile", "permissions", "runtime", "model", "authorization")


def compliance_rules(config: Mapping[str, Any], names: Sequence[str]) -> dict[str, dict[str, list[str]]]:
    """Answers the project accepts, by transition or stage; ``*`` stands for all of them."""
    rules = (config.get("operations") or {}).get("compliance", {})
    if not isinstance(rules, Mapping):
        raise ValueError("operations.compliance must be an object")
    for name, accepted in rules.items():
        if name != "*" and name not in names:
            raise ValueError(f"operations.compliance: unknown transition {name}; known: {', '.join(names)}")
        if not isinstance(accepted, Mapping) or not set(accepted) <= set(CHECKS) or not all(
                _names(v) and set(v) <= {SATISFIED, CONDITIONAL, UNKNOWN, VIOLATED} for v in accepted.values()):
            raise ValueError(f"operations.compliance.{name}: expected {{{', '.join(CHECKS)}}} with lists of answers")
        if VIOLATED in accepted.get("profile", ()):
            raise ValueError(f"operations.compliance.{name}: another profile is never accepted")
    return {name: dict(accepted) for name, accepted in rules.items()}
