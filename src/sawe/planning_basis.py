"""What a shadow plan starts from, with where each known fact was read (S-1a).

``planning.plan`` takes facts as given. A host that plans one piece of work in its
query hands this module a reading instead: the sources it read, each with the
revision it read and the piece of work it is of; the facts, each known value
citing the sources and revisions it was read from; how much was read; and the
operations on the work. Only the host builds a reading, from what it read
itself: a receipt, revision or fact told by somebody else is not a source.

A known value enters the plan only with sources of this reading, of the same
revision and of the same piece of work. ``None`` stays unknown, and an absent
fact or a missing source is never ``False``. A value said to be the result of an
execution needs its operation, its attempt and the verdict already given of that
effect; without them it is unknown. A reading that says two things of one fact
from the same sources is refused; sources that disagree are not chosen between,
and the plan abstains. So does it for a source that is no longer current, or
whose currency is unknown, for an operation that may still be running, whose
outcome is uncertain or unresolved, and for a recommendation calculated on
another snapshot. An operation that has not ended for good (``worker_completed``
included) holds the plan too: its effect is not settled, unless the host says by which other one it is,
and this reading has that one, once and concluded. Whether that one proves it is for the host to judge.

A source is current when, read again at the end of the query, it was still at the
revision the facts were read at. That holds for the window of the query only, and
the sources are not one atomic snapshot: whatever runs later has to read them again.

Nothing here writes or decides what anything means: the host judged it.
``journal_revision`` digests what a journal reading the host passes says of one work.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Callable, Iterable, Mapping, Sequence

from . import planning
from .journal import ACTIVE, STATES
from .planning import PlanningError
from .work_unit import ResourceRef

KINDS = ("journal", "acquisition", "artifact")
ORIGINS = ("observed", "effect")  # an expected effect is never one of them
PROVEN = "proven"


@dataclass(frozen=True)
class Source:
    id: str
    kind: str
    revision: str | None  # of what was read; None when it is not known
    scope: str  # the piece of work it was read for
    current: bool | None  # whether it was still that revision when planned; None when not known


@dataclass(frozen=True)
class Effect:
    operation: str
    attempt: int
    verdict: str  # as already judged of that effect, such as "proven"


@dataclass(frozen=True)
class Claim:
    value: bool | None
    evidence: tuple[tuple[str, str], ...]  # (source, revision)
    origin: str
    effect: Effect | None
    gap: str | None


@dataclass(frozen=True)
class Operation:
    id: str
    attempt: int
    state: str
    superseded_by: str | None = None  # by which one its effect is settled, if that is known (``sawe.supersession``)


@dataclass(frozen=True)
class Reading:
    domain: str
    work_unit: str
    snapshot: Any
    sources: tuple[Source, ...]
    facts: Mapping[str, tuple[Claim, ...]]
    coverage: Mapping[str, Any]
    operations: tuple[Operation, ...]


def _name(value: Any, path: str) -> str:
    if not isinstance(value, str) or not value:
        raise PlanningError("type", path, "must be a non-empty string")
    return value


def _flag(value: Any, path: str, *, unknown: bool = False) -> bool | None:
    if type(value) is bool or (unknown and value is None):
        return value
    raise PlanningError("type", path, "must be true, false" + (" or null" if unknown else ""))


def _attempt(value: Any, path: str) -> int:
    if type(value) is not int or value < 0:
        raise PlanningError("type", path, "must be a non-negative integer")
    return value


def _keys(data: Any, allowed: tuple[str, ...], required: tuple[str, ...], path: str) -> Mapping[str, Any]:
    return planning._keys(data, allowed, required, path)


def _list(data: Any, path: str) -> list[Any]:
    if not isinstance(data, (list, tuple)):
        raise PlanningError("type", path, "must be a list")
    return list(data)


def reading(data: Any) -> Reading:
    """Validate what a host read, before anything is planned from it. Fails closed, saying where."""
    data = _keys(data, ("domain", "work_unit", "snapshot", "sources", "facts", "coverage", "operations"),
                 ("domain", "work_unit", "snapshot", "sources", "facts", "coverage", "operations"), "reading")
    domain, unit = _name(data["domain"], "reading.domain"), _name(data["work_unit"], "reading.work_unit")
    if data["snapshot"] is None:
        raise PlanningError("missing", "reading.snapshot", "the snapshot the reading was made on is required")
    sources: dict[str, Source] = {}
    for i, entry in enumerate(_list(data["sources"], "reading.sources")):
        path = f"reading.sources[{i}]"
        entry = _keys(entry, ("id", "kind", "revision", "scope", "current"), ("id", "kind", "revision", "scope", "current"), path)
        name = _name(entry["id"], f"{path}.id")
        if name in sources:
            raise PlanningError("duplicate_source", f"{path}.id", f"{name!r} is listed twice")
        if entry["kind"] not in KINDS:
            raise PlanningError("source_kind", f"{path}.kind", f"one of {', '.join(KINDS)}")
        revision = None if entry["revision"] is None else _name(entry["revision"], f"{path}.revision")
        sources[name] = Source(name, entry["kind"], revision, _name(entry["scope"], f"{path}.scope"),
                               _flag(entry["current"], f"{path}.current", unknown=True))
    operations = []
    for i, entry in enumerate(_list(data["operations"], "reading.operations")):
        path = f"reading.operations[{i}]"
        entry = _keys(entry, ("id", "attempt", "state", "superseded_by"), ("id", "attempt", "state"), path)
        if entry["state"] not in STATES:
            raise PlanningError("operation_state", f"{path}.state", f"not a state of an operation: {entry['state']!r}")
        by = None if entry.get("superseded_by") is None else _name(entry["superseded_by"], f"{path}.superseded_by")
        if by is not None and entry["state"] != "worker_completed":
            raise PlanningError("operation_state", f"{path}.superseded_by", "only one whose worker ended is superseded")
        operations.append(Operation(_name(entry["id"], f"{path}.id"), _attempt(entry["attempt"], f"{path}.attempt"),
                                    entry["state"], by))
    coverage = _keys(data["coverage"], ("complete", "gaps"), ("complete",), "reading.coverage")
    gaps = _list(coverage.get("gaps", []), "reading.coverage.gaps")
    for i, gap in enumerate(gaps):
        _name(gap, f"reading.coverage.gaps[{i}]")
    if coverage["complete"] is True and gaps:
        raise PlanningError("coverage_incoherent", "reading.coverage.gaps", "a complete reading has no gaps")
    told = data["facts"]
    if not isinstance(told, Mapping):
        raise PlanningError("type", "reading.facts", "must be an object")
    facts = {}
    for fact, claims in told.items():
        planning._fact(fact, f"reading.facts.{fact}")
        built = []
        for j, claim in enumerate(_list(claims, f"reading.facts.{fact}")):
            built.append(_claim(claim, f"reading.facts.{fact}[{j}]", sources, unit))
        if not built:
            raise PlanningError("missing", f"reading.facts.{fact}", "a fact told is told by at least one claim")
        _consistent(built, f"reading.facts.{fact}")
        facts[fact] = tuple(built)
    return Reading(domain, unit, data["snapshot"], tuple(sources.values()), MappingProxyType(facts),
                   MappingProxyType({"complete": bool(_flag(coverage["complete"], "reading.coverage.complete")),
                                     "gaps": tuple(gaps)}), tuple(operations))


def _claim(data: Any, path: str, sources: Mapping[str, Source], unit: str) -> Claim:
    data = _keys(data, ("value", "evidence", "origin", "effect", "gap"), ("value", "origin"), path)
    value = _flag(data["value"], f"{path}.value", unknown=True)
    if data["origin"] not in ORIGINS:
        raise PlanningError("origin", f"{path}.origin", f"one of {', '.join(ORIGINS)}: an expected effect is not observed")
    evidence = []
    for k, item in enumerate(_list(data.get("evidence", []), f"{path}.evidence")):
        where = f"{path}.evidence[{k}]"
        item = _keys(item, ("source", "revision"), ("source", "revision"), where)
        name = _name(item["source"], f"{where}.source")
        if name not in sources:
            raise PlanningError("unknown_source", f"{where}.source", f"{name!r} is not a source of this reading")
        source = sources[name]
        if source.scope != unit:
            raise PlanningError("source_out_of_scope", f"{where}.source", f"{name!r} was read for {source.scope!r}, not {unit!r}")
        if source.revision is None:
            raise PlanningError("source_unrevised", f"{where}.source", f"the revision of {name!r} is not known")
        if item["revision"] != source.revision:
            raise PlanningError("revision_mismatch", f"{where}.revision",
                                f"{name!r} was read at {source.revision!r}, not {item['revision']!r}")
        evidence.append((name, source.revision))
    effect = None
    if data.get("effect") is not None:
        told = _keys(data["effect"], ("operation", "attempt", "verdict"), ("operation", "attempt", "verdict"), f"{path}.effect")
        effect = Effect(_name(told["operation"], f"{path}.effect.operation"),
                        _attempt(told["attempt"], f"{path}.effect.attempt"), _name(told["verdict"], f"{path}.effect.verdict"))
        if data["origin"] != "effect":
            raise PlanningError("origin", f"{path}.effect", "only the result of an execution names an effect")
    gap = data.get("gap")
    if value is None:
        if not isinstance(gap, str) or not gap:
            raise PlanningError("gap_missing", f"{path}.gap", "an unknown value says why it is unknown")
    elif not evidence:
        raise PlanningError("fact_unsourced", f"{path}.evidence", "a known value cites the sources it was read from")
    elif gap is not None:
        raise PlanningError("type", f"{path}.gap", "only an unknown value has a gap")
    return Claim(value, tuple(sorted(set(evidence))), data["origin"], effect, gap)


def _consistent(claims: Iterable[Claim], path: str) -> None:
    """One source, at one revision, cannot say two things of one fact: that reading contradicts itself."""
    said: dict[tuple[str, str], bool] = {}
    for claim in claims:
        if claim.value is None:
            continue
        for pair in claim.evidence:
            if said.setdefault(pair, claim.value) is not claim.value:
                raise PlanningError("contradiction", path, f"{pair[0]!r} at {pair[1]!r} says both true and false")


def qualify(read: Reading) -> tuple[dict[str, bool | None], list[dict[str, Any]], dict[str, Any]]:
    """(the facts a plan may start from, reasons to abstain, what they rest on). Pure."""
    operations = {o.id: o for o in read.operations}
    reasons: list[dict[str, Any]] = []
    for source in read.sources:
        if source.current is False:
            reasons.append({"code": "source_stale", "source": source.id, "revision": source.revision})
        elif source.current is None:
            reasons.append({"code": "freshness_unknown", "source": source.id})
    states: dict[str, list[str]] = {}
    for o in read.operations:
        states.setdefault(o.id, []).append(o.state)
    for o in read.operations:
        if o.state == "uncertain":
            reasons.append({"code": "operation_uncertain", "operation": o.id, "attempt": o.attempt})
        elif o.state in ACTIVE and states.get(o.superseded_by) != ["committed"]:  # a worker that ended has not settled its effect either
            reasons.append({"code": "operation_pending", "operation": o.id, "state": o.state})
    facts: dict[str, bool | None] = {}
    basis: dict[str, Any] = {}
    for fact, claims in sorted(read.facts.items()):
        values, why, cited = set(), [], set()
        for claim in claims:
            if claim.value is None:
                why.append({"code": "unknown", "gap": claim.gap})
                continue
            if claim.origin == "effect":
                problem = _unproven(claim.effect, operations)
                if problem is not None:  # without its verdict, the result of an execution is not known
                    why.append(problem)
                    continue
            values.add(claim.value)
            cited.update(s for s, _ in claim.evidence)
        if len(values) > 1:
            reasons.append({"code": "sources_disagree", "fact": fact})
            facts[fact], why = None, why + [{"code": "sources_disagree"}]
        else:
            facts[fact] = next(iter(values), None)
        basis[fact] = {"value": facts[fact], "sources": sorted(cited) if facts[fact] is not None else [],
                       **({"reasons": why} if facts[fact] is None else {})}
    summary = {"domain": read.domain, "work_unit": read.work_unit,
               "sources": [{"id": s.id, "kind": s.kind, "revision": s.revision, "current": s.current} for s in read.sources],
               "operations": [{"id": o.id, "attempt": o.attempt, "state": o.state,
                               **({} if o.superseded_by is None else {"superseded_by": o.superseded_by})} for o in read.operations],
               "facts": basis}
    return facts, reasons, summary


def qualified_projection(read: Reading) -> dict[str, Any]:
    """The qualified reading for guided proposals (D-G1-2, R95-03): each claim with value, origin and
    evidence, and each source with its scope, without ``current`` or timestamps.

    Any claim that ``qualify`` does not accept as known (unknown value, unproven/unlinked effect,
    or a fact whose sources disagree) enters with ``value: None``, never with the refused value.
    """
    operations = {o.id: o for o in read.operations}
    sources = [
        {"id": s.id, "kind": s.kind, "revision": s.revision, "scope": s.scope}
        for s in sorted(read.sources, key=lambda item: item.id)
    ]
    facts: dict[str, list[dict[str, Any]]] = {}
    for fact, claims in sorted(read.facts.items()):
        accepted_values: set[bool] = set()
        per_claim: list[tuple[bool | None, Claim]] = []
        for claim in claims:
            if claim.value is None:
                per_claim.append((None, claim))
                continue
            if claim.origin == "effect" and _unproven(claim.effect, operations) is not None:
                per_claim.append((None, claim))
                continue
            accepted_values.add(claim.value)
            per_claim.append((claim.value, claim))
        disagree = len(accepted_values) > 1
        facts[fact] = [
            {
                "value": None if disagree else val,
                "origin": claim.origin,
                "evidence": [{"source": s, "revision": r} for s, r in claim.evidence],
            }
            for val, claim in per_claim
        ]
    return {"sources": sources, "facts": facts}


def _unproven(effect: Effect | None, operations: Mapping[str, Operation]) -> dict[str, Any] | None:
    """Why a value said to be the result of an execution does not stand, if it does not."""
    if effect is None:
        return {"code": "effect_unlinked"}
    found = operations.get(effect.operation)
    if found is None or found.attempt != effect.attempt:
        return {"code": "effect_unlinked", "operation": effect.operation, "attempt": effect.attempt}
    if found.state != "committed" or effect.verdict != PROVEN:
        return {"code": "effect_unproven", "operation": effect.operation, "state": found.state, "verdict": effect.verdict}
    return None


def journal_rows(journal: Any, *, targets: Iterable[str], unit: tuple[str, str]) -> list[dict[str, Any]]:
    """The operations of one work in a journal: on its targets, or recorded for it, whatever their target;
    pending or ended. Each once, by identifier."""
    targets = sorted(set(targets))
    found = [*journal.pending(), *(journal.settled(targets) if targets else ()), *journal.of_unit(*unit)]
    rows = {r["operation_id"]: r for r in found if r["target"] in targets or (r.get("domain"), r.get("unit_id")) == tuple(unit)}
    return [rows[k] for k in sorted(rows)]


def journal_revision(journal: Any, *, targets: Iterable[str], unit: tuple[str, str],
                     refs: Sequence[ResourceRef] = ()) -> str:
    """A digest of what a journal says of one work: its operations and their attempts, its record and
    references, and the units associated with ``refs``. Two readings with the same digest said the same of it."""
    rows = journal_rows(journal, targets=targets, unit=unit)
    told = {"operations": rows, "unit": journal.unit(*unit),
            "references": journal.references(*unit), "associated": [journal.units_with(unit[0], ref) for ref in refs]}
    attempts = {r["operation_id"]: found for r in rows if (found := journal.attempts(r["operation_id"]))}
    if attempts:  # each attempt as recorded, receipt included: an observation is of one of them
        told["attempts"] = attempts
    return hashlib.sha256(json.dumps(told, sort_keys=True, default=str).encode()).hexdigest()


def observed(data: Any, transitions: Iterable[Mapping[str, Any]], told: Any, proposal: Mapping[str, Any], *,
             capabilities: Iterable[str] | None = None, contracts: Mapping[str, str | None] | None = None,
             executions: Callable[[], tuple[list[dict[str, Any]], list[dict[str, Any]]]] | None = None,
             include_qualified: bool = False, **how: Any) -> dict[str, Any]:
    """``planning.shadow`` over a qualified reading: the facts, snapshot and coverage come from it alone.

    ``executions``, when the host observes them (``sawe.stateful_observation.assess``): what was observed of
    the operations of the work, and its reasons to abstain; never a fact. Its answer is ``execution_observation``.
    ``include_qualified``: when True, attaches ``qualified_reading`` (sources with scope and per-claim value,
    origin and evidence) for guided step proposals; omitted by default so ``sawe plan`` stays unchanged.
    """
    for key in ("snapshot", "coverage"):
        if key in how:
            raise TypeError(f"{key} comes from the reading")
    try:
        read = reading(told)
        observed_executions = None if executions is None else executions()
    except PlanningError as exc:
        return planning.invalid_model(exc, data, proposal, goal=how.get("goal"), checked=how.get("checked"),
                                      snapshot=told.get("snapshot") if isinstance(told, Mapping) else None)
    facts, reasons, summary = qualify(read)
    if proposal.get("snapshot") != read.snapshot:
        reasons.append({"code": "snapshot_mismatch"})
    abstain = [*how.pop("abstain", ()), *reasons, *(observed_executions[1] if observed_executions else ())]
    result = planning.shadow(data, transitions, facts, proposal, capabilities=capabilities, contracts=contracts,
                             abstain=abstain, snapshot=read.snapshot,
                             coverage={"complete": read.coverage["complete"], "gaps": list(read.coverage["gaps"])}, **how)
    result["observation_basis"] = summary
    if include_qualified:
        result["qualified_reading"] = qualified_projection(read)
    if observed_executions is not None:
        result["execution_observation"] = observed_executions[0]
    return result
