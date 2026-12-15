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
PENDING = ACTIVE
TERMINAL = ("committed", "failed", "not_committed", "abandoned")
STATES = PENDING + TERMINAL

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
  authority_id  text,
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
create table if not exists events (
  id           integer primary key autoincrement,
  operation_id text not null references operations(operation_id),
  at           real not null,
  kind         text not null,
  detail       text
);
create index if not exists events_operation on events(operation_id, id);
"""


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
        for column in ("profile", "worktree", "task"):
            if column not in columns:
                connection.execute(f"alter table operations add column {column} text")
        connection.execute(
            "create unique index if not exists operations_active_worktree on operations(worktree)"
            " where worktree is not null and state in ('intended','submitted','worker_completed','uncertain')"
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
            connection.execute("rollback")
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
                external_active: int = 0) -> tuple[dict[str, Any], bool]:
        """Atomically reserve a semantic unit, a worker slot and a worktree."""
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
            if capacity_limit is not None:
                if type(capacity_limit) is not int or capacity_limit <= 0:
                    raise JournalError("capacity_limit must be a positive integer")
                reserved = connection.execute(
                    "select count(*) from operations where state in ('intended','submitted','worker_completed')"
                ).fetchone()[0]
                if external_active < 0:
                    raise JournalError("external_active must be nonnegative")
                if external_active + reserved >= capacity_limit:
                    raise CapacityError(f"worker capacity exhausted: {external_active}+{reserved} >= {capacity_limit}")
            if worktree is not None:
                busy = connection.execute(
                    "select operation_id from operations where worktree=? and state in"
                    " ('intended','submitted','worker_completed','uncertain')", (worktree,)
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

    def begin_attempt(self, operation_id: str) -> str:
        """Register a new attempt for the same semantic operation."""
        with self.transaction() as connection:
            row = connection.execute(
                "select attempt from operations where operation_id=?", (operation_id,)
            ).fetchone()
            if row is None:
                raise JournalError(f"unknown operation: {operation_id}")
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
        if state not in STATES:
            raise JournalError(f"unknown state: {state}")
        with self.transaction() as connection:
            row = connection.execute("select * from attempts where attempt_id=?", (attempt_id,)).fetchone()
            if row is None:
                raise JournalError(f"unknown attempt: {attempt_id}")
            connection.execute(
                "update attempts set state=?, receipt=coalesce(?, receipt), detail=coalesce(?, detail),"
                " updated_at=? where attempt_id=?",
                (state, None if receipt is None else json.dumps(receipt, ensure_ascii=False),
                 detail, time.time(), attempt_id),
            )

    def attempts(self, operation_id: str) -> list[dict[str, Any]]:
        connection = self._connect()
        try:
            return [dict(r) for r in connection.execute(
                "select attempt_id, number, state, detail from attempts where operation_id=? order by number",
                (operation_id,),
            )]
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
