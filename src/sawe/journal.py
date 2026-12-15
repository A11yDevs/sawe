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

Targets, resources and references are names given by the domain. Each journal has
a version: one written by another is refused, never adapted on the way. Only
``migrate`` changes it, on request, after a backup and in one transaction.
"""
from __future__ import annotations

import json
import sqlite3
import tempfile
import time
import uuid
from contextlib import closing, contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterable, Iterator, Mapping
from urllib.parse import quote

from .work_unit import ResourceRef, WorkUnit

VERSION = 1

ACTIVE = ("intended", "submitted", "worker_completed", "uncertain")
# States that may still hold a worker slot: uncertainty keeps it until reconciled.
SLOT_STATES = ("intended", "submitted", "uncertain")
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

_SCHEMA = (
    """create table if not exists operations (
  operation_id  text primary key,
  operation_key text not null unique,
  capability    text not null,
  target        text not null,
  parameters    text not null default '{}',
  profile       text,
  resource      text,
  task          text,
  dispatch_id   text,
  authority_id  text,
  origin        text,
  run_id        text,
  expectation   text,
  observation   text,
  executor      text,
  domain        text,
  unit_id       text,
  state         text not null,
  attempt       integer not null default 0,
  receipt       text,
  detail        text,
  created_at    real not null,
  updated_at    real not null
)""",
    "create index if not exists operations_state on operations(state)",
    """create unique index if not exists operations_active_resource on operations(resource)
  where resource is not null and state in ('intended','submitted','uncertain')""",
    """create table if not exists attempts (
  attempt_id   text primary key,
  operation_id text not null references operations(operation_id),
  number       integer not null,
  state        text not null,
  receipt      text,
  detail       text,
  created_at   real not null,
  updated_at   real not null,
  unique (operation_id, number)
)""",
    """create table if not exists units (
  domain            text not null,
  unit_id           text not null,
  subject_namespace text not null,
  subject_kind      text not null,
  subject_id        text not null,
  goal              text not null,
  profile           text,
  locator           text,
  updated_at        real not null,
  primary key (domain, unit_id)
)""",
    # Named after a table of the unversioned format on purpose: releases that only
    # know that format fail when they open this one, instead of writing into it.
    "create index if not exists work_units on units(updated_at)",
    """create table if not exists unit_references (
  domain      text not null,
  unit_id     text not null,
  namespace   text not null,
  kind        text not null,
  identifier  text not null,
  basis       text,
  source      text,
  verified    integer,
  locator     text,
  recorded_at real,
  updated_at  real not null,
  primary key (domain, unit_id, namespace, kind, identifier),
  foreign key (domain, unit_id) references units(domain, unit_id)
)""",
    "create index if not exists unit_references_resource on unit_references(namespace, kind, identifier)",
    """create table if not exists events (
  id           integer primary key autoincrement,
  operation_id text not null references operations(operation_id),
  at           real not null,
  kind         text not null,
  detail       text
)""",
    "create index if not exists events_operation on events(operation_id, id)",
)

# An identity given by one executor says nothing about another's. A record that
# does not name its executor may be anyone's, so it is never taken as different.
_SCOPE = "(?='' or executor is null or executor in ('', ?))"


@dataclass
class Imported:
    """What an upgrade read from the previous format, for the journal to write."""
    units: list[tuple[WorkUnit, str | None, float]] = field(default_factory=list)  # unit, locator, updated_at
    # unit, resource, basis, verified, locator, updated_at
    references: list[tuple[WorkUnit, ResourceRef, str | None, bool | None, str | None, float]] = field(
        default_factory=list)
    operations: dict[str, tuple[str, str]] = field(default_factory=dict)  # operation id: (domain, unit id)


Upgrade = Callable[[sqlite3.Connection], Imported]


def occupied_slots(observed_dispatch_ids, rows) -> int:
    """Union of observed dispatch identities and reservations not represented."""
    observed = {d for d in observed_dispatch_ids if isinstance(d, str) and d}
    represented = sum(1 for r in rows if r["dispatch_id"] and r["dispatch_id"] in observed)
    return len(observed) + len(rows) - represented


class JournalError(RuntimeError):
    """Invalid journal transition or corrupted record."""


class CapacityError(JournalError):
    """No worker slot available under the configured limit."""


class ResourceBusyError(JournalError):
    """Another active operation already holds this resource."""


class MigrationRequired(JournalError):
    """The journal was written in an earlier format."""


def _name(resource: ResourceRef | str | None) -> str | None:
    """A domain may name an exclusive resource by itself; a reference never equals such a name
    that has a ``:``."""
    return resource.key if isinstance(resource, ResourceRef) else resource


def _read_only(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{quote(str(Path(path).resolve()))}?mode=ro", uri=True, timeout=5)


def _version(connection: sqlite3.Connection) -> int | None:
    """None for a file without a journal."""
    alone = not connection.in_transaction
    if alone:  # both answers from one moment, or a journal being created would look old
        connection.execute("begin")
    version = connection.execute("pragma user_version").fetchone()[0]
    tables = connection.execute("select 1 from sqlite_master where type='table' and name='operations'").fetchone()
    if alone:
        connection.execute("commit")
    return None if version == 0 and tables is None else version


def _row(row: sqlite3.Row | None) -> dict[str, Any] | None:
    return dict(row) if row is not None else None


class Journal:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        for attempt in range(5):
            try:
                with closing(self._connect()) as connection:
                    self._open(connection)
                return
            except sqlite3.OperationalError:
                if attempt == 4:
                    raise
                time.sleep(0.05 * (attempt + 1))

    def _open(self, connection: sqlite3.Connection) -> None:
        version = _version(connection)
        if version is None:
            connection.execute("pragma journal_mode=wal")
            connection.execute("begin immediate")
            try:
                if _version(connection) is None:
                    self._create(connection)
                connection.execute("commit")
            except BaseException:
                connection.execute("rollback")
                raise
            version = _version(connection)
        if version != VERSION:
            if version is not None and version < VERSION:
                raise MigrationRequired(f"{self.path} has format {version}, this SAWE needs {VERSION}:"
                                        " nothing was changed; run `sawe journal migrate --check`, then without --check")
            raise JournalError(f"{self.path} has format {version}, newer than the {VERSION} of this SAWE")

    @staticmethod
    def _create(connection: sqlite3.Connection) -> None:
        for statement in _SCHEMA:
            connection.execute(statement)
        connection.execute(f"pragma user_version={VERSION}")

    @staticmethod
    def version(path: Path) -> int | None:
        """Format of a journal, without changing it; None if there is none."""
        if not Path(path).is_file():
            return None
        with closing(_read_only(path)) as connection:
            return _version(connection)

    @classmethod
    def migrate(cls, path: Path, upgrades: Mapping[int, Upgrade], *, check: bool = False) -> dict[str, Any]:
        """Bring a journal to this format: all of it, or nothing.

        ``upgrades`` maps a format to what translates it into the next one, given by
        whoever knows it. A backup is taken while no one can write. ``check`` does
        everything on a temporary copy instead.
        """
        path = Path(path)
        version = cls.version(path)
        if version is None:
            raise JournalError(f"no journal at {path}")
        if version == VERSION:
            return {"status": "current", "version": VERSION, "path": str(path)}
        if version > VERSION:
            raise JournalError(f"{path} has format {version}, newer than the {VERSION} of this SAWE")
        missing = [v for v in range(version, VERSION) if v not in upgrades]
        if missing:
            raise JournalError(f"nothing here translates format {missing[0]} of {path}")
        if check:
            with tempfile.TemporaryDirectory() as directory:
                copy = Path(directory) / path.name
                cls._copy(path, copy)
                return {**cls._upgrade(copy, version, upgrades), "status": "checked", "path": str(path)}
        backup = path.with_name(f"{path.name}.v{version}-{time.strftime('%Y%m%dT%H%M%S')}-{uuid.uuid4().hex[:6]}.bak")
        return {**cls._upgrade(path, version, upgrades, backup), "path": str(path), "backup": str(backup)}

    @staticmethod
    def _copy(source: Path, target: Path) -> None:
        with closing(_read_only(source)) as origin, \
                closing(sqlite3.connect(target)) as copy:
            origin.backup(copy)
            if copy.execute("pragma integrity_check").fetchone()[0] != "ok":
                raise JournalError(f"the copy of {source} is not sound; nothing was changed")

    @classmethod
    def _upgrade(cls, path: Path, version: int, upgrades: Mapping[int, Upgrade],
                 backup: Path | None = None) -> dict[str, Any]:
        def content(columns: Mapping[str, list[str]] | None = None) -> dict[str, tuple[list[str], list[tuple]]]:
            found = {}
            for table in ("operations", "attempts", "events"):
                names = [row["name"] for row in connection.execute(f"pragma table_info({table})")]
                names = [n for n in names if columns is None or n in columns[table]]
                rows = connection.execute(f"select {', '.join(names)} from {table} order by rowid") if names else ()
                found[table] = (names, [tuple(row) for row in rows])
            return found

        with closing(cls._connect_to(path)) as connection:
            connection.execute("begin immediate")  # readers go on; nobody else writes
            try:
                if _version(connection) != version:
                    raise JournalError(f"{path} was changed by somebody else; nothing was done")
                if backup is not None:
                    cls._copy(path, backup)
                before, units, references = content(), 0, 0
                for step in range(version, VERSION):
                    imported = upgrades[step](connection)
                    cls._create(connection)
                    for unit, locator, at in imported.units:
                        cls._insert_unit(connection, unit, locator, at)
                    for unit, ref, basis, verified, locator, at in imported.references:
                        # When it was recorded and by whom is not known, and is not made up.
                        connection.execute(
                            "insert into unit_references(domain, unit_id, namespace, kind, identifier, basis, verified,"
                            " locator, updated_at) values (?,?,?,?,?,?,?,?,?)",
                            (unit.domain, unit.id, ref.namespace, ref.kind, ref.identifier, basis, verified, locator, at))
                    for operation_id, (domain, unit_id) in imported.operations.items():
                        connection.execute("update operations set domain=?, unit_id=? where operation_id=?",
                                           (domain, unit_id, operation_id))
                    units, references = len(imported.units), len(imported.references)
                after = content({table: names for table, (names, _) in before.items()})
                for table, (names, rows) in before.items():
                    kept = after[table][0]
                    at = [names.index(name) for name in kept]
                    if [tuple(row[n] for n in at) for row in rows] != after[table][1]:
                        raise JournalError(f"the upgrade changed recorded {table}")
                if connection.execute("pragma foreign_key_check").fetchone() is not None:
                    raise JournalError("the upgrade left broken references")
                connection.execute("commit")
            except BaseException:
                connection.execute("rollback")
                raise
            active = connection.execute(
                "select count(*) from operations where state in (?,?,?,?)", ACTIVE).fetchone()[0]
            return {"status": "migrated", "from": version, "version": VERSION,
                    **{table: len(rows) for table, (_, rows) in before.items()},
                    "active_operations": active, "units": units, "references": references}

    def _connect(self) -> sqlite3.Connection:
        return self._connect_to(self.path)

    @staticmethod
    def _connect_to(path: Path) -> sqlite3.Connection:
        connection = sqlite3.connect(path, timeout=5, isolation_level=None)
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
                resource: ResourceRef | str | None = None, task: str | None = None,
                authority_id: str | None = None, capacity_limit: int | None = None,
                observed_dispatch_ids: tuple[str, ...] = (), executor: str = "",
                unit: tuple[str, str] | None = None,
                expectation: Mapping[str, Any] | None = None) -> tuple[dict[str, Any], bool]:
        """Atomically reserve a semantic unit, a worker slot and an exclusive resource.

        Occupied slots are the union of the dispatch identities observed in the
        executor and journal reservations not represented in that inventory, so a
        worker is never counted twice. An ``uncertain`` operation keeps its slot.
        ``unit`` is the (domain, id) of the Work Unit this is done for, and
        ``expectation`` what it should achieve, from which state.
        """
        resource = _name(resource)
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
                    f" and {_SCOPE}", (executor, executor)
                ).fetchall()
                occupied = occupied_slots(observed_dispatch_ids, rows)
                if occupied >= capacity_limit:
                    raise CapacityError(
                        f"worker capacity exhausted: {occupied} occupied >= {capacity_limit}"
                    )
            self._hold(connection, resource)
            operation_id = "op_" + uuid.uuid4().hex
            connection.execute(
                "insert into operations(operation_id, operation_key, capability, target, parameters,"
                " profile, resource, task, authority_id, executor, domain, unit_id, expectation, state,"
                " created_at, updated_at) values (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (operation_id, operation_key, capability, target, encoded, profile, resource, task, authority_id,
                 executor, *(unit or (None, None)),
                 None if expectation is None else json.dumps(expectation, ensure_ascii=False), "intended", now, now),
            )
            self._event(connection, operation_id, "intended",
                        {"target": target, "resource": resource, "task": task, "profile": profile})
            return _row(connection.execute(
                "select * from operations where operation_id=?", (operation_id,)
            ).fetchone()), True

    @staticmethod
    def _hold(connection: sqlite3.Connection, resource: str | None) -> None:
        """Refuse a resource that an operation that may still act holds."""
        busy = connection.execute(
            "select operation_id from operations where resource=? and state in"
            " ('intended','submitted','uncertain')", (resource,)).fetchone() if resource is not None else None
        if busy is not None:
            raise ResourceBusyError(f"resource busy: {resource} ({busy['operation_id']})")

    def adopt(self, *, operation_key: str, capability: str, target: str, dispatch_id: str,
              expectation: Mapping[str, Any], run_id: str | None = None, task: str | None = None,
              resource: ResourceRef | str | None = None, profile: str | None = None,
              authority_id: str | None = None, executor: str = "",
              unit: tuple[str, str] | None = None) -> tuple[dict[str, Any], bool]:
        """Record an operation that somebody else already submitted.

        It reserves nothing, because the effect already happened, but it holds the
        resource like any other writer. One dispatch is one operation: registering
        it again returns the first record.
        """
        resource = _name(resource)
        if not operation_key or not capability or not target or not dispatch_id:
            raise JournalError("operation_key, capability, target and dispatch_id are required")
        now = time.time()
        with self.transaction() as connection:
            existing = connection.execute(
                f"select * from operations where operation_key=? or (dispatch_id=? and {_SCOPE})",
                (operation_key, dispatch_id, executor, executor)
            ).fetchone()
            if existing is not None:
                return _row(existing), False
            self._hold(connection, resource)
            operation_id = "op_" + uuid.uuid4().hex
            connection.execute(
                "insert into operations(operation_id, operation_key, capability, target, profile, resource, task,"
                " dispatch_id, authority_id, origin, run_id, expectation, executor, domain, unit_id, state,"
                " created_at, updated_at) values (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (operation_id, operation_key, capability, target, profile, resource, task, dispatch_id,
                 authority_id, "external", run_id, json.dumps(expectation, ensure_ascii=False), executor,
                 *(unit or (None, None)), "submitted", now, now),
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

    @staticmethod
    def _insert_unit(connection: sqlite3.Connection, unit: WorkUnit, locator: str | None, at: float) -> None:
        connection.execute(
            "insert into units(domain, unit_id, subject_namespace, subject_kind, subject_id, goal, profile, locator,"
            " updated_at) values (?,?,?,?,?,?,?,?,?) on conflict(domain, unit_id) do update set"
            " profile=coalesce(excluded.profile, profile), locator=coalesce(excluded.locator, locator),"
            " updated_at=excluded.updated_at",
            (unit.domain, unit.id, unit.subject.namespace, unit.subject.kind, unit.subject.identifier, unit.goal,
             unit.profile, locator, at))

    @staticmethod
    def _unit(connection: sqlite3.Connection, domain: str, unit_id: str) -> dict[str, Any] | None:
        row = _row(connection.execute("select * from units where domain=? and unit_id=?", (domain, unit_id)).fetchone())
        if row is None:
            return None
        subject = ResourceRef(row.pop("subject_namespace"), row.pop("subject_kind"), row.pop("subject_id"))
        return {**row, "subject": subject}

    def register_unit(self, unit: WorkUnit, *, locator: str | None = None) -> dict[str, Any]:
        """Keep a Work Unit. What identifies it never changes afterwards."""
        with self.transaction() as connection:
            known = self._unit(connection, unit.domain, unit.id)
            if known is not None and (known["subject"], known["goal"]) != (unit.subject, unit.goal):
                raise JournalError(f"work unit {unit.id} already has another subject or goal")
            self._insert_unit(connection, unit, locator, time.time())
            return self._unit(connection, unit.domain, unit.id)  # type: ignore[return-value]

    def unit(self, domain: str, unit_id: str) -> dict[str, Any] | None:
        with closing(self._connect()) as connection:
            return self._unit(connection, domain, unit_id)

    def refer(self, domain: str, unit_id: str, ref: ResourceRef, *, basis: str | None = None,
              source: str | None = None, verified: bool | None = None, locator: str | None = None,
              over: Iterable[str | None] = (), single: bool = False, exclusive: bool = False,
              operation_id: str | None = None, detail: Mapping[str, Any] | None = None) -> dict[str, Any]:
        """Associate a resource with a Work Unit, and keep how that is known.

        Recording it again proves nothing more: ``basis``, ``source`` and
        ``verified`` only replace a basis listed in ``over``. The domain decides the
        cardinality: ``single`` refuses another resource of the same kind for this
        unit, and ``exclusive`` one that another unit has. A unit whose subject is
        the resource itself does not compete for it.
        """
        with self.transaction() as connection:
            if self._unit(connection, domain, unit_id) is None:
                raise JournalError(f"unknown work unit: {unit_id}")
            last = connection.execute(
                "select identifier from unit_references where domain=? and unit_id=? and namespace=? and kind=?"
                " order by updated_at desc, rowid desc limit 1", (domain, unit_id, ref.namespace, ref.kind)).fetchone()
            if single and last is not None and last["identifier"] != ref.identifier:
                raise JournalError(f"conflicting association of {ref.kind} {ref.identifier} with {unit_id}:"
                                   f" it has {last['identifier']}")
            others = [u["unit_id"] for u in self._units_with(connection, domain, ref) if u["unit_id"] != unit_id]
            if exclusive and others:
                raise JournalError(f"conflicting association of {ref.kind} {ref.identifier} with {unit_id}: {others[0]}")
            where = "domain=? and unit_id=? and namespace=? and kind=? and identifier=?"
            key = (domain, unit_id, ref.namespace, ref.kind, ref.identifier)
            row = connection.execute(f"select * from unit_references where {where}", key).fetchone()
            now = time.time()
            if row is None:
                connection.execute(
                    "insert into unit_references(domain, unit_id, namespace, kind, identifier, basis, source, verified,"
                    " locator, recorded_at, updated_at) values (?,?,?,?,?,?,?,?,?,?,?)",
                    (*key, basis, source, verified, locator, now, now))
            elif row["basis"] in tuple(over) and row["basis"] != basis:
                connection.execute(f"update unit_references set basis=?, source=?, verified=?, recorded_at=? where {where}",
                                   (basis, source, verified, now, *key))
            elif operation_id is not None:
                operation_id = None  # nothing new is known
            connection.execute(f"update unit_references set locator=coalesce(?, locator), updated_at=? where {where}",
                               (locator, now, *key))
            if operation_id is not None:
                self._event(connection, operation_id, "associated", {
                    "work_unit": unit_id, "reference": ref.key, "basis": basis, "verified": verified, **(detail or {})})
            return self._reference(connection.execute(f"select * from unit_references where {where}", key).fetchone())

    @staticmethod
    def _reference(row: sqlite3.Row) -> dict[str, Any]:
        found = dict(row)
        ref = ResourceRef(found.pop("namespace"), found.pop("kind"), found.pop("identifier"))
        return {**found, "ref": ref, "verified": None if found["verified"] is None else bool(found["verified"])}

    def references(self, domain: str, unit_id: str) -> list[dict[str, Any]]:
        """Resources of a Work Unit, the one seen last at the end."""
        with closing(self._connect()) as connection:
            return [self._reference(row) for row in connection.execute(
                "select * from unit_references where domain=? and unit_id=? order by updated_at, rowid",
                (domain, unit_id))]

    @classmethod
    def _units_with(cls, connection: sqlite3.Connection, domain: str, ref: ResourceRef) -> list[dict[str, Any]]:
        rows = connection.execute(
            "select unit_id from unit_references where domain=? and namespace=? and kind=? and identifier=?"
            " order by unit_id", (domain, ref.namespace, ref.kind, ref.identifier)).fetchall()
        return [unit for row in rows if (unit := cls._unit(connection, domain, row["unit_id"]))["subject"] != ref]

    def units_with(self, domain: str, ref: ResourceRef) -> list[dict[str, Any]]:
        """Work Units associated with a resource that is not their own subject."""
        with closing(self._connect()) as connection:
            return self._units_with(connection, domain, ref)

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

    def by_dispatch(self, dispatch_id: str, executor: str = "") -> dict[str, Any] | None:
        with closing(self._connect()) as connection:
            rows = connection.execute(f"select * from operations where dispatch_id=? and {_SCOPE} limit 2",
                                      (dispatch_id, executor, executor)).fetchall()
        if len(rows) > 1:
            raise JournalError(f"{dispatch_id} names operations of more than one executor; use the operation id")
        return _row(rows[0]) if rows else None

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

    def occupied_slots(self, observed_dispatch_ids: tuple[str, ...] = (), executor: str = "") -> int:
        """Union of observed dispatch identities and unrepresented reservations."""
        connection = self._connect()
        try:
            rows = connection.execute(
                "select dispatch_id from operations where state in ('intended','submitted','uncertain')"
                f" and {_SCOPE}", (executor, executor)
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

    def settled(self, targets: Iterable[str]) -> list[dict[str, Any]]:
        """Operations on these targets that ended for good, oldest first."""
        names = sorted(set(targets))
        with closing(self._connect()) as connection:
            return [dict(r) for r in connection.execute(
                f"select * from operations where target in ({','.join('?' * len(names))})"
                f" and state in ({','.join('?' * len(TERMINAL))}) order by created_at", (*names, *TERMINAL))]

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
