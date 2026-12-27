"""Q2-10, Q2-10A and Q2-11 (SEP-0003): each step of ``kernel_model`` is done in the real journal, and ends where the model says.

What the journal answers depends on what its file has and on what it is asked, and not on where each actor of the model is.
So a step is done once for each (what the file has, what is asked, what its actor knows), from a copy of a file that a
sequence of such steps made. It rests on the projection having all that decides the answer: ``distinct`` refuses two steps
that are one here and end otherwise, and with two generations each step is done from two files with different histories."""
from __future__ import annotations

import os
import re
import shutil
import sqlite3
import uuid
from collections import Counter
from contextlib import closing
from functools import cache
from pathlib import Path
from typing import Any, Callable, NamedTuple

import pytest

import kernel_model as M
from sawe.journal import Journal, JournalError, ResourceBusyError, StaleError
from sawe.qualification import explore
from sawe.work_unit import ResourceRef

KEY, PLACE = "k", ResourceRef("n", "place", "x")


# --- what a file has ----------------------------------------------------------------------------------------------------

class Found(NamedTuple):
    projected: tuple[Any, ...]  # as ``kernel_model.projected``
    history: tuple[tuple[bool, str], ...]  # (whether it is of the operation, kind) of all that was ever recorded
    rows: tuple[Any, ...]  # everything, to tell that nothing changed
    op: str | None
    reservations: list[int]
    revisions: list[int]
    kinds: list[str]  # of the event of each
    attempts: list[str]
    calls: list[str]
    dispatch: str | None
    rivals: list[tuple[str, str]]


def read(path, key=KEY) -> Found:
    with closing(sqlite3.connect(path)) as connection:
        connection.row_factory = sqlite3.Row
        operations, attempts, events = (connection.execute(f"select * from {table} order by rowid").fetchall()
                                        for table in ("operations", "attempts", "events"))
        own = next((o for o in operations if o["operation_key"] == key), None)
        op = own and own["operation_id"]
        calls = Journal._calls(connection, op)
    mine = [e for e in events if e["operation_id"] == op]
    tried = sorted((a for a in attempts if a["operation_id"] == op), key=lambda a: a["number"])
    reservations = [e["id"] for e in mine if e["kind"] in ("intended", "reopened")]
    rivals = [(o["operation_id"], o["state"]) for o in operations if o is not own and o["state"] in M.HOLDS]
    return Found(
        (own and own["state"], len(reservations),
         tuple("no receipt" if a["state"] == "submitted" and not a["receipt"] else a["state"] for a in tried),  # IQ-07
         tuple("unsent" if c["unsent"] else "answered" if c["answer"] else "doubt" if c["doubts"] else "begun" for c in calls),
         bool(rivals)),
        tuple((e["operation_id"] == op, e["kind"]) for e in events),
        tuple(tuple(map(tuple, table)) for table in (operations, attempts, events)),
        op, reservations, [e["id"] for e in mine], [e["kind"] for e in mine], [a["attempt_id"] for a in tried], [c["call_id"] for c in calls],
        own and own["dispatch_id"], rivals)


# --- Q2-11 · what each event asks of the journal --------------------------------------------------------------------------

def told(so: bool, otherwise: str) -> str | None:
    return None if so else otherwise


def decided(j: Journal, f: Found, a: M.Actor) -> dict[str, Any]:
    """Whoever read before something was recorded has the revision there was before it."""
    return {"evidence": {"x": 1}, "authority": {"id": "h"}, "revision": f.revisions[-1 if a.fresh else -2]}


def rival(j: Journal, f: Found, a: None) -> None:
    [(op, state)] = f.rivals
    j.mark(op, "not_committed" if state == "intended" else "failed")


def new() -> str:
    return uuid.uuid4().hex


# What is asked -> how, of the journal, what its file has and the actor as it was before. It answers why it was refused, if
# the journal answers that instead of raising it. The generation, the attempt and the call are those of the actor.
ASKS: dict[str, Callable[[Journal, Found, Any], Any]] = {
    "reserve": lambda j, f, a: told(j.reserve(operation_key=KEY, capability="c", target="t", resource=PLACE)[1], "known"),
    "close": lambda j, f, a: j.mark(f.op, "not_committed") and None,
    "complete": lambda j, f, a: j.mark(f.op, "worker_completed") and None,
    "observe": lambda j, f, a: j.record_observation(f.op, {"seen": new()}) and None,
    "reopen": lambda j, f, a: j.reopen(f.op, "again") and None,
    "begin": lambda j, f, a: j.begin_attempt(f.op, generation=f.reservations[a.generation - 1]) and None,
    "release": lambda j, f, a: told(j.release(f.op, "x", generation=f.reservations[a.generation - 1]), "not said"),
    "submitted": lambda j, f, a: j.record_receipt(f.op, f.attempts[a.mine], {"id": "d"}, dispatch_id=new()) and None,
    "not_committed": lambda j, f, a: j.record_not_started(f.op, f.attempts[a.mine], "x") and None,
    "uncertain": lambda j, f, a: j.record_failure(f.op, f.attempts[a.mine], "x") and None,
    "settle": lambda j, f, a: j.settle(f.op, f.attempts[a.mine], "not_committed", reason="x", **decided(j, f, a)) and None,
    "give_up": lambda j, f, a: j.settle(f.op, f.attempts[a.mine], "abandoned", reason="x", **decided(j, f, a)) and None,
    "recover": lambda j, f, a: j.recover_receipt(f.op, f.attempts[a.mine], {"id": "d"}, dispatch_id=new(), **decided(j, f, a)) and None,
    "call": lambda j, f, a: told(j.begin_call(f.op, execution=f":{f.dispatch}", effect="e", intent={})[1], "known"),
    "call_answered": lambda j, f, a: j.record_call(f.op, f.calls[a.mine], answer={"x": 1}) and None,
    "call_doubt": lambda j, f, a: j.record_call(f.op, f.calls[a.mine], doubt="x") and None,
    "call_unsent": lambda j, f, a: j.record_call(f.op, f.calls[a.mine], unsent="no_credential") and None,
    "R.reserve": lambda j, f, a: j.reserve(operation_key=new(), capability="c", target="other", resource=PLACE) and None,
    "R.adopt": lambda j, f, a: j.adopt(operation_key=new(), capability="c", target="other", resource=PLACE, dispatch_id=new(),
                                       expectation={}) and None,
    "R.end": rival}
READS: dict[str, Callable[[Journal, Found, Any], Any]] = {
    "take": lambda j, f, a: told(j.generation(f.op) == f.reservations[-1], "another generation"),
    "read": lambda j, f, a: told(j.current(f.op)[1] == f.revisions[-1], "another revision")}
# Whoever checks says no: nothing is asked of the journal. Who does it, with ``submit``, in ``test_kernel_orders``.
NOT_ASKED = {"refuse": "test_q2_12_who_asked_and_who_closes_and_reopens"}


def asked(event: str) -> str:
    """The same whether it is done or refused."""
    name = event.removesuffix("_refused").removesuffix("_known")
    return name if name.startswith("R.") else name[2:]


def does(journal: Journal, found: Found, what: str, actor: M.Actor | None) -> str | None:
    """Why the real one refused it, or None."""
    try:
        return (READS.get(what) or ASKS[what])(journal, found, actor)
    except StaleError as exc:
        return "revision" if "judged" in str(exc) else "generation"
    except ResourceBusyError:
        return "resource"
    except sqlite3.IntegrityError:
        return "index"
    except JournalError as exc:
        return "attempt" if "attempt " in str(exc) else "state"


# --- the steps ------------------------------------------------------------------------------------------------------------

def reason(s: M.State, event: str, a: M.Actor | None) -> str | None:
    """Why the model refuses it: the first that does not hold. ``release`` does not say which."""
    name = event[2:]
    if name in ("call_known", "release_refused"):
        return {"call_known": "known", "release_refused": "not said"}[name]
    if not name.endswith("_refused"):
        return None
    if name in ("reserve_refused", "reopen_refused"):
        return "resource"
    if name != "begin_refused":
        return "revision"
    return ("generation" if a.generation != s.generation else "state" if s.operation != "intended"
            else "attempt" if s.attempts and s.attempts[-1] in M.BEGUN else "resource")


@cache
def edges(generations: int) -> list[tuple[M.State, str, M.State]]:
    moves = M.moves(generations=generations)
    return [(s, event, after) for s in explore(M.State(), moves, M.INVARIANTS)[1] for event, after in moves(s)]


def distinct(found, projected=M.projected) -> dict[Any, dict[Any, tuple[str, str | None, Any]]]:
    """{what the file has: {(what is asked, what the actor knows): (event, why it is refused, what the file has after)}}."""
    steps: dict[Any, dict[Any, tuple[str, str | None, Any]]] = {}
    for s, event, after in found:
        actor = None if event.startswith("R.") else s.actors["AB".index(event[0])]
        this = event, reason(s, event, actor), projected(after)
        known = steps.setdefault(projected(s), {}).setdefault((asked(event), actor), this)
        assert known[1:] == this[1:], f"{event} of {projected(s)} is not one step: {known[1:]} and {this[1:]}"
    return steps


class Walk(NamedTuple):
    done: Counter  # how many of each sort
    files: dict[Any, set[Any]]  # what a file has -> the histories of those that steps were done from
    missing: list[Any]  # the steps that were not done from as many files as there have to be
    wrong: list[tuple[str, str | None, str | None, tuple[str, ...]]]  # (event, expected, answered, the way to it)

    def otherwise(self) -> set[tuple[str, str | None, str | None]]:
        return {(event[2:], expected, why) for event, expected, why, _ in self.wrong}


def walk(tmp_path: Path, *, generations: int, histories: int, change: Callable[[Journal], None] = lambda journal: None) -> Walk:
    """Every distinct step, from ``histories`` files of each state. One that ends otherwise is told, and nothing goes on
    from it."""
    steps, now = distinct(edges(generations)), tmp_path / "now.db"
    journal = Journal(now)  # each file is put in its place: the instance keeps nothing of the one before
    change(journal)
    start = M.projected(M.State())
    os.replace(now, tmp_path / "0.db")
    first = read(tmp_path / "0.db")
    files, queue = {start: {first.history}}, [(tmp_path / "0.db", first, ())]
    done, times, wrong = Counter(), Counter(), []
    for file, found, way in queue:  # which grows meanwhile
        for (what, actor), (event, expected, after) in steps[found.projected].items():
            times[found.projected, what, actor] += 1
            if what in NOT_ASKED:
                assert (expected, after) == (None, found.projected)
                done["not asked"] += 1
                continue
            shutil.copyfile(file, now)
            why = does(journal, found, what, actor)
            done["refused" if why else "read" if what in READS else "written"] += 1
            seen = read(now)
            if (why or what in READS) and seen.rows != found.rows:
                why = f"{why}, and it wrote"
            if why != expected or seen.projected != after:
                wrong.append((event, expected, why, (*way, event)))
            elif len(files.setdefault(after, set())) < histories and seen.history not in files[after]:
                files[after].add(seen.history)  # an observation too: only the history is another
                kept = tmp_path / f"{len(queue)}.db"
                os.replace(now, kept)
                queue.append((kept, seen, (*way, event)))
    missing = [(at, key) for at, those in steps.items() for key in those if times[(at, *key)] != histories]
    return Walk(done, files, missing, wrong)


@pytest.mark.parametrize("generations, histories, sorts", [
    (3, 1, {"written": 974, "refused": 2824, "read": 36, "not asked": 656}),
    (2, 2, {"written": 980, "refused": 2180, "read": 36, "not asked": 472})])
def test_q2_10_the_real_one_ends_each_step_where_the_model_does(tmp_path, generations, histories, sorts):
    total = sum(map(len, distinct(edges(generations)).values()))
    found = walk(tmp_path, generations=generations, histories=histories)
    assert not found.wrong, found.wrong[:3]
    assert not found.missing and {len(those) for those in found.files.values()} == {histories}
    assert found.done == sorts and sum(sorts.values()) == total * histories == {3: 4490, 2: 3668}[generations]
    if histories > 1:  # what was only observed is a history too, and steps were done from it
        assert any((True, "observed") in history for those in found.files.values() for history in those)


def test_q2_10_the_two_histories_of_a_state_are_different_events(tmp_path):
    """The comparison is of the whole list of events: the same ones in another order, or with one more, are another history."""
    paths = [tmp_path / f"{n}.db" for n in range(3)]
    for n, path in enumerate(paths):
        journal = Journal(path)
        op = journal.reserve(operation_key=KEY, capability="c", target="t", resource=PLACE)[0]["operation_id"]
        for seen in range(n):
            journal.record_observation(op, {"seen": seen})
    found = list(map(read, paths))
    assert len({f.projected for f in found}) == 1 and len({f.history for f in found}) == 3


def no_revision(journal):
    journal._unchanged = lambda *a: None


def no_resource(journal):
    journal._hold = lambda *a: None


def no_generation(journal):
    begin = journal.begin_attempt
    journal.begin_attempt = lambda op, *, generation: begin(op)


@pytest.mark.parametrize("change, otherwise", [
    # Without the revision, it is the attempt that keeps a decision off another one (CQ-19).
    (no_revision, {(event, "revision", why) for event in ("settle_refused", "give_up_refused", "recover_refused")
                   for why in (None, "state", "attempt")}),
    # The index of the file still refuses two reservations, but not a start next to what was adopted. That these two are
    # refused by it, and not by the resource, is seen only if the reason is.
    (no_resource, {("begin_refused", "resource", None), ("reserve_refused", "resource", "index"), ("reopen_refused", "resource", "index")}),
    (no_generation, {("begin_refused", "generation", why) for why in (None, "state", "attempt", "resource")})])
def test_q2_10_without_a_guard_the_real_one_does_otherwise(tmp_path, change, otherwise):
    assert walk(tmp_path, generations=2, histories=1, change=change).otherwise() == otherwise


@pytest.mark.parametrize("lacking", range(len(M.PROJECTED)), ids=M.PROJECTED)
def test_q2_10a_a_projection_that_lacks_something_is_found(lacking):
    with pytest.raises(AssertionError, match="is not one step"):
        distinct(edges(2), lambda s: M.projected(s)[:lacking] + M.projected(s)[lacking + 1:])


def test_q2_11_every_event_says_what_it_asks_or_who_does_it():
    events = {event for generations in (2, 3) for _, event, _ in edges(generations)}
    assert {asked(event) for event in events} == ASKS.keys() | READS.keys() | NOT_ASKED.keys()
    orders = Path(__file__).with_name("test_kernel_orders.py").read_text(encoding="utf-8")
    assert all(re.search(rf"^def {name}\(", orders, re.M) for name in NOT_ASKED.values())
