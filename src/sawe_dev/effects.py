"""Expected effects of an operation of software development, and the contracts made of them.

The catalogue is closed and versioned: changing what an effect or a contract means is a new
version, and the old one stays. Reports, findings and their relations arrive normalized;
who read them, and what links them to a dispatch, is the integration's.

An Architect who reassesses findings has two ways to do it, and the protocol decides which:
a reassessment has to supersede a previous assessment of the Architect, so where there is
none only an initial review can be published. That alternative is admitted there and nowhere
else, with the same snapshot, coverage and relations. It does not make the two types equal.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from hashlib import sha256
from typing import Any, Iterable, Mapping, Sequence

from sawe.contracts import CURRENT, HISTORICAL, STRENGTHS, UNDETERMINED, ContractError, against, all_of, requirements, witness
from sawe.snapshot import matches

from .findings import Assessment, Normalized
from .operations import moment
from .projection import reference

_TYPES = ("implementation-report", "correction-report", "technical-review", "architectural-review", "architectural-reassessment")
# ``start``: the snapshot the operation was registered with. ``produced``: a revision this
# operation delivered. ``own``: either of them, since a correction may only dispute.
_REFERENCES = ("start", "produced", "own")
EFFECTS: Mapping[str, Mapping[int, Mapping[str, Sequence[str]]]] = {
    "head_advanced": {1: {}},
    "report_published": {1: {"type": _TYPES, "reference": _REFERENCES}},
    "findings_answered": {1: {"type": ("correction-report",), "reference": _REFERENCES}},
    # ``previous``: what has to be true of the earlier assessments of the same role.
    "findings_assessed": {1: {"type": ("architectural-review", "architectural-reassessment"), "reference": _REFERENCES,
                              "previous": ("superseded", "absent")}},
}


_ASSESSMENTS = ("architectural-review", "architectural-reassessment")
_UNANSWERED, _UNASSESSED = "findings_not_answered", "findings_not_assessed"


def _effect(name: str, **parameters: str) -> dict[str, Any]:
    return {"effect": name, "version": 1, "with": parameters}


CONTRACTS: Mapping[tuple[str, int], Mapping[str, Any]] = {
    ("dev.implementation", 1): {"role": "developer", "requires": {"all_of": [
        _effect("head_advanced"), _effect("report_published", type="implementation-report", reference="produced")]}},
    ("dev.correction", 1): {"role": "developer", "requires": {"all_of": [
        _effect("report_published", type="correction-report", reference="own"),
        _effect("findings_answered", type="correction-report", reference="own")]}},
    ("dev.technical-review", 1): {"role": "reviewer", "requires": {"all_of": [
        _effect("report_published", type="technical-review", reference="start")]}},
    ("dev.architectural-review", 1): {"role": "architect", "requires": {"all_of": [
        _effect("report_published", type="architectural-review", reference="start")]}},
    ("dev.reassessment", 1): {"role": "architect", "requires": {"any_of": [
        _effect("findings_assessed", type="architectural-reassessment", reference="start", previous="superseded"),
        _effect("findings_assessed", type="architectural-review", reference="start", previous="absent")]}},
}


def contract(named: Any, *, role: str, reports: Iterable[str]) -> dict[str, Any]:
    """The contract a purpose names, if it fits the role and the reports of that purpose."""
    if not isinstance(named, Mapping) or set(named) != {"id", "version"} or type(named["version"]) is not int:
        raise ContractError("a purpose names its contract as {id, version}")
    known = CONTRACTS.get((named["id"], named["version"])) if isinstance(named["id"], str) else None
    if known is None:
        raise ContractError(f"unknown contract {named['id']}@{named['version']}")
    if known["role"] != role:
        raise ContractError(f"contract {named['id']}@{named['version']} is for the role {known['role']}, not {role}")
    if not set(reports) <= report_types(known):
        raise ContractError(f"contract {named['id']}@{named['version']} does not expect {', '.join(sorted(reports))}")
    return {"id": named["id"], "version": named["version"], "requires": known["requires"]}


def report_types(definition: Mapping[str, Any]) -> set[str]:
    """The types of report that a contract can be satisfied with."""
    return {leaf["with"]["type"] for leaf in requirements(definition["requires"]) if "type" in leaf["with"]}


@dataclass(frozen=True)
class Seen:
    """What the integration read for one operation, each thing with what links it to this dispatch."""
    target: str | None = None  # None: there is nothing published to read yet
    current: Mapping[str, Any] = field(default_factory=dict)
    accepted: Sequence[Mapping[str, Any]] = ()
    unread: Sequence[Mapping[str, Any]] = ()  # publications about this work that could not be accepted
    normalized: Normalized = Normalized((), (), ())
    # Revisions this dispatch delivered, in no order: {revision: whether it also created it}.
    revisions: Mapping[str, bool] = field(default_factory=dict)
    pushed: Mapping[str, Mapping[str, Any]] = field(default_factory=dict)  # {revision: what is recorded of its last push}
    # Pushes of which only a part of the revision is known, and may be of several: {that part: which ones}.
    unidentified: Mapping[str, Sequence[str]] = field(default_factory=dict)
    whole: bool = False  # whether every push of this operation could be seen
    known_at: Mapping[str, float] = field(default_factory=dict)  # {revision: since when its delivery is recorded}
    links: Mapping[str, Mapping[str, Any]] = field(default_factory=dict)  # {candidate: {strength, how}}
    others: Mapping[str, Sequence[str]] = field(default_factory=dict)  # {report id: other operations with proof of it}
    at: float | None = None
    doubts: Mapping[str, Mapping[str, Sequence[str]]] = field(default_factory=dict)  # see ``doubts``


def candidates(binding: Mapping[str, Any], accepted: Iterable[Mapping[str, Any]]) -> dict[str, dict[str, Any]]:
    """Publications of this role since the dispatch, whatever their type: {reference: publication}.

    The reference covers the content and whether it was edited: what was shown of one
    version is never taken for another.
    """
    found = {}
    for report in accepted:
        if report["role"] != binding["role"]:
            continue
        dated = sorted((at, n) for n, a in enumerate(report["artifacts"]) if (at := moment(a.get("snapshot"))) is not None)
        at, n = dated[0] if dated else (None, 0)
        if at is not None and at < int(binding["since"]):
            continue
        artifact = report["artifacts"][n]
        version = json.dumps([report["content"], artifact.get("edited")], sort_keys=True, ensure_ascii=False)
        found[f"{report['report_id']}#{sha256(version.encode()).hexdigest()[:12]}"] = {
            "report": report, "artifact": artifact, "at": at, "head": report["head_sha"],
            "base": (report["content"].get("base") or {}).get("sha") if isinstance(report["content"].get("base"), Mapping) else None}
    return found


def claimed_publications(evaluation: Mapping[str, Any] | None) -> set[str]:
    """Reports this operation has a whole receipt of, whatever was concluded of them afterwards.

    The receipt is what was seen. That it is contested, or that the publication was edited, does not erase it.
    """
    evaluation = evaluation or {}
    records = {**((evaluation.get("last") or {}).get("evidence") or {}), **(evaluation.get("evidence") or {})}
    return {r["report"] for r in records.values() if r["kind"] == "publication" and _claims(r["link"])}


def _claims(link: Mapping[str, Any]) -> bool:
    """A command of this dispatch published it: what is missing for a proof, if anything, is about the publication."""
    receipt = link.get("receipt") or {}
    return link.get("strength") == "confirmed" or all(receipt.get(k) is True for k in ("succeeded", "published", "exclusive"))


def keep(evaluation: dict[str, Any], known: Mapping[str, Mapping[str, Any]], binding: Mapping[str, Any], seen: Seen) -> None:
    """What once proved something stays in the evaluation, also when nothing uses it any more, with what is in doubt of it.

    So do the revisions that were delivered, and when, whether or not the contract asks for any.
    """
    evaluation["evidence"] = {
        **{ref: r for ref, r in known.items() if r["kind"] in ("publication", "revision") and _claims(r["link"])},
        **{f"revision:{head}": _revision(binding, seen, head) for head in (*seen.revisions, *seen.unidentified)},
        **evaluation["evidence"]}
    for ref, record in evaluation["evidence"].items():
        evaluation["evidence"][ref] = {**{k: v for k, v in record.items() if k != "doubts"},
                                       **({"doubts": seen.doubts[ref]} if ref in seen.doubts else {})}


def _revision(binding: Mapping[str, Any], seen: Seen, head: str) -> dict[str, Any]:
    """The record of a revision: whether this operation delivered it, how, and when its last known push began."""
    link = ({"strength": "confirmed", "how": "created" if seen.revisions[head] else "pushed"} if head in seen.revisions
            else {"strength": "associated", "how": "pushed", "candidates": list(seen.unidentified[head])}
            if head in seen.unidentified else {"strength": "none"})
    return {"kind": "revision", "origin": "git", "target": seen.target, "seen_at": seen.known_at.get(head, seen.at),
            "since": binding["snapshot"].get("head"), "modality": "observed", "head": head, "link": link,
            **seen.pushed.get(head, {})}


def acquired(evidence: Mapping[str, Mapping[str, Any]], known: Mapping[str, Mapping[str, Any]]) -> None:
    """What is seen again as it was keeps when it was first seen. What was put together has no such moment: its parts have."""
    def simple(records: Mapping[str, Mapping[str, Any]]) -> list[tuple[str, Any]]:
        return [(p["ref"], p) for r in records.values() for p in r.get("of", ())] + [
            (ref, r) for ref, r in records.items() if "of" not in r]

    first = dict(simple(known))
    for ref, record in simple(evidence):
        was = first.get(ref)
        if was and _seen(was) == _seen(record):
            record["seen_at"] = was["seen_at"]


def _seen(record: Mapping[str, Any]) -> dict[str, Any]:
    """The record without what is not of the thing itself: when it was read, and its place in something else."""
    return {k: v for k, v in record.items()
            if k not in ("seen_at", "ref", "findings", "basis", "doubts") and not k.startswith("pushed_")}


def contested(record: Mapping[str, Any], seen: Seen) -> set[str]:
    """Other operations with proof of this evidence, or of a part of it that the others do not make up for.

    Without a receipt of its own there is nothing to contest: it is just somebody else's.
    """
    parts = [p for p in record.get("of") or (record,) if _claims(p.get("link") or {})]
    enough = _sustained([p for p in parts if not seen.others.get(p.get("report"))], seen)
    return {o for p in parts if not p.get("findings") or set(p["findings"]) - enough for o in seen.others.get(p.get("report"), ())}


def _sustained(parts: Iterable[Mapping[str, Any]], seen: Seen) -> set[str]:
    """Findings that these parts answer, without those whose identity is in doubt."""
    return {key for p in parts for key in p.get("findings", ()) if key not in seen.doubts.get(p["ref"], {})}


def doubts(binding: Mapping[str, Any], seen: Seen, earlier: Mapping[str, Any]) -> dict[str, dict[str, list[str]]]:
    """What publications were shown to say about a finding, and may have said about another: {reference: {finding: by}}.

    It is kept with each publication, whatever it was part of, until that same version is
    read again as saying so with what raised the doubt in sight.
    """
    if seen.target is None:
        return {}
    last = earlier.get("last") or earlier
    records, here = last.get("evidence") or {}, set(candidates(binding, seen.accepted))
    sight = {n for r in seen.accepted if not r.get("unverified") for n in _names(r)}
    found: dict[str, dict[str, set[str]]] = {}
    for ref, record in records.items():
        for key, by in record.get("doubts", {}).items():
            says = _says(seen, record["report"]) if ref in here else None
            if not (says is not None and key in says and set(by) <= sight):
                found.setdefault(ref, {})[key] = set(by)
    for leaf in last.get("requirements", ()):
        for told in leaf["witnesses"]:
            record = records.get(told["ref"])
            if not record or not told.get("basis"):
                continue
            for part in record.get("of") or ({**record, **told, "findings": binding["findings"]},):
                for key, by in _unsettled(seen, part, part["ref"] in here).items():
                    found.setdefault(part["ref"], {}).setdefault(key, set()).update(by)
    return {ref: {key: sorted(by) for key, by in sorted(each.items())} for ref, each in found.items()}


def _says(seen: Seen, report_id: str) -> set[str] | None:
    """The findings a report answers or assesses, as they are known now; None if it cannot be told."""
    correction = next((c for c in seen.normalized.corrections if c.report_id == report_id), None)
    if correction is not None:
        return set(correction.answers)
    assessment = next((a for a in seen.normalized.assessments if a.report_id == report_id), None)
    return None if assessment is None else {o.finding.key for o in assessment.observations if o.status}


def _unsettled(seen: Seen, part: Mapping[str, Any], here: bool) -> dict[str, set[str]]:
    """Findings of something proven which a publication that was already there, and was not in sight, leaves in doubt.

    ``here``: that same version can still be read, so it is asked again. If it cannot, or what
    it was read from is not all there, only a publication that it cited and nobody had read
    counts, and only if it states another finding by the same name: seeing less is no doubt.
    """
    basis, at = part["basis"], moment(part["published_at"])
    judged = {b for b in basis if b[0] not in "?>"}  # what was there and could not be read told nothing
    read = {r["report_id"]: r for r in seen.accepted if not r.get("unverified")}
    new = {i: _names(r) for i, r in read.items() if not _names(r) & judged and _earlier(r, at) is not False}
    says = _says(seen, part["report"]) if here else None
    lost = set(part["findings"]) - (says or set())
    if not new or not lost:
        return {}
    then = {b[1:] for b in basis if b.startswith(">") and ":" not in b}
    if says is not None and then <= set().union(*map(_names, read.values())):
        follows = seen.normalized.lineage.get(part["report"], frozenset())
        # If it no longer follows what it did, the new one broke the succession instead of entering it.
        kept = then <= {n for i in follows if i in read for n in _names(read[i])}
        by = {n for i, names in new.items() if i in follows or not kept for n in names}
        return {key: by for key in lost} if by else {}
    cited = {_number(b) for b in basis if ":" in b}
    stated = [(o.finding, new[a.report_id]) for a in seen.normalized.assessments if a.report_id in new
              and {_number(n) for n in new[a.report_id]} & cited for o in a.observations]
    return {key: by for key in lost if (by := {n for f, names in stated if f.key != key
                                               and f.local_id == key.rpartition(":")[2] for n in names})}


def _number(name: str) -> str:
    """GitHub's number of a publication, which its address and the reference to it have in common."""
    return name[len(name.rstrip("0123456789")):]


def deliveries(contract: Mapping[str, Any], found: Mapping[str, Mapping[str, Any]]) -> dict[str, Mapping[str, Any]]:
    """The candidates that are what the operation had to publish: validated, delivered and of an expected type."""
    types = report_types(contract)
    return {ref: p for ref, p in found.items() if p["at"] is not None and not p["report"].get("unverified")
            and p["report"]["report_type"] in types and (p["report"]["role"] != "developer" or _state(p["report"]) == "PUBLISHED")}


def _state(report: Mapping[str, Any]) -> Any:
    delivery = report["content"].get("delivery")
    return delivery.get("state") if isinstance(delivery, Mapping) else None


def look(binding: Mapping[str, Any], leaf: Mapping[str, Any], seen: Seen) -> tuple[list[dict[str, Any]], bool, str | None]:
    """The witnesses of one expected effect, whether there can be no others, and why not."""
    if seen.target is None:
        return [], False, "nothing_published_yet"
    if leaf["effect"] == "head_advanced":
        return _advances(binding, seen)
    hidden = [r for r in seen.unread if _may_be(r, (leaf["with"]["type"],))
              and ((at := moment(r["artifact"].get("snapshot"))) is None or at >= int(binding["since"]))]
    found = candidates(binding, seen.accepted)
    witnesses = [_published(binding, leaf, seen, ref, publication) for ref, publication in found.items()]
    if leaf["effect"] == "findings_answered":
        witnesses += _together(binding, seen, [(w, found[w["ref"]]["report"]) for w in witnesses])
    return witnesses, not hidden, "unreadable_publication" if hidden else "no_publication_of_this_role"


def _may_be(unread: Mapping[str, Any], types: Iterable[str]) -> bool:
    """A publication that could not be accepted may be of these types, unless it says it is of another one that is known."""
    return unread.get("report_type") in types or unread.get("report_type") not in _TYPES


def _together(binding: Mapping[str, Any], seen: Seen,
              published: Sequence[tuple[Mapping[str, Any], Mapping[str, Any]]]) -> list[dict[str, Any]]:
    """Answers of one operation in more than one publication, which only together are all the ones asked.

    What relates them is that each is an answer of this operation, so together they are
    worth what links the weakest one to it, and nothing that is somebody else's enters.
    """
    answers = {c.report_id: c.answers for c in seen.normalized.corrections}
    asked = set(binding["findings"])
    parts = [(w, asked & answers.get(r["report_id"], frozenset()) - set(seen.doubts.get(w["ref"], {}))) for w, r in published
             if not w["elsewhere"] and not w["conflict"] and w["reference"] is not False
             and all(why.startswith(_UNANSWERED) for why in w["why"])]
    for strength in reversed(STRENGTHS[1:]):
        pool = [(w, keys) for w, keys in parts if keys and STRENGTHS.index(w["attribution"]) >= STRENGTHS.index(strength)]
        if not asked or asked - set().union(*(keys for _, keys in pool)):
            continue
        if any(keys >= asked for _, keys in pool):
            return []  # one of them is enough
        pool.sort(key=lambda part: part[0]["ref"])
        refs, applies = [w["ref"] for w, _ in pool], {w["applicability"] for w, _ in pool}
        return [witness("+".join(refs), realization=True, reference=all_of(w["reference"] for w, _ in pool), attribution=strength,
                        applicability=applies.pop() if len(applies) == 1 else HISTORICAL if HISTORICAL in applies else UNDETERMINED,
                        basis={b for w, _ in pool for b in w["basis"]}, evidence={"kind": "publications", "modality": "derived", "of": [
                            {**w["evidence"], "ref": w["ref"], "findings": sorted(keys), "basis": w["basis"]} for w, keys in pool]})]
    return []


def _delivered(binding: Mapping[str, Any], seen: Seen) -> dict[str, bool | None]:
    """Revisions of this operation that are known to be past the one it started from.

    One it created is, even if it was registered later than that. One it only moved the
    branch to may be where it had started.
    """
    start = binding["snapshot"]
    return {head: True if created or start.get("source") == "no_pull_request" else
            None if start.get("head") is None else head != start["head"] for head, created in seen.revisions.items()}


def _applies(head: str | None, base: str | None, seen: Seen) -> str:
    return {True: CURRENT, False: HISTORICAL, None: UNDETERMINED}[matches({"head": head, "base": base}, {
        k: seen.current.get(k) for k in ("head", "base")})]


def _advances(binding: Mapping[str, Any], seen: Seen) -> tuple[list[dict[str, Any]], bool, str | None]:
    start, current, own = binding["snapshot"], seen.current.get("head"), _delivered(binding, seen)

    def one(head: str, value: bool | None, why: Sequence[str]) -> dict[str, Any]:
        evidence = _revision(binding, seen, head)
        return witness(f"revision:{head}", realization=value, reference=None if value is None else True,
                       attribution=evidence["link"]["strength"], why=why, evidence=evidence,
                       applicability=UNDETERMINED if current is None else CURRENT if head == current else HISTORICAL)

    why: Mapping[bool | None, list[str]] = {True: [], None: ["start_not_known"], False: ["head_not_advanced"]}
    found = [one(head, value, why[value]) for head, value in own.items()]
    found += [one(head, None, ["revision_not_identified"]) for head in seen.unidentified]
    # Somebody advanced it and nothing says who: it may have been this operation.
    if current is not None and current not in own and current != start.get("head"):
        known = start.get("head") is not None or start.get("source") == "no_pull_request"
        found.append(one(current, True if known else None, ["advanced_by_somebody" if known else "start_not_known"]))
    if current is None:
        return found, False, "head_not_read"
    # It may have been advanced and moved back: only all its pushes tell that it was not.
    return found, seen.whole, "head_not_advanced" if seen.whole else "pushes_not_all_seen"


def _published(binding: Mapping[str, Any], leaf: Mapping[str, Any], seen: Seen, ref: str,
               found: Mapping[str, Any]) -> dict[str, Any]:
    report, artifact, wanted = found["report"], found["artifact"], leaf["with"]
    valid, link = not report.get("unverified"), seen.links.get(ref) or {}
    strength = link.get("strength") or ("none" if found["at"] is None else "consistent")
    conditions: list[tuple[bool | None, str]] = [
        (report["report_type"] == wanted["type"], f"another_type:{report['report_type']}"),
        (True if valid else None, "not_validated"), (True if found["at"] is not None else None, "publication_date_not_known"),
        (report["role"] != "developer" or _state(report) == "PUBLISHED", "delivery_not_published")]
    evidence = {"kind": "publication", "origin": artifact.get("channel"), "modality": "observed", "target": seen.target,
                "report": report["report_id"], "type": report["report_type"], "role": report["role"], "url": artifact.get("url"),
                "head": found["head"], "base": found["base"], "published_at": artifact.get("snapshot"), "seen_at": seen.at,
                "edited": artifact.get("edited"), "validated": True if valid else None,
                "link": {"strength": strength, **{k: v for k, v in link.items() if k != "strength"}}}
    contrary: list[dict[str, Any]] = []
    if conditions[0][0] and valid:
        if leaf["effect"] == "findings_answered":
            conditions.append(_answers(binding, seen, report))
        elif leaf["effect"] == "findings_assessed":
            more, contrary = _assesses(binding, seen, report, evidence, wanted["previous"])
            conditions += more
    asked, differs = _about(binding, seen, found, wanted["reference"])
    others = sorted(seen.others.get(report["report_id"], ()))
    return witness(
        ref, realization=all_of(value for value, _ in conditions), reference=asked, attribution=strength,
        applicability=_applies(found["head"], found["base"], seen), why=[why for value, why in conditions if value is not True],
        differs=differs, elsewhere=others[0] if others and not _claims(link) else None, conflict=others if _claims(link) else (),
        against=contrary, basis=_in_sight(seen, report["report_id"]) if leaf["effect"] != "report_published" else (),
        evidence=evidence)


def _about(binding: Mapping[str, Any], seen: Seen, found: Mapping[str, Any], reference: str) -> tuple[bool | None, list[str]]:
    """Whether the report is about the state the contract refers to, or None if not known; and what is known to differ."""
    start, own = binding["snapshot"], _delivered(binding, seen)
    if reference == "start":
        return (matches({k: found[k] for k in ("head", "base")}, {k: start.get(k) for k in ("head", "base")}),
                [k for k in ("head", "base") if found[k] and start.get(k) and found[k] != start[k]])
    if own.get(found["head"]) or reference == "own" and found["head"] in (*own, start.get("head")):
        return True, []
    return (False, ["head"]) if reference == "produced" and found["head"] == start.get("head") else (None, [])


def _unresolved(normalized: Normalized, report_id: str) -> bool:
    """Something this report refers to could not be traced, so what it lacks may be there."""
    return (any(c.get("report") == report_id and c.get("status") == "unknown" for c in normalized.cited)
            or any(g.source is not None and g.source.partition(":")[0] == report_id for g in normalized.gaps
                   if g.reason != "supersedes_other_role"))  # that one is known, and wrong


def _covers(binding: Mapping[str, Any], seen: Seen, report_id: str, keys: Iterable[str], why: str) -> tuple[bool | None, str]:
    lacking = set(binding["findings"]) - set(keys)
    return (True if not lacking else None if _unresolved(seen.normalized, report_id) else False,
            f"{why}:{len(lacking)}_of_{len(binding['findings'])}")


def _answers(binding: Mapping[str, Any], seen: Seen, report: Mapping[str, Any]) -> tuple[bool | None, str]:
    """One publication answers every finding asked. An answer is not a resolution."""
    correction = next((c for c in seen.normalized.corrections if c.report_id == report["report_id"]), None)
    if not binding["findings"] or correction is None:
        return None, "answers_not_known"
    return _covers(binding, seen, report["report_id"], correction.answers, _UNANSWERED)


def _names(publication: Mapping[str, Any]) -> set[str]:
    """What identifies a publication, whatever its content comes to say."""
    artifacts = publication.get("artifacts") or [publication["artifact"]]
    return {str(reference(a.get("url")) or publication.get("report_id")) for a in artifacts}


def _in_sight(seen: Seen, report_id: str) -> list[str]:
    """Every publication there is now, and what this report was read from.

    ``?``: not read or validated or, as ``kind:number``, cited by this report and not found.
    ``>``: the same of its lineage: a report it refers to, or what one of those cites and is not found or read.
    """
    lineage = seen.normalized.lineage.get(report_id, frozenset())
    return [*(("?" if r.get("unverified") else "") + n for r in seen.accepted for n in _names(r)),
            *("?" + n for r in seen.unread for n in _names(r)),
            *(">" + n for r in seen.accepted if r["report_id"] in lineage for n in _names(r)),
            *(("?" if c["report"] == report_id else ">?") + c["target"] for c in seen.normalized.cited
              if "target" in c and c["report"] in {report_id, *lineage}),
            *(f">?unread:{_number(g.source)}" for g in seen.normalized.gaps  # found, but nobody could read it
              if g.source and g.acknowledged_by & {report_id, *lineage} and any(g.source == u.get("url") for u in seen.unread))]


def _earlier(other: Mapping[str, Any], at: float | None) -> bool | None:
    """Published before that moment; None if the dates, which come in seconds, cannot tell."""
    moments = [m for a in other.get("artifacts") or [other["artifact"]] if (m := moment(a.get("snapshot"))) is not None]
    return None if not moments or at in (None, min(moments)) else min(moments) < at


def _premises(binding: Mapping[str, Any], seen: Seen, previous: str, record: Mapping[str, Any],
              assessment: Assessment | None, basis: Iterable[str] = ()) -> list[dict[str, Any]]:
    """What is against an assessment having considered all there was and, if it is the initial one, against there being none.

    ``basis`` is what was in sight when this was shown to be so: it was judged then, and
    a later edit of it, or not being able to read it now, says nothing of that moment.
    """
    identity, at, judged = record["report"], moment(record["published_at"]), {b.lstrip("?>") for b in basis}
    reports = {r["report_id"]: r for r in seen.accepted}
    considers = assessment.considers if assessment else frozenset()
    acknowledged = {g.source for g in seen.normalized.gaps if assessment and identity in g.acknowledged_by}
    # What it cites and nobody found may be what it seems not to have considered.
    unresolved = _unresolved(seen.normalized, identity) if assessment else any(b.startswith("?") and ":" in b for b in basis)

    def there(some: Iterable[Mapping[str, Any]]) -> list[tuple[bool | None, set[str]]]:
        return [(when, names) for r in some if r.get("report_id") != identity and not (names := _names(r)) & judged
                and (when := _earlier(r, at)) is not False]

    def unseen(types: Sequence[str], but: Iterable[str | None] = ()) -> list[tuple[bool | None, set[str]]]:
        """Publications that may be of these types, could not be read or validated, and may have been there."""
        return there([*(u for u in seen.unread if _may_be(u, types) and u.get("url") not in but),
                      *(r for r in seen.accepted if r.get("unverified") and r["report_type"] in types)])

    def told(why: str, doubt: str, sure: list[set[str]], perhaps: list[set[str]]) -> list[dict[str, Any]]:
        return ([against(why, set().union(*sure), conclusive=True)] if sure else
                [against(doubt, set().union(*perhaps), conclusive=False)] if perhaps else [])

    # A correction of these findings that was already there has to have been considered.
    due = there(reports[c.report_id] for c in seen.normalized.corrections
                if c.answers & set(binding["findings"]) and c.report_id not in considers)
    # One that could not be read, or tied to a finding, may be of these.
    untied = there(reports[source] for g in seen.normalized.gaps if g.reason == "correction_finding_not_linked"
                   and not (assessment and identity in g.acknowledged_by)
                   and (source := str(g.source).partition(":")[0]) in reports)
    sure = [names for when, names in due if when and not unresolved]
    found = told("correction_not_considered", "correction_not_considered", sure,
                 [names for _, names in (*due, *untied, *unseen(("correction-report",), acknowledged))])
    if previous == "absent":
        assessed = {a.report_id for a in seen.normalized.assessments}
        others = [r for r in seen.accepted if r["role"] == record["role"] and r["report_id"] in assessed]
        replaces = [_names(r) for r in others if assessment and r["report_id"] in assessment.supersedes]  # it says so itself
        before = there(others)
        found += told("previous_assessment_exists", "previous_assessment_not_known", [*(n for when, n in before if when), *replaces],
                      [n for _, n in (*before, *unseen(_ASSESSMENTS))])
    return found


def refuted(binding: Mapping[str, Any], seen: Seen, leaf: Mapping[str, Any], told: Mapping[str, Any],
            record: Mapping[str, Any], now: Mapping[str, Any] | None) -> list[dict[str, Any]]:
    """What is now known against something that was proven, also if the publication itself is no longer there as it was.

    Only a publication that was not in sight then and may have been there can be. Seeing
    less than before is never against it.
    """
    basis = told.get("basis")
    if not basis or seen.target is None:
        return []
    if leaf["effect"] == "findings_assessed":
        same = now is not None and now["evidence"]["validated"]
        assessment = next((a for a in seen.normalized.assessments if a.report_id == record["report"]), None) if same else None
        found = _premises(binding, seen, leaf["with"]["previous"], record, assessment, basis)
        if found:
            return found
    parts = record.get("of") or ({**record, "ref": told["ref"], "findings": binding["findings"]},)
    asked = set(binding["findings"])
    lacking = asked - _sustained(parts, seen)
    touched = {p["ref"]: lost for p in parts if (lost := lacking & set(seen.doubts.get(p["ref"], {})))}
    if touched:
        why = _UNANSWERED if leaf["effect"] == "findings_answered" else _UNASSESSED
        return [against(f"{why}:{len(lacking)}_of_{len(asked)}", conclusive=False, of=touched if "of" in record else None,
                        by={n for ref, keys in touched.items() for key in keys for n in seen.doubts[ref][key]})]
    return _succession(seen, record, basis, now) if now is not None else []


def _succession(seen: Seen, record: Mapping[str, Any], basis: Iterable[str], now: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The same publication, with all it was judged from still there, is not seen to say the same: something new changed it."""
    read = {b for b in now["basis"] if b[0] not in "?>"}
    if now["realization"] is True or not {b for b in basis if b[0] not in "?>"} <= read or not now["why"]:
        return []
    at, judged = moment(record["published_at"]), {b for b in basis if b[0] not in "?>"}
    new = [n for r in seen.accepted if not r.get("unverified") and not _names(r) & judged and _earlier(r, at) is not False
           for n in _names(r)]
    return [against(why, new, conclusive=False) for why in now["why"] if not why.startswith(_UNASSESSED)] if new else []


def _assesses(binding: Mapping[str, Any], seen: Seen, report: Mapping[str, Any], record: Mapping[str, Any],
              previous: str) -> tuple[list[tuple[bool | None, str]], list[dict[str, Any]]]:
    """What the protocol and the contract ask of an assessment, and what is against it. Leaving a finding open is assessing it."""
    identity = report["report_id"]
    assessment = next((a for a in seen.normalized.assessments if a.report_id == identity), None)
    if assessment is None:
        return [(None, "assessment_not_known")], []
    contrary = _premises(binding, seen, previous, record, assessment)
    conditions: list[tuple[bool | None, str]] = [
        (True if assessment.complete else None, "assessment_not_complete"),
        _covers(binding, seen, identity, (o.finding.key for o in assessment.observations if o.status), _UNASSESSED),
        *((False if a["conclusive"] else None, a["why"]) for a in contrary)]
    if previous == "superseded":
        # Only an assessment of the same role that was already there can be the one it replaces.
        at, assessed = moment(record["published_at"]), {a.report_id for a in seen.normalized.assessments}
        others = [r for r in seen.accepted if r["role"] == report["role"] and r["report_id"] != identity]
        replaced = [_earlier(r, at) for r in others if r["report_id"] in assessment.supersedes & assessed]
        hidden = any(_earlier(r, at) is not False for r in (
            *(u for u in seen.unread if _may_be(u, _ASSESSMENTS)),
            *(r for r in seen.accepted if r.get("unverified") and r["report_type"] in _ASSESSMENTS)))
        return [*conditions, (True if True in replaced else None if None in replaced or _unresolved(seen.normalized, identity)
                              or hidden else False, "previous_assessment_not_superseded")], contrary
    if not binding["findings"]:  # nothing tells that it was these findings it had to look at
        conditions.append((None, "no_findings_asked"))
    if any(c.get("report") == identity and c.get("relation") == "supersedes" for c in seen.normalized.cited):
        conditions.append((None, "previous_assessment_not_known"))  # the one it says it replaces was not found
    return conditions, contrary
