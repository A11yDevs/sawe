"""Reconstruct the logical state of one PR and propose the next transition.

Pure function. Lifecycle order, report-to-stage mapping and decision mapping
come from the external project profile: no repository, gate name or workflow
rule is hardcoded here.

Three separate notions:

- publication: which ACP reports were published, on which channel and HEAD;
- assessment: what the latest applicable report decided;
- advance conditions: CI, draft, mergeability, merge/close state.
"""
from __future__ import annotations

from typing import Any, Mapping, Sequence

_PENDING_STATUS = {"QUEUED", "IN_PROGRESS", "PENDING", "WAITING", "REQUESTED"}
_FAILED = {"FAILURE", "CANCELLED", "TIMED_OUT", "ACTION_REQUIRED", "STARTUP_FAILURE"}


def checks_state(rollup: Sequence[Mapping[str, Any]]) -> str:
    """passed | failed | pending | unknown from the raw check rollup."""
    if not rollup:
        return "unknown"
    pending = failed = 0
    for check in rollup:
        conclusion = str(check.get("conclusion") or "").upper()
        status = str(check.get("status") or check.get("state") or "").upper()
        if conclusion in _FAILED:
            failed += 1
        elif status in _PENDING_STATUS or (not conclusion and status != "COMPLETED" and status != "SUCCESS"):
            pending += 1
    if failed:
        return "failed"
    if pending:
        return "pending"
    return "passed"


def reconstruct(*, repository: str, pr: int, pull: Mapping[str, Any],
                reports: Sequence[Mapping[str, Any]], invalid_envelopes: int = 0,
                lifecycle: Sequence[str] = (), report_stages: Mapping[str, str] | None = None,
                decision_map: Mapping[str, str] | None = None,
                work_unit: str | None = None) -> dict:
    report_stages = dict(report_stages or {})
    decision_map = dict(decision_map or {})

    head = pull.get("headRefOid")
    base_sha = pull.get("baseRefOid")
    base_ref = pull.get("baseRefName")
    state = pull.get("state")
    merged = bool(pull.get("mergedAt")) or state == "MERGED"
    closed = state == "CLOSED" and not merged
    draft = bool(pull.get("isDraft"))
    mergeable = pull.get("mergeable")
    checks = checks_state(pull.get("statusCheckRollup") or [])
    snapshot_known = isinstance(head, str) and bool(head)

    if not snapshot_known:
        current, stale, unverifiable = [], [], list(reports)
    else:
        current = [r for r in reports if r.get("head_sha") == head]
        stale = [r for r in reports if r.get("head_sha") != head]
        unverifiable = []

    completed: list[str] = []
    for report in current:
        stage = report_stages.get(report["report_type"])
        if stage and stage not in completed:
            completed.append(stage)

    decisions: list[str] = []
    for report in current:
        decisions.extend(report.get("decisions") or [])
    latest_decision = decisions[-1] if decisions else None

    gates = {"ci": checks, "draft": draft, "mergeable": mergeable,
             "merged": merged, "closed_unmerged": closed}
    blocked: list[str] = []
    if draft:
        blocked.append("draft")
    if closed:
        blocked.append("closed_unmerged")
    if checks == "failed":
        blocked.append("checks_failed")
    elif checks == "pending":
        blocked.append("checks_pending")
    elif checks == "unknown":
        blocked.append("checks_unknown")
    if mergeable is False:
        blocked.append("merge_conflict")

    if merged:
        nxt = "merged"
    elif closed:
        nxt = "closed_unmerged"
    elif not snapshot_known:
        nxt = "unknown"
    else:
        nxt = "maintainer_review"
        for stage in lifecycle:
            if stage not in completed:
                nxt = stage
                break
        mapped = decision_map.get(latest_decision or "")
        if mapped:
            nxt = mapped

    merge_ready = (
        snapshot_known and not merged and not closed and not draft
        and checks == "passed" and mergeable is not False
        and latest_decision != "MERGE_NOT_RECOMMENDED"
        and (latest_decision in (None, "MERGE_RECOMMENDED"))
    )

    return {
        "work_unit": work_unit or f"{repository}#pr{pr}",
        "pr_ref": f"{repository}#pr{pr}",
        "pr": pr,
        "repository": repository,
        "snapshot": {"head": head, "base": base_sha, "base_ref": base_ref, "known": snapshot_known},
        "state": state,
        "merged": merged,
        "delivered": snapshot_known and state in ("OPEN", "MERGED"),
        "publication": [{"type": r["report_type"], "role": r["role"], "stage": report_stages.get(r["report_type"]),
                         "channel": r.get("channel"), "head": r.get("head_sha"), "url": r.get("url")}
                        for r in current],
        "assessment": {"latest_decision": latest_decision, "decisions": decisions,
                       "blocking": latest_decision == "MERGE_NOT_RECOMMENDED"},
        "completed_stages": completed,
        "next": nxt,
        "gates": gates,
        "merge_ready": merge_ready,
        "blocked": blocked,
        "stale_reports": len(stale),
        "unverifiable_reports": len(unverifiable),
        "invalid_envelopes": invalid_envelopes,
    }
