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

Targets, resources and references are names given by the domain. A journal has a
format, its version and schema: a file of any other is refused, unchanged.
"""
from __future__ import annotations

import json
import re
import sqlite3
import time
import uuid
from contextlib import closing, contextmanager
from functools import cache
from pathlib import Path
from typing import Any, Iterable, Iterator, Mapping
from urllib.parse import quote

from .guided import BASIS_EVENT, MAX_BASIS_BYTES, canonical as _canonical_basis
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

# Why it is known that a call was not sent (``record_call``). In these words, and no other.
UNSENT = frozenset({"authorization_expired", "configuration_changed", "no_credential", "refused_before_sending"})

_SCHEMA = (
    """create table operations (
  operation_id  text primary key,
  operation_key text not null unique,
  capability    text not null,
  target        text not null,
  parameters    text not null default '{}',
  profile       text,
  resource      text,
  dispatch_id   text,
  authority_id  text,
  origin        text,
  expectation   text,
  observation   text,
  executor      text not null default '',
  domain        text,
  unit_id       text,
  state         text not null,
  attempt       integer not null default 0,
  receipt       text,
  detail        text,
  created_at    real not null,
  updated_at    real not null
)""",
    "create index operations_state on operations(state)",
    # What was already running when it was recorded may share a resource; a reservation never does.
    """create unique index operations_active_resource on operations(resource)
  where resource is not null and origin is null and state in ('intended','submitted','uncertain')""",
    """create table attempts (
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
    """create table units (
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
    # A guard, not a need: releases before 0.2.0 create a table of this name when they open a journal: they
    # fail here, instead of adding their columns to this format and writing into it.
    "create index work_units on units(updated_at)",
    """create table unit_references (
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
    "create index unit_references_resource on unit_references(namespace, kind, identifier)",
    """create table events (
  id           integer primary key autoincrement,
  operation_id text not null references operations(operation_id),
  at           real not null,
  kind         text not null,
  detail       text
)""",
    "create index events_operation on events(operation_id, id)",
)

# An identity given by one executor says nothing about another's. Who does not name
# an executor, when recording or asking, may mean any: it is never taken as different.
_SCOPE = "(?='' or executor in ('', ?))"


def _precall(precall: Any) -> dict[str, Any]:
    """The inventory listed right before a call, validated: an executor, distinct ids, and complete."""
    if not isinstance(precall, Mapping) or set(precall) != {"executor", "dispatch_ids", "complete"}:
        raise JournalError("precall has an executor, its dispatch_ids and complete")
    ids = precall["dispatch_ids"]
    if not isinstance(precall["executor"], str) or precall["complete"] is not True:
        raise JournalError("precall is of an executor, and complete")
    if not isinstance(ids, (list, tuple)) or not all(isinstance(i, str) and i for i in ids) or len(set(ids)) != len(ids):
        raise JournalError("precall dispatch_ids are distinct, non-empty names")
    return {"executor": precall["executor"], "dispatch_ids": sorted(ids), "complete": True}


def occupied_slots(observed_dispatch_ids, rows) -> int:
    """Union of observed dispatch identities and reservations not represented."""
    observed = {d for d in observed_dispatch_ids if isinstance(d, str) and d}
    represented = sum(1 for r in rows if r["dispatch_id"] and r["dispatch_id"] in observed)
    return len(observed) + len(rows) - represented


class JournalError(RuntimeError):
    """Invalid journal transition or corrupted record."""


class OperationExistsError(JournalError):
    """Reservation found an existing semantic operation (``created == False``)."""

    def __init__(self, message: str, *, operation_id: str, state: str):
        super().__init__(message)
        self.operation_id = operation_id
        self.state = state


class RecordedOtherwise(JournalError):
    """The execution is recorded, and not as it is being asked now. Nothing was changed."""

    def __init__(self, message: str, *, operation_id: str):
        super().__init__(message)
        self.operation_id = operation_id


class StaleError(JournalError):
    """What a decision was made on changed before it was recorded: observe again, and decide again."""


class CapacityError(JournalError):
    """No worker slot available under the configured limit."""


class ResourceBusyError(JournalError):
    """Another active operation already holds this resource."""


class FormatError(JournalError):
    """The file is not a journal of this format. It is never changed or adapted."""


def _structure(connection: sqlite3.Connection) -> dict[str, Any]:
    """What SQLite says it enforces, by object; not how it was written.

    It is for telling this schema from any other, not for comparing two schemas in
    general: what no pragma tells is looked for by its words, and refused if found.
    """
    found: dict[str, Any] = {}
    for kind, name, sql in connection.execute(
            "select type, name, sql from sqlite_master where lower(substr(name, 1, 7)) <> 'sqlite_'").fetchall():
        if kind == "index":
            # Its predicate is only in the text; the columns are with the table.
            found[name] = (kind, " ".join(sql.partition(" where ")[2].split()))
        elif kind == "table":
            indexes = [(None if origin != "c" else index, unique, partial, tuple(connection.execute(
                "select name, desc, coll from pragma_index_xinfo(?) where key order by seqno", (index,)).fetchall()))
                for index, unique, origin, partial in connection.execute(
                    'select name, "unique", origin, partial from pragma_index_list(?)', (name,)).fetchall()]
            keys: dict[int, list[tuple]] = {}  # the columns of one key stay together
            for number, *column in connection.execute(
                    'select id, "table", "from", coalesce("to", \'\'), on_update, on_delete, "match"'
                    " from pragma_foreign_key_list(?) order by id, seq", (name,)).fetchall():
                keys.setdefault(number, []).append(tuple(column))
            found[name] = (
                kind, connection.execute('select name, upper(type), "notnull", dflt_value, pk, hidden'
                                         " from pragma_table_xinfo(?) order by cid", (name,)).fetchall(),
                sorted(keys.values()),
                sorted(indexes, key=repr),
                # No pragma tells these.
                sorted(re.findall(r"\b(?:check|collate|conflict|strict|without|autoincrement|deferrable|deferred)\b", sql.lower())))
        else:
            found[name] = (kind,)
    return found


def _format(connection: sqlite3.Connection) -> tuple[int, dict[str, Any]]:
    """(version, structure) of a file, both from one moment."""
    factory, connection.row_factory = connection.row_factory, None
    alone = not connection.in_transaction
    if alone:
        connection.execute("begin")
    try:
        return connection.execute("pragma user_version").fetchone()[0], _structure(connection)
    finally:
        if alone:
            connection.execute("commit")
        connection.row_factory = factory


def _found(path: Path) -> tuple[int | None, dict[str, Any]]:
    """The format of an existing file, opened in a way that cannot change it."""
    with closing(sqlite3.connect(f"file:{quote(str(Path(path).resolve()))}?mode=ro", uri=True, timeout=5)) as connection:
        try:
            return _format(connection)
        except sqlite3.OperationalError:
            raise
        except sqlite3.DatabaseError:
            return None, {}  # not even a database


def _create(connection: sqlite3.Connection) -> None:
    for statement in _SCHEMA:
        connection.execute(statement)
    connection.execute(f"pragma user_version={VERSION}")


@cache
def _expected() -> tuple[int, dict[str, Any]]:
    with closing(sqlite3.connect(":memory:")) as connection:
        _create(connection)
        return _format(connection)


_EMPTY: tuple[int, dict[str, Any]] = (0, {})


def _row(row: sqlite3.Row | None) -> dict[str, Any] | None:
    return dict(row) if row is not None else None


class Journal:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        for attempt in range(5):
            try:
                return self._open()
            except sqlite3.OperationalError:
                if attempt == 4:
                    raise
                time.sleep(0.05 * (attempt + 1))

    def _open(self) -> None:
        found = _found(self.path) if self.path.is_file() else _EMPTY
        if found == _EMPTY:
            with closing(self._connect()) as connection:
                connection.execute("pragma journal_mode=wal")
                connection.execute("begin immediate")
                try:
                    if _format(connection) == _EMPTY:  # nobody else created it meanwhile
                        _create(connection)
                    connection.execute("commit")
                except BaseException:
                    connection.execute("rollback")
                    raise
                found = _format(connection)
        if found != _expected():
            raise FormatError(
                f"{self.path} is not a journal of format {VERSION}"
                f" ({'not a database' if found[0] is None else f'found {found[0]}, or another structure'}):"
                " nothing was changed; keep it, and start a new journal in another state directory")

    @staticmethod
    def compatible(path: Path) -> bool | None:
        """Whether a file is a journal of this format, without changing it; None if there is none."""
        return _found(path) == _expected() if Path(path).is_file() else None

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
                resource: ResourceRef | None = None,
                authority_id: str | None = None, capacity_limit: int | None = None,
                observed_dispatch_ids: tuple[str, ...] = (), executor: str = "",
                unit: tuple[str, str] | None = None,
                expectation: Mapping[str, Any] | None = None,
                basis: Mapping[str, Any] | None = None) -> tuple[dict[str, Any], bool]:
        """Atomically reserve a semantic unit, a worker slot and an exclusive resource.

        Occupied slots are the union of the dispatch identities observed in the
        executor and journal reservations not represented in that inventory, so a
        worker is never counted twice. An ``uncertain`` operation keeps its slot.
        A resource not known which cannot be reserved, and whoever may still act on
        one of its kind without it being known which keeps all of them busy.
        ``unit`` is the (domain, id) of the Work Unit this is done for,
        ``expectation`` what it should achieve, from which state, and ``basis``,
        if given, the guided basis recorded as ``guided_basis`` in the same transaction.
        One created now says its ``generation``, for ``release``.
        """
        if not operation_key or not capability or not target:
            raise JournalError("operation_key, capability and target are required")
        if resource is not None and resource.identifier is None:
            raise JournalError(f"cannot reserve a resource without knowing which: {resource.key}")
        encoded = json.dumps(dict(parameters or {}), sort_keys=True, ensure_ascii=False)
        encoded_basis = None
        if basis is not None:
            if not isinstance(basis, Mapping):
                raise JournalError("basis must be an object")
            basis_copy = dict(basis)
            # Reconcile basis.authorization with the authority_id actually applied by the host (R95-01).
            if authority_id is None:
                if "authorization" in basis_copy:
                    basis_copy["authorization"] = None
            else:
                auth = basis_copy.get("authorization")
                if not isinstance(auth, Mapping) or auth.get("authority_id") != authority_id:
                    raise JournalError(
                        f"guided basis authorization does not match reserved authority_id {authority_id!r}"
                    )
            try:
                encoded_basis = _canonical_basis(basis_copy)
            except (TypeError, ValueError) as exc:
                raise JournalError(f"invalid guided basis: {exc}") from None
            if len(encoded_basis.encode("utf-8")) > MAX_BASIS_BYTES:
                raise JournalError(
                    f"guided basis exceeds {MAX_BASIS_BYTES} bytes ({len(encoded_basis.encode('utf-8'))})"
                )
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
            self._hold(connection, resource and resource.key)
            operation_id = "op_" + uuid.uuid4().hex
            connection.execute(
                "insert into operations(operation_id, operation_key, capability, target, parameters,"
                " profile, resource, authority_id, executor, domain, unit_id, expectation, state,"
                " created_at, updated_at) values (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (operation_id, operation_key, capability, target, encoded, profile, resource and resource.key, authority_id,
                 executor, *(unit or (None, None)),
                 None if expectation is None else json.dumps(expectation, ensure_ascii=False), "intended", now, now),
            )
            self._event(connection, operation_id, "intended",
                        {"target": target, "resource": resource and resource.key, "profile": profile})
            if encoded_basis is not None:
                connection.execute(
                    "insert into events(operation_id, at, kind, detail) values (?,?,?,?)",
                    (operation_id, now, BASIS_EVENT, encoded_basis),
                )
            return {**_row(connection.execute(
                "select * from operations where operation_id=?", (operation_id,)
            ).fetchone()), "generation": self._generation(connection, operation_id)}, True

    def by_guided_proposal(self, digest: str) -> str | None:
        """The latest operation reserved with a ``guided_basis`` event naming ``digest``."""
        with closing(self._connect()) as connection:
            for row in connection.execute(
                "select operation_id, detail from events where kind=? order by id desc", (BASIS_EVENT,)
            ):
                if row["detail"]:
                    try:
                        if json.loads(row["detail"]).get("proposal_sha256") == digest:
                            return row["operation_id"]
                    except ValueError:
                        continue
        return None

    @staticmethod
    def _holders(connection: sqlite3.Connection, key: str | None, but: str = "") -> list[str]:
        """Operations that may still act on a resource, or on one of its kind if it is not known which."""
        if key is None:
            return []
        group = "/".join(key.split("/", 2)[:2]) + "/"
        return [row["operation_id"] for row in connection.execute(
            "select operation_id from operations where state in ('intended','submitted','uncertain') and operation_id<>?"
            " and (resource in (?, ?) or (?=? and substr(resource, 1, length(?))=?)) order by created_at, rowid",
            (but, key, group, key, group, group, group))]

    @classmethod
    def _hold(cls, connection: sqlite3.Connection, key: str | None, but: str = "") -> None:
        busy = cls._holders(connection, key, but)
        if busy:
            raise ResourceBusyError(f"resource busy: {key} ({', '.join(busy)})")

    def contenders(self, operation_id: str) -> list[str]:
        """Other operations that may still act on the resource of this one."""
        with closing(self._connect()) as connection:
            row = connection.execute("select resource from operations where operation_id=?", (operation_id,)).fetchone()
            return self._holders(connection, row and row["resource"], operation_id)

    def adopt(self, *, operation_key: str, capability: str, target: str, dispatch_id: str,
              expectation: Mapping[str, Any],
              resource: ResourceRef | None = None, profile: str | None = None,
              authority_id: str | None = None, executor: str = "",
              unit: tuple[str, str] | None = None, kept: bool = False) -> tuple[dict[str, Any], bool]:
        """Record an operation that somebody else already submitted.

        It is not refused, because the effect already happened, but it holds the
        resource like any other writer. If another one may still be acting on it, that
        is recorded, and nothing is reserved there until both are settled. One dispatch
        is one operation: registering it again returns the first record.

        ``kept``: the unit has to be there as one of ``profile`` in this same transaction; if somebody changed that since it was
        looked at, nothing is recorded (``StaleError``).
        """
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
            if kept and unit is not None and (now_kept := self._unit(connection, *unit) or {}).get("profile") != profile:
                raise StaleError(f"work unit {unit[1]} is of {now_kept.get('profile')} now: look at it again")
            others = self._holders(connection, resource and resource.key)
            operation_id = "op_" + uuid.uuid4().hex
            connection.execute(
                "insert into operations(operation_id, operation_key, capability, target, profile, resource,"
                " dispatch_id, authority_id, origin, expectation, executor, domain, unit_id, state,"
                " created_at, updated_at) values (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (operation_id, operation_key, capability, target, profile, resource and resource.key, dispatch_id,
                 authority_id, "external", json.dumps(expectation, ensure_ascii=False), executor,
                 *(unit or (None, None)), "submitted", now, now),
            )
            self._event(connection, operation_id, "adopted", {"dispatch_id": dispatch_id})
            if others:
                self._event(connection, operation_id, "resource_conflict",
                            {"resource": resource and resource.key, "operations": others})
            return _row(connection.execute(
                "select * from operations where operation_id=?", (operation_id,)
            ).fetchone()), True

    def record_observation(self, operation_id: str, observation: Mapping[str, Any], *,
                           states: tuple[str, ...] = (), revision: int | None = None,
                           references: Iterable[Mapping[str, Any]] = ()) -> dict[str, Any]:
        """Keep the latest observation and follow ``states`` in order, atomically.

        ``revision``: the one of the operation (``current``) that this was judged on. If anything was
        recorded of it since, nothing is recorded (``StaleError``). ``references``: what the observation found of
        its unit, as ``refer`` takes it (``domain``, ``unit_id``, ``ref`` and the rest), kept by this operation in the
        same transaction, or not at all.
        """
        encoded = json.dumps(observation, sort_keys=True, ensure_ascii=False)
        with self.transaction() as connection:
            row = connection.execute(
                "select * from operations where operation_id=?", (operation_id,)
            ).fetchone()
            if row is None:
                raise JournalError(f"unknown operation: {operation_id}")
            self._unchanged(connection, operation_id, revision)
            for reference in references:
                self._refer(connection, **{**reference, "operation_id": operation_id})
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

    # One call for one effect of one execution, to whoever keeps that effect. It is recorded before it is
    # made, so that a lost answer is known to be lost. What it is about is for the domain to say and to judge.

    def begin_call(self, operation_id: str, *, execution: str, effect: str,
                   intent: Mapping[str, Any]) -> tuple[dict[str, Any], bool]:
        """Take the only call that this execution may make for this effect: (call, whether it was taken now).

        The execution may have ended (``worker_completed``): what it made may still be waiting for its call (#117).

        Whoever did not take it does not make it, however long ago it was and whatever came of it. Only a call recorded
        as not sent (``record_call``) had no effect: it stays recorded, and another one, with its own id, may be taken.
        """
        with self.transaction() as connection:
            row = connection.execute("select * from operations where operation_id=?", (operation_id,)).fetchone()
            if row is None:
                raise JournalError(f"unknown operation: {operation_id}")
            for known in self._calls(connection, operation_id):
                if (known["execution"], known["effect"]) == (execution, effect) and known["unsent"] is None:
                    return known, False
            if row["state"] not in ("submitted", "worker_completed") or execution != f"{row['executor']}:{row['dispatch_id']}":
                raise JournalError(f"{execution} is not the execution in progress of {operation_id} ({row['state']})")
            self._event(connection, operation_id, "call_begun", {
                "call_id": "call_" + uuid.uuid4().hex, "execution": execution, "effect": effect, "intent": dict(intent)})
            return self._calls(connection, operation_id)[-1], True

    def record_call(self, operation_id: str, call_id: str, *, answer: Mapping[str, Any] | None = None,
                    doubt: str | None = None, unsent: str | None = None) -> dict[str, Any]:
        """Keep what a call was answered, why nobody knows, or why it is known that it was never sent (``unsent``, one of
        ``UNSENT``). It changes no state: an answer may come after the end. If it may have been sent, it is ``doubt``."""
        if [answer, doubt, unsent].count(None) != 2:
            raise JournalError("a call is either answered, in doubt or not sent")
        if unsent is not None and unsent not in UNSENT:
            raise JournalError("unknown reason for a call that was not sent")
        with self.transaction() as connection:
            call = next((c for c in self._calls(connection, operation_id) if c["call_id"] == call_id), None)
            if call is None:
                raise JournalError(f"unknown call of {operation_id}: {call_id}")
            if answer is not None and call["answer"] is not None:
                if call["answer"] != json.loads(json.dumps(answer)):
                    raise JournalError(f"{call_id} was already answered, and not the same")
                return call
            if call["unsent"] is not None or (unsent is not None and (call["answer"] is not None or call["doubts"])):
                raise JournalError(f"{call_id} cannot be both sent and not sent: what is recorded of it says otherwise")
            kind = "call_answered" if answer is not None else "call_in_doubt" if doubt is not None else "call_not_sent"
            self._event(connection, operation_id, kind, {
                "call_id": call_id, **({"answer": dict(answer)} if answer is not None else {"why": unsent or doubt})})
            return next(c for c in self._calls(connection, operation_id) if c["call_id"] == call_id)

    def current(self, operation_id: str) -> tuple[dict[str, Any] | None, int]:
        """An operation and its revision, read together: anything recorded of it, its state, its observation or its calls, changes it."""
        with closing(self._connect()) as connection:
            connection.execute("begin")  # it only reads, in one moment
            row = connection.execute("select * from operations where operation_id=?", (operation_id,)).fetchone()
            found = (None if row is None else _row(row)), self._revision(connection, operation_id)
            connection.execute("rollback")
            return found

    @staticmethod
    def _revision(connection: sqlite3.Connection, operation_id: str) -> int:
        return connection.execute("select coalesce(max(id), 0) from events where operation_id=?", (operation_id,)).fetchone()[0]

    @classmethod
    def _unchanged(cls, connection: sqlite3.Connection, operation_id: str, revision: int | None) -> None:
        if revision is not None and (now := cls._revision(connection, operation_id)) != revision:
            raise StaleError(f"{operation_id} changed while it was judged ({revision} -> {now}): observe it again")

    def calls(self, operation_id: str) -> list[dict[str, Any]]:
        """The calls of an operation, oldest first. One without an answer may have had its effect, unless ``unsent`` says
        why it is known that it was not sent."""
        with closing(self._connect()) as connection:
            return self._calls(connection, operation_id)

    @staticmethod
    def _calls(connection: sqlite3.Connection, operation_id: str) -> list[dict[str, Any]]:
        found: dict[str, dict[str, Any]] = {}
        for row in connection.execute("select at, kind, detail from events where operation_id=? and kind in"
                                      " ('call_begun','call_answered','call_in_doubt','call_not_sent') order by id", (operation_id,)):
            told = json.loads(row["detail"])
            if row["kind"] == "call_begun":
                found[told["call_id"]] = {**told, "at": row["at"], "answer": None, "doubts": [], "unsent": None}
            elif row["kind"] == "call_answered":
                found[told["call_id"]]["answer"] = told["answer"]
            elif row["kind"] == "call_not_sent":
                found[told["call_id"]]["unsent"] = told["why"]
            else:
                found[told["call_id"]]["doubts"].append(told["why"])
        return list(found.values())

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

    def register_unit(self, unit: WorkUnit, *, locator: str | None = None, reference: Mapping[str, Any] | None = None,
                      unless: tuple[str, str] | None = None) -> dict[str, Any]:
        """Keep a Work Unit. What identifies it never changes afterwards.

        ``reference``: a resource of it, as ``refer`` takes it, kept in the same transaction. ``unless``: the (dispatch, executor) this
        prepares the record of; if that is recorded already, nothing is written (``StaleError``).
        """
        with self.transaction() as connection:
            if unless is not None and connection.execute(
                    f"select 1 from operations where dispatch_id=? and {_SCOPE}", (unless[0], unless[1], unless[1])).fetchone():
                raise StaleError(f"{unless[0]} was recorded meanwhile: look at it again")
            known = self._unit(connection, unit.domain, unit.id)
            if known is not None and (known["subject"], known["goal"]) != (unit.subject, unit.goal):
                raise JournalError(f"work unit {unit.id} already has another subject or goal")
            self._insert_unit(connection, unit, locator, time.time())
            if reference is not None:
                self._refer(connection, unit.domain, unit.id, **reference)
            return self._unit(connection, unit.domain, unit.id)  # type: ignore[return-value]

    def unit(self, domain: str, unit_id: str) -> dict[str, Any] | None:
        with closing(self._connect()) as connection:
            return self._unit(connection, domain, unit_id)

    def refer(self, domain: str, unit_id: str, ref: ResourceRef, *, basis: str | None = None,
              source: str | None = None, verified: bool | None = None, locator: str | None = None,
              over: Iterable[str | None] = (), single: bool = False, exclusive: bool = False,
              operation_id: str | None = None, detail: Mapping[str, Any] | None = None,
              revision: int | None = None) -> dict[str, Any]:
        """Associate a resource with a Work Unit, and keep how that is known.

        Recording it again proves nothing more: ``basis``, ``source`` and
        ``verified`` only replace a basis listed in ``over``. The domain decides the
        cardinality: ``single`` refuses another resource of the same kind for this
        unit, and ``exclusive`` one that another unit has. A unit whose subject is
        the resource itself does not compete for it. ``revision``: that of ``operation_id`` this was judged
        on; if anything was recorded of it since, nothing is recorded (``StaleError``).
        """
        if revision is not None and operation_id is None:
            raise JournalError("a revision is of an operation")
        with self.transaction() as connection:
            if operation_id is not None:
                self._unchanged(connection, operation_id, revision)
            return self._refer(connection, domain, unit_id, ref, basis=basis, source=source, verified=verified,
                               locator=locator, over=over, single=single, exclusive=exclusive,
                               operation_id=operation_id, detail=detail)

    def _refer(self, connection: sqlite3.Connection, domain: str, unit_id: str, ref: ResourceRef, *,
               basis: str | None = None, source: str | None = None, verified: bool | None = None,
               locator: str | None = None, over: Iterable[str | None] = (), single: bool = False,
               exclusive: bool = False, operation_id: str | None = None,
               detail: Mapping[str, Any] | None = None) -> dict[str, Any]:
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

    def abandon(self, operation_id: str, reason: str, *, authority: Mapping[str, Any],
                revision: int | None = None, evidence: Mapping[str, Any] | None = None) -> dict[str, Any]:
        """Give up an operation whose worker ended, keeping who decided, why and on what evidence.

        ``evidence``: what more than its observation it rests on, recorded with it."""
        if not reason.strip():
            raise JournalError("a reason is required")
        with self.transaction() as connection:
            row = connection.execute("select * from operations where operation_id=?", (operation_id,)).fetchone()
            if row is None or row["state"] != "worker_completed":
                raise JournalError(f"operation {operation_id} is {row['state'] if row else 'unknown'}: not abandoned")
            self._unchanged(connection, operation_id, revision)
            connection.execute("update operations set state='abandoned', detail=?, updated_at=? where operation_id=?",
                               (reason[:500], time.time(), operation_id))
            self._event(connection, operation_id, "abandoned", {
                "reason": reason, "authority": dict(authority), "observation": json.loads(row["observation"] or "null"),
                **({"evidence": dict(evidence)} if evidence is not None else {})})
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
             detail: str | None = None, revision: int | None = None,
             evidence: Mapping[str, Any] | None = None) -> dict[str, Any]:
        """Move an operation to ``state``.

        ``revision``: the one it was read at (``current``); if anything was recorded of it since, nothing is
        written and ``StaleError`` is raised, in the same transaction. ``evidence``: what the move rests on,
        recorded with it in its event, as ``{"detail": detail, "evidence": evidence}``.
        """
        if state not in STATES:
            raise JournalError(f"unknown state: {state}")
        with self.transaction() as connection:
            row = connection.execute(
                "select * from operations where operation_id=?", (operation_id,)
            ).fetchone()
            if row is None:
                raise JournalError(f"unknown operation: {operation_id}")
            self._unchanged(connection, operation_id, revision)
            if state != row["state"] and state not in _TRANSITIONS[row["state"]]:
                raise JournalError(f"invalid transition {row['state']} -> {state} for {operation_id}")
            if (row["state"], state) == ("intended", "not_committed") and (begun := self._begun(connection, operation_id)):
                raise JournalError(f"attempt {begun} of {operation_id} may have had its effect: it is not {state}")
            connection.execute(
                "update operations set state=?, receipt=coalesce(?, receipt), detail=coalesce(?, detail),"
                " updated_at=? where operation_id=?",
                (state, None if receipt is None else json.dumps(receipt, ensure_ascii=False),
                 detail, time.time(), operation_id),
            )
            self._event(connection, operation_id, state,
                        detail if evidence is None else {"detail": detail, "evidence": dict(evidence)})
            return _row(connection.execute(
                "select * from operations where operation_id=?", (operation_id,)
            ).fetchone())

    @staticmethod
    def _begun(connection: sqlite3.Connection, operation_id: str) -> str | None:
        """The last attempt of an operation, if it began and nobody knows that it had no effect."""
        last = connection.execute("select attempt_id, state from attempts where operation_id=? order by number desc limit 1",
                                  (operation_id,)).fetchone()
        return last["attempt_id"] if last is not None and last["state"] in ("started", "uncertain") else None

    @staticmethod
    def _generation(connection: sqlite3.Connection, operation_id: str) -> int:
        return connection.execute("select coalesce(max(id), 0) from events where operation_id=? and kind in"
                                  " ('intended','reopened')", (operation_id,)).fetchone()[0]

    def generation(self, operation_id: str) -> int:
        """Which reservation of the operation this is: each time it is reopened, it is another one."""
        with closing(self._connect()) as connection:
            return self._generation(connection, operation_id)

    def release(self, operation_id: str, detail: str, *, generation: int) -> bool:
        """Close as ``not_committed`` a reservation whose effect was never asked for; False if it is not that any more.

        It is one transaction: only if the operation is still ``intended``, in that ``generation``, and its last attempt
        did not begin. Whoever began one owns it: its state, its slot and its resource stay as they are (R124-12)."""
        with self.transaction() as connection:
            row = connection.execute("select state from operations where operation_id=?", (operation_id,)).fetchone()
            if row is None:
                raise JournalError(f"unknown operation: {operation_id}")
            if (row["state"] != "intended" or self._generation(connection, operation_id) != generation
                    or self._begun(connection, operation_id) is not None):
                return False
            connection.execute("update operations set state='not_committed', detail=?, updated_at=? where operation_id=?",
                               (detail[:500], time.time(), operation_id))
            self._event(connection, operation_id, "not_committed", detail[:500])
            return True

    def record_receipt(self, operation_id: str, attempt_id: str, receipt: Mapping[str, Any],
                       *, dispatch_id: str, revision: int | None = None,
                       expectation: Mapping[str, Any] | None = None) -> dict[str, Any]:
        """Persist attempt, operation receipt and dispatch identity atomically.

        ``revision``: that of the operation the receipt was found on (``current``); if anything was recorded of it
        since, nothing is recorded (``StaleError``). ``expectation``, if given, replaces the one recorded at the
        reservation in the same transaction: what the operation should achieve, now bound to its execution.
        """
        if not isinstance(dispatch_id, str) or not dispatch_id:
            raise JournalError("dispatch_id is required to record a receipt")
        if not isinstance(receipt, Mapping):
            raise JournalError("receipt must be an object")
        encoded = json.dumps(receipt, ensure_ascii=False)
        bound = None if expectation is None else json.dumps(dict(expectation), ensure_ascii=False)
        with self.transaction() as connection:
            operation = connection.execute(
                "select * from operations where operation_id=?", (operation_id,)
            ).fetchone()
            if operation is None:
                raise JournalError(f"unknown operation: {operation_id}")
            self._unchanged(connection, operation_id, revision)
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
                "update operations set state='submitted', receipt=?, dispatch_id=?, detail=?, updated_at=?,"
                " expectation=coalesce(?, expectation) where operation_id=?",
                (encoded, dispatch_id, "receipt_received", now, bound, operation_id),
            )
            self._event(connection, operation_id, "submitted",
                        {"attempt_id": attempt_id, "dispatch_id": dispatch_id})
            return _row(connection.execute(
                "select * from operations where operation_id=?", (operation_id,)
            ).fetchone())

    def recover_receipt(self, operation_id: str, attempt_id: str, receipt: Mapping[str, Any], *, dispatch_id: str,
                        evidence: Mapping[str, Any], authority: Mapping[str, Any], revision: int,
                        expectation: Mapping[str, Any] | None = None) -> dict[str, Any]:
        """Record, for an attempt ``uncertain`` without a receipt, the receipt of the execution a human named (S-1b3).

        The one way from ``uncertain`` to ``submitted``: ``mark`` cannot take it. In one transaction, only if the
        operation is ``uncertain``, ``attempt_id`` is its last attempt, ``uncertain`` and without a receipt, nothing was
        recorded of it since ``revision`` (else ``StaleError``), and no other operation of its executor has that
        ``dispatch_id``. The resource stays held as it was. ``evidence`` and ``authority`` are recorded in the event.
        """
        if not isinstance(dispatch_id, str) or not dispatch_id:
            raise JournalError("dispatch_id is required to recover a receipt")
        if not isinstance(receipt, Mapping) or not isinstance(evidence, Mapping) or not isinstance(authority, Mapping):
            raise JournalError("receipt, evidence and authority must be objects")
        encoded = json.dumps(dict(receipt), ensure_ascii=False)
        bound = None if expectation is None else json.dumps(dict(expectation), ensure_ascii=False)
        with self.transaction() as connection:
            operation = connection.execute("select * from operations where operation_id=?", (operation_id,)).fetchone()
            if operation is None:
                raise JournalError(f"unknown operation: {operation_id}")
            self._unchanged(connection, operation_id, revision)
            if operation["state"] != "uncertain":
                raise JournalError(f"operation {operation_id} is {operation['state']}, not uncertain")
            last = connection.execute("select * from attempts where operation_id=? order by number desc limit 1",
                                      (operation_id,)).fetchone()
            if last is None or last["attempt_id"] != attempt_id:
                raise JournalError(f"{attempt_id} is not the current attempt of {operation_id}")
            if last["state"] != "uncertain" or last["receipt"] is not None:
                raise JournalError(f"attempt {attempt_id} is {last['state']} with{'' if last['receipt'] else 'out'} a receipt")
            other = connection.execute(
                f"select operation_id from operations where dispatch_id=? and operation_id<>? and {_SCOPE} limit 1",
                (dispatch_id, operation_id, operation["executor"], operation["executor"])).fetchone()
            if other is not None:
                raise JournalError(f"dispatch already bound to {other['operation_id']}")
            now = time.time()
            connection.execute("update attempts set state='submitted', receipt=?, updated_at=? where attempt_id=?",
                               (encoded, now, attempt_id))
            connection.execute(
                "update operations set state='submitted', receipt=?, dispatch_id=?, detail=?, updated_at=?,"
                " expectation=coalesce(?, expectation) where operation_id=?",
                (encoded, dispatch_id, "receipt_recovered", now, bound, operation_id))
            self._event(connection, operation_id, "receipt_recovered",
                        {"attempt_id": attempt_id, "dispatch_id": dispatch_id, "evidence": dict(evidence),
                         "authority": dict(authority)})
            return _row(connection.execute("select * from operations where operation_id=?", (operation_id,)).fetchone())

    def settle(self, operation_id: str, attempt_id: str, state: str, *, reason: str, evidence: Mapping[str, Any],
               authority: Mapping[str, Any], revision: int) -> dict[str, Any]:
        """Close an operation left ``uncertain`` by an attempt without a receipt, on a human's authority (#114).

        ``not_committed``: it is proven that the attempt did nothing, and the attempt says so too. ``abandoned``: it is
        given up without that proof, and the attempt stays ``uncertain``. In one transaction, only if ``attempt_id`` is
        the last attempt, ``uncertain`` and without a receipt, and nothing was recorded of the operation since
        ``revision`` (else ``StaleError``). What it rests on and who decided are recorded in the event."""
        if state not in ("not_committed", "abandoned"):
            raise JournalError(f"an uncertain attempt is not settled as {state}")
        if not reason.strip():
            raise JournalError("a reason is required")
        if not authority.get("id"):
            raise JournalError("an authority with an id is required")
        with self.transaction() as connection:
            operation = connection.execute("select * from operations where operation_id=?", (operation_id,)).fetchone()
            if operation is None:
                raise JournalError(f"unknown operation: {operation_id}")
            self._unchanged(connection, operation_id, revision)
            if operation["state"] != "uncertain":
                raise JournalError(f"operation {operation_id} is {operation['state']}, not uncertain")
            last = connection.execute("select * from attempts where operation_id=? order by number desc limit 1",
                                      (operation_id,)).fetchone()
            if last is None or last["attempt_id"] != attempt_id:
                raise JournalError(f"{attempt_id} is not the current attempt of {operation_id}")
            if last["state"] != "uncertain" or last["receipt"] is not None:
                raise JournalError(f"attempt {attempt_id} is {last['state']} with{'' if last['receipt'] else 'out'} a receipt")
            now = time.time()
            if state == "not_committed":
                connection.execute("update attempts set state=?, updated_at=? where attempt_id=?", (state, now, attempt_id))
            connection.execute("update operations set state=?, detail=?, updated_at=? where operation_id=?",
                               (state, reason[:500], now, operation_id))
            self._event(connection, operation_id, state, {
                "attempt_id": attempt_id, "reason": reason, "authority": dict(authority), "evidence": dict(evidence)})
            return _row(connection.execute("select * from operations where operation_id=?", (operation_id,)).fetchone())

    def begin_attempt(self, operation_id: str, *, precall: Mapping[str, Any] | None = None,
                      generation: int | None = None) -> str:
        """Register a new attempt for the same semantic operation.

        Refused for terminal, uncertain or already-running operations, and when
        somebody else is known to be acting on its resource: one registered after the
        reservation was not refused, so what the reservation found may be outdated.

        ``precall``: what the executor listed, complete, right before the call (S-1b3): ``{"executor",
        "dispatch_ids", "complete": True}``. It is recorded in the event of the attempt, its ids sorted: an
        execution that was there already is not the one this attempt started. One that is not of that form is
        refused before anything is written.

        ``generation``: the reservation this attempt was checked for. If the operation was reopened since, it is another
        one, for whoever reopened it to check and to begin: nothing is written (``StaleError``, R124-15).
        """
        told = None if precall is None else _precall(precall)
        with self.transaction() as connection:
            row = connection.execute(
                "select state, attempt, resource from operations where operation_id=?", (operation_id,)
            ).fetchone()
            if row is None:
                raise JournalError(f"unknown operation: {operation_id}")
            if generation is not None and self._generation(connection, operation_id) != generation:
                raise StaleError(f"{operation_id} was reopened while this attempt was being checked: nothing was started")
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
            self._hold(connection, row["resource"], operation_id)
            number = row["attempt"] + 1
            attempt_id = "at_" + uuid.uuid4().hex
            now = time.time()
            connection.execute("update operations set attempt=?, updated_at=? where operation_id=?",
                               (number, now, operation_id))
            connection.execute(
                "insert into attempts(attempt_id, operation_id, number, state, created_at, updated_at)"
                " values (?,?,?,?,?,?)", (attempt_id, operation_id, number, "started", now, now),
            )
            self._event(connection, operation_id, "attempt", {"attempt_id": attempt_id, "number": number,
                                                              **({"precall": told} if told is not None else {})})
            return attempt_id

    def record_failure(self, operation_id: str, attempt_id: str, detail: str) -> dict[str, Any]:
        """Persist an uncertain outcome for the attempt and the operation atomically."""
        return self._ended(operation_id, attempt_id, "uncertain", detail)

    def record_not_started(self, operation_id: str, attempt_id: str, detail: str, *,
                           evidence: Mapping[str, Any] | None = None) -> dict[str, Any]:
        """The same of an attempt that is known to have started nothing: ``not_committed``. ``evidence``: who says it."""
        return self._ended(operation_id, attempt_id, "not_committed", detail, evidence)

    def record_seen(self, operation_id: str, attempt_id: str, dispatch_id: str) -> None:
        """What the executor was seen to have made, after an attempt that failed. It proves nothing and changes no state."""
        with self.transaction() as connection:
            attempt = connection.execute("select operation_id from attempts where attempt_id=?", (attempt_id,)).fetchone()
            if attempt is None or attempt["operation_id"] != operation_id:
                raise JournalError("unknown operation or attempt")
            self._event(connection, operation_id, "dispatch_seen", {"attempt_id": attempt_id, "dispatch_id": dispatch_id})

    def _ended(self, operation_id: str, attempt_id: str, state: str, detail: str,
               evidence: Mapping[str, Any] | None = None) -> dict[str, Any]:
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
            if state not in _TRANSITIONS[operation["state"]]:
                raise JournalError(f"invalid transition {operation['state']} -> {state}")
            now = time.time()
            connection.execute(
                "update attempts set state=?, detail=?, updated_at=? where attempt_id=?",
                (state, detail[:500], now, attempt_id),
            )
            connection.execute(
                "update operations set state=?, detail=?, updated_at=? where operation_id=?",
                (state, detail[:500], now, operation_id),
            )
            self._event(connection, operation_id, state, {
                "attempt_id": attempt_id, "detail": detail[:500], **({"evidence": dict(evidence)} if evidence is not None else {})})
            return _row(connection.execute(
                "select * from operations where operation_id=?", (operation_id,)
            ).fetchone())

    def reopen(self, operation_id: str, reason: str) -> dict[str, Any]:
        """Reopen a proven-not-executed or reconciled failure. Never an uncertain one, nor one whose last attempt is still
        ``started``: whoever began it may be having its effect, and reopening proves nothing of it (R124-12). An attempt
        that was ``uncertain`` ends as the operation was proven to have ended, ``failed`` or ``not_committed``. The
        operation is answered with its new ``generation``, which is what its next attempt is made for."""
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
            if begun := connection.execute("select number from attempts where operation_id=? and state='started'",
                                           (operation_id,)).fetchone():
                raise JournalError(f"operation {operation_id} is {row['state']}, and its attempt {begun['number']} is started:"
                                   " cannot reopen. That attempt may have had its effect, and nothing recorded says how it"
                                   " ended. No command settles this")
            self._hold(connection, row["resource"], operation_id)  # somebody else may have it by now
            connection.execute(
                "update operations set state='intended', detail=?, updated_at=? where operation_id=?",
                (f"reopened: {reason}"[:500], time.time(), operation_id),
            )
            connection.execute(
                "update attempts set state=?, detail=coalesce(detail, ?), updated_at=? where operation_id=? and state='uncertain'",
                (row["state"], f"reopened: {reason}"[:500], time.time(), operation_id),
            )
            self._event(connection, operation_id, "reopened", {"reason": reason})
            return {**_row(connection.execute(
                "select * from operations where operation_id=?", (operation_id,)
            ).fetchone()), "generation": self._generation(connection, operation_id)}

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

    def of_unit(self, domain: str, unit_id: str) -> list[dict[str, Any]]:
        """Every operation recorded for a Work Unit, whatever its state, oldest first."""
        with closing(self._connect()) as connection:
            return [dict(r) for r in connection.execute(
                "select * from operations where domain=? and unit_id=? order by created_at, rowid", (domain, unit_id))]

    def every(self) -> list[dict[str, Any]]:
        """Every operation, whatever its state, oldest first."""
        with closing(self._connect()) as connection:
            return [dict(r) for r in connection.execute("select * from operations order by created_at, rowid")]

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


REQUESTED = "requested"


class RequestedJournal(Journal):
    """The journal as one request by name writes in it (SEP-0006, D-CG-4).

    Each transaction that records events of an operation also records one of its own, ``requested``: for which consumer it was asked,
    by what name, and the kinds that it caused, in order. Neither is there without the other, and the others are as they always were.
    The file is made only when there is something to write: a request that is refused before leaves no journal, and no folder.
    """

    def __init__(self, path: Path, *, consumer: str, capability: str):
        self.path, self._by, self._capability = Path(path), {"consumer": consumer, "assurance": "declared"}, capability
        self._made = False
        self._look()

    def _look(self) -> bool:
        """Whether there is a journal now. Somebody else may make it at any moment: that there was none is never remembered."""
        if not self._made and (self.path.is_symlink() or self.path.exists()) and (not self.path.is_file() or _found(self.path) != _EMPTY):
            self._made = True
            super().__init__(self.path)
        return self._made

    def _connect(self) -> sqlite3.Connection:
        if self._look():
            return super()._connect()
        empty = sqlite3.connect(":memory:", isolation_level=None)  # what a journal that is not there says
        _create(empty)
        empty.row_factory = sqlite3.Row
        empty.execute("pragma query_only=on")
        return empty

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        if not self._made:
            self._made = True
            super().__init__(self.path)
        with super().transaction() as connection:
            last = connection.execute("select coalesce(max(id), 0) from events").fetchone()[0]
            yield connection
            caused: dict[str, list[str]] = {}
            for row in connection.execute("select operation_id, kind from events where id>? order by id", (last,)):
                caused.setdefault(row["operation_id"], []).append(row["kind"])
            for operation_id, kinds in caused.items():
                self._event(connection, operation_id, REQUESTED, {"by": self._by, "capability": self._capability, "of": kinds})


def attributed(events: Iterable[Mapping[str, Any]]) -> list[dict[str, Any] | None]:
    """For each event of one operation, in order, for which consumer it was asked by name; None if nothing says so.

    ``requested`` speaks of the ones that are right before it, if they are what it says. Nobody says for whom the others were."""
    found: list[dict[str, Any] | None] = []
    kinds: list[str] = []
    for event in events:
        kinds.append(event["kind"])
        found.append(None)
        if event["kind"] != REQUESTED:
            continue
        try:
            told = json.loads(event["detail"])
            by, of = told["by"], told["of"]
            good = (set(by) == {"consumer", "assurance"} and isinstance(by["consumer"], str) and by["assurance"] == "declared"
                    and isinstance(of, list) and of and REQUESTED not in of and kinds[-1 - len(of):-1] == of)
        except (TypeError, ValueError, KeyError):
            continue
        if good:
            found[-1 - len(of):] = [dict(by)] * (len(of) + 1)
    return found


class _Kept(sqlite3.Connection):
    """Serves every read of a copy: the methods of the journal close what they open."""

    def close(self) -> None:
        pass


class JournalReading(Journal):
    """What a journal said at one moment, copied to memory: it can be read for as long as needed.

    The file is opened read-only, in one transaction that ends before anything else is
    read. SQLite may create or update its own ``-shm`` and an empty ``-wal``, which a
    journal in WAL mode needs to be read; nothing recorded changes, and a journal that is
    not there is not created. One that cannot be read answers as if it were empty:
    ``available`` tells them apart, and ``detail`` says why.
    """

    def __init__(self, path: Path):
        self.path, self.at = Path(path), time.time()
        self.exists, self.detail = False, None
        try:
            # A broken link is not the absence of a journal.
            self.exists = self.path.is_symlink() or self.path.exists()
            for attempt in range(5):
                self._copy = self._read() if self.exists else self._empty()
                if _format(self._copy) != _EMPTY:
                    break
                # The file is there and has nothing yet: somebody may be making it right now. One that stays so is no journal.
                sqlite3.Connection.close(self._copy)
                time.sleep(0.05 * (attempt + 1))
            else:
                raise FormatError(f"not a journal of format {VERSION}")
        except (sqlite3.Error, OSError, FormatError) as exc:
            self.exists, self.detail, self._copy = True, f"{type(exc).__name__}: {exc}", self._empty()
        self._copy.row_factory = sqlite3.Row
        self._copy.execute("pragma query_only=on")

    @property
    def available(self) -> bool:
        return self.detail is None

    def profiles(self) -> set[str]:
        """Every profile that something recorded names."""
        return {name for (name,) in self._copy.execute("select profile from operations union select profile from units") if name}

    def marks(self) -> tuple[tuple[Any, ...], ...]:
        """What is not the same after anything at all is recorded, whoever did it. It says that, and not what it was."""
        return (*(tuple(self._copy.execute(f"select count(*), total(updated_at), max(updated_at) from {table}").fetchone())
                  for table in ("operations", "attempts", "units", "unit_references")),
                tuple(self._copy.execute("select count(*), max(id) from events").fetchone()))

    @staticmethod
    def _empty() -> sqlite3.Connection:
        copy = sqlite3.connect(":memory:", isolation_level=None, factory=_Kept)
        _create(copy)
        return copy

    def _read(self) -> sqlite3.Connection:
        copy = sqlite3.connect(":memory:", isolation_level=None, factory=_Kept)
        try:
            with closing(sqlite3.connect(f"file:{quote(str(self.path.resolve()))}?mode=ro", uri=True, timeout=5,
                                         isolation_level=None)) as source:
                source.execute("pragma query_only=on")
                source.execute("begin")
                source.execute("select count(*) from sqlite_master").fetchone()  # the moment that is read
                source.backup(copy)
                source.execute("commit")
            if _format(copy) not in (_expected(), _EMPTY):
                raise FormatError(f"not a journal of format {VERSION}")
        except BaseException:
            sqlite3.Connection.close(copy)
            raise
        return copy

    def _connect(self) -> sqlite3.Connection:
        return self._copy

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """A reading of the copy, which is never written: what would write in it is refused (``query_only``)."""
        connection = self._connect()
        connection.execute("begin")
        try:
            yield connection
        finally:
            connection.execute("rollback")

    def close(self) -> None:
        sqlite3.Connection.close(self._copy)
