"""Durable multi-operation journal backed by SQLite.

Semantic identity (``operation_key``) is separate from attempt identity
(``attempt_id``): a retry or a model change adds an attempt, never a second
operation for the same activity.

    intended -> submitted -> worker_completed -> committed | failed
    intended -> uncertain -> committed | failed | not_committed
    (anything active) -> abandoned

An ``uncertain`` operation is never retried automatically: it must be
reconciled first. The journal stores intentions and observed receipts, never
inferred success.
"""
from __future__ import annotations

import json
import sqlite3
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator, Mapping

ACTIVE = ("intended", "submitted", "worker_completed", "uncertain")
# States that may still hold a worker slot: uncertainty keeps it until reconciled.
SLOT_STATES = ("intended", "submitted", "uncertain")
PENDING = ACTIVE
TERMINAL = ("committed", "failed", "not_committed", "abandoned")
STATES = PENDING + TERMINAL

# How the PR of an issue's Work Unit is known, from the weakest: somebody said so,
# GitHub links them, the operation itself created the PR.
ASSOCIATIONS = ("declared", "closes_issue", "created_by_operation")

_TRANSITIONS = {
    "intended": {"submitted", "uncertain", "not_committed", "abandoned"},
    "submitted": {"worker_completed", "committed", "failed", "uncertain"},
    "worker_completed": {"committed", "failed", "uncertain", "abandoned"},
    "uncertain": {"committed", "failed", "not_committed", "abandoned", "worker_completed"},
    "committed": set(), "failed": set(), "not_committed": set(), "abandoned": set(),
}

_SCHEMA = """
create table if not exists operations (
  operation_id  text primary key,
  operation_key text not null unique,
  capability    text not null,
  target        text not null,
  parameters    text not null default '{}',
  profile       text,
  worktree      text,
  task          text,
  dispatch_id   text,
  authority_id  text,
  origin        text,
  run_id        text,
  expectation   text,
  observation   text,
  state         text not null,
  attempt       integer not null default 0,
  receipt       text,
  detail        text,
  created_at    real not null,
  updated_at    real not null
);
create index if not exists operations_state on operations(state);
create table if not exists attempts (
  attempt_id   text primary key,
  operation_id text not null references operations(operation_id),
  number       integer not null,
  state        text not null,
  receipt      text,
  detail       text,
  created_at   real not null,
  updated_at   real not null,
  unique (operation_id, number)
);
create table if not exists work_units (
  unit_id      text primary key,
  repository   text not null,
  issue        integer,
  pr           integer,
  pr_basis     text,
  profile      text,
  refs         text not null default '[]',
  updated_at   real not null
);
create table if not exists events (
  id           integer primary key autoincrement,
  operation_id text not null references operations(operation_id),
  at           real not null,
  kind         text not null,
  detail       text
);
create index if not exists events_operation on events(operation_id, id);
"""


def occupied_slots(observed_dispatch_ids, rows) -> int:
    """Union of observed dispatch identities and reservations not represented."""
    observed = {d for d in observed_dispatch_ids if isinstance(d, str) and d}
    represented = sum(1 for r in rows if r["dispatch_id"] and r["dispatch_id"] in observed)
    return len(observed) + len(rows) - represented


class JournalError(RuntimeError):
    """Invalid journal transition or corrupted record."""


class CapacityError(JournalError):
    """No worker slot available under the configured limit."""


class WorktreeBusyError(JournalError):
    """Another active operation already holds this worktree."""


def _row(row: sqlite3.Row | None) -> dict[str, Any] | None:
    return dict(row) if row is not None else None


class Journal:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        for attempt in range(5):
            connection = self._connect()
            try:
                connection.execute("pragma journal_mode=wal")
                connection.executescript(_SCHEMA)
                self._migrate_columns(connection)
                return
            except sqlite3.OperationalError:
                if attempt == 4:
                    raise
                time.sleep(0.05 * (attempt + 1))
            finally:
                connection.close()

    @staticmethod
    def _migrate_columns(connection: sqlite3.Connection) -> None:
        columns = {row["name"] for row in connection.execute("pragma table_info(operations)")}
        for column in ("profile", "worktree", "task", "dispatch_id",
                       "origin", "run_id", "expectation", "observation"):
            if column not in columns:
                connection.execute(f"alter table operations add column {column} text")
        if "pr_basis" not in {row["name"] for row in connection.execute("pragma table_info(work_units)")}:
            connection.execute("alter table work_units add column pr_basis text")
        existing = connection.execute(
            "select sql from sqlite_master where type='index' and name='operations_active_worktree'"
        ).fetchone()
        wanted = ("intended", "submitted", "uncertain")
        if existing is not None and "worker_completed" in (existing["sql"] or ""):
            connection.execute("begin immediate")
            try:
                connection.execute("drop index operations_active_worktree")
                connection.execute(
                    "create unique index operations_active_worktree on operations(worktree)"
                    " where worktree is not null and state in ('intended','submitted','uncertain')"
                )
                connection.execute("commit")
            except BaseException:
                connection.execute("rollback")
                raise
        elif existing is None:
            connection.execute(
                "create unique index if not exists operations_active_worktree on operations(worktree)"
                " where worktree is not null and state in ('intended','submitted','uncertain')"
            )

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=5, isolation_level=None)
        connection.row_factory = sqlite3.Row
        connection.execute("pragma busy_timeout=5000")
        connection.execute("pragma foreign_keys=on")
        return connection

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        connection = self._connect()
        try:
            connection.execute("begin immediate")
            yield connection
            connection.execute("commit")
        except BaseException:
            try:
                connection.execute("rollback")
            except sqlite3.Error:
                pass  # never mask the original error
            raise
        finally:
            connection.close()

    @staticmethod
    def _event(connection, operation_id: str, kind: str, detail: Any = None) -> None:
        connection.execute(
            "insert into events(operation_id, at, kind, detail) values (?,?,?,?)",
            (operation_id, time.time(), kind, None if detail is None else json.dumps(detail, ensure_ascii=False)),
        )

    def reserve(self, *, operation_key: str, capability: str, target: str,
                parameters: Mapping[str, Any] | None = None, profile: str | None = None,
                worktree: str | None = None, task: str | None = None,
                authority_id: str | None = None, capacity_limit: int | None = None,
                observed_dispatch_ids: tuple[str, ...] = ()) -> tuple[dict[str, Any], bool]:
        """Atomically reserve a semantic unit, a worker slot and a worktree.

        Occupied slots are the union of observed Orca dispatch identities and
        journal reservations not represented in that inventory, so a worker is
        never counted twice. An ``uncertain`` operation keeps its slot.
        """
        if not operation_key or not capability or not target:
            raise JournalError("operation_key, capability and target are required")
        encoded = json.dumps(dict(parameters or {}), sort_keys=True, ensure_ascii=False)
        now = time.time()
        with self.transaction() as connection:
            existing = connection.execute(
                "select * from operations where operation_key=?", (operation_key,)
            ).fetchone()
            if existing is not None:
                return _row(existing), False
            fence = connection.execute(
                "select operation_id from operations where state='uncertain' and target=?", (target,)
            ).fetchone()
            if fence is not None:
                raise JournalError(f"unresolved uncertainty for {target}: {fence['operation_id']}")
            if capacity_limit is not None:
                if type(capacity_limit) is not int or capacity_limit <= 0:
                    raise JournalError("capacity_limit must be a positive integer")
                rows = connection.execute(
                    "select dispatch_id from operations where state in ('intended','submitted','uncertain')"
                ).fetchall()
                occupied = occupied_slots(observed_dispatch_ids, rows)
                if occupied >= capacity_limit:
                    raise CapacityError(
                        f"worker capacity exhausted: {occupied} occupied >= {capacity_limit}"
                    )
            if worktree is not None:
                busy = connection.execute(
                    "select operation_id from operations where worktree=? and state in"
                    " ('intended','submitted','uncertain')", (worktree,)
                ).fetchone()
                if busy is not None:
                    raise WorktreeBusyError(f"worktree busy: {worktree} ({busy['operation_id']})")
            operation_id = "op_" + uuid.uuid4().hex
            connection.execute(
                "insert into operations(operation_id, operation_key, capability, target, parameters,"
                " profile, worktree, task, authority_id, state, created_at, updated_at)"
                " values (?,?,?,?,?,?,?,?,?,?,?,?)",
                (operation_id, operation_key, capability, target, encoded, profile, worktree,
                 task, authority_id, "intended", now, now),
            )
            self._event(connection, operation_id, "intended",
                        {"target": target, "worktree": worktree, "task": task, "profile": profile})
            return _row(connection.execute(
                "select * from operations where operation_id=?", (operation_id,)
            ).fetchone()), True

    def adopt(self, *, operation_key: str, capability: str, target: str, dispatch_id: str,
              expectation: Mapping[str, Any], run_id: str | None = None, task: str | None = None,
              worktree: str | None = None, profile: str | None = None,
              authority_id: str | None = None) -> tuple[dict[str, Any], bool]:
        """Record an operation that somebody else already submitted.

        It reserves nothing, because the effect already happened, but it holds the
        worktree like any other writer. One dispatch is one operation: registering
        it again returns the first record.
        """
        if not operation_key or not capability or not target or not dispatch_id:
            raise JournalError("operation_key, capability, target and dispatch_id are required")
        now = time.time()
        with self.transaction() as connection:
            existing = connection.execute(
                "select * from operations where dispatch_id=? or operation_key=?", (dispatch_id, operation_key)
            ).fetchone()
            if existing is not None:
                return _row(existing), False
            busy = connection.execute(
                "select operation_id from operations where worktree=? and state in"
                " ('intended','submitted','uncertain')", (worktree,)
            ).fetchone() if worktree is not None else None
            if busy is not None:
                raise WorktreeBusyError(f"worktree busy: {worktree} ({busy['operation_id']})")
            operation_id = "op_" + uuid.uuid4().hex
            connection.execute(
                "insert into operations(operation_id, operation_key, capability, target, profile, worktree, task,"
                " dispatch_id, authority_id, origin, run_id, expectation, state, created_at, updated_at)"
                " values (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (operation_id, operation_key, capability, target, profile, worktree, task, dispatch_id,
                 authority_id, "external", run_id, json.dumps(expectation, ensure_ascii=False), "submitted", now, now),
            )
            self._event(connection, operation_id, "adopted", {"dispatch_id": dispatch_id, "run_id": run_id})
            return _row(connection.execute(
                "select * from operations where operation_id=?", (operation_id,)
            ).fetchone()), True

    def record_observation(self, operation_id: str, observation: Mapping[str, Any], *,
                           states: tuple[str, ...] = ()) -> dict[str, Any]:
        """Keep the latest observation and follow ``states`` in order, atomically."""
        encoded = json.dumps(observation, sort_keys=True, ensure_ascii=False)
        with self.transaction() as connection:
            row = connection.execute(
                "select * from operations where operation_id=?", (operation_id,)
            ).fetchone()
            if row is None:
                raise JournalError(f"unknown operation: {operation_id}")
            if row["observation"] != encoded:
                connection.execute("update operations set observation=?, updated_at=? where operation_id=?",
                                   (encoded, time.time(), operation_id))
                self._event(connection, operation_id, "observed", observation)
            current = row["state"]
            for state in states:
                if state == current:
                    continue
                if state not in _TRANSITIONS[current]:
                    raise JournalError(f"invalid transition {current} -> {state} for {operation_id}")
                connection.execute("update operations set state=?, updated_at=? where operation_id=?",
                                   (state, time.time(), operation_id))
                self._event(connection, operation_id, state, "from observation")
                current = state
            return _row(connection.execute(
                "select * from operations where operation_id=?", (operation_id,)
            ).fetchone())

    def associate(self, operation_id: str, unit_id: str, pr: int, basis: str) -> dict[str, Any]:
        """Give an issue's Work Unit its PR; its identity does not change.

        ``basis`` says how it is known. A stronger one replaces a weaker one, and
        never the opposite; each is kept as an event.
        """
        if basis not in ASSOCIATIONS:
            raise JournalError(f"unknown basis of association: {basis}")
        with self.transaction() as connection:
            unit = connection.execute("select * from work_units where unit_id=?", (unit_id,)).fetchone()
            if unit is None:
                raise JournalError(f"unknown work unit: {unit_id}")
            other = connection.execute(
                "select unit_id from work_units where repository=? and pr=? and issue is not null and unit_id<>?",
                (unit["repository"], pr, unit_id)).fetchone()
            if other is not None or unit["pr"] not in (None, pr):
                raise JournalError(f"conflicting association of PR {pr} with {unit_id}:"
                                   f" {other['unit_id'] if other else 'it has PR ' + str(unit['pr'])}")
            if unit["pr"] is None or ASSOCIATIONS.index(basis) > ASSOCIATIONS.index(unit["pr_basis"] or "declared"):
                connection.execute("update work_units set pr=?, pr_basis=?, updated_at=? where unit_id=?",
                                   (pr, basis, time.time(), unit_id))
                self._event(connection, operation_id, "associated", {"work_unit": unit_id, "pr": pr, "basis": basis})
            return _row(connection.execute("select * from work_units where unit_id=?", (unit_id,)).fetchone())

    def work_unit_of(self, repository: str, pr: int) -> dict[str, Any] | None:
        """Work Unit that started as an issue and now has this PR."""
        connection = self._connect()
        try:
            return _row(connection.execute(
                "select * from work_units where repository=? and pr=? and issue is not null", (repository, pr)
            ).fetchone())
        finally:
            connection.close()

    def abandon(self, operation_id: str, reason: str, *, authority: Mapping[str, Any]) -> dict[str, Any]:
        """Give up an operation whose worker ended, keeping who decided, why and on what evidence."""
        if not reason.strip():
            raise JournalError("a reason is required")
        with self.transaction() as connection:
            row = connection.execute("select * from operations where operation_id=?", (operation_id,)).fetchone()
            if row is None or row["state"] != "worker_completed":
                raise JournalError(f"operation {operation_id} is {row['state'] if row else 'unknown'}: not abandoned")
            connection.execute("update operations set state='abandoned', detail=?, updated_at=? where operation_id=?",
                               (reason[:500], time.time(), operation_id))
            self._event(connection, operation_id, "abandoned", {
                "reason": reason, "authority": dict(authority), "observation": json.loads(row["observation"] or "null")})
            return _row(connection.execute(
                "select * from operations where operation_id=?", (operation_id,)).fetchone())

    def by_dispatch(self, dispatch_id: str) -> dict[str, Any] | None:
        connection = self._connect()
        try:
            return _row(connection.execute(
                "select * from operations where dispatch_id=?", (dispatch_id,)
            ).fetchone())
        finally:
            connection.close()

    def mark(self, operation_id: str, state: str, *, receipt: Mapping[str, Any] | None = None,
             detail: str | None = None) -> dict[str, Any]:
        if state not in STATES:
            raise JournalError(f"unknown state: {state}")
        with self.transaction() as connection:
            row = connection.execute(
                "select * from operations where operation_id=?", (operation_id,)
            ).fetchone()
            if row is None:
                raise JournalError(f"unknown operation: {operation_id}")
            if state != row["state"] and state not in _TRANSITIONS[row["state"]]:
                raise JournalError(f"invalid transition {row['state']} -> {state} for {operation_id}")
            connection.execute(
                "update operations set state=?, receipt=coalesce(?, receipt), detail=coalesce(?, detail),"
                " updated_at=? where operation_id=?",
                (state, None if receipt is None else json.dumps(receipt, ensure_ascii=False),
                 detail, time.time(), operation_id),
            )
            self._event(connection, operation_id, state, detail)
            return _row(connection.execute(
                "select * from operations where operation_id=?", (operation_id,)
            ).fetchone())

    def record_receipt(self, operation_id: str, attempt_id: str, receipt: Mapping[str, Any],
                       *, dispatch_id: str) -> dict[str, Any]:
        """Persist attempt, operation receipt and dispatch identity atomically."""
        if not isinstance(dispatch_id, str) or not dispatch_id:
            raise JournalError("dispatch_id is required to record a receipt")
        if not isinstance(receipt, Mapping):
            raise JournalError("receipt must be an object")
        encoded = json.dumps(receipt, ensure_ascii=False)
        with self.transaction() as connection:
            operation = connection.execute(
                "select * from operations where operation_id=?", (operation_id,)
            ).fetchone()
            if operation is None:
                raise JournalError(f"unknown operation: {operation_id}")
            attempt = connection.execute(
                "select * from attempts where attempt_id=?", (attempt_id,)
            ).fetchone()
            if attempt is None or attempt["operation_id"] != operation_id:
                raise JournalError(f"unknown attempt for operation: {attempt_id}")
            if attempt["state"] != "started":
                raise JournalError(f"attempt already finished: {attempt_id} ({attempt['state']})")
            if "submitted" not in _TRANSITIONS[operation["state"]]:
                raise JournalError(f"invalid transition {operation['state']} -> submitted")
            now = time.time()
            connection.execute(
                "update attempts set state='submitted', receipt=?, updated_at=? where attempt_id=?",
                (encoded, now, attempt_id),
            )
            connection.execute(
                "update operations set state='submitted', receipt=?, dispatch_id=?, detail=?, updated_at=?"
                " where operation_id=?",
                (encoded, dispatch_id, "receipt_received", now, operation_id),
            )
            self._event(connection, operation_id, "submitted",
                        {"attempt_id": attempt_id, "dispatch_id": dispatch_id})
            return _row(connection.execute(
                "select * from operations where operation_id=?", (operation_id,)
            ).fetchone())

    def attach_dispatch(self, operation_id: str, dispatch_id: str,
                        receipt: Mapping[str, Any] | None = None) -> dict[str, Any]:
        """Record an already persisted dispatch identity without a state change."""
        if not isinstance(dispatch_id, str) or not dispatch_id:
            raise JournalError("dispatch_id is required")
        with self.transaction() as connection:
            row = connection.execute(
                "select * from operations where operation_id=?", (operation_id,)
            ).fetchone()
            if row is None:
                raise JournalError(f"unknown operation: {operation_id}")
            if row["dispatch_id"] and row["dispatch_id"] != dispatch_id:
                raise JournalError(f"operation already bound to {row['dispatch_id']}")
            connection.execute(
                "update operations set dispatch_id=?, receipt=coalesce(?, receipt), updated_at=?"
                " where operation_id=?",
                (dispatch_id, None if receipt is None else json.dumps(receipt, ensure_ascii=False),
                 time.time(), operation_id),
            )
            self._event(connection, operation_id, "dispatch_recovered", {"dispatch_id": dispatch_id})
            return _row(connection.execute(
                "select * from operations where operation_id=?", (operation_id,)
            ).fetchone())

    def begin_attempt(self, operation_id: str) -> str:
        """Register a new attempt for the same semantic operation.

        Refused for terminal, uncertain or already-running operations.
        """
        with self.transaction() as connection:
            row = connection.execute(
                "select state, attempt from operations where operation_id=?", (operation_id,)
            ).fetchone()
            if row is None:
                raise JournalError(f"unknown operation: {operation_id}")
            if row["state"] != "intended":
                raise JournalError(
                    f"operation {operation_id} is {row['state']}: reconcile the previous dispatch first"
                )
            latest = connection.execute(
                "select attempt_id, state from attempts where operation_id=? order by number desc limit 1",
                (operation_id,),
            ).fetchone()
            if latest is not None and latest["state"] in ("started", "uncertain"):
                raise JournalError(
                    f"attempt {latest['attempt_id']} is {latest['state']}: reconcile before a new attempt"
                )
            number = row["attempt"] + 1
            attempt_id = "at_" + uuid.uuid4().hex
            now = time.time()
            connection.execute("update operations set attempt=?, updated_at=? where operation_id=?",
                               (number, now, operation_id))
            connection.execute(
                "insert into attempts(attempt_id, operation_id, number, state, created_at, updated_at)"
                " values (?,?,?,?,?,?)", (attempt_id, operation_id, number, "started", now, now),
            )
            self._event(connection, operation_id, "attempt", {"attempt_id": attempt_id, "number": number})
            return attempt_id

    def finish_attempt(self, attempt_id: str, state: str, *, receipt: Mapping[str, Any] | None = None,
                       detail: str | None = None) -> None:
        allowed = {"submitted", "uncertain", "failed", "not_committed"}
        if state not in allowed:
            raise JournalError(f"invalid attempt result: {state}")
        with self.transaction() as connection:
            row = connection.execute("select * from attempts where attempt_id=?", (attempt_id,)).fetchone()
            if row is None:
                raise JournalError(f"unknown attempt: {attempt_id}")
            if row["state"] != "started":
                raise JournalError(f"attempt already finished: {attempt_id} ({row['state']})")
            connection.execute(
                "update attempts set state=?, receipt=coalesce(?, receipt), detail=coalesce(?, detail),"
                " updated_at=? where attempt_id=?",
                (state, None if receipt is None else json.dumps(receipt, ensure_ascii=False),
                 detail, time.time(), attempt_id),
            )

    def record_failure(self, operation_id: str, attempt_id: str, detail: str) -> dict[str, Any]:
        """Persist an uncertain outcome for the attempt and the operation atomically."""
        with self.transaction() as connection:
            operation = connection.execute(
                "select * from operations where operation_id=?", (operation_id,)
            ).fetchone()
            attempt = connection.execute(
                "select * from attempts where attempt_id=?", (attempt_id,)
            ).fetchone()
            if operation is None or attempt is None or attempt["operation_id"] != operation_id:
                raise JournalError("unknown operation or attempt")
            if attempt["state"] != "started":
                raise JournalError(f"attempt already finished: {attempt_id}")
            if "uncertain" not in _TRANSITIONS[operation["state"]]:
                raise JournalError(f"invalid transition {operation['state']} -> uncertain")
            now = time.time()
            connection.execute(
                "update attempts set state='uncertain', detail=?, updated_at=? where attempt_id=?",
                (detail[:500], now, attempt_id),
            )
            connection.execute(
                "update operations set state='uncertain', detail=?, updated_at=? where operation_id=?",
                (detail[:500], now, operation_id),
            )
            self._event(connection, operation_id, "uncertain", {"attempt_id": attempt_id, "detail": detail[:500]})
            return _row(connection.execute(
                "select * from operations where operation_id=?", (operation_id,)
            ).fetchone())

    def reopen(self, operation_id: str, reason: str) -> dict[str, Any]:
        """Reopen a proven-not-executed or reconciled failure. Never an uncertain one."""
        if not reason:
            raise JournalError("reopen requires a reason")
        with self.transaction() as connection:
            row = connection.execute(
                "select * from operations where operation_id=?", (operation_id,)
            ).fetchone()
            if row is None:
                raise JournalError(f"unknown operation: {operation_id}")
            if row["state"] not in ("failed", "not_committed"):
                raise JournalError(f"operation {operation_id} is {row['state']}: cannot reopen")
            connection.execute(
                "update operations set state='intended', detail=?, updated_at=? where operation_id=?",
                (f"reopened: {reason}"[:500], time.time(), operation_id),
            )
            connection.execute(
                "update attempts set state='not_committed', detail=coalesce(detail, ?), updated_at=?"
                " where operation_id=? and state in ('started','uncertain')",
                (f"reopened: {reason}"[:500], time.time(), operation_id),
            )
            self._event(connection, operation_id, "reopened", {"reason": reason})
            return _row(connection.execute(
                "select * from operations where operation_id=?", (operation_id,)
            ).fetchone())

    def attempts(self, operation_id: str) -> list[dict[str, Any]]:
        connection = self._connect()
        try:
            return [dict(r) for r in connection.execute(
                "select attempt_id, number, state, receipt, detail from attempts where operation_id=? order by number",
                (operation_id,),
            )]
        finally:
            connection.close()

    def upsert_work_unit(self, unit_id: str, repository: str, *, issue: int | None = None,
                         pr: int | None = None, profile: str | None = None,
                         references: tuple[str, ...] = (), pr_basis: str | None = None) -> dict[str, Any]:
        with self.transaction() as connection:
            connection.execute(
                "insert into work_units(unit_id, repository, issue, pr, profile, refs, updated_at, pr_basis)"
                " values (?,?,?,?,?,?,?,?) on conflict(unit_id) do update set"
                " issue=coalesce(excluded.issue, issue), pr=coalesce(excluded.pr, pr),"
                " profile=coalesce(excluded.profile, profile), refs=excluded.refs,"
                " updated_at=excluded.updated_at, pr_basis=coalesce(pr_basis, excluded.pr_basis)",
                (unit_id, repository, issue, pr, profile, json.dumps(list(references)), time.time(), pr_basis),
            )
            return _row(connection.execute("select * from work_units where unit_id=?", (unit_id,)).fetchone())

    def get_work_unit(self, unit_id: str) -> dict[str, Any] | None:
        connection = self._connect()
        try:
            return _row(connection.execute("select * from work_units where unit_id=?", (unit_id,)).fetchone())
        finally:
            connection.close()

    def list_work_units(self) -> list[dict[str, Any]]:
        connection = self._connect()
        try:
            return [dict(r) for r in connection.execute("select * from work_units order by updated_at desc")]
        finally:
            connection.close()

    def occupied_slots(self, observed_dispatch_ids: tuple[str, ...] = ()) -> int:
        """Union of observed dispatch identities and unrepresented reservations."""
        connection = self._connect()
        try:
            rows = connection.execute(
                "select dispatch_id from operations where state in ('intended','submitted','uncertain')"
            ).fetchall()
        finally:
            connection.close()
        return occupied_slots(observed_dispatch_ids, rows)

    def find_active(self, target: str, capability: str,
                    parameters: Mapping[str, Any] | None = None) -> dict[str, Any] | None:
        """An active operation for the same work, whatever key algorithm recorded it."""
        encoded = json.dumps(dict(parameters or {}), sort_keys=True, ensure_ascii=False)
        connection = self._connect()
        try:
            return _row(connection.execute(
                "select * from operations where target=? and capability=? and parameters=?"
                " and state in ('intended','submitted','worker_completed','uncertain')"
                " order by created_at limit 1", (target, capability, encoded)
            ).fetchone())
        finally:
            connection.close()

    def get(self, operation_id: str) -> dict[str, Any] | None:
        connection = self._connect()
        try:
            return _row(connection.execute(
                "select * from operations where operation_id=?", (operation_id,)
            ).fetchone())
        finally:
            connection.close()

    def by_key(self, operation_key: str) -> dict[str, Any] | None:
        connection = self._connect()
        try:
            return _row(connection.execute(
                "select * from operations where operation_key=?", (operation_key,)
            ).fetchone())
        finally:
            connection.close()

    def pending(self) -> list[dict[str, Any]]:
        connection = self._connect()
        try:
            return [dict(r) for r in connection.execute(
                "select * from operations where state in (?,?,?,?) order by created_at", ACTIVE
            )]
        finally:
            connection.close()

    def summary(self) -> dict[str, int]:
        connection = self._connect()
        try:
            return {state: count for state, count in connection.execute(
                "select state, count(*) from operations group by state"
            )}
        finally:
            connection.close()

    def events(self, operation_id: str) -> list[dict[str, Any]]:
        connection = self._connect()
        try:
            return [dict(r) for r in connection.execute(
                "select at, kind, detail from events where operation_id=? order by id", (operation_id,)
            )]
        finally:
            connection.close()

    def migrate_legacy(self, path: Path) -> dict[str, Any] | None:
        """Import an uncertain record of the old single-attempt JSON journal.

        The original file is preserved: it is copied, never deleted.
        """
        path = Path(path)
        if not path.is_file():
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or not data:
            return None
        status = str(data.get("status", "unknown"))
        state = "uncertain" if status in ("uncertain", "receipt_received") else "abandoned"
        key = "legacy:" + uuid.uuid5(uuid.NAMESPACE_URL, json.dumps(data, sort_keys=True)).hex
        with self.transaction() as connection:
            existing = connection.execute("select * from operations where operation_key=?", (key,)).fetchone()
            if existing is not None:
                return _row(existing)
            operation_id = "op_" + uuid.uuid4().hex
            now = time.time()
            connection.execute(
                "insert into operations(operation_id, operation_key, capability, target, parameters,"
                " state, receipt, detail, created_at, updated_at) values (?,?,?,?,?,?,?,?,?,?)",
                (operation_id, key, "legacy", str(data.get("target", "legacy")), "{}", state,
                 json.dumps(data.get("receipt")) if data.get("receipt") else None,
                 f"migrated from {path.name}: {status}", now, now),
            )
            self._event(connection, operation_id, "migrated", {"source": str(path), "status": status})
            return _row(connection.execute(
                "select * from operations where operation_id=?", (operation_id,)
            ).fetchone())
