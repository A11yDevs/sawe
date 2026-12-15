"""Durable multi-operation journal backed by SQLite.

One row per logical operation, keyed by a semantic operation key, so the same
unit cannot be dispatched twice even across processes.

    intended -> submitted -> committed | failed
    intended -> uncertain -> committed | failed | not_committed

An ``uncertain`` operation is never retried automatically: it must be
reconciled against Orca/GitHub first. The journal stores intentions and
observed receipts, never inferred success.
"""
from __future__ import annotations

import json
import sqlite3
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator, Mapping

PENDING = ("intended", "submitted", "uncertain")
TERMINAL = ("committed", "failed", "not_committed", "abandoned")
STATES = PENDING + TERMINAL

_SCHEMA = """
create table if not exists operations (
  operation_id  text primary key,
  operation_key text not null unique,
  capability    text not null,
  target        text not null,
  parameters    text not null default '{}',
  authority_id  text,
  state         text not null,
  attempt       integer not null default 0,
  receipt       text,
  detail        text,
  created_at    real not null,
  updated_at    real not null
);
create index if not exists operations_state on operations(state);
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
                return
            except sqlite3.OperationalError:
                if attempt == 4:
                    raise
                time.sleep(0.05 * (attempt + 1))
            finally:
                connection.close()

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
                parameters: Mapping[str, Any] | None = None,
                authority_id: str | None = None) -> tuple[dict[str, Any], bool]:
        """Atomically reserve a semantic unit. Returns (record, created)."""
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
            operation_id = "op_" + uuid.uuid4().hex
            connection.execute(
                "insert into operations(operation_id, operation_key, capability, target, parameters,"
                " authority_id, state, created_at, updated_at) values (?,?,?,?,?,?,?,?,?)",
                (operation_id, operation_key, capability, target, encoded, authority_id, "intended", now, now),
            )
            self._event(connection, operation_id, "intended", {"target": target})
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
            if row["state"] in TERMINAL and state != row["state"]:
                raise JournalError(f"operation {operation_id} is terminal ({row['state']})")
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

    def attempt(self, operation_id: str) -> int:
        with self.transaction() as connection:
            connection.execute(
                "update operations set attempt=attempt+1, updated_at=? where operation_id=?",
                (time.time(), operation_id),
            )
            row = connection.execute(
                "select attempt from operations where operation_id=?", (operation_id,)
            ).fetchone()
            if row is None:
                raise JournalError(f"unknown operation: {operation_id}")
            return row["attempt"]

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
                "select * from operations where state in (?,?,?) order by created_at",
                PENDING,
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
