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

``--not-started`` (#114) is for the attempt that left nothing to name. It takes both a proof and an authorization: two
equal readings of the whole list of workers and of ``dispatch-show --task``, once a start still on its way would have
been seen (D-120-4), without a dispatch of the task that may have run; and an exact ``settle_not_started``, which a human
types (``grants settle``, D-120-3). In any doubt it writes nothing.

A dispatch that failed as its brief was being delivered is no such proof: nobody knows that its agent read nothing. With
an exact ``abandon_operation`` a human may give it up and take that risk (``operation close --undelivered``, D-120-5).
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
# What settles an attempt without a receipt, by what Orca says of it: that it started nothing, or that its brief did not
# get through, which does not prove that nothing ran.
SETTLE, ABANDON = "settle_not_started", "abandon_operation"
RISK = "execution_not_disproven"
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


def one_line(text: Any) -> str | None:
    """What a failure says, for whoever reads it: one line, of a length to read, that a terminal shows as it is. It
    decides nothing."""
    if not isinstance(text, str):
        return None
    return "".join(c if c.isprintable() else "?" for c in " ".join(text.split())[:300]) or None


def _undelivered(orca: Orca, task: str, listed: Mapping[str, Any], shown: Mapping[str, Any]) -> tuple[bool, str | None]:
    """(whether the dispatch failed as its brief was being delivered, what the failure says) (A-27).

    Only fields decide, and all of them have to be there: one that was not sent is no proof that it is null."""
    if (listed["state"], listed["liveness"], shown.get("task_id"), shown.get("status")) != ("failed", "exited", task, "failed"):
        return False, None
    if not all(key in shown and shown[key] is None for key in ("brief_fetched_at", "last_heartbeat_at")):
        return False, None
    ending = orca.ending(listed["dispatchId"])
    return (ending["task"], ending["state"], ending["liveness"], ending["stage"]) == (
        task, "failed", "exited", "dispatch_input"), one_line(shown.get("last_failure")) or one_line(ending["error"])


def _became(orca: Orca, task: str, before: set[str]) -> tuple[str | None, dict[str, Any], str | None]:
    """(why it is not proven that nothing of the attempt started, what was read, what its failure says).

    The table of 1.2.0, §5.3. Only the dispatches of the task that were not listed ``before`` the call count. One that
    ended without having been materialized started nothing. One alone, whose brief was not delivered, is told apart
    (``brief_not_delivered``). Any other may have run, and is for ``recover --dispatch``."""
    try:
        inventory, shown = orca.inventory(), orca.dispatched(task)
        if inventory.incomplete is not None:
            return "inventory_incomplete", {"detail": inventory.incomplete}, None
        mine = {w["dispatchId"]: w for w in inventory.workers if w["taskId"] == task and w["dispatchId"] not in before}
        there = shown["id"] if shown is not None else None
        read = {"task": task, "dispatch": there, "workers": len(inventory.workers), "of_task": sorted(mine)}
        if there is not None and there not in mine and there not in before:  # one that nobody listed
            return "may_have_started", read, None
        if all(inventory.non_occupying.get(d) == "not_materialized" for d in mine):
            return None, read, None
        if len(mine) == 1 and there in mine:
            undelivered, cause = _undelivered(orca, task, mine[there], shown)
            if undelivered:
                return "brief_not_delivered", read, cause
        return "may_have_started", read, None
    except OrcaError as exc:
        return "orca_unavailable", {"detail": str(exc)[:300]}, None


def judged(source: Journal, orca: Orca, operation_id: str, now: float) -> dict[str, Any]:
    """What became of an attempt without a receipt, by two equal readings, and the attempt and revision it is said of.

    ``code`` is None if it is proven that it started nothing, ``brief_not_delivered`` if that is all Orca says of it
    (with its ``dispatch`` and ``cause``), or why neither can be said. Nothing is written."""
    current, revision = source.current(operation_id)
    attempts = source.attempts(operation_id)
    attempt = attempts[-1] if attempts else None
    said: dict[str, Any] = {"attempt": attempt, "revision": revision}
    if (state := state_of(current, attempt)) != "uncertain_no_receipt":
        return {**said, "code": state}
    events = _events(source, operation_id)
    bounds = window(events, attempt["attempt_id"])
    if bounds is None:
        return {**said, "code": "attempt_undated"}
    if now <= bounds[1]:  # a start that timed out may still be on its way
        return {**said, "code": "too_early", "seconds": int(bounds[1] - now) + 1}
    task = (json.loads(current["expectation"] or "{}").get("execution") or {}).get("task")
    if not isinstance(task, str) or not task:
        return {**said, "code": "task_unknown"}
    before = precall(events, attempt["attempt_id"]) or set()
    readings, cause = [], None
    for _ in range(2):
        why, read, cause = _became(orca, task, before)
        if why not in (None, "brief_not_delivered"):
            return {**said, "code": why, "read": read}
        readings.append((why, read))
    if readings[0] != readings[1]:  # the text of a failure is not compared: it decides nothing
        return {**said, "code": "reading_changed"}
    return {**said, "code": why, "read": read, **({"dispatch": read["dispatch"], "cause": cause} if why else {})}


def settlement(operation_id: str, attempt_id: str, dispatch: str | None = None) -> dict[str, Any]:
    """What an authorization to settle is for: this attempt of this operation and, to give it up, this dispatch (A-31)."""
    return {"operation": operation_id, "attempt": attempt_id, **({"dispatch": dispatch} if dispatch is not None else {})}


def _shown(said: Mapping[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in said.items() if k in ("read", "seconds", "dispatch", "cause")}


def _settled(journal: Journal, op: str, state: str, said: Mapping[str, Any], *, reason: str, now: float,
             authority: Mapping[str, Any], **more: Any) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    """(the operation as it was closed or None, what the answer says)."""
    attempt = said["attempt"]
    evidence = {"source": "orca", "failure": attempt["detail"], **_shown(said), "at": now, **more}
    try:
        return journal.settle(op, attempt["attempt_id"], state, reason=reason, evidence=evidence, authority=authority,
                              revision=said["revision"]), {}
    except StaleError:
        return None, {"kind": "abstain", "code": "journal_changed"}
    except JournalError as exc:
        return None, {"kind": "refused", "code": "journal_refused", "detail": str(exc)}


def not_started(journal: Journal, orca: Orca, row: Mapping[str, Any], *, reason: str, now: float, authorize: Any,
                settling: str | None = None, reading: Journal | None = None) -> dict[str, Any]:
    """Settle ``not_committed`` an attempt without a receipt, only if Orca proves, twice, that it started nothing, and
    ``authorize(attempt_id, None)`` gives the authority that covers it.

    ``settling``: the command that makes the authorization. ``reading``: decide on it, ask for no authorization, write
    nothing."""
    op = row["operation_id"]
    said = judged(reading or journal, orca, op, now)
    answer: dict[str, Any] = {"operation": op, "candidates": [], **_shown(said)}
    command = {"command": settling} if settling else {}
    if said["code"] is not None:
        return {**answer, "kind": "abstain", "code": said["code"], **(command if said["code"] == "brief_not_delivered" else {})}
    if reading is not None:
        return {**answer, "kind": "would_settle"}
    if (authority := authorize(said["attempt"]["attempt_id"], None)) is None:
        return {**answer, "kind": "abstain", "code": "authorization_required", **command}
    closed, why = _settled(journal, op, "not_committed", said, reason=reason, now=now, authority=authority)
    return {**answer, **why} if closed is None else {**answer, "kind": "not_started", "state": closed["state"]}


def undelivered(journal: Journal, orca: Orca, row: Mapping[str, Any], *, dispatch: str, reason: str, now: float,
                authorize: Any, settling: str | None = None) -> dict[str, Any]:
    """Give up an attempt whose only dispatch, the one a human names, failed as its brief was being delivered (A-27).

    The operation ends ``abandoned`` and its attempt stays ``uncertain``: that its agent read nothing is not proven, and
    the event says that risk."""
    op = row["operation_id"]
    said = judged(journal, orca, op, now)
    code = {None: "nothing_started", "brief_not_delivered": None}.get(said["code"], said["code"])
    if code is None and said["dispatch"] != dispatch:
        code = "dispatch_not_candidate"
    answer: dict[str, Any] = {"operation": op, **_shown(said)}
    if code is not None:
        return {**answer, "kind": "abstain", "code": code}
    if (authority := authorize(said["attempt"]["attempt_id"], dispatch)) is None:
        return {**answer, "kind": "abstain", "code": "authorization_required", **({"command": settling} if settling else {})}
    closed, why = _settled(journal, op, "abandoned", said, reason=reason, now=now, authority=authority, risk=RISK)
    return {**answer, **why} if closed is None else {
        **answer, "kind": "abandoned", "operation_id": op, "state": closed["state"], "risk": RISK}


def ok(answer: Mapping[str, Any]) -> bool:
    """Whether ``sawe operation recover`` ends well: it listed, would recover, or recovered."""
    return answer.get("kind") in _OK
