"""ACP normalization: installed protocol fields -> SAWE's generic records.

Kept in the integration: the kernel never learns ACP field names. Input is only
what ``sawe.evidence.collect_reports`` accepted or rejected.

| ACP field                                   | SAWE record                          |
|---------------------------------------------|--------------------------------------|
| findings[].id + typed references            | Finding identity (originating report)|
| findings[].status / blocking / evidence_ids | Observation.resolved / .blocking     |
| findings[].proposal (developer)             | Correction.fixed / .disputed         |
| references[].relation = supersedes          | Assessment.supersedes (same role)    |
| references[].relation = considers           | Assessment.considers                 |
| references[].relation = responds_to         | Correction.responds_to               |
| assessment.verdict                          | Assessment.decisive                  |
| assessment.additional_reviewer_required     | Assessment.additional_review         |
| head_sha + base.sha                         | Snapshot                             |

ACP scopes a finding id to the PR and lets later reports repeat it. A repeated
id is taken as the same finding only when the references of the report that
repeats it lead to the report that originated it: for tracing an id any
relation serves, because none of them changes what the id means.

Replacing a conclusion is different (ACP sections 3 and 4): ``supersedes``
replaces an earlier report of the same role; ``considers`` only takes a report
into account, and the Architect consolidates the Reviewer's findings that way,
never the opposite; ``responds_to`` is the Developer's answer and settles
nothing. ACP has no field for the operation that produced a report, so that
link is never claimed.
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

_RELATIONS = ("supersedes", "considers", "responds_to")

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


def _references(content: Mapping[str, Any], *relations: str) -> set[Publication]:
    """Referenced publications, for the given relations (all when omitted)."""
    references = content.get("references")
    return {(r["kind"], r["id"]) for r in (references if isinstance(references, list) else [])
            if isinstance(r, Mapping) and isinstance(r.get("kind"), str) and type(r.get("id")) is int
            and (not relations or r.get("relation") in relations)}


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
    the published reports do not state: ``report_links`` ({report id: {relation:
    [report ids]}}, with the ACP relations) and ``finding_links`` ({finding key:
    finding key it duplicates}).
    """
    report_links = _links(report_links, "report_links")
    finding_links = _links(finding_links, "finding_links")
    for report, relations in report_links.items():
        if not isinstance(relations, Mapping) or not set(relations) <= set(_RELATIONS) or not all(
                isinstance(t, list) and all(isinstance(i, str) for i in t) for t in relations.values()):
            raise ValueError(f"report_links[{report}] must map {'/'.join(_RELATIONS)} to lists of report ids")
    if not all(isinstance(target, str) for target in finding_links.values()):
        raise ValueError("finding_links must map a finding key to another")

    unverified = [r for r in accepted if r.get("unverified")]
    accepted = [r for r in accepted if not r.get("unverified")]
    contents = {r["report_id"]: r["content"] for r in accepted}
    published = {publication(a): r["report_id"] for r in accepted for a in r["artifacts"]}
    published.pop(None, None)
    gaps: list[EvidenceGap] = []
    for report in unverified:  # no reference to it can be trusted to settle it
        gaps.append(EvidenceGap("not_normatively_verified", report.get("url"), snapshot(report["content"])))

    def targets(report_id: str, *relations: str) -> set[str]:
        linked = {published[p] for p in _references(contents[report_id], *relations) if p in published}
        for relation, reports in (report_links.get(report_id) or {}).items():
            if not relations or relation in relations:
                linked |= {t for t in reports if t in contents}
        return linked - {report_id}

    edges = {r: targets(r) for r in contents}
    cyclic = {r for r in edges if r in _closure(r, edges)}
    for report_id in cyclic:  # an impossible succession orders nothing
        gaps.append(EvidenceGap("cyclic_references", report_id, snapshot(contents[report_id])))
        edges[report_id] = set()
    lineage = {r: _closure(r, edges) for r in edges}  # traces ids; decides nothing

    replaced: dict[str, set[str]] = {}
    for report_id, content in contents.items():
        claimed = targets(report_id, "supersedes") & edges[report_id]
        replaced[report_id] = {t for t in claimed if contents[t]["role"] == content["role"]}
        if claimed - replaced[report_id]:
            gaps.append(EvidenceGap("supersedes_other_role", report_id, snapshot(content),
                                    frozenset(r for r in contents if report_id in targets(r, "supersedes"))))
    superseded = {r: _closure(r, replaced) for r in replaced}
    considered = {}
    for report_id in contents:
        # What a report took into account, including through versions it replaces,
        # and the versions those reports had themselves replaced.
        direct = {t for r in superseded[report_id] | {report_id}
                  for t in targets(r, "considers") & edges[r]}
        considered[report_id] = frozenset(direct.union(*(superseded[t] for t in direct)))

    def considered_by(reference: Publication | None) -> frozenset[str]:
        direct = {r for r, c in contents.items()
                  if reference is not None and reference in _references(c, "supersedes", "considers")}
        return frozenset(r for r in contents if r in direct or direct & superseded[r])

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
                report_id, at, tuple(observations),
                supersedes=superseded[report_id], considers=considered[report_id],
                complete=_complete(content), decisive=isinstance(detail.get("verdict"), str),
                additional_review=additional if type(additional) is bool else None))
        elif content["role"] == "developer":
            correction = Correction(report_id, at, responds_to=frozenset(
                t for r in superseded[report_id] | {report_id} for t in targets(r, "responds_to") & edges[r]))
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
                        frozenset(r for r in contents if report_id in considered[r])))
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
    # A finished operation without a delivery is reconciled, not dispatched again.
    settled = {**idle, "operation_outcome_unproven": False}
    return [
        {"name": "request_correction", "stage": decision_map.get("MERGE_NOT_RECOMMENDED", "corrections"),
         "capability": "dispatch_developer",
         "requires": {"correctable_blocking_findings_present": True, "reassessment_required": False, **settled}},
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
