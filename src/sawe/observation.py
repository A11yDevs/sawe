"""Reconstruct the logical state of one PR and propose the next transition.

Pure function: the lifecycle order and the report-to-stage mapping come from the
external project profile, never from hardcoded application rules.
"""
from __future__ import annotations

from typing import Any, Mapping, Sequence


def reconstruct(*, repository: str, pr: int, pull: Mapping[str, Any],
                reports: Sequence[Mapping[str, Any]], invalid_envelopes: int = 0,
                lifecycle: Sequence[str] = (), report_stages: Mapping[str, str] | None = None) -> dict:
    report_stages = dict(report_stages or {})
    head = pull.get("headRefOid")
    state = pull.get("state")
    merged = bool(pull.get("mergedAt")) or state == "MERGED"
    draft = bool(pull.get("isDraft"))

    applicable = [r for r in reports if not head or r.get("head_sha") == head]
    stale = [r for r in reports if head and r.get("head_sha") != head]
    completed: list[str] = []
    for report in applicable:
        stage = report_stages.get(report["report_type"])
        if stage and stage not in completed:
            completed.append(stage)

    blocked: list[str] = []
    if draft:
        blocked.append("draft")
    if merged:
        nxt = "merged"
    elif not head:
        nxt = "unknown"
        blocked.append("missing_head")
    else:
        nxt = "maintainer_review"
        for stage in lifecycle:
            if stage not in completed:
                nxt = stage
                break

    return {
        "work_unit": f"{repository}#pr{pr}",
        "pr": pr,
        "head": head,
        "base": pull.get("baseRefName"),
        "state": state,
        "merged": merged,
        "delivered": bool(head) and state in ("OPEN", "MERGED"),
        "reports": [{"type": r["report_type"], "role": r["role"], "head": r.get("head_sha"),
                     "channel": r.get("channel"), "url": r.get("url")} for r in applicable],
        "stale_reports": len(stale),
        "invalid_envelopes": invalid_envelopes,
        "completed_stages": completed,
        "next": nxt,
        "blocked": blocked,
    }
