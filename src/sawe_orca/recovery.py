"""``sawe operation recover``: the receipt of an attempt that became ``uncertain`` without one, named by a human (S-1b3).

A ``worker-start`` that failed or timed out may have started a worker anyway. Orca takes no token of the caller, so
nothing recorded before the call identifies it. This lists what Orca has of the operation's task, reads each one
twice in full (``worker-show --full``), and gives the core (``sawe.recovery``) the facts of table C: whether the
reading is complete, whether another operation has that dispatch, whether its task and workspace are those of the
operation, whether it was already listed before the call (``precall``, D-S1b3-2), and whether it started in the
window of the attempt (D-S1b3-3). Nothing is chosen: a human names one, with a reason and an authorization
``recover_receipt`` (D-S1b3-1), and even a single candidate is only listed. Only ``worker-list`` and ``worker-show``
are asked of Orca; nothing is started or written there.

The recovered expectation is made by ``adapter.bound_expectation`` from what the reservation recorded and the record
of the dispatch (D-S1b3-5): nothing read of the PR now enters it. A contract is bound from the recorded purpose,
Work Unit, PR and frozen revisions; one that cannot be is ``unbindable`` (K07).
"""
from __future__ import annotations

import hashlib
import json
import time
from typing import Any, Mapping

from sawe import recovery
from sawe.journal import TERMINAL, Journal, JournalError, StaleError
from sawe_dev import effects as contracted_effects
from sawe_dev.operations import moment

from .adapter import EXECUTOR, bound_expectation, worktree_ref
from .orca import Orca, OrcaError, directory

RECOVER = "recover_receipt"
# The window of the start of a candidate (D-S1b3-3): from a while before the attempt, for the clocks, to the timeout of
# a start after the attempt became uncertain, and the clocks again.
CLOCK, TIMEOUT = 120.0, 90.0
BEFORE, AFTER = CLOCK, TIMEOUT + CLOCK
_SAME = ("dispatch", "run", "task", "worktree", "started_at")
_OK = ("list", "would_recover", "recover")


def _events(journal: Journal, operation_id: str) -> list[dict[str, Any]]:
    found = []
    for event in journal.events(operation_id):
        try:
            detail = json.loads(event["detail"]) if event["detail"] else None
        except ValueError:
            detail = None
        found.append({"at": event["at"], "kind": event["kind"], "detail": detail})
    return found


def _of_attempt(events: list[dict[str, Any]], kind: str, attempt_id: str) -> dict[str, Any] | None:
    return next((e for e in reversed(events) if e["kind"] == kind and isinstance(e["detail"], Mapping)
                 and e["detail"].get("attempt_id") == attempt_id), None)


def window(events: list[dict[str, Any]], attempt_id: str) -> tuple[float, float] | None:
    """From the start of the attempt, less the clocks, to when it became uncertain, plus a start's timeout and the clocks."""
    began, failed = _of_attempt(events, "attempt", attempt_id), _of_attempt(events, "uncertain", attempt_id)
    if began is None or failed is None:
        return None
    return began["at"] - BEFORE, failed["at"] + AFTER


def precall(events: list[dict[str, Any]], attempt_id: str) -> set[str] | None:
    """The dispatches listed right before the call of the attempt, or None if it recorded none (an older one)."""
    began = _of_attempt(events, "attempt", attempt_id)
    told = (began or {}).get("detail", {}).get("precall") if began else None
    return set(told["dispatch_ids"]) if isinstance(told, Mapping) else None


def digest(record: Mapping[str, Any]) -> str:
    return hashlib.sha256(json.dumps(dict(record), sort_keys=True, default=str).encode()).hexdigest()


def state_of(row: Mapping[str, Any], attempt: Mapping[str, Any] | None) -> str:
    """The ``state`` fact of table K."""
    if row["state"] in TERMINAL:
        return "terminal"
    if row["state"] != "uncertain":
        return "other_active"
    if attempt is not None and attempt["state"] == "uncertain" and attempt["receipt"] is None:
        return "uncertain_no_receipt"
    return "uncertain_with_receipt"


def _identity(record: Mapping[str, Any], row: Mapping[str, Any], execution: Mapping[str, Any]) -> str:
    """Of the task and the workspace of the operation, as recorded at its reservation."""
    task, worktree = record.get("task"), record.get("worktree")
    if not task or not worktree or not execution.get("task"):
        return "unknown"
    if task != execution["task"]:
        return "differs"
    if row.get("resource"):
        if not record.get("host"):
            return "unknown"
        return "match" if worktree_ref(record["host"], directory(worktree)).key == row["resource"] else "differs"
    expected = execution.get("worktree")
    if not isinstance(expected, str) or "::" not in expected:  # a selector, not the id Orca gives back
        return "unknown"
    return "match" if worktree == expected else "differs"


def _started(record: Mapping[str, Any], bounds: tuple[float, float] | None) -> str:
    when = moment(record.get("started_at")) if record.get("started_at") is not None else None
    if when is None or bounds is None:
        return "unknown"
    return "before" if when < bounds[0] else "late" if when > bounds[1] else "in_window"


def read_candidates(journal: Journal, orca: Orca, row: Mapping[str, Any], attempt: Mapping[str, Any],
                    named: str | None) -> tuple[list[dict[str, Any]], dict[str, Any], bool]:
    """The facts of table C of each dispatch of the operation's task, and of the one named; the records read; and
    whether the named one is known to Orca. Each record is read twice: the two readings have to agree."""
    preliminary = json.loads(row["expectation"] or "{}")
    execution = preliminary.get("execution") or {}
    events = _events(journal, row["operation_id"])
    bounds, before = window(events, attempt["attempt_id"]), precall(events, attempt["attempt_id"])
    try:
        inventory = orca.inventory()
        complete = inventory.incomplete is None
        listed = {w["dispatchId"] for w in inventory.workers if w.get("taskId") == execution.get("task")}
    except OrcaError:
        complete, listed = False, set()
    facts, records, known = [], {}, named is None
    for dispatch in sorted(listed | ({named} if named else set())):
        try:
            first, second = orca.worker(dispatch), orca.worker(dispatch)
        except OrcaError as exc:
            if dispatch == named and exc.code == "dispatch_not_found":
                continue  # Orca has none: it is no candidate
            first = second = None
        if dispatch == named:
            known = True
        same = first is not None and second is not None and all(first.get(k) == second.get(k) for k in _SAME)
        other = journal.by_dispatch(dispatch, row.get("executor") or "")
        facts.append({
            "dispatch": dispatch,
            "reading": "complete" if complete and same else "incomplete",
            "bound": "elsewhere" if other is not None and other["operation_id"] != row["operation_id"] else "free",
            "identity": _identity(first, row, execution) if first is not None else "unknown",
            "precall": "unknown" if before is None else "present" if dispatch in before else "absent",
            "started": _started(first, bounds) if first is not None else "unknown"})
        if first is not None:
            records[dispatch] = {"first": first, "second": second}
    return facts, {"records": records, "window": bounds, "precall": before}, known


def contract_decision(row: Mapping[str, Any], config: Mapping[str, Any]) -> dict[str, Any] | None:
    """Where the decision to bind a contract comes from: the reservation does not record it, so the profile at the
    recovery decides (R82-01), and says so. None for an operation dispatched without a purpose."""
    preliminary = json.loads(row["expectation"] or "{}")
    if "purpose" not in preliminary:
        return None
    contracts = (config.get("operations") or {}).get("contracts", [])
    try:
        asked = contracted_effects.contracted(config, preliminary)
    except ValueError:
        asked = None
    return {"decided_by": "profile_at_recovery", "asked": asked,
            "contracts": list(contracts) if isinstance(contracts, list) else contracts}


def recovered_expectation(row: Mapping[str, Any], record: Mapping[str, Any], config: Mapping[str, Any]
                          ) -> tuple[str, dict[str, Any] | None]:
    """(the ``expectation`` fact of table K, the expectation to record): from the reservation and the record alone."""
    preliminary = json.loads(row["expectation"] or "{}")
    if "purpose" not in preliminary:  # dispatched without one: nothing to bind (a legacy dispatch_developer)
        return "not_needed", None
    try:
        contract = None
        if contracted_effects.contracted(config, preliminary):
            contract = contracted_effects.contract(
                preliminary["purpose"], work_unit=preliminary["work_unit"], target=row["target"], profile=row["profile"],
                repository=row["target"].partition("#")[0], pr=preliminary.get("pr"),
                snapshot=preliminary.get("snapshot") or {}, operation=row["operation_key"],
                execution=f"{EXECUTOR}:{record['dispatch']}")
            if contracted_effects.unsupported(contract):
                return "unbindable", None
        started = moment(record.get("started_at"))
        return "bound", bound_expectation(
            preliminary, run=record.get("run"), agent=record["runtime"]["launched"], model=record["model"]["launched"],
            dispatch=record["dispatch"], started_at=started if started is not None else time.time(), contract=contract)
    except (ValueError, KeyError, TypeError):  # ContractError is a ValueError
        return "unbindable", None


def recover(journal: Journal, orca: Orca, row: Mapping[str, Any], *, config: Mapping[str, Any],
            authorize: Any, dispatch: str | None = None, reason: str | None = None, dry_run: bool = False,
            reading: Journal | None = None) -> dict[str, Any]:
    """What may be done with the operation, and, only when a human named a candidate and is authorized, do it.

    ``authorize(record)``: the authority that covers ``recover_receipt`` of the named record, or None. ``reading``: the
    journal the decision is made on (a copy, for ``dry_run``); ``journal`` is written only when it is not a dry run.
    """
    source = reading or journal
    op = row["operation_id"]
    current, revision = source.current(op)
    attempts = source.attempts(op)
    attempt = attempts[-1] if attempts else None
    state = state_of(current, attempt)
    answer: dict[str, Any] = {"operation": op, "candidates": [], **({"named": dispatch} if dispatch else {})}
    judged, trace_c, seen = [], None, {"records": {}, "window": None, "precall": None}
    if state == "uncertain_no_receipt":
        facts, seen, known = read_candidates(source, orca, current, attempt, dispatch)
        judged, trace_c = recovery.candidates(facts)
        answer["candidates"] = judged
    else:
        known = dispatch is None
    record = (seen["records"].get(dispatch) or {}).get("first") if dispatch else None
    expectation_fact, expectation = ("not_needed", None)
    if record is not None:
        expectation_fact, expectation = recovered_expectation(current, record, config)
    decision = contract_decision(current, config)
    if state == "uncertain_no_receipt":  # whoever authorizes sees it before anything is written
        answer["expectation"] = {"contract": decision, **({"status": expectation_fact} if record is not None else {})}
    authority = authorize(record) if record is not None and not dry_run else None
    named = recovery.named(judged, dispatch) if known else "not_candidate"
    decided, trace_k = recovery.decide({
        "state": state, "revision": "changed" if source.current(op)[1] != revision else "unchanged",
        "named": named, "expectation": expectation_fact,
        "authorization": "covered" if authority else "not_covered", "mode": "dry_run" if dry_run else "write"})
    answer.update(decided)
    if decided["kind"] != "recover":
        return answer
    chosen = next(j for j in judged if j["dispatch"] == dispatch)
    readings = seen["records"][dispatch]
    evidence = {
        "row_c": chosen["row"], **({"code_c": chosen["code"]} if "code" in chosen else {}), "row_k": decided["row"],
        "alternatives": [j for j in judged if j["dispatch"] != dispatch],
        "precall": "unknown" if seen["precall"] is None else "recorded", "window": list(seen["window"] or ()),
        "readings": [{"sha256": digest(readings["first"])}, {"sha256": digest(readings["second"])}],
        "record": dict(readings["first"]), "rules": {**trace_c["rules"], "digest": trace_c["digest"]},
        "contract": decision, "reason": reason}
    try:
        journal.recover_receipt(op, attempt["attempt_id"], dict(record), dispatch_id=dispatch, evidence=evidence,
                                authority=authority, revision=revision, expectation=expectation)
    except StaleError:
        return {**answer, "row": "K04", "kind": "abstain", "code": "journal_changed"}
    except JournalError as exc:
        return {**answer, "kind": "refused", "code": "journal_refused", "detail": str(exc)}
    return {**answer, "evidence": evidence}


def ok(answer: Mapping[str, Any]) -> bool:
    """Whether ``sawe operation recover`` ends well: it listed, would recover, or recovered."""
    return answer.get("kind") in _OK
