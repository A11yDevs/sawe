"""ACP normalization: installed protocol fields -> SAWE's generic records.

Kept in the integration: the kernel never learns ACP field names. Input is only
what ``sawe.evidence.collect_reports`` accepted or rejected.

| ACP field                                   | SAWE record                          |
|---------------------------------------------|--------------------------------------|
| findings[].id + typed references            | Finding identity (originating report)|
| findings[].status / blocking / evidence_ids | Observation.resolved / .blocking     |
| findings[].proposal (developer)             | Correction.fixed / .disputed         |
| references[] (kind, id)                     | lineage, via the GitHub publication  |
| assessment.verdict                          | Assessment.decisive                  |
| assessment.additional_reviewer_required     | Assessment.additional_review         |
| head_sha + base.sha                         | Snapshot                             |

ACP scopes a finding id to the PR and lets later reports repeat it. A repeated
id is taken as the same finding only when the references of the report that
repeats it lead to the report that originated it. ACP has no field for the
operation that produced a report, so that link is never claimed.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, replace
from typing import Any, Iterable, Mapping, Sequence

from sawe.findings import Assessment, Correction, EvidenceGap, Finding, Observation, Snapshot

ASSESSMENT_TYPES = ("technical-review", "architectural-review", "architectural-reassessment")
# ACP section 3: which role may publish each report type.
ROLE_TYPES = {
    "developer": ("implementation-report", "correction-report"),
    "reviewer": ("technical-review",),
    "architect": ("architectural-review", "architectural-reassessment", "post-merge-verification"),
}
# NOT_VERIFIABLE, or any other value, proves neither resolution nor its absence.
_RESOLVED = {"RESOLVED": True, "WITHDRAWN": True,
             "OPEN": False, "PARTIALLY_RESOLVED": False, "REOPENED": False}
_PUBLICATION = re.compile(r"#(issuecomment|pullrequestreview)-(\d+)$")
_KINDS = {"issuecomment": "issue_comment", "pullrequestreview": "review"}
_FOREIGN = {"repository_mismatch", "pr_mismatch"}

Publication = tuple[str, int]


@dataclass(frozen=True)
class Normalized:
    assessments: tuple[Assessment, ...]
    corrections: tuple[Correction, ...]
    gaps: tuple[EvidenceGap, ...]


def snapshot(data: Mapping[str, Any]) -> Snapshot:
    base = data.get("base")
    sha = base.get("sha") if isinstance(base, Mapping) else None
    head = data.get("head_sha")
    return Snapshot(head if isinstance(head, str) else None, sha if isinstance(sha, str) else None)


def publication(artifact: Mapping[str, Any]) -> Publication | None:
    """(kind, numeric id) as ACP references name a GitHub publication."""
    match = _PUBLICATION.search(str(artifact.get("url") or ""))
    return (_KINDS[match[1]], int(match[2])) if match else None


def _references(content: Mapping[str, Any]) -> set[Publication]:
    references = content.get("references")
    return {(r["kind"], r["id"]) for r in (references if isinstance(references, list) else [])
            if isinstance(r, Mapping) and isinstance(r.get("kind"), str) and type(r.get("id")) is int}


def _closure(start: str, edges: Mapping[str, set[str]]) -> frozenset[str]:
    seen: set[str] = set()
    pending = list(edges[start])
    while pending:
        node = pending.pop()
        if node not in seen:
            seen.add(node)
            pending.extend(edges[node])
    return frozenset(seen)


def _links(value: Any, name: str) -> Mapping[str, Any]:
    if value is None:
        return {}
    if not isinstance(value, Mapping):
        raise ValueError(f"{name} must be an object")
    return value


def normalize(accepted: Sequence[Mapping[str, Any]], rejected: Iterable[Mapping[str, Any]] = (), *,
              report_links: Any = None, finding_links: Any = None) -> Normalized:
    """Assessments, corrections and gaps of one PR.

    Two explicit reconciliations are accepted from the maintainer, for relations
    the published reports do not state: ``report_links`` ({report id: [report
    ids it takes into account]}) and ``finding_links`` ({finding key: finding
    key it duplicates}).
    """
    report_links = _links(report_links, "report_links")
    finding_links = _links(finding_links, "finding_links")
    for report, targets in report_links.items():
        if not isinstance(targets, list) or not all(isinstance(t, str) for t in targets):
            raise ValueError(f"report_links[{report}] must be a list of report ids")
    if not all(isinstance(target, str) for target in finding_links.values()):
        raise ValueError("finding_links must map a finding key to another")

    contents = {r["report_id"]: r["content"] for r in accepted}
    published = {publication(a): r["report_id"] for r in accepted for a in r["artifacts"]}
    published.pop(None, None)
    gaps: list[EvidenceGap] = []

    edges: dict[str, set[str]] = {}
    for report_id, content in contents.items():
        targets = {published[p] for p in _references(content) if p in published}
        targets |= {t for t in report_links.get(report_id, ()) if t in contents}
        edges[report_id] = targets - {report_id}
    cyclic = {r for r in edges if r in _closure(r, edges)}
    for report_id in cyclic:  # an impossible succession orders nothing
        gaps.append(EvidenceGap("cyclic_references", report_id, snapshot(contents[report_id])))
    for report_id in cyclic:
        edges[report_id] = set()
    lineage = {r: _closure(r, edges) for r in edges}

    def considered_by(reference: Publication | None) -> frozenset[str]:
        direct = {r for r, c in contents.items() if reference is not None and reference in _references(c)}
        return frozenset(r for r in contents if r in direct or direct & lineage[r])

    for item in rejected:
        if not _FOREIGN & set(item["reasons"]):
            gaps.append(EvidenceGap(",".join(item["reasons"]), item.get("url"), snapshot(item),
                                    considered_by(publication(item["artifact"]))))

    stated = {r: _items(c) for r, c in contents.items() if c["report_type"] in ASSESSMENT_TYPES}
    origins: dict[tuple[str, str], frozenset[Finding]] = {}

    def origin(report_id: str, local_id: str) -> frozenset[Finding]:
        """Originating findings of an id, following the report's lineage."""
        if (report_id, local_id) not in origins:
            found = frozenset(f for other in lineage[report_id]
                              if any(i.get("id") == local_id for i in stated.get(other, ()))
                              for f in origin(other, local_id))
            if not found and report_id in stated:
                content = contents[report_id]
                found = frozenset({Finding(content["repository"], content["pr"], report_id, local_id)})
            origins[report_id, local_id] = found
        return origins[report_id, local_id]

    roots = {f.key: f for r, items in stated.items() for i in items if isinstance(i.get("id"), str)
             for f in origin(r, i["id"])}
    for alias, target in finding_links.items():
        if alias not in roots or target not in roots:
            gaps.append(EvidenceGap("unknown_finding_link", alias))

    def canonical(report_id: str, local_id: str) -> set[Finding]:
        result = set()
        for finding in origin(report_id, local_id):
            visited = {finding.key}
            while finding.key in finding_links and finding_links[finding.key] in roots:
                finding = roots[finding_links[finding.key]]
                if finding.key in visited:
                    raise ValueError(f"finding_links has a cycle at {finding.key}")
                visited.add(finding.key)
            result.add(finding)
        return result

    assessments, corrections = [], []
    for report_id, content in contents.items():
        at = snapshot(content)
        if report_id in stated:
            observations = []
            for item in stated[report_id]:
                if not isinstance(item.get("id"), str):
                    continue
                findings = canonical(report_id, item["id"])
                if len(findings) > 1:
                    # The id was recycled: what it says applies to none of them.
                    gaps.append(EvidenceGap("ambiguous_finding", f"{report_id}:{item['id']}", at))
                    continue
                observations.append(_observation(findings.pop(), report_id, at, item, content))
            detail = content.get("assessment")
            detail = detail if isinstance(detail, Mapping) else {}
            additional = detail.get("additional_reviewer_required")
            assessments.append(Assessment(
                report_id, at, tuple(observations), lineage[report_id],
                complete=_complete(content), decisive=isinstance(detail.get("verdict"), str),
                additional_review=additional if type(additional) is bool else None))
        elif content["role"] == "developer":
            correction = Correction(report_id, at, lineage=lineage[report_id])
            delivery = content.get("delivery")
            if not isinstance(delivery, Mapping) or delivery.get("state") != "PUBLISHED":
                corrections.append(correction)  # nothing was delivered
                continue
            answered: dict[str, set[str]] = {"FIX_REPORTED": set(), "DISPUTED": set()}
            for item in _items(content):
                if item.get("proposal") not in answered or not isinstance(item.get("id"), str):
                    continue
                findings = canonical(report_id, item["id"])
                if len(findings) == 1:
                    answered[item["proposal"]].add(findings.pop().key)
                else:
                    gaps.append(EvidenceGap(
                        "correction_finding_not_linked", f"{report_id}:{item['id']}", at,
                        frozenset(r for r in lineage if report_id in lineage[r])))
            corrections.append(replace(correction, fixed=frozenset(answered["FIX_REPORTED"]),
                                       disputed=frozenset(answered["DISPUTED"])))
    return Normalized(tuple(assessments), tuple(corrections), tuple(gaps))


def _items(content: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    findings = content.get("findings")
    return [f for f in findings if isinstance(f, Mapping)] if isinstance(findings, list) else []


def _complete(content: Mapping[str, Any]) -> bool:
    findings = content.get("findings")
    return isinstance(findings, list) and all(
        isinstance(f, Mapping) and isinstance(f.get("id"), str) for f in findings)


def _observation(finding: Finding, report_id: str, at: Snapshot, item: Mapping[str, Any],
                 content: Mapping[str, Any]) -> Observation:
    status, blocking = item.get("status"), item.get("blocking")
    resolved = _RESOLVED.get(status) if isinstance(status, str) else None
    evidence = content.get("evidence")
    known = {e.get("id") for e in (evidence if isinstance(evidence, list) else []) if isinstance(e, Mapping)}
    cited = item.get("evidence_ids")
    cited = tuple(e for e in cited if isinstance(e, str)) if isinstance(cited, list) else ()
    if resolved is True and (not cited or not set(cited) <= known):
        resolved = None  # a conclusion without the evidence it must cite
    blocking = blocking if type(blocking) is bool else None
    if resolved is None and status in ("RESOLVED", "WITHDRAWN"):
        blocking = None  # not blocking only because it claimed to be resolved
    return Observation(finding, report_id, at, resolved, blocking,
                       status=status if isinstance(status, str) else None, local_id=item["id"],
                       original_severity=item.get("original_severity"),
                       assessed_severity=item.get("assessed_severity"), evidence_ids=cited)


def default_transitions(report_stages: Mapping[str, str], decision_map: Mapping[str, str], *,
                        consolidated_before: bool = True) -> list[dict[str, Any]]:
    """Correction cycle of the ACP flow, in order of precedence.

    Stage labels follow the profile vocabulary. These are recommendations: the
    capability still has to pass policy, authorization and reservation.
    """
    reassessment = report_stages.get("architectural-reassessment", "reassessment")
    if not consolidated_before:
        reassessment = report_stages.get("architectural-review", reassessment)
    idle = {"correction_in_progress": False}
    return [
        {"name": "request_correction", "stage": decision_map.get("MERGE_NOT_RECOMMENDED", "corrections"),
         "capability": "dispatch_developer",
         "requires": {"correctable_blocking_findings_present": True, "reassessment_required": False, **idle}},
        {"name": "request_reassessment", "stage": reassessment,
         "requires": {"reassessment_required": True, **idle}},
        {"name": "request_revalidation", "stage": reassessment,
         "requires": {"revalidation_required": True, **idle}},
        {"name": "request_consolidation", "stage": reassessment,
         "requires": {"consolidation_required": True, **idle}},
        {"name": "request_additional_review", "stage": report_stages.get("technical-review", "technical_review"),
         "requires": {"additional_review_required": True, "required_reviews_current": True, **idle}},
        {"name": "request_merge_decision", "stage": decision_map.get("MERGE_RECOMMENDED", "maintainer_review"),
         "human_only": True, "requires": {"all_required_findings_resolved": True}},
    ]
