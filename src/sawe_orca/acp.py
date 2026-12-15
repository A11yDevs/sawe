"""ACP-specific normalization: real ACP fields -> SAWE's generic finding model.

Kept in the integration: the kernel never learns ACP field names. Only the
installed ACP schema shapes are used (findings: id, origin, status, blocking,
severities, evidence_ids; references: kind/id/relation).
"""
from __future__ import annotations

from typing import Any, Callable, Iterable, Mapping

from sawe.evidence import envelopes
from sawe.findings import Correction, Finding, Reassessment, Snapshot

Validator = Callable[[Mapping[str, Any]], bool]


def snapshot(data: Mapping[str, Any]) -> Snapshot:
    base = data.get("base")
    sha = base.get("sha") if isinstance(base, dict) else None
    return Snapshot(data.get("head_sha"), sha if isinstance(sha, str) else None)


def normalize_reports(artifacts: Iterable[Mapping[str, Any]], *,
                      validator: Validator | None = None) -> list[dict[str, Any]]:
    reports = []
    for artifact in artifacts:
        for data in envelopes(str(artifact.get("body", ""))):
            if validator is not None and not validator(data):
                continue
            findings = []
            for item in data.get("findings") or []:
                if not isinstance(item, dict) or not isinstance(item.get("id"), str):
                    continue
                findings.append(Finding(
                    repository=str(data.get("repository")),
                    pr=int(data.get("pr") or 0),
                    report_id=str(data.get("report_id")),
                    local_id=item["id"],
                    origin=str(item.get("origin") or "unknown"),
                    snapshot=snapshot(data),
                    status=str(item.get("status") or "NOT_VERIFIABLE"),
                    blocking=bool(item.get("blocking")),
                    original_severity=item.get("original_severity"),
                    assessed_severity=item.get("assessed_severity"),
                    evidence_ids=tuple(item.get("evidence_ids") or ()),
                    report_type=data.get("report_type"),
                    channel=artifact.get("channel"),
                    url=artifact.get("url"),
                ))
            reports.append({
                "report_id": data.get("report_id"),
                "report_type": data.get("report_type"),
                "role": data.get("role"),
                "snapshot": snapshot(data),
                "references": [r for r in (data.get("references") or []) if isinstance(r, dict)],
                "findings": findings,
                "channel": artifact.get("channel"),
                "url": artifact.get("url"),
            })
    return reports


def corrections(reports: Iterable[Mapping[str, Any]], links: Mapping[str, Iterable[str]] | None = None) -> list[Correction]:
    """Links are explicit reconciliations (report id -> finding keys); never inferred from text."""
    links = links or {}
    result = []
    for report in reports:
        if report["report_type"] != "correction-report":
            continue
        result.append(Correction(report_id=report["report_id"], snapshot=report["snapshot"],
                                 finding_keys=tuple(links.get(report["report_id"], ()))))
    return result


def reassessments(reports: Iterable[Mapping[str, Any]],
                  links: Mapping[str, Iterable[str]] | None = None) -> list[Reassessment]:
    links = links or {}
    result = []
    for report in reports:
        if report["report_type"] != "architectural-reassessment":
            continue
        resolved = {key: True for key in links.get(report["report_id"], ())}
        for finding in report["findings"]:
            if finding.key in resolved and finding.status not in ("RESOLVED", "WITHDRAWN"):
                resolved[finding.key] = False
        result.append(Reassessment(report_id=report["report_id"], snapshot=report["snapshot"],
                                   resolved=resolved))
    return result
