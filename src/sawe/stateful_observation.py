"""What a host's observer read of the execution of an operation the journal recorded (S-1b1).

A shadow plan already abstains while an operation of its work has not ended for good
(``sawe.planning_basis``). This module says why, from outside the journal: whether the
execution the journal recorded is queued, running or ended, or cannot be told. It does
not decide anything of the effect. A worker that ended, or a provider that says
"success", is not a proven effect: the verdict of an effect is given of its attempt by
the evidence the host judges (F03), and the operation keeps holding the plan.

The host installs an observer in code: a callable that, given an operation row and its
current attempt as the journal copy recorded them, reads the external state and answers
a list of readings, one per source it read, normalized to ``FIELDS``. It reads and
nothing else: it does not start, resend, mark or release anything. The host calls it
twice in the window of the query, and reads the journal file again at the end
(``planning_basis.journal_revision`` covers the attempts).

A reading is attributed to the operation only when its identity is the one recorded:
the same operation, attempt (identifier and number), executor, external execution id
(the ``dispatch_id`` recorded with the receipt of the current attempt) and Work Unit.
Without a recorded identity, an id the operation kept from an earlier attempt included,
the observer is not asked: there is nothing to look up by, and nothing is chosen by
time or by capability. A reading that names another identity is a conflict. A reading
that is partial, without a revision, or not the same when read again is not current.
Readings of one source at one revision that say different things are refused; sources
that disagree are not chosen between. Each of these is a reason to abstain; none is
ever a fact of the plan.

Nothing here knows what an executor, a review, a document or a job is: the host does.
"""
from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Callable, Iterable, Mapping, Sequence

from . import planning
from .journal import ACTIVE
from .planning import PlanningError

WORKER = ("queued", "running", "ended", "unknown")
RESULT = ("known", "unknown")  # whether the execution told its result; never whether the effect is proven
FIELDS = ("source", "revision", "scope", "complete", "operation_id", "attempt_id", "attempt_number", "executor",
          "external_execution_id", "worker_status", "result_status", "evidence_refs")
IDENTITY = ("operation_id", "attempt_id", "attempt_number", "executor", "external_execution_id", "scope")
# What the host's observer is: given the operation and its current attempt, as the journal copy recorded them.
Observer = Callable[[Mapping[str, Any], Mapping[str, Any]], Sequence[Mapping[str, Any]]]


@dataclass(frozen=True)
class Execution:
    source: str
    revision: str | None  # of the whole projection read, state, identity and coverage included
    scope: str | None
    complete: bool
    operation_id: str | None
    attempt_id: str | None
    attempt_number: int | None
    executor: str | None
    external_execution_id: str | None
    worker_status: str
    result_status: str
    evidence_refs: tuple[str, ...]

    def told(self) -> tuple[Any, ...]:
        return tuple(getattr(self, f) for f in FIELDS if f not in ("source", "revision"))


def _text(value: Any, path: str, *, unknown: bool = True) -> str | None:
    if (unknown and value is None) or (isinstance(value, str) and value):
        return value
    raise PlanningError("type", path, "must be a non-empty string" + (" or null" if unknown else ""))


def execution(data: Any, path: str) -> Execution:
    """Validate one reading an observer answered. Fails closed, saying where."""
    data = planning._keys(data, FIELDS, ("source", "revision", "complete", "worker_status", "result_status"), path)
    if type(data["complete"]) is not bool:
        raise PlanningError("type", f"{path}.complete", "must be true or false")
    number = data.get("attempt_number")
    if number is not None and (type(number) is not int or number < 1):
        raise PlanningError("type", f"{path}.attempt_number", "must be a positive integer or null")
    if data["worker_status"] not in WORKER:
        raise PlanningError("worker_status", f"{path}.worker_status", f"one of {', '.join(WORKER)}")
    if data["result_status"] not in RESULT:
        raise PlanningError("result_status", f"{path}.result_status", f"one of {', '.join(RESULT)}")
    refs = data.get("evidence_refs", [])
    if not isinstance(refs, (list, tuple)):
        raise PlanningError("type", f"{path}.evidence_refs", "must be a list")
    executor = data.get("executor")
    if executor is not None and not isinstance(executor, str):  # "" is an executor the journal records too
        raise PlanningError("type", f"{path}.executor", "must be a string or null")
    return Execution(
        source=_text(data["source"], f"{path}.source", unknown=False), revision=_text(data["revision"], f"{path}.revision"),
        scope=_text(data.get("scope"), f"{path}.scope"), complete=data["complete"],
        operation_id=_text(data.get("operation_id"), f"{path}.operation_id"),
        attempt_id=_text(data.get("attempt_id"), f"{path}.attempt_id"), attempt_number=number, executor=executor,
        external_execution_id=_text(data.get("external_execution_id"), f"{path}.external_execution_id"),
        worker_status=data["worker_status"], result_status=data["result_status"],
        evidence_refs=tuple(_text(r, f"{path}.evidence_refs[{i}]", unknown=False) for i, r in enumerate(refs)))


def identity(row: Mapping[str, Any], attempts: Sequence[Mapping[str, Any]]) -> tuple[Mapping[str, Any] | None, list[str]]:
    """(the current attempt, if the journal identified its execution; what is missing, if it did not).

    The external id of an operation is that of its current attempt only once that attempt has its own
    receipt: the journal records both in one transaction, and a later attempt starts without either.
    The operation keeps the id of an earlier attempt until then, and that id says nothing of this one.
    """
    attempt = next((a for a in attempts if a["number"] == row["attempt"]), None)
    later = any(a["number"] > row["attempt"] for a in attempts)
    missing = []
    if attempt is None or later:
        missing.append("attempt")
    elif attempt.get("receipt") is None or row["state"] == "intended":  # intended: what ran before was reopened
        missing.append("receipt")
    if not row.get("dispatch_id"):
        missing.append("external_execution_id")
    return (attempt, []) if not missing else (None, missing)


def observe(journal: Any, rows: Iterable[Mapping[str, Any]], observer: Observer) -> dict[str, Any]:
    """Ask ``observer`` of each operation of ``rows`` that has not ended and whose execution the journal
    identified. By operation: what it answered, or None if it could not answer. It asks nothing else."""
    told: dict[str, Any] = {}
    for row in rows:
        if row["state"] not in ACTIVE:
            continue
        attempt, missing = identity(row, journal.attempts(row["operation_id"]))
        if missing:
            continue
        try:
            told[row["operation_id"]] = list(observer(MappingProxyType(dict(row)), MappingProxyType(dict(attempt))))
        except Exception:  # an observer that fails says nothing; the host's own error is not a reading
            told[row["operation_id"]] = None
    return told


def _readings(told: Any, path: str) -> dict[str, Execution]:
    if not isinstance(told, (list, tuple)):
        raise PlanningError("type", path, "must be a list")
    found: dict[str, Execution] = {}
    for i, entry in enumerate(told):
        e = execution(entry, f"{path}[{i}]")
        seen = found.get(e.source)
        if seen is not None:
            if seen.revision == e.revision and seen.told() != e.told():
                raise PlanningError("contradiction", f"{path}[{i}]",
                                    f"{e.source!r} at {e.revision!r} says two things of one execution")
            if seen.revision != e.revision:
                raise PlanningError("duplicate_source", f"{path}[{i}].source", f"{e.source!r} is read twice")
        found[e.source] = e
    return found


def assess(journal: Any, rows: Iterable[Mapping[str, Any]], first: Mapping[str, Any], second: Mapping[str, Any], *,
           unit: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """(by operation, what the observation says, without anything raw; reasons to abstain). Pure over the copy.

    ``first`` and ``second`` are what ``observe`` answered at the start and at the end of the window.
    """
    summaries, reasons = [], []
    for row in rows:
        if row["state"] not in ACTIVE:
            continue
        op = row["operation_id"]
        attempt, missing = identity(row, journal.attempts(op))
        summary: dict[str, Any] = {"operation": op, "attempt": row["attempt"], "state": row["state"],
                                   "external_execution_id": None if missing else row["dispatch_id"],
                                   "sources": [], "status": "unknown"}
        if row.get("resource"):
            summary["resource"] = {"id": row["resource"], "released": None}  # nothing here proves a release
        summaries.append(summary)
        if missing:
            reasons.append({"code": "execution_identity_unknown", "operation": op, "attempt": row["attempt"],
                            "missing": missing})
            summary["status"] = "identity_unknown"
            continue
        expected = {"operation_id": op, "attempt_id": attempt["attempt_id"], "attempt_number": attempt["number"],
                    "executor": row.get("executor") or "", "external_execution_id": row["dispatch_id"], "scope": unit}
        if first.get(op) is None:
            reasons.append({"code": "execution_unobserved", "operation": op})
            continue
        before = _readings(first[op], f"execution.{op}.first")
        after = None if second.get(op) is None else _readings(second[op], f"execution.{op}.second")
        if not before:
            reasons.append({"code": "execution_unobserved", "operation": op})
            continue
        attributed = []
        for name, e in sorted(before.items()):
            again = None if after is None else after.get(name)
            if again is not None and again.revision == e.revision and again.told() != e.told():
                raise PlanningError("contradiction", f"execution.{op}.second",
                                    f"{name!r} at {e.revision!r} says two things of one execution")
            conflict = sorted(k for k, v in expected.items() if getattr(e, k) is not None and getattr(e, k) != v)
            unknown = sorted(k for k in expected if getattr(e, k) is None)
            current = None if e.revision is None or not e.complete or again is None else (
                again.revision == e.revision and again.complete)
            summary["sources"].append({"id": name, "revision": e.revision, "complete": e.complete, "current": current,
                                       "worker_status": e.worker_status, "result_status": e.result_status})
            if conflict:
                reasons.append({"code": "execution_identity_conflict", "operation": op, "source": name,
                                "fields": conflict})
            elif unknown:
                reasons.append({"code": "execution_identity_unknown", "operation": op, "source": name,
                                "missing": unknown})
            elif not e.complete:
                reasons.append({"code": "execution_incomplete", "operation": op, "source": name})
            elif current is None:
                reasons.append({"code": "freshness_unknown", "operation": op, "source": name})
            elif current is False:
                reasons.append({"code": "source_stale", "operation": op, "source": name, "revision": e.revision})
            else:
                attributed.append(e)
        if not attributed:
            continue
        said = {e.worker_status for e in attributed}
        if len(said) > 1:
            reasons.append({"code": "executions_disagree", "operation": op, "sources": sorted(e.source for e in attributed)})
            summary["status"] = "reconcile"
            continue
        status = said.pop()
        if status in ("queued", "running"):
            reasons.append({"code": "execution_running", "operation": op, "attempt": row["attempt"],
                            "worker_status": status})
            summary["status"] = "wait"
        elif status == "ended":  # what it did is for the verdict of its effect to say, not for the worker
            reasons.append({"code": "reconciliation_required", "operation": op, "attempt": row["attempt"],
                            "result_status": attributed[0].result_status})
            summary["status"] = "reconcile"
        else:
            reasons.append({"code": "execution_unknown", "operation": op})
    return summaries, reasons
