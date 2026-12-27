"""``sawe reconcile`` of the operations dispatched through Orca, over ``sawe.reconciliation`` (S-1b2).

The observer reads Orca only, by ``worker-show``, and answers one reading in the form of the S-1b1. Orca knows the
dispatch (``dispatchId``) and its task, and nothing of the journal: the identity of the source is the dispatch. That
it is the dispatch of the current attempt is what the journal guarantees, since ``record_receipt`` writes both in one
transaction. So the observer checks itself what Orca can say (the dispatch, and the run and task of an execution
whose receipt bound it), and echoes from the journal what Orca cannot (operation, attempt, executor and scope).
Of an execution the receipt bound, the whole record is read (``worker-show --full``), and its dispatch, run and
task are compared as ``track`` compares them (``same_execution``).

Table W of the S-1b2 maps what Orca says to the status of the worker: ``exited`` with a terminal state is ended,
``live`` or ``running`` is running, anything else is unknown. The legacy rule of this host (table H, D-R3), in the
module ``sawe_orca.reconciliation``, settles ``failed`` an operation dispatched without a purpose whose worker
ended failed or cancelled: one that nothing follows has nothing that would settle it later.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Mapping

from sawe import reconciliation
from sawe.journal import ACTIVE, Journal, StaleError
from sawe.rules import Module
from sawe_dev.operations import is_followed

from .orca import Orca, OrcaError, OrcaMismatch, same_execution, summarized

MODULE = Module("sawe_orca.reconciliation", 1, Path(__file__).parent / "rules" / "reconciliation.clp")
SOURCE = "orca"
ENDED = ("succeeded", "failed", "cancelled")
EXECUTORS = ("", "orca")


def worker_of(found: Mapping[str, Any]) -> tuple[str, str]:
    """Table W: (worker_status, claim) of what Orca said of a dispatch."""
    if found.get("liveness") == "exited" and found.get("state") in ENDED:
        return "ended", found["state"]  # W01
    if found.get("liveness") in ("live", "running"):
        return "running", "other"  # W02
    return "unknown", "other"  # W03


def revision(found: Mapping[str, Any]) -> str:
    """Of the whole projection read: the same answer has the same revision, any change another."""
    told = {k: found.get(k) for k in ("dispatchId", "taskId", "run", "state", "liveness")}
    return hashlib.sha256(json.dumps(told, sort_keys=True).encode()).hexdigest()


def _bound(row: Mapping[str, Any]) -> Mapping[str, Any] | None:
    """The execution the receipt bound (dispatch, run and task), if the expectation names this very dispatch."""
    try:
        execution = (json.loads(row.get("expectation") or "{}") or {}).get("execution")
    except ValueError:
        return None
    bound = isinstance(execution, Mapping) and execution.get("dispatch") == row.get("dispatch_id")
    return execution if bound else None


def unit_of(row: Mapping[str, Any]) -> Any:
    return row.get("unit_id")


class Observer:
    """Reads Orca, by the dispatch the journal identified; never writes, starts or stops anything.

    ``told``: by operation, what Orca answered at each call, in the form ``sawe reconcile`` always said it.
    ``binding``: its version, as ``plan --bindings`` tells it (S-2b).
    """

    binding = "sawe_orca.reconciliation.observer@1"

    def __init__(self, orca: Orca):
        self.orca, self.told = orca, {}

    def __call__(self, row: Mapping[str, Any], attempt: Mapping[str, Any]) -> list[dict[str, Any]]:
        dispatch, execution = row["dispatch_id"], _bound(row)
        said: dict[str, Any] = {"orca": "not_found"}
        self.told.setdefault(row["operation_id"], []).append(said)
        try:
            # Of an execution the receipt bound, the whole record (``--full``): its run and task are checked, as
            # ``track`` checks them. Of any other, its state and liveness, as ``sawe reconcile`` always read them.
            found = self._full(dispatch) if execution is not None else summarized(self.orca.seen(dispatch), dispatch)
        except OrcaMismatch as exc:
            said.update(orca="unavailable", detail=str(exc))
            if not isinstance(exc.answered, str) or not exc.answered:
                return []  # in no form a record has: nothing is read of it
            found = {"dispatchId": exc.answered}  # of another dispatch: a reading whose identity is not this one
        except OrcaError as exc:
            if exc.code == "dispatch_not_found":
                return []
            said.update(orca="unavailable", detail=str(exc))
            return []
        if found is None:
            return []
        status, claim = worker_of(found)
        external = found["dispatchId"]
        if external == dispatch:
            said.update(orca={"state": found["state"], "liveness": found["liveness"]}, claim=claim)
            if found["state"] == "succeeded" and found["liveness"] != "exited":
                said["liveness"] = found["liveness"]
            if execution is not None and not same_execution(
                    {"dispatch": found["dispatchId"], "run": found.get("run"), "task": found.get("taskId")}, execution):
                # Orca told of another run or task under this dispatch: nothing of it is of this execution.
                external = f"{external}#run={found.get('run')}#task={found.get('taskId')}"
                said["detail"] = (f"{dispatch} is told of run {found.get('run')} and task {found.get('taskId')},"
                                  f" not of {execution.get('run')} and {execution.get('task')}")
        return [{"source": SOURCE, "revision": revision(found), "scope": unit_of(row), "complete": True,
                 "operation_id": row["operation_id"], "attempt_id": attempt["attempt_id"],
                 "attempt_number": attempt["number"], "executor": row.get("executor") or "",
                 "external_execution_id": external, "worker_status": status,
                 "result_status": "known" if status == "ended" else "unknown",
                 "evidence_refs": [f"orca:dispatch:{found['dispatchId']}"]}]

    def _full(self, dispatch: str) -> dict[str, Any]:
        worker = self.orca.worker(dispatch)  # normalized by ``observed``: dispatch, run, task, state, liveness
        return {"dispatchId": worker["dispatch"], "taskId": worker["task"], "run": worker["run"],
                "state": worker["state"], "liveness": worker["liveness"]}

    def facts(self, row: Mapping[str, Any], first: Any) -> list[tuple[str, dict[str, Any]]]:
        """P10: whether the operation is followed, and what Orca claimed of its end, at the first reading."""
        said = (self.told.get(row["operation_id"]) or [{}])[0]
        return [("orca-end", {"operation": row["operation_id"], "followed": "true" if is_followed(row) else "false",
                              "claim": said.get("claim", "other")})]


def reconcile_operations(journal: Journal, orca: Orca, *, dry_run: bool = False, operation: str | None = None,
                         revision: int | None = None) -> list[dict]:
    """Compare the pending operations of Orca with what Orca says of the execution the journal identified.

    A worker that ended is not proof of the task result: it becomes ``worker_completed``, never ``committed``
    (``failed`` for one dispatched without a purpose, table H). What Orca does not know, or could not answer, is
    reported and left untouched; so is an operation whose current attempt has no receipt of its own.

    ``operation``: only that one. ``revision``: the one of it that was judged; on any other nothing is written (``StaleError``).
    """
    rows = journal.pending()
    if operation is not None:  # with its revision, read together: one that ended since it was judged is not pending any more
        record, now = journal.current(operation)
        if revision not in (None, now):
            raise StaleError(f"{operation} changed since it was judged ({revision} -> {now})")
        rows = [record] if record is not None and record["state"] in ACTIVE else []
    rows = [r for r in rows if r["executor"] in EXECUTORS]
    observer = Observer(orca)
    results = reconciliation.reconcile(journal, rows, observer, unit_of=unit_of, dry_run=dry_run, revision=revision,
                                       host=reconciliation.Host((MODULE,), observer.facts))
    by_id = {r["operation_id"]: r for r in rows}
    observations = []
    for result in results:
        row = by_id[result["operation_id"]]
        said = (observer.told.get(result["operation_id"]) or [None])[0]
        if said is None:
            said = {"orca": "not_asked" if row.get("dispatch_id") else "not_found"}
        observation = {"operation_id": result["operation_id"], "state": result["state"],
                       "dispatch_id": row.get("dispatch_id") or None,
                       **{k: v for k, v in said.items() if k != "claim"},
                       "attempt": result["attempt"], "outcome": result["outcome"], "row": result["row"],
                       "reasons": result["reasons"], "written": result["written"]}
        if "settled" in result:
            observation["reconciled"] = result["settled"]
        if "would_settle" in result:
            observation["would_reconcile"] = result["would_settle"]
        observations.append(observation)
    return observations
