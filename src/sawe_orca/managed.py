"""Operations dispatched by someone else (the Coordinator), registered and followed.

Nothing here starts, stops or authorizes a worker. Roles, the profiles that may
serve them and the effects of each purpose belong to the project profile.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Mapping, Sequence

from sawe import managed

from . import acp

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


def deliveries(expectation: Mapping[str, Any], accepted: Sequence[Mapping[str, Any]]) -> dict[str, float]:
    """Verified reports this operation may have produced: {report id: publication}."""
    found = {}
    for report in accepted:
        if report.get("unverified") or report["report_type"] not in expectation["reports"]:
            continue
        delivery = report["content"].get("delivery")
        if report["role"] == "developer" and not (
                isinstance(delivery, Mapping) and delivery.get("state") == "PUBLISHED"):
            continue
        dates = [d for d in (moment(a.get("snapshot")) for a in report["artifacts"]) if d is not None]
        if dates and min(dates) >= int(expectation["started_at"]):
            found[report["report_id"]] = min(dates)
    return found


def effects(expectation: Mapping[str, Any], pull: Mapping[str, Any], accepted: Sequence[Mapping[str, Any]],
            produced: set[str], doubtful: bool, normalized: acp.Normalized) -> dict[str, bool | None]:
    """Expected effects as observed now; None when the evidence cannot tell."""
    start, head = expectation["snapshot"].get("head"), pull.get("headRefOid")
    answered = {key for c in normalized.corrections if c.report_id in produced for key in c.answers}
    values: dict[str, bool | None] = {
        # A HEAD that moved is credited only if a delivery of the operation names the new one.
        "head_advanced": (None if not start or not head else False if head == start else
                          True if any(r["report_id"] in produced and r["head_sha"] != start for r in accepted)
                          else None),
        "report_published": True if produced else (None if doubtful else False),
        "findings_answered": (True if set(expectation["findings"]) <= answered else
                              None if doubtful else False),
    }
    return {name: values[name] for name in expectation["effects"]}


def divergences(execution: Mapping[str, Any], session: Mapping[str, Any] | None) -> list[dict[str, Any]]:
    """Requested and observed values that differ, field by field."""
    found = []
    for field in ("runtime", "model"):
        asked, launched = execution[field]["requested"], execution[field]["launched"]
        seen = session["models"] if field == "model" and session and session["models"] else (
            [launched] if launched else [])
        if asked and seen and seen != [asked]:
            found.append({"field": field, "requested": asked, "observed": seen})
    return found


def compatibility(expectation: Mapping[str, Any], session: Mapping[str, Any] | None,
                  denied: Sequence[Any] | None) -> dict[str, Any]:
    return managed.compatibility(expectation["profiles"], (session or {}).get("profiles"), denied)
