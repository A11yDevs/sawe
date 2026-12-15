"""The one way an operation is started: reserve, check again, attempt, record.

The host supplies what is particular: the checks made right before the effect,
the effect itself and how its receipt names the execution. An effect that fails
may have happened anyway, so it becomes ``uncertain`` and is never repeated here.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any, Callable, Iterable, Mapping, Sequence

from .journal import SLOT_STATES, Journal, JournalError
from .managed import PROVEN, UNKNOWN, unaccepted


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
           identify: Callable[[Mapping[str, Any]], Any], **reservation: Any) -> dict[str, Any]:
    """Start an operation at most once; returns the receipt of its attempt.

    ``recheck`` lists what no longer holds. ``start`` receives the attempt id.
    ``identify`` finds in the receipt the identity the executor gave.
    """
    prior = journal.find_active(target, capability, parameters)
    if prior is not None and prior["operation_key"] != key:
        raise JournalError(
            f"operation already recorded under another identity: {prior['operation_id']} ({prior['state']})")
    record, created = journal.reserve(operation_key=key, capability=capability, target=target,
                                      parameters=parameters, **reservation)
    operation_id = record["operation_id"]
    if not created:
        if record["state"] in ("failed", "not_committed"):
            raise JournalError(f"operation {operation_id} is {record['state']}; reopen it explicitly before retrying")
        raise JournalError(f"operation already recorded: {operation_id} ({record['state']})")
    return attempt(journal, operation_id, recheck=recheck, start=start, identify=identify)


def attempt(journal: Journal, operation_id: str, *, recheck: Callable[[], Sequence[str]],
            start: Callable[[str], Mapping[str, Any]],
            identify: Callable[[Mapping[str, Any]], Any]) -> dict[str, Any]:
    """One attempt of a reserved, or explicitly reopened, operation."""
    problems = list(recheck())
    if problems:
        journal.mark(operation_id, "not_committed", detail="; ".join(problems)[:500])
        raise JournalError("preconditions failed: " + "; ".join(problems))
    attempt_id = journal.begin_attempt(operation_id)
    try:
        receipt = start(attempt_id)
    except BaseException as exc:
        journal.record_failure(operation_id, attempt_id, f"{type(exc).__name__}: {exc}")
        raise
    identity = identify(receipt) if isinstance(receipt, Mapping) else None
    if not isinstance(identity, str) or not identity:
        detail = "invalid receipt: the executor did not identify the execution"
        journal.record_failure(operation_id, attempt_id, detail)
        raise JournalError(detail)
    journal.record_receipt(operation_id, attempt_id, receipt, dispatch_id=identity)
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
