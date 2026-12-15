"""Compact operational view of a ``next`` result: a deterministic projection.

Nothing is computed or summarized here: every value is copied from the detailed
result, which remains the source for diagnosis.
"""
from __future__ import annotations

from typing import Any, Mapping

from .findings import SETTLED, count_states


def reference(url: Any) -> Any:
    """The fragment names the publication; the rest repeats the PR address."""
    return url.rpartition("#")[2] if isinstance(url, str) else None


def compact(result: Mapping[str, Any]) -> dict[str, Any]:
    facts = result.get("findings") or {}
    checks = result["required_checks"]
    work_class = result.get("work_class") or {}
    view: dict[str, Any] = {
        "work_unit": result["work_unit"], "pr": result["pr_ref"],
        "snapshot": {k: result["snapshot"][k] for k in ("head", "base", "base_ref")},
        "next": result["next"], "next_kind": result["next_kind"], "merge_ready": result["merge_ready"],
        "transition": result["selected_transition"],
        "impediments": result["impediments"],
        # Needed, but an open operation does it or may do it: which one, and why it is not known.
        **({"engaged": result["engaged"]} if result.get("engaged") else {}),
        "reports": {reference(p["url"]): p["type"] for p in result["publication"] if p.get("verified")},
    }
    optional = {
        "class": {k: work_class[k] for k in ("name", "status", "reason", "impact") if work_class.get(k)}
        if work_class.get("status") in ("verified", "unresolved") else None,
        "pending_stage": result["pending_stage"] if result["pending_stage"] != result["next"] else None,
        "required_checks": checks["status"],
        "checks": {name: state for name, state in checks["states"].items() if state != "passed"},
        "optional_checks": {name: state for name, state in checks["optional"].items() if state != "passed"},
        # Originating report and id, which name the finding within this PR.
        "findings": {":".join(item["key"].split(":")[-2:]): item["state"]
                     for item in facts.get("items") or () if item["state"] not in SETTLED},
        "gaps": facts.get("gaps"),
        "operations": [o["operation_id"] for o in result.get("operations") or ()],
        "followed": {o["operation_id"]: {k: o[k] for k in (
                         "purpose", "worker", "delivery", "objective", "compliance", "impeded_by", "conflicts", "not_judged") if k in o}
                     for o in result.get("operations") or () if "purpose" in o},
        # Who else may be writing where an operation of this PR may be, whatever it works on.
        "resource_conflicts": result.get("resource_conflicts"),
        # Over, but failed, given up or not known to have been done as asked.
        "settled": {o["operation_id"]: {k: v for k, v in o.items() if k not in ("operation_id", "capability")}
                    for o in result.get("settled_operations") or ()
                    if o["state"] != "committed" or o.get("compliance") != "compliant"},
        "acp_validation": ((result.get("acp_validation") or {}).get("status")
                           if (result.get("acp_validation") or {}).get("status") != "available" else None),
    }
    if facts:  # zeros included: a finding that is not listed above is told to be settled, not left out
        view["finding_counts"] = count_states(facts["items"])
    view.update({k: v for k, v in optional.items() if v})
    return view
