"""ACP normalization: installed protocol fields -> records of the development domain.

Kept in the integration: neither the kernel nor the development domain learns ACP
field names. Input is only what ``evidence.collect_reports`` accepted or rejected.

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
| assessment.technical (reviewer)             | conclusion, only where the class of  |
|                                             | work has no architectural review     |
| head_sha + base.sha                         | Snapshot                             |

ACP scopes a finding id to the PR and lets later reports repeat it. A repeated
id is taken as the same finding only when the references of the report that
repeats it lead to the report that originated it: for tracing an id any
relation serves, because none of them changes what the id means.

Replacing a conclusion is different (ACP sections 3 and 4): ``supersedes``
replaces an earlier report of the same role, and only if both are sustained by
what GitHub says of them, and in that order; ``considers`` only takes a report
into account, and the Architect consolidates the Reviewer's findings that way,
never the opposite; ``responds_to`` is the Developer's answer and settles
nothing. ACP has no field for the operation that produced a report, so that
link is never claimed.
"""
from __future__ import annotations

import re
from dataclasses import replace
from typing import Any, Callable, Iterable, Mapping, Sequence

from sawe_dev.findings import Assessment, Correction, Doubt, EvidenceGap, Finding, Normalized, Observation, Snapshot
from sawe_dev.operations import moment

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
_RECOMMENDS = {"MERGE_RECOMMENDED": True, "MERGE_NOT_RECOMMENDED": False}
_PUBLICATION = re.compile(r"#(issuecomment|pullrequestreview)-(\d+)$")
# What GitHub says of a review that was submitted. One that was dismissed was published all the same.
_SUBMITTED = ("COMMENTED", "APPROVED", "CHANGES_REQUESTED", "DISMISSED")
_KINDS = {"issuecomment": "issue_comment", "pullrequestreview": "review"}
_MENTION = re.compile(r"(?:[\w.-]+/[\w.-]+)?#\d+")  # prose: shown for tracing, proves nothing
_FOREIGN = {"repository_mismatch", "pr_mismatch"}

_RELATIONS = ("supersedes", "considers", "responds_to")

Publication = tuple[str, int]


def snapshot(data: Mapping[str, Any]) -> Snapshot:
    base = data.get("base")
    sha = base.get("sha") if isinstance(base, Mapping) else None
    head = data.get("head_sha")
    return Snapshot(head if isinstance(head, str) else None, sha if isinstance(sha, str) else None)


def publication(artifact: Mapping[str, Any]) -> Publication | None:
    """(kind, numeric id) as ACP references name a GitHub publication. Its address only tells where nothing else does."""
    if "number" in artifact:
        return (artifact["kind"], artifact["number"]) if artifact["number"] is not None else None
    match = _PUBLICATION.search(str(artifact.get("url") or ""))
    return (_KINDS[match[1]], int(match[2])) if match else None


def foreign(rejected: Mapping[str, Any]) -> bool:
    """It was not accepted because it is about another PR, so nothing of this one is hidden in it."""
    return bool(_FOREIGN & set(rejected["reasons"]))


def submitted(artifact: Mapping[str, Any]) -> bool | None:
    """Whether a publication was submitted: None if GitHub does not say so of a review. A comment always was."""
    return True if artifact.get("channel") != "review" or artifact.get("state") in _SUBMITTED and moment(
        artifact.get("snapshot")) is not None else None


def inadmissible(artifact: Mapping[str, Any], head: Any) -> str | None:
    """Why what GitHub says of one publication does not sustain the report it carries, about ``head``; None if it does.

    GitHub ties a review to a commit, and that is the one it can be about. A comment has none: its report is all there is.
    """
    if artifact.get("ambiguous"):
        return "publication_ambiguous"  # a reference or a receipt that names it may be of the other
    if artifact.get("channel") != "review":
        return None
    if submitted(artifact) is None:
        return "review_submission_unknown"
    if artifact.get("commit") is None:
        return "review_commit_unknown"
    return None if artifact["commit"] == head else "review_of_another_commit"


def classified(report: Mapping[str, Any]) -> dict[str, Any]:
    """A report with what each publication of it is worth, for everybody who asks.

    One that is ``inadmissible`` is shown, and witnesses nothing: neither its id nor its date.
    If none is admissible the report is ``unsustained``. The first one published that is stands for the
    report where only one is shown, and of two of the same second the one with the first kind and number.
    """
    artifacts = []
    for artifact in report["artifacts"]:
        why = inadmissible(artifact, report["content"].get("head_sha"))
        artifacts.append({**{k: v for k, v in artifact.items() if k != "inadmissible"}, **({"inadmissible": why} if why else {})})
    found = {**{k: v for k, v in report.items() if k != "unsustained"}, "artifacts": artifacts}
    if not artifacts:
        return found
    artifacts.sort(key=_order)  # not by how they arrived
    good = _admissible(artifacts)
    return {**found, **{k: (good or artifacts)[0].get(k) for k in ("channel", "url", "snapshot")},
            **({} if good else {"unsustained": min(a["inadmissible"] for a in artifacts)})}


def _order(artifact: Mapping[str, Any]) -> tuple[Any, ...]:
    at, (kind, number) = moment(artifact.get("snapshot")), publication(artifact) or ("", 0)
    return at is None, at or 0, kind, number, str(artifact.get("node") or ""), str(artifact.get("url") or "")


def _admissible(artifacts: Iterable[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    return [a for a in artifacts if "inadmissible" not in a]


def _unedited(artifacts: Iterable[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    """Those whose text is the one they were published with, so that their date is the date of what they say."""
    return [a for a in artifacts if a.get("edited") is False]


def _dated(artifacts: Iterable[Mapping[str, Any]]) -> float | None:
    return min((at for a in artifacts if (at := moment(a.get("snapshot"))) is not None), default=None)


def _doubt(reason: str, source: str | None, report_type: Any, artifacts: Iterable[Mapping[str, Any]],
           copy_of: str | None = None) -> list[Doubt]:
    """A report that was not admitted, as what it may have been: none if its type assesses nothing."""
    if report_type in ROLE_TYPES["developer"]:
        return []
    roles = [role for role, types in ROLE_TYPES.items() if report_type in types]
    return [Doubt(reason, source, _as_it_is(artifacts), roles[0] if len(roles) == 1 else None, copy_of)]


def _as_it_is(artifacts: Iterable[Mapping[str, Any]]) -> float | None:
    """When something was first published with the text it has now: None if one of them may say otherwise, as an edition has no date."""
    artifacts = list(artifacts)
    return _dated(artifacts) if all(a.get("edited") is False and moment(a.get("snapshot")) is not None for a in artifacts) else None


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
              report_links: Any = None, finding_links: Any = None,
              reviewer_concludes: bool = False,
              located: Iterable[Publication | None] = (),
              locate: Callable[[str, Sequence[str], set[Publication]], Mapping[str, Any] | None] | None = None,
              unread: Iterable[tuple[str, str | None]] = (),
              ) -> Normalized:
    """Assessments, corrections and gaps of one PR.

    Two explicit reconciliations are accepted from the maintainer, for relations
    the published reports do not state: ``report_links`` ({report id: {relation:
    [report ids]}}, with the ACP relations) and ``finding_links`` ({finding key:
    finding key it duplicates}).

    ``reviewer_concludes``: this class of work has no architectural review, so
    the technical review concludes, unless the Architect assessed it anyway or a
    finding was corrected, blocking or not (workflow W07 leads to W08, which is
    the Architect's).

    ``located``: every publication of this PR, conforming report or not.
    ``locate(id, mentions, publications)``: where another PR verifiably states a
    finding, or None. ``unread``: (reason, where) of what was published on this PR and
    nobody read, so that no report can have accounted for it.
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
    accepted = [classified(r) for r in accepted if not r.get("unverified")]
    contents = {r["report_id"]: r["content"] for r in accepted}
    published = {publication(a): r["report_id"] for r in accepted for a in r["artifacts"]}
    published.pop(None, None)
    copies = {publication(a): a for r in accepted for a in r["artifacts"]}
    here = set(published) | set(located)
    gaps = [EvidenceGap(reason, where) for reason, where in unread]
    doubts = [Doubt(gap.reason, gap.source) for gap in gaps]
    for report in unverified:  # no reference to it can be trusted to settle it
        gaps.append(EvidenceGap("not_normatively_verified", report.get("url"), snapshot(report["content"])))
        doubts += _doubt("not_normatively_verified", report["report_id"], report["report_type"], report["artifacts"])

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

    unsustained = {r["report_id"]: r["unsustained"] for r in accepted if r.get("unsustained")}
    sources = {r["report_id"]: r["artifacts"] for r in accepted}
    dated = {r: _dated(_admissible(artifacts)) for r, artifacts in sources.items()}
    versioned = {r: _dated(_unedited(_admissible(artifacts))) for r, artifacts in sources.items()}  # when it already said this

    def linked(report_id: str, relation: str, target: str) -> bool:
        return target in (report_links.get(report_id) or {}).get(relation, ())

    def referenced(report_id: str, relation: str, target: str) -> list[Mapping[str, Any]]:
        """The very publications of ``target`` that a report names: another copy of it does not answer for them."""
        return [copies[p] for p in _references(contents[report_id], relation) if published.get(p) == target]

    def follows(later: str, earlier: str) -> bool | None:
        """Whether a report was published after what it names to replace, each as it is now; None if nothing tells.

        An edition has no date, so it has no place in an order. There, as in the same second, the maintainer may say so.
        """
        confirmed = linked(later, "supersedes", earlier)
        mine = (dated if confirmed else versioned)[later]
        dates = [moment(a.get("snapshot")) if "inadmissible" not in a and a.get("edited") is False else None
                 for a in referenced(later, "supersedes", earlier)]
        dates += [dated[earlier]] if confirmed else []
        holds = {None if at is None or mine is None else confirmed or None if at == mine else at < mine for at in dates}
        return True if True in holds else None if None in holds else False

    def without_force(report_id: str, relation: str, target: str) -> bool:
        """It names only copies that witness nothing, of a report that others sustain.

        Who considered one that was edited may have considered another text.
        """
        named = _admissible(referenced(report_id, relation, target))
        return target not in unsustained and not linked(report_id, relation, target) and not (
            _unedited(named) if relation == "considers" else named)

    def shown_before(report_id: str, target: str) -> bool:
        confirmed = linked(report_id, "supersedes", target)
        seen, mine = (_dated(sources[target]), dated[report_id]) if confirmed else (_as_it_is(sources[target]), versioned[report_id])
        return None not in (seen, mine) and seen < mine

    # What each one says it replaces, and whether it can. Only those that hold lead to the next one.
    alleged: dict[str, dict[str, bool | None]] = {}
    refused: list[tuple[str, str]] = []
    for report_id, content in contents.items():
        claimed = targets(report_id, "supersedes") & edges[report_id]
        alleged[report_id] = {t: follows(report_id, t) for t in claimed if contents[t]["role"] == content["role"]}
        if claimed - alleged[report_id].keys():
            refused.append(("supersedes_other_role", report_id))
        if report_id in unsustained:
            continue
        powerless = {t for relation in ("supersedes", "considers") for t in targets(report_id, relation) & edges[report_id]
                     if without_force(report_id, relation, t)}
        if powerless:
            refused.append(("reference_without_force", report_id))
        if any(not holds and t not in powerless and not (t in unsustained and shown_before(report_id, t))
               for t, holds in alleged[report_id].items()):
            refused.append(("supersedes_not_earlier", report_id))
    replaced = {r: {t for t, holds in edges_.items() if holds} for r, edges_ in alleged.items()}
    superseded = {r: _closure(r, replaced) for r in replaced}
    for reason, report_id in refused:
        gaps.append(EvidenceGap(reason, report_id, snapshot(contents[report_id]), frozenset(r for r in contents if report_id in (
            targets(r, "supersedes") if reason == "supersedes_other_role" else replaced[r]))))

    def responded(report_id: str) -> set[str]:
        """The reports it answers by a publication that stands: one that stands nowhere may be discussed, and is not answered."""
        return {t for t in targets(report_id, "responds_to") & edges[report_id]
                if linked(report_id, "responds_to", t) or _admissible(referenced(report_id, "responds_to", t))}

    def answers(report_id: str) -> set[str]:
        """What a correction shows that it is about, each relation by what it needs."""
        return responded(report_id) | replaced[report_id] | {
            t for t in targets(report_id, "considers") & edges[report_id]
            if linked(report_id, "considers", t) or t not in unsustained and not without_force(report_id, "considers", t)}

    traced = {r: answers(r) if c["role"] == "developer" else edges[r] for r, c in contents.items()}
    corrected = {r: {t for t in edges[r] if contents[t]["role"] == "developer"} for r, c in contents.items() if c["role"] == "developer"}
    # What it names and nobody finds, or is no report any more, may be what it answers.
    unproven = {r for r in corrected if edges[r] - traced[r] or _references(contents[r]) - published.keys()}
    considered = {}
    for report_id in contents:
        # What a report took into account, including through versions it replaces,
        # and the versions those reports had themselves replaced.
        direct = {t for r in superseded[report_id] | {report_id}
                  for t in {t for t in targets(r, "considers") & edges[r] if not without_force(r, "considers", t)} | {
                      # one that cannot be replaced was taken into account all the same
                      t for t in alleged[r] if t in unsustained and r not in unsustained and shown_before(r, t)}}
        considered[report_id] = frozenset(direct.union(*(superseded[t] for t in direct)))

    for report_id in contents:
        if report_id not in unsustained and ("reference_without_force", report_id) not in refused and any(
                t not in responded(report_id) for t in targets(report_id, "responds_to") & edges[report_id]):
            gaps.append(EvidenceGap("reference_without_force", report_id, snapshot(contents[report_id]), frozenset(
                r for r in contents if report_id in considered[r] | superseded[r])))

    def considered_by(reference: Publication | None) -> frozenset[str]:
        direct = {r for r, c in contents.items()
                  if reference is not None and reference in _references(c, "supersedes", "considers")}
        return frozenset(r for r in contents if r in direct or direct & superseded[r])

    for item in rejected:
        if not foreign(item):
            doubts += _doubt(",".join(item["reasons"]), item.get("url"), item.get("report_type"), [item["artifact"]])
            gaps.append(EvidenceGap(",".join(item["reasons"]), item.get("url"), snapshot(item),
                                    considered_by(publication(item["artifact"]))))

    for report_id, why in unsustained.items():
        # What it found is still there. What it would settle is not settled by it.
        gaps.append(EvidenceGap(why, report_id, snapshot(contents[report_id]), frozenset(
            r for r in contents if r not in unsustained and report_id in considered[r] | superseded[r])))
        doubts += _doubt(why, report_id, contents[report_id]["report_type"], sources[report_id])
    for report_id, artifacts in sources.items():
        for artifact in artifacts:  # it may have been there before the copy that counts
            if report_id not in unsustained and "inadmissible" in artifact:
                doubts += _doubt(artifact["inadmissible"], artifact.get("url"), contents[report_id]["report_type"], [artifact], report_id)

    stated = {r: _items(c) for r, c in contents.items() if c["report_type"] in ASSESSMENT_TYPES}
    origins: dict[tuple[str, str], frozenset[Finding]] = {}

    def origin(report_id: str, local_id: str) -> frozenset[Finding]:
        """Originating findings of an id, following the report's lineage."""
        if (report_id, local_id) not in origins:
            # What a correction answers is what it names; an id alone does not say which finding it is.
            named = _closure(report_id, traced) if contents[report_id]["role"] == "developer" else lineage[report_id]
            found = frozenset(f for other in named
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

    def untraced(report_id: str, item: Mapping[str, Any]) -> tuple[dict[str, Any], bool]:
        """(record, whether it leaves a gap) of an answered id no assessment here explains.

        ACP references always name this PR. So a delivery that responds to a
        publication we cannot find may answer a finding we do not see: a gap. One
        that responds to nothing claims no relation to this PR, and only informs.
        Another PR is its origin only when ``locate`` finds the finding there.
        """
        content = contents[report_id]
        answered = _references(content, "responds_to")
        mentions = sorted(set(_MENTION.findall(str(item.get("reason") or ""))))
        record = {"kind": "finding", "report": report_id, "id": item["id"], "proposal": item["proposal"],
                  "mentions": mentions}
        stated_later = any(i.get("id") == item["id"] and report_id not in lineage[r]
                           for r, items in stated.items() for i in items)
        if (content["report_type"] != "implementation-report" or answered & here or stated_later
                or targets(report_id, "responds_to")):
            return {**record, "status": "unknown"}, True
        source = locate(item["id"], mentions, answered) if locate and mentions else None
        if source:
            return {**record, "status": "external", "source": dict(source)}, False
        return {**record, "status": "unknown" if answered else "informative"}, bool(answered)

    assessments, corrections = [], []
    cited: list[dict[str, Any]] = []
    if here:
        for report_id, content in contents.items():
            # Not found is not foreign: it may have been deleted or be mistyped.
            cited += [{"kind": "publication", "status": "unknown", "report": report_id, "relation": r["relation"],
                          "target": f'{r["kind"]}:{r["id"]}'}
                         for r in content.get("references") or () if isinstance(r, Mapping)
                         and r.get("kind") in _KINDS.values() and (r["kind"], r.get("id")) not in here]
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
                observation = _observation(findings.pop(), report_id, at, item, content)
                if report_id in unsustained and observation.resolved:
                    observation = replace(observation, resolved=None, blocking=None)
                observations.append(observation)
            detail = content.get("assessment")
            detail = detail if isinstance(detail, Mapping) else {}
            additional = detail.get("additional_reviewer_required")
            assessments.append(Assessment(
                report_id, at, tuple(observations),
                supersedes=superseded[report_id], considers=considered[report_id],
                complete=_complete(content),
                decisive=isinstance(detail.get("verdict"), str) and report_id not in unsustained,
                recommends=None if report_id in unsustained else _RECOMMENDS.get(detail.get("verdict")),
                additional_review=additional if type(additional) is bool else None,
                role=content["role"], at=_as_it_is(_admissible(sources[report_id])),
                by=versioned[report_id], alleged=tuple(sorted({
                    **alleged[report_id], **dict.fromkeys(targets(report_id, "supersedes") - edges[report_id]),
                    **{f"{kind}:{number}": None for kind, number in _references(content, "supersedes")
                       if (kind, number) not in published}}.items()))))
        elif content["role"] == "developer":
            correction = Correction(report_id, at, responds_to=frozenset(
                t for r in superseded[report_id] | {report_id} for t in responded(r)),
                unproven=bool(unproven & (_closure(report_id, corrected) | {report_id})))
            delivery = content.get("delivery")
            if report_id in unsustained or not isinstance(delivery, Mapping) or delivery.get("state") != "PUBLISHED":
                corrections.append(correction)  # nothing was delivered, or nothing tells that it was
                continue
            answered: dict[str, set[str]] = {"FIX_REPORTED": set(), "DISPUTED": set()}
            for item in _items(content):
                if item.get("proposal") not in answered or not isinstance(item.get("id"), str):
                    continue
                findings = canonical(report_id, item["id"])
                if len(findings) == 1:
                    answered[item["proposal"]].add(findings.pop().key)
                    continue
                gap = True
                if not findings:
                    record, gap = untraced(report_id, item)
                    cited.append(record)
                if gap:
                    gaps.append(EvidenceGap(
                        "correction_finding_not_linked", f"{report_id}:{item['id']}", at,
                        frozenset(r for r in contents if report_id in considered[r])))
            corrections.append(replace(correction, fixed=frozenset(answered["FIX_REPORTED"]),
                                       disputed=frozenset(answered["DISPUTED"])))
    if reviewer_concludes and not any(a.decisive for a in assessments) and not any(c.answers for c in corrections):
        assessments = [a if a.report_id in unsustained else replace(
            a, decisive=True, additional_review=False, recommends=_reviewer_recommends(contents[a.report_id])) for a in assessments]
    return Normalized(tuple(assessments), tuple(corrections), tuple(gaps), tuple(cited), tuple(doubts))


def _reviewer_recommends(content: Mapping[str, Any]) -> bool | None:
    detail = content.get("assessment")
    detail = detail if isinstance(detail, Mapping) else {}
    # The checks are observed, not read from the report: they may finish after it.
    return {"NO_BLOCKERS": True, "CHANGES_REQUIRED": False}.get(detail.get("technical"))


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
