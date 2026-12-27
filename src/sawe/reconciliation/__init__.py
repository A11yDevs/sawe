"""What the end of an execution, observed from outside the journal, lets the journal record (S-1b2).

The host's observer (``sawe.stateful_observation``) reads the external state of an operation the journal
recorded. This records, of that reading, the one thing it can sustain: that the worker of the identified
execution ended (``worker_completed``). Never the outcome of the effect: that is for the verdict of the effect,
given by the evidence of its attempt (F03), and ``worker_completed`` frees the writer and the slot without
saying that anything was done. A host may ask ``failed`` instead, by its own rules, for what it does not follow.

Three steps, as in F03:

- ``project`` (Python, rule P of the S-1b2 tables): from the journal and the two readings of the window, the
  typed facts of each operation. Identity, completeness and currency are computed as the S-1b1 computes them,
  by the same functions: an execution is identified by the receipt of the current attempt, or by the external
  id of an operation registered from an execution started elsewhere; without either, nobody is asked.
- ``judge`` (CLIPS, module ``sawe.reconciliation``, tables S and O): one run for every operation of the call.
  Each conclusion names the row of the tables it comes from.
- ``settle`` (Python): writes only what the rules settled, through ``Journal.mark`` at the revision read
  before the first reading. If anything was recorded of the operation since, nothing is written, and it is
  not tried again (X01): whoever calls again reconciles what there is then.

Nothing here starts, resends, reopens, receipts or abandons anything, and nothing here knows what an
executor, a provider or a host is.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any, Callable, Iterable, Mapping, Sequence

from .. import stateful_observation as observation
from ..journal import TERMINAL, JournalError, StaleError
from ..planning import PlanningError
from ..rules import Fact, Module, RuleError, Rules

MODULE = Module("sawe.reconciliation", 1, Path(__file__).parent / "rules" / "reconciliation.clp")
RULES = Rules(MODULE)
WANTED = ("source-verdict", "outcome", "settle")
ACTIVE = ("submitted", "uncertain")
DETAIL = "execution ended (reconciled); effect not proven"
# What the rules may settle, by the row that settles it: nothing else is ever written, whatever they say.
WRITES = {"O13": "worker_completed", "O14": "failed"}


@dataclass(frozen=True)
class Host:
    """What a host adds to a reconciliation: its modules of rules, loaded after this one, and its own facts
    of each operation, given its row and what its observer answered first (None if nothing)."""
    modules: tuple[Module, ...] = ()
    facts: Callable[[Mapping[str, Any], Any], Iterable[Fact]] = lambda row, first: ()


@dataclass(frozen=True)
class Projected:
    """One operation, as projected for the rules (P01 to P09)."""
    row: Mapping[str, Any]
    state: str  # P01: submitted, uncertain, intended, worker_completed or terminal
    identity: str  # P02-P04: attempt_receipt, registered or none
    attempt: Mapping[str, Any] | None
    missing: tuple[str, ...]
    revision: int  # read before the first reading
    revision_changed: bool  # P05
    observer: str  # P06: readings, unobserved or invalid
    sources: tuple[observation.Qualified, ...]  # P07-P09
    first: Any  # what the observer answered first, for the host's facts

    @property
    def operation_id(self) -> str:
        return self.row["operation_id"]

    def facts(self) -> list[Fact]:
        op = self.operation_id
        found: list[Fact] = [("operation", {"id": op, "state": self.state, "identity": self.identity,
                                            "revision-changed": _flag(self.revision_changed), "observer": self.observer})]
        for e in self.sources:
            found.append(("reading", {"operation": op, "source": e.source, "identity": e.identity,
                                      "complete": _flag(e.complete),
                                      "current": "unknown" if e.current is None else _flag(e.current),
                                      "worker": e.worker_status}))
        return found


@dataclass(frozen=True)
class Verdict:
    """What the rules concluded of one operation."""
    operation_id: str
    row: str
    outcome: str
    code: str | None
    sources: tuple[Mapping[str, Any], ...]
    state: str | None  # what to write; None: nothing
    revision: int
    trace: Mapping[str, Any]


def _flag(value: bool) -> str:
    return "true" if value else "false"


def state_of(state: str) -> str:
    """P01: what the rules know of a state of the journal."""
    return "terminal" if state in TERMINAL else state


def identity_of(row: Mapping[str, Any], attempts: Sequence[Mapping[str, Any]]
                ) -> tuple[str, Mapping[str, Any] | None, tuple[str, ...]]:
    """P02-P04: (attempt_receipt, registered or none; the attempt; what is missing). The identity of the S-1b1."""
    attempt, missing = observation.identity(row, attempts)
    if missing:
        return "none", None, tuple(missing)
    return ("registered" if attempt["attempt_id"] is None else "attempt_receipt"), attempt, ()


def project(journal: Any, row: Mapping[str, Any], first: Any, second: Any, *, unit: Any,
            revisions: tuple[int, int]) -> Projected:
    """The facts of one operation (P01 to P09), from the journal, the two readings and the revisions of the
    operation read before the first reading and after the second. Pure over what it is given."""
    kind, attempt, missing = identity_of(row, journal.attempts(row["operation_id"]))
    state = state_of(row["state"])
    sources: tuple[observation.Qualified, ...] = ()
    seen = "unobserved"
    if state in ACTIVE and kind != "none" and first:  # P06: None, [] or an error say nothing
        try:
            sources = tuple(observation.qualify(row["operation_id"], observation.expected(row, attempt, unit),
                                                first, second))
            seen = "readings"
        except PlanningError:
            seen = "invalid"
    return Projected(row, state, kind, attempt, missing, revisions[0], revisions[0] != revisions[1], seen, sources,
                     first)


def judge(projected: Sequence[Projected], host_facts: Iterable[Fact] = (), *, rules: Rules = RULES) -> list[Verdict]:
    """One run of the rules for every operation. Raises ``RuleError`` if they did not get to one answer of each."""
    found = rules.conclude([f for p in projected for f in p.facts()] + list(host_facts), WANTED)
    verdicts = []
    for p in projected:
        op = p.operation_id
        outcomes = [o for o in found["outcome"] if o["operation"] == op]
        settles = [s for s in found["settle"] if s["operation"] == op]
        if len(outcomes) != 1 or len(settles) > 1:
            raise RuleError(f"{op}: {len(outcomes)} outcomes and {len(settles)} settlements")
        [outcome] = outcomes
        verdicts.append(Verdict(
            op, outcome["row"], outcome["kind"], outcome["code"],
            tuple(dict(v) for v in found["source-verdict"] if v["operation"] == op),
            settles[0]["state"] if settles else None, p.revision, dict(found.trace)))
    return verdicts


def evidence(p: Projected, verdict: Verdict) -> dict[str, Any]:
    """What a settlement rests on, recorded with it: never a raw reading."""
    return {"row": verdict.row, **({"host_row": verdict.code} if verdict.row == "O14" else {}),
            "attempt_id": p.attempt and p.attempt["attempt_id"], "attempt_number": p.attempt and p.attempt["number"],
            "external_execution_id": p.row.get("dispatch_id"),
            "sources": [{"source": e.source, "revision": e.revision} for e in p.sources],
            "evidence_refs": sorted({r for e in p.sources for r in e.evidence_refs}),
            "rules": dict(verdict.trace["rules"]), "digest": verdict.trace["digest"]}


def settle(journal: Any, verdict: Verdict, projected: Projected, *, dry_run: bool = False) -> dict[str, Any] | None:
    """Write what the rules settled, at the revision read before the first reading; None if they settled nothing.

    Raises ``StaleError`` if anything was recorded of the operation since (X01); it is not tried again. With
    ``dry_run``, nothing is written, and what would be is answered.
    """
    if verdict.state is None:
        return None
    if WRITES.get(verdict.row) != verdict.state:  # never anything the tables do not write, whatever the rules said
        raise RuleError(f"{verdict.operation_id}: {verdict.row} does not write {verdict.state}")
    told = evidence(projected, verdict)
    if not dry_run:
        journal.mark(verdict.operation_id, verdict.state, revision=verdict.revision, detail=DETAIL, evidence=told)
    return {"state": verdict.state, "evidence": told}


def _reasons(p: Projected, verdict: Verdict) -> list[dict[str, Any]]:
    """Why nothing was written, in the words of the S-1b1: each source not attributed, and the operation's own."""
    reasons = [r for r in (observation.source_reason(e) for e in p.sources) if r is not None]
    if verdict.code == "execution_identity_unknown":
        reasons.append({"code": verdict.code, "missing": list(p.missing)})
    elif verdict.code is not None and verdict.code not in ("source_reasons", "host_override"):
        reasons.append({"code": verdict.code})
    return reasons


def _ask(observer: observation.Observer, row: Mapping[str, Any], attempt: Mapping[str, Any]) -> Any:
    try:
        return list(observer(MappingProxyType(dict(row)), MappingProxyType(dict(attempt))))
    except Exception:  # an observer that fails says nothing; the host's own error is not a reading
        return None


def _judged(operation_id: str, revision: int | None, now: int) -> None:
    if revision is not None and now != revision:
        raise StaleError(f"{operation_id} changed since it was judged ({revision} -> {now})")


def reconcile(journal: Any, rows: Iterable[Mapping[str, Any]], observer: observation.Observer, *,
              unit_of: Callable[[Mapping[str, Any]], Any], host: Host | None = None,
              dry_run: bool = False, revision: int | None = None) -> list[dict[str, Any]]:
    """Reconcile each operation of ``rows`` with what ``observer`` reads of its execution. By operation, what was
    concluded and whether it was written. An error of one operation is said of it, and the others go on.

    ``revision``: that of the only operation of ``rows`` that somebody judged. If it is another at any time until it is
    written, nothing is written and it is ``StaleError``."""
    host = host or Host()
    rules = Rules(MODULE, *host.modules) if host.modules else RULES
    projected: list[Projected] = []
    results: dict[str, dict[str, Any]] = {}
    host_facts: list[Fact] = []
    for given in rows:
        op = given["operation_id"]
        results[op] = {"operation_id": op, "state": given["state"], "attempt": None, "outcome": None, "row": None,
                       "reasons": [], "written": False}
        try:
            row, before = journal.current(op)
            _judged(op, revision, before)
            if row is None:
                raise JournalError(f"unknown operation: {op}")
            results[op].update(state=row["state"])
            kind, attempt, _ = identity_of(row, journal.attempts(op))
            results[op]["attempt"] = None if attempt is None else attempt["number"]
            first = second = None
            if state_of(row["state"]) in ACTIVE and kind != "none":
                first, second = _ask(observer, row, attempt), _ask(observer, row, attempt)
            _, after = journal.current(op)
            _judged(op, revision, after)
            p = project(journal, row, first, second, unit=unit_of(row), revisions=(before, after))
            if p.observer == "readings":
                host_facts.extend(host.facts(row, first))
            projected.append(p)
        except StaleError:
            raise
        except (JournalError, PlanningError, sqlite3.Error, KeyError, TypeError, ValueError) as exc:
            results[op].update(outcome="error", reasons=[{"code": "error", "detail": f"{type(exc).__name__}: {exc}"}])
    try:
        verdicts = judge(projected, host_facts, rules=rules)
    except RuleError as exc:  # nothing of this call is written
        for p in projected:
            results[p.operation_id].update(outcome="rules_failed", reasons=[{"code": "rules_failed", "detail": str(exc)}])
        return list(results.values())
    for p, verdict in zip(projected, verdicts):
        result = results[p.operation_id]
        result.update(outcome=verdict.outcome, row=verdict.row, reasons=_reasons(p, verdict))
        try:
            done = settle(journal, verdict, p, dry_run=dry_run)
        except StaleError:  # X01: recorded since it was read; not tried again
            if revision is not None:
                raise
            result.update(outcome="journal_changed", reasons=[{"code": "journal_changed"}])
            continue
        except (JournalError, RuleError, sqlite3.Error) as exc:
            result.update(outcome="error", reasons=[{"code": "error", "detail": f"{type(exc).__name__}: {exc}"}])
            continue
        if done is not None:
            result["settled" if not dry_run else "would_settle"] = done["state"]
            result["written"] = not dry_run
    return list(results.values())
