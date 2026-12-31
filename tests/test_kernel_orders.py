"""Q2-12 and Q2-13 (SEP-0003): real actors on one file, each with its own ``Journal``, in every order of their transactions
and readings.

An actor stops before each connection to the file (``Gated``), so whatever it reads outside of a transaction is a step of
its own. What the actors do outside, as sending or executing, is a function of the test. Each scene fails without the guard
it is about, and does its work in some order: one that refuses everything proves nothing."""
from __future__ import annotations

import inspect
import itertools
import shutil
import sqlite3
from contextlib import closing
from functools import cache
from typing import Any, Callable

import pytest

import kernel_model as M
from sawe import coordination
from sawe.journal import Journal, JournalError, StaleError
from sawe.qualification import APPROVED, VIOLATED, Report, interleave
from test_documents import Library, demo, needs_opa
from test_kernel_steps import KEY, PLACE, moves, read


class Gated(Journal):
    """The journal of one actor. The step has the name of what opens the file."""

    def __init__(self, path, stage):
        self._stage = None
        super().__init__(path)
        self._stage = stage

    def _connect(self):
        if self._stage is not None:
            frame = inspect.currentframe().f_back
            while frame.f_code.co_name in ("transaction", "__enter__"):
                frame = frame.f_back
            self._stage.gate(frame.f_code.co_name)
        return super()._connect()


def quietly(act: Callable[[], Any]) -> Callable[[], None]:
    """An actor that the journal refuses ends there: it is an answer, and no fault."""
    def acts():
        try:
            act()
        except JournalError:
            pass
    return acts


@cache
def reached() -> frozenset[Any]:
    """What the file may have, in the model: before and after each step that TLC found."""
    return frozenset(state for move in moves(3) for state in (move.before, move.after))


def test_q2c_03_the_scenes_know_every_state_that_the_model_gets_to():
    """As many as the model in Python got to, and the same ones, before it was taken out."""
    assert len(reached()) == 284 and M.projected(M.State()) in reached()


def holding(path) -> set[str]:
    with closing(sqlite3.connect(path)) as connection:
        return {op for op, state, place in connection.execute("select operation_id, state, resource from operations")
                if state in M.HOLDS and place == PLACE.key}


class Run:
    """One order: what is seen of the file after each step, and what the actors did outside of it."""

    def __init__(self, path):
        self.path, self.seen, self.starts, self.sent, self.decisions = path, [], [], [], []

    def start(self, who, generation, key=KEY):
        """The effect. ``generation``: a function that says the one that it was checked for."""
        def started(attempt):
            now = read(self.path, key)
            self.starts.append((who, generation(), now.projected[1], sorted(holding(self.path) - {now.op})))
            return {"id": who}
        return started

    def kept(self):
        """After each step. The invariants are those of the model, asked of what the real one has."""
        now = read(self.path)
        self.seen.append(now.projected)
        for name in (M.TWICE, M.CLOSED, M.UNPROVEN, M.CALLS):
            assert M.INVARIANTS[name](M.State(*now.projected)), f"{name}: {now.projected}"
        for who, checked, had, others in self.starts:
            assert checked == had, f"{M.BEGINS}: {who} was checked for {checked}, and starts in {had}"
            assert not others, f"{M.TAKEN}: {who} starts, and {others} may be acting there"
        for who, revision, kind in self.decisions:
            since = [k for at, k in zip(now.revisions, now.kinds) if at > revision]
            assert since[0] == kind, f"{M.STALE}: {who} decided on {revision}, and there was {since}"
        assert len(self.sent) <= 1, f"{M.CALLS}: {self.sent}"
        assert now.projected in reached(), f"the model never gets to {now.projected}"

    def end(self):
        return self.seen[-1], [who for who, *_ in self.starts]


def played(tmp_path, actors, *, before=lambda journal: None, change=lambda journal: None) -> tuple[Report, list[Run]]:
    """``actors(run, journal)``: what each one does, by name. ``journal()`` is one more instance, of whoever asks for it,
    on the file of this order, that ``change`` changed. ``before``: what the file has at the beginning."""
    base, number, runs = tmp_path / "base.db", itertools.count(), []
    before(Journal(base))

    def scene(stage):
        path = tmp_path / f"{next(number)}.db"
        shutil.copyfile(base, path)
        run = Run(path)
        runs.append(run)

        def journal():
            made = Gated(path, stage)
            change(made)
            return made
        return actors(run, journal), run.kept
    return interleave(scene), runs


def order(found: Report) -> str:
    return " ".join(found.violations[0]["order"])


# --- who asked, and who closes and reopens (CQ-01 to CQ-05, CQ-21) --------------------------------------------------------

def reservation(refused, attempted):
    def actors(run, journal):
        mine, other, reopened = journal(), journal(), []

        def asks():
            coordination.submit(mine, key=KEY, capability="c", target="t", parameters={}, resource=PLACE,
                                recheck=lambda: ["no"] if refused else [], start=run.start("A", lambda: 1), identify=lambda r: r["id"])

        def reopens():
            row = other.by_key(KEY)
            if row is None:
                return
            op = row["operation_id"]
            if attempted:
                other.record_not_started(op, other.begin_attempt(op), "x")
            else:
                other.mark(op, "not_committed")
            generation = other.reopen(op, "again")["generation"]
            reopened.append(read(run.path).projected[1])
            coordination.attempt(other, op, recheck=list, start=run.start("B", lambda: reopened[0]), identify=lambda r: r["id"],
                                 generation=generation)
        return {"A": quietly(asks), "B": quietly(reopens)}
    return actors


@pytest.mark.parametrize("refused, attempted, orders", [(False, False, 16), (False, True, 21), (True, False, 7), (True, True, 8)])
def test_q2_12_who_asked_and_who_closes_and_reopens(tmp_path, refused, attempted, orders):
    found, runs = played(tmp_path, reservation(refused, attempted))
    assert (found.status, found.counts["orders"]) == (APPROVED, orders), found
    ends = [run.end() for run in runs]
    tried = ("not_committed",) if attempted else ()
    for (state, generation, attempts, *_), starts in ends:
        if generation == 2:  # whoever reopened it begins it, once, and nobody else does (CQ-02, CQ-05, CQ-21)
            assert (state, attempts, starts) == ("submitted", (*tried, "submitted"), ["B"])
        elif starts:  # nobody closed it before (CQ-01)
            assert (state, attempts, starts) == ("submitted", ("submitted",), ["A"]) and not refused
        else:  # it was refused, and closed by whoever asked, or by the other one before (CQ-04)
            assert state == "not_committed"
    assert {"B"} <= {who for _, starts in ends for who in starts} == ({"B"} if refused else {"A", "B"})


def begins_in_any_generation(journal):
    begin = journal.begin_attempt
    journal.begin_attempt = lambda op, *, generation=None, **how: begin(op, **how)


def compares_the_generation_before(journal):
    begin = journal.begin_attempt

    def begins(op, *, generation=None, **how):
        if generation is not None and journal.generation(op) != generation:
            raise StaleError("reopened")
        return begin(op, **how)
    journal.begin_attempt = begins


def reads_the_last_attempt_before(journal):
    """MQ-02: the last attempt is read, and the reservation is closed in another transaction."""
    def release(op, detail, *, generation):
        if journal.generation(op) != generation or any(a["state"] in M.BEGUN for a in journal.attempts(op)):
            return False
        with journal.transaction() as connection:
            connection.execute("update operations set state='not_committed' where operation_id=? and state='intended'", (op,))
        return True
    journal.release = release


@pytest.mark.parametrize("attempted", [False, True])
@pytest.mark.parametrize("change, refused, broken, step", [
    (begins_in_any_generation, False, M.BEGINS, "A.begin_attempt"),
    (compares_the_generation_before, False, M.BEGINS, "A.generation"),
    (reads_the_last_attempt_before, True, M.CLOSED, "A.attempts")])
def test_q2_13_without_its_guard_a_reservation_is_taken_from_whoever_has_it(tmp_path, change, refused, broken, step, attempted):
    found, _ = played(tmp_path, reservation(refused, attempted), change=change)
    assert found.status == VIOLATED and found.violations[0]["broken"].startswith(broken), found
    assert step in order(found)  # what is read outside of the transaction is a step too


# --- the retry of another domain (CQ-22) ----------------------------------------------------------------------------------

def retry(tmp_path, capsys, says=True):
    """The example of the documents, with an extraction that failed. ``says``: whether the retry says which generation it is of. The operation is in the states of its own domain, so
    here the model is not asked."""
    def fails(folder, producer):
        raise OSError("disk")
    library = Library(tmp_path / "base", capsys, extract_structure=fails)
    library.dispatched("extract_structure", code=1)
    op = library.journal.pending()[0]["operation_id"]
    library.run("operation", "track", op, "--profile", "documents")
    base, number, runs = library.path, itertools.count(), []

    def scene(stage):
        library.path = tmp_path / str(next(number)) / "d"
        shutil.copytree(base, library.path)
        path, document, started, mine = library.path / "state/journal.db", library.path / "library/report", [], []
        retried, closer = Gated(path, stage), Gated(path, stage)
        plain, reopen = Journal(path), retried.reopen
        runs.append(started)

        def reopens(*asked):
            row = reopen(*asked)
            mine.append(row["generation"])
            return row
        retried.reopen = reopens

        def extract(folder, producer):
            started.append(plain.generation(op))
            return demo.extract(folder, producer)

        def retry():
            retried.reopen(op, "again")
            coordination.attempt(retried, op, recheck=lambda: [] if retried.get(op) else ["gone"], identify=lambda r: r["execution"], **({"generation": mine[-1]} if says else {}),
                                 start=lambda attempt: demo.run(document, "extract_structure", attempt, {"extract_structure": extract}))

        def closes():
            closer.mark(op, "not_committed")
            closer.reopen(op, "mine")

        def after():
            assert started in ([], mine), f"{M.BEGINS}: the retry reopened {mine}, and ran in {started}"
        return {"A": quietly(retry), "B": quietly(closes)}, after
    return interleave(scene), runs


@needs_opa
def test_q2_12_the_retry_of_the_documents(tmp_path, capsys):
    found, runs = retry(tmp_path, capsys)
    assert (found.status, found.counts["orders"]) == (APPROVED, 10), found
    assert any(runs) and not all(runs)  # in some order it ran, and in another it was refused


@needs_opa
def test_q2_13_a_retry_that_does_not_say_its_generation_runs_in_another(tmp_path, capsys):
    found, _ = retry(tmp_path, capsys, says=False)  # as it was before R124-15
    assert found.status == VIOLATED and found.violations[0]["broken"].startswith(M.BEGINS), found
    assert order(found).index("B.reopen") < order(found).index("A.begin_attempt")


# --- two people decide on an uncertain attempt, and something is observed (CQ-07, CQ-19) -------------------------------------

def uncertain(journal):
    op = journal.reserve(operation_key=KEY, capability="c", target="t", resource=PLACE)[0]["operation_id"]
    journal.record_failure(op, journal.begin_attempt(op), "x")


def decisions(run, journal):
    found = read(run.path)
    [attempt], how = found.attempts, {"evidence": {"x": 1}, "authority": {"id": "h"}}

    def decides(who, kind, decide):
        mine = journal()

        def act():
            revision = mine.current(found.op)[1]
            decide(mine, revision)
            run.decisions.append((who, revision, kind))
        return quietly(act)
    observer = journal()
    return {"A": decides("A", "not_committed", lambda j, at: j.settle(found.op, attempt, "not_committed", reason="x", revision=at, **how)),
            "B": decides("B", "receipt_recovered", lambda j, at: j.recover_receipt(found.op, attempt, {"id": "d"}, dispatch_id="d", revision=at, **how)),
            "C": quietly(lambda: observer.record_observation(found.op, {"seen": 1}))}


def test_q2_12_two_people_decide_on_an_uncertain_attempt(tmp_path):
    found, runs = played(tmp_path, decisions, before=uncertain)
    assert (found.status, found.counts["orders"]) == (APPROVED, 30), found
    ends = {(tuple(who for who, *_ in run.decisions), run.seen[-1][0], run.seen[-1][2]) for run in runs}
    assert ends == {(("A",), "not_committed", ("not_committed",)), (("B",), "submitted", ("submitted",)),
                    ((), "uncertain", ("uncertain",))}  # neither: what was observed was after both had read (CQ-07)


def test_q2_13_without_the_revision_a_decision_is_on_what_changed(tmp_path):
    def change(journal):
        journal._unchanged = lambda *a: None
    found, _ = played(tmp_path, decisions, before=uncertain, change=change)
    assert found.status == VIOLATED and found.violations[0]["broken"].startswith(M.STALE), found
    assert order(found).index(".current") < order(found).index("C.record_observation")


# --- two calls for one effect of one execution (CQ-17) -----------------------------------------------------------------------

def submitted(journal):
    op = journal.reserve(operation_key=KEY, capability="c", target="t", resource=PLACE)[0]["operation_id"]
    journal.record_receipt(op, journal.begin_attempt(op), {"id": "d"}, dispatch_id="d")


def calls(first):
    """``first``: what comes of the call of A, if it takes it: ``unsent``, or ``doubt`` after it may have been sent."""
    def actors(run, journal):
        op = read(run.path).op

        def makes(who, outcome):
            mine = journal()

            def act():
                call, taken = mine.begin_call(op, execution=":d", effect="e", intent={"by": who})
                if taken:
                    if "unsent" not in outcome:
                        run.sent.append(who)
                    mine.record_call(op, call["call_id"], **outcome)
            return quietly(act)
        return {"A": makes("A", {"unsent": "no_credential"} if first == "unsent" else {"doubt": "x"}), "B": makes("B", {"answer": {"x": 1}})}
    return actors


@pytest.mark.parametrize("first, ends", [  # the call of B is known, or taken: another one only after one that was not sent
    ("unsent", {("unsent", "answered"), ("unsent",), ("answered",)}), ("doubt", {("doubt",), ("answered",)})])
def test_q2_12_two_calls_for_one_effect(tmp_path, first, ends):
    found, runs = played(tmp_path, calls(first), before=submitted)
    assert (found.status, found.counts["orders"]) == (APPROVED, 4), found
    assert {run.seen[-1][3] for run in runs} == ends


def test_q2_13_another_call_after_one_in_doubt_is_a_second_one(tmp_path):
    def change(journal):
        known = journal._calls
        journal._calls = lambda *a: [{**c, "unsent": c["unsent"] or (c["doubts"] or [None])[0]} for c in known(*a)]
    found, _ = played(tmp_path, calls("doubt"), before=submitted, change=change)
    assert found.status == VIOLATED and found.violations[0]["broken"].startswith(M.CALLS), found
    assert order(found) == "A.begin_call A.record_call B.begin_call"


# --- two requests for one resource, and what somebody else already did there (CQ-07) -------------------------------------------

def requests(run, journal):
    def asks(who, key):
        mine = journal()
        return quietly(lambda: coordination.submit(
            mine, key=key, capability="c", target=key, parameters={}, resource=PLACE, recheck=list,
            start=run.start(who, lambda: 1, key), identify=lambda r: r["id"]))
    adopting = journal()
    return {"A": asks("A", KEY), "B": asks("B", "other"), "C": quietly(lambda: adopting.adopt(
        operation_key="external", capability="c", target="external", dispatch_id="e", expectation={}, resource=PLACE))}


def test_q2_12_two_requests_for_one_resource_and_an_external_operation(tmp_path):
    found, runs = played(tmp_path, requests)
    assert (found.status, found.counts["orders"]) == (APPROVED, 26), found
    assert {tuple(run.end()[1]) for run in runs} == {(), ("A",), ("B",)}


def test_q2_13_a_start_that_does_not_look_at_the_resource_is_next_to_another(tmp_path):
    def change(journal):
        begin, hold = journal.begin_attempt, journal._hold

        def begins(*a, **how):
            journal._hold = lambda *a: None
            try:
                return begin(*a, **how)
            finally:
                journal._hold = hold
        journal.begin_attempt = begins
    found, _ = played(tmp_path, requests, change=change)
    assert found.status == VIOLATED and found.violations[0]["broken"].startswith(M.TAKEN), found
    assert order(found).index("C.adopt") < order(found).index(".begin_attempt")
