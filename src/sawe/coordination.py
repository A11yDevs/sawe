"""The one way an operation is started: reserve, check again, attempt, record.

The host supplies what is particular: the checks made right before the effect,
the effect itself and how its receipt names the execution. An effect that fails
may have happened anyway, so it becomes ``uncertain`` and is never repeated here. Only
an executor that knows that it did not says so, with ``NotStarted``.
"""
from __future__ import annotations

import hashlib
import json
from contextlib import suppress
from typing import Any, Callable, Iterable, Mapping, Sequence

from .journal import SLOT_STATES, Journal, JournalError, OperationExistsError, ResourceBusyError
from .managed import PROVEN, UNKNOWN, unaccepted


class NotStarted(RuntimeError):
    """Raised by ``start`` when it is known that nothing was started. In any doubt it is another exception.

    ``evidence``: who says it and how, recorded as it is with the event. Here it is not read."""

    def __init__(self, message: str, evidence: Mapping[str, Any] | None = None):
        super().__init__(message)
        self.evidence = evidence


def _not_begun(journal: Journal, operation_id: str, exc: BaseException, what: str) -> None:
    """Close a reservation whose start was never called, and say so in ``exc``. Only the type of ``exc`` is recorded: its
    text is of whatever failed. An attempt that somebody else began is not touched, and ``exc`` is never hidden."""
    with suppress(Exception):
        attempts = journal.attempts(operation_id)
        if not attempts or attempts[-1]["state"] not in ("started", "uncertain"):
            journal.mark(operation_id, "not_committed", detail=f"{what}: {type(exc).__name__}")
            exc.not_committed = operation_id


def operation_key(capability: str, target: str, parameters: Mapping[str, Any]) -> str:
    """Semantic identity of an activity: the same work has the same key.

    The domain leaves out of ``parameters`` whatever only says how it is executed.
    """
    unit = {"capability": capability, "target": target, "parameters": dict(parameters)}
    return hashlib.sha256(
        json.dumps(unit, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    ).hexdigest()


def submit(journal: Journal, *, key: str, capability: str, target: str, parameters: Mapping[str, Any],
           recheck: Callable[[], Sequence[str]], start: Callable[[str], Mapping[str, Any]],
           identify: Callable[[Mapping[str, Any]], Any],
           bind_expectation: Callable[[Mapping[str, Any], str], Mapping[str, Any]] | None = None,
           precall: Mapping[str, Any] | None = None, basis: Mapping[str, Any] | None = None,
           **reservation: Any) -> dict[str, Any]:
    """Start an operation at most once; returns the receipt of its attempt.

    ``recheck`` lists what no longer holds. ``start`` receives the attempt id.
    ``identify`` finds in the receipt the identity the executor gave. ``bind_expectation``, if given, completes
    the expectation of the reservation with the receipt and that identity, in memory: it is recorded with them.
    ``precall``: what the executor listed right before, recorded with the attempt (``Journal.begin_attempt``).
    ``basis``: if given, the guided basis recorded with the reservation in the same transaction.
    """
    record, created = journal.reserve(operation_key=key, capability=capability, target=target,
                                      parameters=parameters, basis=basis, **reservation)
    operation_id = record["operation_id"]
    if not created:
        if record["state"] in ("failed", "not_committed"):
            raise OperationExistsError(
                f"operation {operation_id} is {record['state']}; reopen it explicitly before retrying",
                operation_id=operation_id, state=record["state"],
            )
        raise OperationExistsError(
            f"operation already recorded: {operation_id} ({record['state']})",
            operation_id=operation_id, state=record["state"],
        )
    return attempt(journal, operation_id, recheck=recheck, start=start, identify=identify,
                   bind_expectation=bind_expectation, precall=precall)


def attempt(journal: Journal, operation_id: str, *, recheck: Callable[[], Sequence[str]],
            start: Callable[[str], Mapping[str, Any]],
            identify: Callable[[Mapping[str, Any]], Any],
            bind_expectation: Callable[[Mapping[str, Any], str], Mapping[str, Any]] | None = None,
            precall: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """One attempt of a reserved, or explicitly reopened, operation.

    Between the effect and its record nothing is asked of anybody: ``bind_expectation`` only computes. If it fails,
    the execution started all the same: its receipt and identity are recorded, and the operation is ``uncertain``.
    What is raised of an attempt left without a receipt names its operation, as ``uncertain``; or as ``not_committed``,
    if ``start`` said, with ``NotStarted``, that it started nothing, or if what comes before ``start`` failed.
    """
    try:
        problems = list(recheck())
    except BaseException as exc:
        _not_begun(journal, operation_id, exc, "the checks before the start failed")
        raise
    if problems:
        journal.mark(operation_id, "not_committed", detail="; ".join(problems)[:500])
        raise JournalError("preconditions failed: " + "; ".join(problems))
    try:
        attempt_id = journal.begin_attempt(operation_id, **({"precall": precall} if precall is not None else {}))
    except ResourceBusyError as exc:  # nothing was started: it keeps nobody else out
        journal.mark(operation_id, "not_committed", detail=str(exc)[:500])
        raise
    except BaseException as exc:
        _not_begun(journal, operation_id, exc, "the attempt was not recorded")
        raise
    try:
        receipt = start(attempt_id)
    except NotStarted as exc:
        journal.record_not_started(operation_id, attempt_id, f"{type(exc).__name__}: {exc}", evidence=exc.evidence)
        exc.not_committed = operation_id
        raise
    except BaseException as exc:
        journal.record_failure(operation_id, attempt_id, f"{type(exc).__name__}: {exc}")
        exc.uncertain = operation_id
        raise
    identity = identify(receipt) if isinstance(receipt, Mapping) else None
    if not isinstance(identity, str) or not identity:
        detail = "invalid receipt: the executor did not identify the execution"
        journal.record_failure(operation_id, attempt_id, detail)
        lost = JournalError(detail)
        lost.uncertain = operation_id
        raise lost
    if bind_expectation is None:
        journal.record_receipt(operation_id, attempt_id, receipt, dispatch_id=identity)
        return dict(receipt)
    try:
        bound = bind_expectation(receipt, identity)
        if not isinstance(bound, Mapping):
            raise TypeError("bound expectation must be a mapping")
        json.dumps(dict(bound), ensure_ascii=False)  # what cannot be recorded is not bound either
    except BaseException as exc:
        journal.record_receipt(operation_id, attempt_id, receipt, dispatch_id=identity)
        journal.mark(operation_id, "uncertain", detail=f"expectation not bound to the execution: {type(exc).__name__}")
        raise
    journal.record_receipt(operation_id, attempt_id, receipt, dispatch_id=identity, expectation=bound)
    return dict(receipt)


def unresolved(record: Mapping[str, Any]) -> bool:
    """An ended operation without a worker known to have stopped and a proven objective."""
    if record["state"] != "worker_completed":
        return False
    seen = json.loads(record["observation"] or "{}")
    return not ((seen.get("worker") or {}).get("status") == "ended"
                and (seen.get("objective") or {}).get("status") == PROVEN)


def pending_facts(records: Sequence[Mapping[str, Any]]) -> dict[str, bool]:
    """What the operations of one piece of work say to every transition about it."""
    return {"conflicting_operation_pending": any(r["state"] in SLOT_STATES for r in records),
            "operation_outcome_unproven": any(unresolved(r) for r in records)}


def held(records: Sequence[Mapping[str, Any]], rules: Mapping[str, Mapping[str, Sequence[str]]],
         names: Iterable[str], checks: Iterable[str]) -> dict[str, list[str]]:
    """Ended operations whose compliance the rules do not accept, by transition or stage.

    ``checks`` are the ones the domain makes; a check nobody made is unknown.
    """
    ended = {r["operation_id"]: (json.loads(r["observation"] or "{}").get("compliance") or {}).get("checks")
             or dict.fromkeys(checks, UNKNOWN) for r in records if r["state"] == "worker_completed"}
    return {name: [o for o, found in ended.items() if unaccepted(rules, found, name)] for name in names}
