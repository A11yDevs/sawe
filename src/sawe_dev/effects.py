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
from functools import cached_property
from hashlib import sha256
from pathlib import Path
from typing import Any, Iterable, Iterator, Mapping, Sequence

from sawe.contracts import SHOWN, UNDETERMINED, WITNESSES, ContractError, against, requirements, witness, witnesses
from sawe.rules import Conclusions, Fact, Module, RuleError, Rules

from .findings import Normalized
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



# What each effect asks of what was seen, and which finding each publication is about. Another meaning is another version.
_REPORTS = Module("sawe_dev.reports", 1, Path(__file__).with_name("reports.clp"))
_DOUBTS = Module("sawe_dev.doubts", 1, Path(__file__).with_name("doubts.clp"))
_RULES = Module("sawe_dev.effects", 1, Path(__file__).with_name("effects.clp"))
DOUBTS, RULES = Rules(_REPORTS, _DOUBTS), Rules(WITNESSES, _REPORTS, _RULES)
VERSIONS = {**DOUBTS.versions, **RULES.versions}
# What the contracts that do not say their rules were made with. It is history: it does not follow the lines above.
BASELINE = {"sawe.witnesses": 1, "sawe_dev.reports": 1, "sawe_dev.doubts": 1, "sawe_dev.effects": 1}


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
    named: Mapping[str, str | None] = field(default_factory=dict)  # {revision: the longest name that git gave it here}
    pushed: Mapping[str, Mapping[str, Any]] = field(default_factory=dict)  # {revision: what is recorded of its last push}
    # Pushes of which only a part of the revision is known, and may be of several: {that part: which ones}.
    unidentified: Mapping[str, Sequence[str]] = field(default_factory=dict)
    whole: bool = False  # whether every push of this operation could be seen
    unlisted: Sequence[str] = ()  # places of this work where there may be publications that nobody told of
    known_at: Mapping[str, float] = field(default_factory=dict)  # {revision: since when its delivery is recorded}
    links: Mapping[str, Mapping[str, Any]] = field(default_factory=dict)  # {candidate: {strength, how}}
    others: Mapping[str, Sequence[str]] = field(default_factory=dict)  # {report id: other operations with proof of it}
    at: float | None = None


def candidates(binding: Mapping[str, Any], accepted: Iterable[Mapping[str, Any]]) -> dict[str, dict[str, Any]]:
    """Publications of this role since the dispatch, whatever their type: {reference: publication}.

    The reference covers the content and whether it was edited, and which publication it is and of what
    commit: what was shown of one is never taken for another, nor for a copy of it.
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
        version = json.dumps([report["content"], artifact.get("edited"), artifact.get("url"), artifact.get("commit")], sort_keys=True, ensure_ascii=False)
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


def keep(evaluation: dict[str, Any], known: Mapping[str, Mapping[str, Any]], examined: Examined) -> None:
    """What once proved something stays in the evaluation, also when nothing uses it any more, with what is in doubt of it.

    So do the revisions that were delivered, and when, whether or not the contract asks for any.
    """
    binding, seen = examined.binding, examined.seen
    try:
        doubted = examined.doubts
    except RuleError:  # nothing was concluded, so what was in doubt still is
        doubted = {ref: r["doubts"] for ref, r in known.items() if "doubts" in r}
    evaluation["evidence"] = {
        **{ref: r for ref, r in known.items() if r["kind"] in ("publication", "revision") and _claims(r["link"])},
        **{f"revision:{head}": _revision(binding, seen, head) for head in (*seen.revisions, *seen.unidentified)},
        **evaluation["evidence"]}
    for ref, record in evaluation["evidence"].items():
        evaluation["evidence"][ref] = {**{k: v for k, v in record.items() if k != "doubts"},
                                       **({"doubts": doubted[ref]} if ref in doubted else {})}


def without(contract: Mapping[str, Any], earlier: Mapping[str, Any], heads: Iterable[str]) -> dict[str, Any]:
    """An evaluation without the proofs that rested on having delivered these revisions, which nobody can tell any more.

    They are judged again by what is seen now. A publication is still whose it was: what it is about is what is not known.
    """
    last, heads = earlier.get("last") or earlier, set(heads)
    start, records = contract["binding"]["snapshot"].get("head"), last.get("evidence") or {}
    asked = {leaf["id"]: leaf for leaf in requirements(contract["requires"])}

    def rests(leaf: Mapping[str, Any], ref: str) -> bool:
        record = records.get(ref) or {}
        about = {part.get("head") for part in record.get("of") or (record,)} & heads
        reference = leaf["with"].get("reference")
        return bool(about) and (leaf["effect"] == "head_advanced" or reference == "produced" or reference == "own" and about != {start})
    return {**last, "requirements": [
        {**told, "witnesses": [w for w in told["witnesses"] if not rests(asked[told["id"]], w["ref"])]}
        for told in last.get("requirements", ())]}


def _revision(binding: Mapping[str, Any], seen: Seen, head: str) -> dict[str, Any]:
    """The record of a revision: whether this operation delivered it, how, and when its last known push began."""
    link = ({"strength": "confirmed", "how": "created" if seen.revisions[head] else "pushed"} if head in seen.revisions
            else {"strength": "associated", "how": "pushed", "candidates": list(seen.unidentified[head])}
            if head in seen.unidentified else {"strength": "none"})
    return {"kind": "revision", "origin": "git", "target": seen.target, "seen_at": seen.known_at.get(head, seen.at),
            "since": binding["snapshot"].get("head"), "modality": "observed", "head": head, "link": link,
            **({"named": seen.named[head]} if head in seen.revisions and seen.named.get(head) else {}),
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
            if k not in ("seen_at", "ref", "findings", "basis", "doubts", "named") and not k.startswith("pushed_")}


def _number(name: str) -> str:
    """GitHub's number of a publication, which its address and the reference to it have in common."""
    return name[len(name.rstrip("0123456789")):]


def deliveries(contract: Mapping[str, Any], found: Mapping[str, Mapping[str, Any]]) -> dict[str, Mapping[str, Any]]:
    """The candidates that are what the operation had to publish: validated, delivered and of an expected type."""
    types = report_types(contract)
    return {ref: p for ref, p in found.items() if p["at"] is not None and not p["report"].get("unverified")
            and p["report"]["report_type"] in types and (p["report"]["role"] != "developer" or _state(p["report"]["content"]) == "PUBLISHED")}


def _state(content: Mapping[str, Any]) -> Any:
    delivery = content.get("delivery")
    return delivery.get("state") if isinstance(delivery, Mapping) else None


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


# --- What was seen, as the rules take it -------------------------------------------------------

def _reports(binding: Mapping[str, Any], seen: Seen) -> Iterator[Fact]:
    """The publications of this pull request and what they say: the facts of ``reports.clp``."""
    said = seen.normalized
    yield "work", {"published": seen.target is not None, "since": int(binding["since"])}
    yield from (("asked", {"finding": key}) for key in binding["findings"])
    yield from (("known", {"type": name}) for name in _TYPES)
    for n, (read, r) in enumerate((*((True, r) for r in seen.accepted), *((False, r) for r in seen.unread))):
        moments = [at for a in r.get("artifacts") or [r["artifact"]] if (at := moment(a.get("snapshot"))) is not None]
        names, told = sorted(_names(r)), r.get("content") or {}
        yield "report", {"n": n, "read": read, "validated": read and not r.get("unverified"), "at": min(moments, default=None),
                         "id": _text(r.get("report_id")), "role": _text(r.get("role")), "type": _text(r.get("report_type")),
                         "state": _text(_state(told)), "url": _text(r.get("url")), "names": names, "numbers": [_number(name) for name in names]}
    for c in said.corrections:
        yield "correction", {"report": c.report_id}
        yield from (("answers", {"report": c.report_id, "finding": key}) for key in c.answers)
    for a in said.assessments:
        yield "assessment", {"report": a.report_id, "complete": a.complete}
        yield from (("supersedes", {"report": a.report_id, "other": other}) for other in (a.supersedes if a.claims is None else a.claims))
        yield from (("considers", {"report": a.report_id, "other": other}) for other in a.considers)
        yield from (("statement", {"report": a.report_id, "finding": o.finding.key, "local": o.finding.local_id, "assessed": bool(o.status)})
                    for o in a.observations)
    yield from (("lineage", {"report": report, "other": other}) for report, others in said.lineage.items() for other in others)
    yield from (("cited", {"report": c["report"], "status": _text(c.get("status")), "relation": _text(c.get("relation"))})
                for c in said.cited if c.get("report") is not None)
    for n, gap in enumerate(said.gaps):
        if gap.reason == "supersedes_not_earlier":
            continue  # the rules are given what it claims and when each one was published
        yield "gap", {"id": n, "reason": gap.reason, "source": gap.source, "report": gap.source and gap.source.partition(":")[0]}
        yield from (("acknowledged", {"gap": n, "by": by}) for by in gap.acknowledged_by)


def _text(value: Any) -> str | None:
    return value if isinstance(value, str) else None


def _basis(requirement: str, ref: str, of: str, basis: Iterable[str]) -> Iterator[Fact]:
    for told in basis:
        name = told.lstrip("?>")
        yield "basis", {"requirement": requirement, "ref": ref, "of": of, "mark": told[:len(told) - len(name)], "name": name,
                        "number": _number(name), "cited": ":" in name}


def _parts(requirement: str, ref: str, record: Mapping[str, Any], here: Iterable[str]) -> Iterator[Fact]:
    """The publications that something was made of, or the only one it is."""
    for part in record.get("of") or ({**record, "ref": ref},) if record.get("kind") in ("publication", "publications") else ():
        yield "part", {"requirement": requirement, "ref": ref, "of": part["ref"], "report": part.get("report"),
                       "at": moment(part.get("published_at")), "claimed": _claims(part.get("link") or {}), "whole": "of" not in record,
                       "here": part["ref"] in here, "findings": sorted(part.get("findings", ()))}


def doubts(binding: Mapping[str, Any], seen: Seen, earlier: Mapping[str, Any]) -> dict[str, dict[str, list[str]]]:
    """What publications were shown to say about a finding, and may have said about another: {reference: {finding: by}}.

    It is kept with each publication, whatever it was part of, until that same version is
    read again as saying so with what raised the doubt in sight.
    """
    return _doubts(binding, seen, earlier)[0]


def _doubts(binding: Mapping[str, Any], seen: Seen, earlier: Mapping[str, Any]) -> tuple[dict[str, dict[str, list[str]]], list[Mapping[str, Any]]]:
    last = earlier.get("last") or earlier
    records, here = last.get("evidence") or {}, set(candidates(binding, seen.accepted))
    facts: list[Fact] = []
    for ref, record in records.items():
        facts += (("kept", {"ref": ref, "report": record["report"], "here": ref in here, "finding": key, "by": sorted(by)})
                  for key, by in record.get("doubts", {}).items())
    for leaf in last.get("requirements", ()):
        for told in leaf["witnesses"]:
            record = records.get(told["ref"])
            if record and told.get("basis"):
                for part in record.get("of") or ({**record, "ref": told["ref"], "basis": told["basis"], "findings": binding["findings"]},):
                    facts += _basis(leaf["id"], told["ref"], part["ref"], part["basis"])
                    facts += (("named", {"finding": key, "local": key.rpartition(":")[2]}) for key in part["findings"])
                    facts += _parts(leaf["id"], told["ref"], {"kind": "publications", "of": [part]}, here)
    if seen.target is None or not facts:
        return {}, []
    concluded, found = DOUBTS.conclude([*_reports(binding, seen), *facts], ("doubt",)), {}
    for doubt in concluded["doubt"]:
        found.setdefault(doubt["ref"], {}).setdefault(doubt["finding"], set()).update(doubt["by"])
    return {ref: {key: sorted(by) for key, by in each.items()} for ref, each in found.items()}, [concluded.trace]


class Examined:
    """What the rules conclude of one operation: what ``sawe.contracts.evaluate`` asks of a domain.

    They run once, when the first answer is asked for, so that if they fail it is the evaluation that fails.
    """

    def __init__(self, contract: Mapping[str, Any], seen: Seen, earlier: Mapping[str, Any]):
        self.contract, self.seen, self.last = contract, seen, earlier.get("last") or earlier

    @property
    def binding(self) -> Mapping[str, Any]:
        return self.contract["binding"]

    @cached_property
    def found(self) -> dict[str, dict[str, Any]]:
        return candidates(self.binding, self.seen.accepted) if self.seen.target is not None else {}

    @cached_property
    def doubts(self) -> dict[str, dict[str, list[str]]]:
        return self._read_before[0]

    @cached_property
    def _read_before(self) -> tuple[dict[str, dict[str, list[str]]], list[Mapping[str, Any]]]:
        return _doubts(self.binding, self.seen, self.last)

    @cached_property
    def concluded(self) -> Conclusions:
        return RULES.conclude([*_reports(self.binding, self.seen), *self._facts()],
                              (*SHOWN, "joined", "joint", "gives", "contested", "touched", "changed"))

    def traces(self) -> list[Mapping[str, Any]]:
        return [*self._read_before[1], self.concluded.trace]

    def _facts(self) -> Iterator[Fact]:
        """What was asked and what links what was seen to this operation: the facts of ``effects.clp``."""
        start, seen = self.binding["snapshot"], self.seen
        for leaf in requirements(self.contract["requires"]):
            yield "wanted", {"requirement": leaf["id"], "effect": leaf["effect"], **{k: leaf["with"].get(k) for k in ("type", "reference", "previous")}}
        yield "start", {k: start.get(k) for k in ("head", "base", "source")}
        yield "now", {k: seen.current.get(k) for k in ("head", "base")}
        yield "pushes", {"whole": seen.whole}
        yield from (("unlisted", {"place": place}) for place in seen.unlisted)
        yield from (("revision", {"head": head, "created": created}) for head, created in seen.revisions.items())
        yield from (("unidentified", {"head": head}) for head in seen.unidentified)
        yield from (("published-by", {"report": report, "operation": o}) for report, others in seen.others.items() for o in others)
        yield from (("doubt", {"ref": ref, "finding": key, "by": by}) for ref, each in self.doubts.items() for key, by in each.items())
        place = {id(report): n for n, report in enumerate(seen.accepted)}
        for ref, p in self.found.items():
            link = seen.links.get(ref) or {}
            yield "version", {"ref": ref, "n": place[id(p["report"])], "head": p["head"], "base": p["base"], "link": link.get("strength"),
                              "claimed": _claims(link)}
        records = self.last.get("evidence") or {}
        for leaf in self.last.get("requirements", ()):
            for told in leaf["witnesses"]:
                ref, record = told["ref"], records.get(told["ref"]) or {}
                if ref in self.found:  # what links it may be better known now
                    record = {**record, "link": seen.links.get(ref) or record.get("link")}
                yield from _parts(leaf["id"], ref, record, self.found)
                if told.get("basis"):
                    yield "told", {"requirement": leaf["id"], "ref": ref, "report": record.get("report"), "role": record.get("role"),
                                   "at": moment(record.get("published_at"))}
                    yield from _basis(leaf["id"], ref, "", told["basis"])

    # What ``evaluate`` asks.

    def look(self, leaf: Mapping[str, Any]) -> tuple[list[dict[str, Any]], bool, str | None]:
        """The witnesses of one expected effect, whether there can be no others, and why not."""
        found, complete, reason = witnesses(
            self.concluded, leaf["id"], lambda ref, strength: self._evidence(leaf, ref, strength),
            lambda ref: _in_sight(self.seen, self.found[ref]["report"]["report_id"]) if leaf["effect"].startswith("findings_") else ())
        return [*found, *self._together(leaf, {w["ref"]: w for w in found})], complete, reason

    def _evidence(self, leaf: Mapping[str, Any], ref: str, strength: str) -> dict[str, Any]:
        if leaf["effect"] == "head_advanced":
            return _revision(self.binding, self.seen, ref.partition(":")[2])
        found, seen, link = self.found[ref], self.seen, self.seen.links.get(ref) or {}
        report, artifact = found["report"], found["artifact"]
        return {"kind": "publication", "origin": artifact.get("channel"), "modality": "observed", "target": seen.target,
                "report": report["report_id"], "type": report["report_type"], "role": report["role"], "url": artifact.get("url"),
                "head": found["head"], "base": found["base"], "published_at": artifact.get("snapshot"), "seen_at": seen.at,
                **({"commit": artifact.get("commit")} if artifact.get("channel") == "review" else {}),
                "edited": artifact.get("edited"), "validated": None if report.get("unverified") else True,
                "link": {"strength": strength, **{k: v for k, v in link.items() if k != "strength"}}}

    def _together(self, leaf: Mapping[str, Any], alone: Mapping[str, Mapping[str, Any]]) -> list[dict[str, Any]]:
        """Answers of one operation in more than one publication, which only together are all the ones asked."""
        joined = [f for f in self.concluded["joined"] if f["requirement"] == leaf["id"]]
        if not joined:
            return []
        parts = [alone[ref] for ref in sorted(f["ref"] for f in joined)]
        joint = {f["of"]: f["is"] for f in self.concluded["joint"] if f["requirement"] == leaf["id"]}
        strength, = {f["strength"] for f in joined}
        return [witness("+".join(w["ref"] for w in parts), realization=True, reference=joint.get("about"), attribution=strength,
                        applicability=joint.get("applies", UNDETERMINED), basis={b for w in parts for b in w["basis"]},
                        evidence={"kind": "publications", "modality": "derived", "of": [
                            {**w["evidence"], "ref": w["ref"], "basis": w["basis"], "findings": sorted(
                                f["finding"] for f in self.concluded["gives"] if (f["requirement"], f["ref"]) == (leaf["id"], w["ref"]))}
                            for w in parts]})]

    def contested(self, record: Mapping[str, Any]) -> set[str]:
        """Other operations with proof of something that was told before, if this one has it too."""
        return {f["by"] for f in self.concluded["contested"] if f["ref"] == record["ref"]}

    def refuted(self, leaf: Mapping[str, Any], told: Mapping[str, Any], record: Mapping[str, Any],
                now: Mapping[str, Any] | None) -> list[dict[str, Any]]:
        """What is now known against something that was proven, also if the publication itself is no longer there as it was."""
        def of(template: str) -> list[Mapping[str, Any]]:
            return [f for f in self.concluded[template] if (f["requirement"], f["ref"]) == (leaf["id"], told["ref"])]
        return [*(against(f["why"], f["by"], conclusive=f["conclusive"]) for f in of("objection") if f["when"] == "before"),
                *(against(f["why"], f["by"], conclusive=False, of={f["of"]: [f["finding"]]} if "of" in record else None) for f in of("touched")),
                *(against(f["why"], f["by"], conclusive=False) for f in of("changed"))]
