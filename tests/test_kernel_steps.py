"""Q2-10, Q2-10A, Q2-11 and Q2B-12 (SEP-0003): each step that TLC found in ``formal/Kernel.tla`` is done in the real journal,
and ends where the model says, for the reason that it says.

The steps are in ``fixtures/qualification/kernel_steps.json``, which ``test_kernel_formal`` writes and compares, byte by byte,
with what TLC says now. Here no TLC is needed: only that the file is of the model as it is.

What the journal answers depends on what its file has and on what it is asked, and not on where each actor of the model is.
So a step is done once for each (what the file has, what is asked, what its actor knows), from a copy of a file that a
sequence of such steps made. It rests on the projection having all that decides the answer: ``distinct`` refuses two steps
that are one here and end otherwise, and with two generations each step is done from two files with different histories."""
from __future__ import annotations

import json
import os
import re
import shutil
import sqlite3
import uuid
from collections import Counter
from contextlib import closing
from functools import cache
from hashlib import sha256
from pathlib import Path
from typing import Any, Callable, Iterable, NamedTuple

import pytest

import kernel_model as M
from sawe.journal import Journal, JournalError, ResourceBusyError, StaleError
from sawe.work_unit import ResourceRef

KEY, PLACE = "k", ResourceRef("n", "place", "x")
MODEL = Path(__file__).with_name("formal") / "Kernel.tla"
STEPS = Path(__file__).with_name("fixtures") / "qualification" / "kernel_steps.json"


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
    return event.removesuffix("_refused").removesuffix("_known")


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

class Move(NamedTuple):
    """One step, whoever of the two actors does it. Those of the rival are ``R.``, and have no actor."""
    before: tuple[Any, ...]  # what the file has, as ``kernel_model.projected``
    event: str
    why: str | None  # it is refused
    actor: M.Actor | None  # what the actor knows
    after: tuple[Any, ...]


def distinct(found: Iterable[Move]) -> dict[Any, dict[Any, Move]]:
    """{what the file has: {(what is asked, what the actor knows): the step}}."""
    steps: dict[Any, dict[Any, Move]] = {}
    for move in found:
        known = steps.setdefault(move.before, {}).setdefault((asked(move.event), move.actor), move)
        assert known == move, f"{move.event} of {move.before} is not one step: {known[1:]} and {move[1:]}"
    return steps


def line(value: Any) -> str:
    return json.dumps(value, separators=(",", ":"))


def written(found: dict[int, Iterable[Move]], **digests: str) -> str:
    """The file of the steps of {generations: moves}. It is the same in whatever order they come: the states and the actors
    are two lists in the order of their text, and a step names them by their place there. One step in each line."""
    every = {n: [move for those in distinct(moves).values() for move in those.values()] for n, moves in found.items()}
    states = sorted({line(s) for moves in every.values() for move in moves for s in (move.before, move.after)})
    actors = sorted({line(move.actor) for moves in every.values() for move in moves if move.actor})
    at, of = ({text: n for n, text in enumerate(those)} for those in (states, actors))

    def lines(those: Iterable[str]) -> str:
        return "[\n" + ",\n".join(those) + "]"
    steps = {n: sorted([at[line(m.before)], m.event, m.why or "", of[line(m.actor)] if m.actor else -1, at[line(m.after)]]
                       for m in moves) for n, moves in every.items()}
    return ("{" + "".join(f"{line(name)}:{line(digest)},\n" for name, digest in sorted(digests.items()))
            + f'"states":{lines(states)},\n"actors":{lines(actors)},\n"steps":{{'
            + ",\n".join(f'"{n}":{lines(map(line, steps[n]))}' for n in sorted(steps)) + "}}\n")


def frozen(value: Any) -> Any:
    return tuple(map(frozen, value)) if isinstance(value, list) else value


@cache
def moves(generations: int) -> tuple[Move, ...]:
    """The steps of the file, with ``generations``."""
    kept = json.loads(STEPS.read_text(encoding="utf-8"))
    states, actors = frozen(kept["states"]), [M.Actor(*a) for a in kept["actors"]]
    return tuple(Move(states[before], event, why or None, None if actor < 0 else actors[actor], states[after])
                 for before, event, why, actor, after in kept["steps"][str(generations)])


class Walk(NamedTuple):
    done: Counter  # how many of each sort
    files: dict[Any, set[Any]]  # what a file has -> the histories of those that steps were done from
    missing: list[Any]  # the steps that were not done from as many files as there have to be
    wrong: list[tuple[str, str | None, str | None, tuple[str, ...]]]  # (event, expected, answered, the way to it)

    def otherwise(self) -> set[tuple[str, str | None, str | None]]:
        return {(event, expected, why) for event, expected, why, _ in self.wrong}


def walk(tmp_path: Path, *, generations: int, histories: int, change: Callable[[Journal], None] = lambda journal: None) -> Walk:
    """Every distinct step, from ``histories`` files of each state. One that ends otherwise is told, and nothing goes on
    from it. The rival comes last, so that the first file where it holds what was closed is one where it reserved it: the
    index of the file does not keep a reopening off what was adopted, and only ``_hold`` does."""
    steps, now = distinct(moves(generations)), tmp_path / "now.db"
    journal = Journal(now)  # each file is put in its place: the instance keeps nothing of the one before
    change(journal)
    start = M.projected(M.State())
    os.replace(now, tmp_path / "0.db")
    first = read(tmp_path / "0.db")
    files, queue = {start: {first.history}}, [(tmp_path / "0.db", first, ())]
    done, times, wrong = Counter(), Counter(), []
    for file, found, way in queue:  # which grows meanwhile
        for (what, actor), (_, event, expected, _, after) in sorted(steps[found.projected].items(), key=lambda step: step[0][1] is None):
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
    found = walk(tmp_path, generations=generations, histories=histories)
    assert not found.wrong, found.wrong[:3]
    assert not found.missing and {len(those) for those in found.files.values()} == {histories}
    assert found.done == sorts and sum(sorts.values()) == len(moves(generations)) * histories == {3: 4490, 2: 3668}[generations]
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
    (no_resource, {("begin_refused", "resource", None), ("reserve_refused", "resource", "index"),
                   ("R.reserve_refused", "resource", "index"), ("reopen_refused", "resource", "index")}),
    (no_generation, {("begin_refused", "generation", why) for why in (None, "state", "attempt", "resource")})])
def test_q2_10_without_a_guard_the_real_one_does_otherwise(tmp_path, change, otherwise):
    assert walk(tmp_path, generations=2, histories=1, change=change).otherwise() == otherwise


@pytest.mark.parametrize("lacking", range(len(M.PROJECTED)), ids=M.PROJECTED)
def test_q2_10a_a_projection_that_lacks_something_is_found(lacking):
    with pytest.raises(AssertionError, match="is not one step"):
        distinct(move._replace(before=move.before[:lacking] + move.before[lacking + 1:],
                               after=move.after[:lacking] + move.after[lacking + 1:]) for move in moves(2))


def test_q2b_11_the_steps_are_of_the_model_as_it_is():
    """MQ-18: whoever changes the model has to ask TLC for the steps again. ``test_kernel_formal`` says how."""
    assert json.loads(STEPS.read_text(encoding="utf-8"))["model_sha256"] == sha256(MODEL.read_bytes()).hexdigest()


def test_q2_11_every_event_says_what_it_asks_or_who_does_it():
    events = {move.event for generations in (2, 3) for move in moves(generations)}
    assert {asked(event) for event in events} == ASKS.keys() | READS.keys() | NOT_ASKED.keys()
    orders = Path(__file__).with_name("test_kernel_orders.py").read_text(encoding="utf-8")
    assert all(re.search(rf"^def {name}\(", orders, re.M) for name in NOT_ASKED.values())
