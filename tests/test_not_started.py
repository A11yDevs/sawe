"""Closing an attempt without a receipt (#114, PR A of 1.2.0): A-20 to A-31 of docs/specs/1.2.0/especificacao.md.

``operation recover --not-started`` settles it ``not_committed`` only if Orca proves, in two equal readings, that it
started nothing. ``operation close --undelivered`` gives up one whose task was not delivered, which proves less. Both take
an exact authorization, that a human types in ``grants settle``. Orca answers from fixtures, in the forms read in Orca
1.4.322, and fails if anything else is asked of it.
"""
import json
import os
import shlex
import stat
import sys
import time
from copy import deepcopy

import pytest

from orca_fixtures import not_materialized, transferred, worker, workers_answer
from sawe.authorization import parameters_digest
from sawe.journal import Journal, JournalError, JournalReading, StaleError
from sawe_orca import grants, recovery
from sawe_orca.orca import Orca, OrcaError, OrcaMismatch
from sawe_orca.runtime import OrcaRuntime
from sawe_orca.recovery import RISK
from test_dispatch_contracts_and_pilot import Yard, argv, known_finding, material
from test_before_dispatch import SECRET_TEXT, SECRETS
from test_documents import needs_opa
from test_grants import Typed
from test_recovery import uncertain

LATER = 10_000  # seconds after the attempt, well past its window
WHY = "Orca refused it"
FAILURE = "Agent could not take the brief:\n  model not found: x/y"


def failed(dispatch="d1", task="task_1"):
    """The dispatch of the unavailable model, as ``worker-list``, ``dispatch-show`` and ``worker-show --full`` say it."""
    return {
        "listed": worker(dispatch, "failed", "exited", task),
        "record": {"id": dispatch, "run_id": "run_1", "task_id": task, "status": "failed", "last_failure": FAILURE,
                   "brief_fetched_at": None, "last_heartbeat_at": None, "completed_at": "2026-12-25 10:00:00"},
        "full": {"dispatch": {"id": dispatch, "runId": "run_1", "taskId": task},
                 "worker": {"state": "failed", "stage": "dispatch_input", "lastError": FAILURE},
                 "projection": {"liveness": {"verdict": "exited"}}}}


class Lists:
    """Orca that only lists its workers and shows a dispatch. ``shown``: the id, or the record, it has of the task."""

    def __init__(self, *workers, shown=None, full=None, scope="all", then=None):
        self.workers, self.shown, self.full, self.scope = list(workers), shown, full, scope
        self.then, self.asked = then or (lambda lists: None), []

    def __call__(self, args):
        self.asked.append(args[2])
        if args[2] == "dispatch-show":
            assert args[3:] == ["--task", "task_1", "--json"]
            answer = {"id": self.shown} if isinstance(self.shown, str) else deepcopy(self.shown)
            self.then(self)  # what changes once the first reading was made
            return {"ok": True, "result": {"dispatch": answer}}
        if args[2] == "worker-show":
            return {"ok": True, "result": deepcopy(self.full)}
        assert args[2] == "worker-list", args
        return workers_answer(args, self.workers, scope=self.scope)


def of(case, *others, **change):
    return Lists(case["listed"], *others, shown=case["record"], full=case["full"], **change)


@pytest.fixture
def journal(tmp_path):
    return Journal(tmp_path / "journal.db")


HUMAN = {"status": "covered", "id": "human-1"}


def settles(journal, op, lists, now=LATER, authority=HUMAN, **more):
    return recovery.not_started(journal, Orca(runner=lists), journal.get(op), reason=WHY, now=time.time() + now,
                                authorize=lambda attempt, dispatch: authority, **more)


def gives_up(journal, op, lists, dispatch="d1", now=LATER, authority=HUMAN, **more):
    return recovery.undelivered(journal, Orca(runner=lists), journal.get(op), dispatch=dispatch, reason=WHY,
                                now=time.time() + now, authorize=lambda attempt, dispatch: authority, **more)


def states(journal, op):
    return journal.get(op)["state"], journal.attempts(op)[-1]["state"]


def abstains(journal, op, lists, code, by=settles, **more):
    """It says why, and nothing is written."""
    before = journal.events(op)
    answer = by(journal, op, lists, **more)
    assert (answer["kind"], answer["code"]) == ("abstain", code), answer
    assert journal.events(op) == before and states(journal, op) == ("uncertain", "uncertain")
    return answer


# --- A-22 · the table: what is proven, and what is not -----------------------------------------------------------------

@pytest.mark.parametrize("lists, known", [
    (lambda: Lists(), ()),
    (lambda: Lists(worker("d2", "ready", "live", "task_2")), ()),                                 # of another task
    (lambda: Lists(worker("d0", "succeeded", "exited", "task_1"), shown="d0"), ("d0",)),            # of before the call
    (lambda: Lists(worker("d0", "ready", "live", "task_1"), shown="d0"), ("d0",)),
    (lambda: Lists(not_materialized("d1", task="task_1")), ()),
    (lambda: Lists(not_materialized("d1", task="task_1"), shown="d1"), ()),
    (lambda: Lists(not_materialized("d1", task="task_1"), not_materialized("d2", task="task_1"), shown="d2"), ()),
    (lambda: Lists(not_materialized("d1", task="task_1"), worker("d0", task="task_1"), shown="d0"), ("d0",))])
def test_what_orca_proves_not_to_have_started_is_settled(tmp_path, journal, lists, known):
    op, asked = uncertain(journal, known=known), lists()
    before = journal.events(op)
    copy = JournalReading(tmp_path / "journal.db")
    would = settles(journal, op, asked, reading=copy)  # A-20: --dry-run
    copy.close()
    assert would["kind"] == "would_settle" and journal.events(op) == before and journal.get(op)["state"] == "uncertain"
    done = settles(journal, op, asked)
    assert (done["kind"], done["state"], *states(journal, op)) == ("not_started", *["not_committed"] * 3)  # A-23: both
    assert asked.asked == ["worker-list", "dispatch-show"] * 4  # two readings each time, and nothing else
    assert settles(journal, op, asked)["code"] == "terminal"


@pytest.mark.parametrize("lists, known, code", [
    (lambda: Lists(worker("d1", "ready", "live", "task_1"), shown="d1"), (), "may_have_started"),
    (lambda: Lists(worker("d1", "failed", "exited", "task_1")), (), "may_have_started"),
    (lambda: Lists(worker("d1", "failed", "unverifiable", "task_1")), (), "may_have_started"),
    (lambda: Lists(transferred("d1", task="task_1")), (), "may_have_started"),          # it was handed on: it ran
    (lambda: Lists(not_materialized("d1", task="task_1"), worker("d2", "ready", "live", "task_1")), (), "may_have_started"),
    (lambda: Lists(worker("d0", "succeeded", "exited", "task_1"), worker("d1", "ready", "live", "task_1"), shown="d0"), ("d0",),
     "may_have_started"),
    (lambda: Lists(shown="d9"), (), "may_have_started"),                                # nobody listed it
    (lambda: Lists(not_materialized("d1", task="task_1"), shown="d9"), (), "may_have_started"),
    (lambda: Lists(scope="run"), (), "orca_unavailable"),
    (lambda: Lists(shown=7), (), "orca_unavailable"), (lambda: Lists(shown={"id": None}), (), "orca_unavailable"),
    (lambda: Lists(shown={"id": "d0", "task_id": "task_2"}), ("d0",), "orca_unavailable")])
def test_in_doubt_it_stays_uncertain(journal, lists, known, code):
    abstains(journal, uncertain(journal, known=known), lists(), code)


@pytest.mark.parametrize("lists", [lambda: Lists(worker("d0", task="task_1")), lambda: Lists(shown="d0")])
def test_without_a_precall_every_dispatch_of_the_task_counts(journal, lists):
    abstains(journal, uncertain(journal, precall=False), lists(), "may_have_started")


def test_a_list_that_is_not_whole_proves_no_absence(journal):
    op = uncertain(journal)
    many = [worker(f"w{n}", task="task_2") for n in range(150)]

    def cut(args):
        if "--cursor" in args:
            return {"ok": False, "error": {"code": "busy"}}
        return Lists(*many)(args)
    assert "detail" in abstains(journal, op, cut, "inventory_incomplete")["read"]


def test_an_orca_that_fails_or_says_nothing_of_the_dispatch_proves_nothing(journal):
    op = uncertain(journal)

    def answers(result):
        return lambda args: result if args[2] == "dispatch-show" else Lists()(args)
    for result in ({"ok": True, "result": {}}, {"ok": False, "error": {"code": "task_not_found"}}, {"ok": True}):
        abstains(journal, op, answers(result), "orca_unavailable")
    with pytest.raises(OrcaMismatch, match="does not say"):
        Orca(runner=answers({"ok": True, "result": {}})).dispatched("task_1")


@pytest.mark.parametrize("then, code", [
    (lambda lists: lists.workers.append(worker("d1", "ready", "live", "task_1")), "may_have_started"),
    (lambda lists: lists.workers.append(not_materialized("d1", task="task_1")), "reading_changed"),
    (lambda lists: setattr(lists, "scope", "run"), "orca_unavailable")])
def test_one_reading_is_not_enough(journal, then, code):
    abstains(journal, uncertain(journal), Lists(then=then), code)


def test_it_is_settled_with_both_the_proof_and_an_authorization(journal):
    """A-22 and D-120-3: Orca proves it, and nobody decided it."""
    op = uncertain(journal)
    told = abstains(journal, op, Lists(), "authorization_required", authority=None, settling="settle it")
    assert told["command"] == "settle it"
    abstains(journal, op, Lists(worker("d1", "ready", "live", "task_1")), "may_have_started")  # authorized, not proven


# --- D-120-4 and A-21 · when, and of what ---------------------------------------------------------------------------------

def test_a_start_that_may_be_on_its_way_is_waited_for(journal):
    op, lists = uncertain(journal), Lists()
    assert recovery.AFTER == 210
    assert 200 <= abstains(journal, op, lists, "too_early", now=5)["seconds"] <= 206
    assert abstains(journal, op, lists, "too_early", now=208)["seconds"] <= 3 and lists.asked == []
    assert settles(journal, op, lists, now=211)["kind"] == "not_started"


@pytest.mark.parametrize("state, code", [("submitted", "other_active"), ("uncertain", "uncertain_with_receipt")])
def test_what_has_a_receipt_is_not_settled(journal, state, code):
    op = journal.reserve(operation_key="k", capability="c", target="demo/repo#1", executor="orca",
                         expectation={"execution": {"task": "task_1"}})[0]["operation_id"]
    journal.record_receipt(op, journal.begin_attempt(op), {"dispatchId": "d1"}, dispatch_id="d1")
    if state == "uncertain":
        journal.mark(op, "uncertain", detail="the expectation was not bound")
    lists = Lists()
    assert settles(journal, op, lists)["code"] == code and journal.get(op)["state"] == state and lists.asked == []


# --- A-23 · what is recorded ------------------------------------------------------------------------------------------------

def test_the_event_keeps_why_and_what_was_read(journal):
    op = uncertain(journal, known=("d0",))
    settles(journal, op, Lists(worker("d0", task="task_1"), worker("d2", "ready", "live", "task_2"), shown="d0"))
    last = journal.events(op)[-1]
    detail = json.loads(last["detail"])
    assert last["kind"] == "not_committed" and detail == {
        "attempt_id": journal.attempts(op)[-1]["attempt_id"], "reason": WHY, "authority": HUMAN, "evidence": {
            "source": "orca", "at": detail["evidence"]["at"],
            "read": {"task": "task_1", "dispatch": "d0", "workers": 2, "of_task": []}}}


def test_what_changed_while_it_was_judged_is_not_written_over(journal):
    op, lists = uncertain(journal), Lists()

    def recorded(_):
        if lists.asked.count("dispatch-show") == 2:
            journal.mark(op, "uncertain", detail="seen by another")
    lists.then = recorded
    answer = settles(journal, op, lists)
    assert answer["code"] == "journal_changed" and states(journal, op) == ("uncertain", "uncertain")
    assert not any(e["kind"] == "not_committed" for e in journal.events(op))


def test_only_the_last_attempt_uncertain_and_without_a_receipt_is_settled(journal):
    op = uncertain(journal)
    attempt, revision = journal.attempts(op)[-1]["attempt_id"], journal.current(op)[1]

    def settle(state="not_committed", attempt=attempt, op=op, **change):
        return journal.settle(op, attempt, state, **{"reason": WHY, "evidence": {}, "authority": HUMAN, "revision": revision, **change})
    for asked, why in (({"state": "failed"}, "not settled as"), ({"reason": " "}, "reason"), ({"authority": {}}, "authority"),
                       ({"attempt": "at_0"}, "not the current attempt"), ({"op": "op_0"}, "unknown operation")):
        with pytest.raises(JournalError, match=why):
            settle(**asked)
    with pytest.raises(StaleError):
        settle(revision=revision - 1)
    assert states(journal, op) == ("uncertain", "uncertain")
    settle()
    with pytest.raises(JournalError, match="is not_committed, not uncertain"):
        settle(revision=journal.current(op)[1])
    other = journal.reserve(operation_key="k2", capability="c", target="demo/repo#2", executor="orca")[0]["operation_id"]
    told = journal.begin_attempt(other)
    journal.record_receipt(other, told, {"dispatchId": "d1"}, dispatch_id="d1")
    journal.mark(other, "uncertain")
    with pytest.raises(JournalError, match="with a receipt"):
        settle(op=other, attempt=told, revision=journal.current(other)[1])


# --- A-27 to A-29 · a dispatch whose brief was never delivered ----------------------------------------------------------------

def test_one_whose_brief_was_not_delivered_is_given_up_and_never_called_not_started(tmp_path, journal):
    """Mutation 16: the operation ends ``abandoned``, and what its attempt did is still not known."""
    op = uncertain(journal)
    told = abstains(journal, op, of(failed()), "brief_not_delivered", settling="settle it")
    assert (told["dispatch"], told["cause"], told["command"]) == (
        "d1", "Agent could not take the brief: model not found: x/y", "settle it")
    copy = JournalReading(tmp_path / "journal.db")
    assert settles(journal, op, of(failed()), reading=copy)["code"] == "brief_not_delivered"
    copy.close()
    abstains(journal, op, of(failed()), "authorization_required", by=gives_up, authority=None)
    lists = of(failed())
    done = gives_up(journal, op, lists)
    assert (done["kind"], done["state"], done["risk"], done["operation_id"]) == ("abandoned", "abandoned", RISK, op)
    assert RISK == "execution_not_disproven" and states(journal, op) == ("abandoned", "uncertain")
    assert lists.asked == ["worker-list", "dispatch-show", "worker-show"] * 2
    last = journal.events(op)[-1]
    detail = json.loads(last["detail"])
    assert (last["kind"], detail["authority"], detail["reason"]) == ("abandoned", HUMAN, WHY)
    assert {k: detail["evidence"][k] for k in ("dispatch", "risk")} == {"dispatch": "d1", "risk": RISK}
    # D-120-12: the cause is a text of somebody else, shown and never recorded.
    assert done["cause"] == told["cause"] and "cause" not in detail["evidence"]
    assert "model not found" not in json.dumps([journal.get(op), journal.attempts(op), journal.events(op)])


def test_what_started_nothing_is_not_given_up(journal):
    op = uncertain(journal)
    abstains(journal, op, Lists(), "nothing_started", by=gives_up)
    abstains(journal, op, of(failed()), "too_early", by=gives_up, now=5)


GONE = object()


@pytest.mark.parametrize("where, key, value", [
    ("listed", "liveness", "live"), ("listed", "state", "cancelled"),
    ("record", "status", "completed"), ("record", "status", GONE), ("record", "task_id", GONE),
    ("record", "brief_fetched_at", "2026-12-25 10:00:00"), ("record", "brief_fetched_at", GONE),
    ("record", "last_heartbeat_at", "2026-12-25 10:00:00"), ("record", "last_heartbeat_at", GONE),
    ("worker", "state", "cancelled"), ("worker", "stage", "running"), ("worker", "stage", None), ("worker", "stage", GONE),
    ("dispatch", "taskId", "task_2"), ("liveness", "verdict", "unverifiable"), ("liveness", "verdict", GONE)])
def test_every_field_has_to_say_that_it_was_not_delivered(journal, where, key, value):
    """Mutation 11: a field that was not sent is not null. The text of the failure is the same in all of them."""
    case = failed()
    part = {"listed": case["listed"], "record": case["record"], "worker": case["full"]["worker"],
            "dispatch": case["full"]["dispatch"], "liveness": case["full"]["projection"]["liveness"]}[where]
    if value is GONE:
        del part[key]
    else:
        part[key] = value
    op = uncertain(journal)
    for by in (settles, gives_up):
        abstains(journal, op, of(case), "may_have_started", by=by)


@pytest.mark.parametrize("other", [failed("d2")["listed"], not_materialized("d2", task="task_1"), worker("d2", "ready", "live", "task_1")])
def test_it_has_to_be_the_only_new_dispatch_of_the_task(journal, other):
    """Mutation 12"""
    op = uncertain(journal)
    abstains(journal, op, of(failed(), other), "may_have_started")
    for named in ("d1", "d2"):
        abstains(journal, op, of(failed(), other), "may_have_started", by=gives_up, dispatch=named)


def test_one_of_before_the_call_does_not_count_against_it(journal):
    op = uncertain(journal, known=("d0",))
    assert gives_up(journal, op, of(failed(), worker("d0", task="task_1")))["kind"] == "abandoned"


def test_only_the_dispatch_that_failed_is_named(journal):
    abstains(journal, uncertain(journal), of(failed()), "dispatch_not_candidate", by=gives_up, dispatch="d9")


@pytest.mark.parametrize("then, code", [
    (lambda lists: lists.shown.update(brief_fetched_at="2026-12-25 10:00:00"), "may_have_started"),
    (lambda lists: lists.workers.clear() or setattr(lists, "shown", None), "reading_changed")])
def test_one_reading_is_not_enough_to_give_it_up(journal, then, code):
    asked = []

    def once(lists):  # after the first answer
        asked.append(1) or (len(asked) == 1 and then(lists))
    abstains(journal, uncertain(journal), of(failed(), then=once), code, by=gives_up)


def test_the_text_of_the_failure_is_shown_and_decides_nothing(journal):
    texts = iter(["one", "another", None, 7, "x" * 5000])
    case, op = failed(), uncertain(journal)
    lists = of(case, then=lambda lists: lists.shown.update(last_failure=next(texts)))
    assert gives_up(journal, op, lists)["kind"] == "abandoned"  # two readings, with two texts
    for text, told in ((None, "of the worker"), (7, "of the worker"), ("x" * 5000, "x" * 300), (" \n", "of the worker"), ("a\x1b[2Jb", "a?[2Jb")):
        case["record"]["last_failure"], case["full"]["worker"]["lastError"] = text, "of the worker"
        other = Journal(journal.path.parent / f"{len(told)}-{text!r:.4}.db")
        assert settles(other, uncertain(other), of(case))["cause"] == told
    case["record"]["last_failure"] = case["full"]["worker"]["lastError"] = None
    other = Journal(journal.path.parent / "none.db")
    assert settles(other, uncertain(other), of(case))["cause"] is None


def test_another_dispatch_than_the_one_asked_for_proves_nothing(journal):
    case = failed()
    case["full"]["dispatch"]["id"] = "d2"
    abstains(journal, uncertain(journal), of(case), "orca_unavailable", by=gives_up)
    case = failed()
    case["full"]["worker"]["dispatchId"] = "d2"
    other = Journal(journal.path.parent / "other.db")
    abstains(other, uncertain(other), of(case), "orca_unavailable", by=gives_up)


# --- the command line, from a dispatch that Orca refused to the one that supersedes it -------------------------------------------

class Refuses(Yard):
    """A pilot whose Orca refuses ``worker-start``: with nothing made of it, or with a dispatch that got no brief."""

    refuses, undelivered = True, False
    causes = FAILURE, FAILURE  # what the dispatch, and what its worker, say of the failure

    def orca(self, args):
        if args[1:3] == ["orchestration", "dispatch-show"]:
            return {"ok": True, "result": {"dispatch": self.case["record"] if self.undelivered else None}}
        if self.undelivered and args[1:3] == ["orchestration", "worker-show"] and args[args.index("--dispatch") + 1] == "d1":
            return {"ok": True, "result": self.case["full"]}
        if self.refuses and args[1:3] == ["orchestration", "worker-start"]:
            self.started.append(args)
            if self.undelivered:
                self.case = failed(task=args[args.index("--task") + 1])
                self.case["record"]["last_failure"], self.case["full"]["worker"]["lastError"] = self.causes
                self.extra.append(self.case["listed"])
            raise OrcaError("orca orchestration worker-start exited 1 (consumer_fenced)", "consumer_fenced")
        return super().orca(args)

    def refused(self):
        self.authorize()
        code, out = self.dispatch(*argv())
        assert code == 1 and out["status"] == "error"
        op, = [r["operation_id"] for r in self.journal.pending() if r["state"] == "uncertain"]
        return op, out

    def older(self):
        """As if the attempt had been made long ago."""
        with self.journal.transaction() as connection:
            connection.execute("update events set at = at - 1000")

    def pasted(self, command, code=0):
        """The command SAWE said, as somebody would paste it."""
        program, *args = shlex.split(command)
        assert program == "sawe" and args[:4] == ["--config-dir", str(self.path), "--state-dir", str(self.path / "state")]
        return self.run(*args[4:], code=code)


    def settle(self, op, line="AUTHORIZE\n", *extra, name="settle.json", terminal=True, screen=True):
        """``grants settle``, with ``line`` typed on a simulated terminal: (code, answer, what was shown)."""
        seen = Typed(terminal=screen)
        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(sys, "stdin", Typed(line, terminal))
            patch.setattr(sys, "stderr", seen)
            patch.setattr(grants.termios, "tcflush", lambda *_: None)
            code = grants.main(["settle", op, "--profile", "p", "--config-dir", str(self.path), "--state-dir", str(self.path / "state"),
                                "--output", str(self.path / "host" / name), *extra], orca=Orca(runner=self.orca))
        return code, json.loads(self.capsys.readouterr().out), seen.shown

    def unsettled(self, op, *args, why, name="settle.json", **more):
        code, out, shown = self.settle(op, *args, name=name, **more)
        assert code == 1 and out["status"] == "error" and why in out["message"], out
        assert not (self.path / "host" / name).exists()
        return shown

    def snapshot(self):
        return (self.path / "state/journal.db").read_bytes()


@pytest.fixture
def yard(tmp_path, capsys):
    return Refuses(tmp_path, capsys)


def closing(yard, *args):
    """The options of ``recover --not-started`` and of ``close --undelivered``, on the state of the yard."""
    return ("operation", *args, "--profile", "p", "--reason", WHY)


@needs_opa
def test_a_refused_dispatch_says_how_it_is_closed_and_its_work_is_dispatched_again(yard):
    """A-20, A-24, A-25, A-26 and A-30."""
    op, out = yard.refused()
    assert out["note"].endswith(shlex.join([
        "python", "-m", "sawe_orca.grants", "settle", op, "--profile", "p", "--config-dir", str(yard.path),
        "--state-dir", str(yard.path / "state"), "--output", "FILE"]))
    early = yard.run(*closing(yard, "recover", op, "--not-started"), code=1)
    assert early["code"] == "too_early" and early["seconds"] > 0
    yard.unsettled(op, why="too_early")
    yard.older()
    assert yard.run(*closing(yard, "recover", op, "--not-started", "--dry-run"))["kind"] == "would_settle"
    lacking = yard.run(*closing(yard, "recover", op, "--not-started"), code=1)  # a reason alone closes nothing
    assert lacking["code"] == "authorization_required" and lacking["command"] in out["note"]
    before = yard.snapshot()
    code, told, shown = yard.settle(op)
    assert code == 0 and yard.snapshot() == before and states(yard.journal, op) == ("uncertain", "uncertain")
    for seen in (op, told["target"], "consumer_fenced", "nothing of this attempt started", "not_committed", "4 h"):
        assert seen in shown, seen
    done = yard.pasted(told["command"])
    assert done["kind"] == "not_started" and states(yard.journal, op) == ("not_committed", "not_committed")
    assert json.loads(yard.journal.events(op)[-1]["detail"])["authority"]["id"] == told["authority_id"]
    assert yard.pasted(told["command"], code=1)["code"] == "terminal"
    yard.unsettled(op, why="terminal", name="again.json")
    yard.refuses = False
    yard.authorize(asked=material(supersedes=op))
    code, again = yard.dispatch(*argv(**{"--supersedes": op}))
    assert code == 0 and again["status"] == "submitted"


@needs_opa
@pytest.mark.parametrize("undelivered, state", [(False, "not_committed"), (True, "abandoned")])
def test_the_worktree_of_a_developer_that_was_closed_is_free_again(yard, undelivered, state):
    """A-24, for both ways of closing it."""
    key = known_finding(yard)
    asked = material("correction", findings=[key])
    yard.serves, yard.undelivered = "developer", undelivered
    yard.authorize("dispatch_developer", asked=asked)
    assert yard.dispatch(*argv("correction", findings=[key]))[0] == 1
    held, = yard.journal.pending()
    assert held["state"] == "uncertain" and held["resource"]
    yard.older()
    yard.pasted(yard.settle(held["operation_id"])[1]["command"])
    assert yard.journal.get(held["operation_id"])["state"] == state
    yard.refuses = False
    yard.authorize("dispatch_developer", asked={**asked, "supersedes": held["operation_id"]})
    code, again = yard.dispatch(*argv("correction", findings=[key], **{"--supersedes": held["operation_id"]}))
    assert code == 0 and yard.record(again["receipt"]["dispatchId"])["resource"] == held["resource"]


@needs_opa
def test_a_brief_that_was_not_delivered_is_given_up_by_the_command_a_human_authorized(yard):
    """A-27 to A-30"""
    yard.undelivered = True
    op, out = yard.refused()
    yard.older()
    for extra in ((), ("--dry-run",)):
        told = yard.run(*closing(yard, "recover", op, "--not-started", *extra), code=1)
        assert (told["code"], told["dispatch"]) == ("brief_not_delivered", "d1") and "model not found" in told["cause"]
        assert told["command"] in out["note"]
    lacking = yard.run(*closing(yard, "close", op, "--undelivered", "d1"), code=1)
    assert lacking["code"] == "authorization_required" and states(yard.journal, op) == ("uncertain", "uncertain")
    code, given, shown = yard.settle(op)
    assert code == 0 and (given["capability"], given["dispatch"]) == ("abandon_operation", "d1")
    assert "NOT proven" in shown and "take that risk" in shown and "model not found" in shown and "abandoned" in shown
    assert "nothing started" not in shown and "not_committed" not in shown
    wrong = shlex.split(given["command"])
    wrong[wrong.index("d1")] = "d9"
    assert yard.pasted(shlex.join(wrong), code=1)["code"] == "dispatch_not_candidate"
    assert shlex.split(given["command"])[-2:] == ["--reason", "the task was not delivered"]  # the reason is recorded: no cause in it
    done = yard.pasted(given["command"])
    assert (done["kind"], done["state"], done["risk"]) == ("abandoned", "abandoned", RISK)
    assert "model not found" not in json.dumps([yard.journal.get(op), yard.journal.attempts(op), yard.journal.events(op)])
    assert states(yard.journal, op) == ("abandoned", "uncertain")


@needs_opa
@pytest.mark.parametrize("causes", [(SECRET_TEXT, "another text"), (None, SECRET_TEXT)], ids=["last_failure", "lastError"])
def test_R124_09_what_orca_says_of_an_undelivered_brief_is_shown_without_credentials(yard, causes):
    """D-120-12, in each of the two places where Orca says it. Every value here is made up."""
    yard.undelivered, yard.causes = True, causes
    op, _ = yard.refused()
    yard.older()
    lacking = yard.run(*closing(yard, "close", op, "--undelivered", "d1"), code=1)
    code, given, shown = yard.settle(op)
    done = yard.pasted(given["command"])
    assert code == 0 and lacking["code"] == "authorization_required" and done["kind"] == "abandoned"
    for told in (lacking["cause"], shown):
        assert "model not found: x/y; token=***" in told and "\x1b" not in told
    kept = [yard.journal.get(op), yard.journal.attempts(op), yard.journal.events(op)]
    for told in (shown, *(json.dumps(x) for x in (lacking, given, done, kept))):
        assert not [x for x in SECRETS if x in told]


@needs_opa
def test_C0_04_a_failure_recorded_by_an_earlier_version_is_shown_without_credentials(yard):
    """Up to 1.1.0 the text of the failure was recorded as it came: ``grants settle`` still shows it, filtered (M-2 b)."""
    op, _ = yard.refused()
    yard.older()
    with yard.journal.transaction() as connection:
        connection.execute("update attempts set detail=? where operation_id=?", (SECRET_TEXT, op))
    code, given, shown = yard.settle(op)
    failure, = (line for line in shown.splitlines() if line.startswith("  failure:"))
    assert code == 0 and "model not found: x/y; token=***" in failure and "\x1b" not in shown
    assert not [x for x in SECRETS if x in shown or x in json.dumps(given)]


@needs_opa
def test_R124_11_the_command_to_paste_does_not_repeat_the_failure(yard):
    op, _ = yard.refused()
    yard.older()
    code, given, shown = yard.settle(op)
    assert code == 0 and shlex.split(given["command"])[-2:] == ["--reason", "nothing started"]
    assert "consumer_fenced" in shown and "consumer_fenced" not in given["command"]


@needs_opa
def test_it_needs_a_reason_and_names_no_dispatch(yard):
    op, _ = yard.refused()
    yard.older()
    for given, why in (((), "reason"), (("--reason", ""), "reason"), (("--reason", "  "), "reason"),
                       (("--reason", WHY, "--dispatch", "d1"), "--dispatch")):
        out = yard.run("operation", "recover", op, "--profile", "p", "--not-started", *given, code=1)
        assert out["status"] == "error" and why in out["message"]
    out = yard.run("operation", "close", op, "--profile", "p", "--undelivered", "d1", "--reason", " ", code=1)
    assert out["status"] == "error" and "reason" in out["message"]
    with pytest.raises(ValueError, match="reason"):
        OrcaRuntime(**yard.transports()).not_started(yard.journal, None, yard.journal.get(op), " ", {})
    assert states(yard.journal, op) == ("uncertain", "uncertain")
    listed = yard.run("operation", "recover", op, "--profile", "p")  # without it, the command is what it was
    assert listed["kind"] == "list"
    out = yard.run("operation", "close", op, "--profile", "p", "--reason", WHY, code=1)
    assert out["status"] == "error" and states(yard.journal, op) == ("uncertain", "uncertain")


GRANT = {"approved": None, "authority_id": None, "expires_at": "2000-01-01T00:00:00Z", "profile": "q", "target": "o/r#1",
         "capabilities": [], "parameters_digest": "0" * 64, "grant_mode": "scoped", "scope_digest": "0" * 64}


@needs_opa
@pytest.mark.parametrize("undelivered", [False, True], ids=["not started", "undelivered"])
def test_only_the_exact_authorization_of_this_attempt_closes_it(yard, undelivered):
    """A-31 and mutation 13"""
    yard.undelivered = undelivered
    op, _ = yard.refused()
    yard.older()
    _, told, _ = yard.settle(op)
    path = yard.path / "host/settle.json"
    good, attempt = json.loads(path.read_text()), yard.journal.attempts(op)[-1]["attempt_id"]
    of_this = {"operation": op, "attempt": attempt, **({"dispatch": "d1"} if undelivered else {})}
    assert good["parameters_digest"] == parameters_digest(of_this)
    other = "settle_not_started" if undelivered else "abandon_operation"
    bound = [{**of_this, "operation": "op_0"}, {**of_this, "attempt": "at_0"}, {**of_this, "dispatch": "d9"}, {}]
    for change in (*({k: v} for k, v in GRANT.items()), {"authority_id": " "}, {"authority_id": True}, {"capabilities": [other]},
                   {"expires_at": "2999-01-01T00:00:00"}, *({"parameters_digest": parameters_digest(b)} for b in bound)):
        path.write_text(json.dumps({k: v for k, v in {**good, **change}.items() if v is not None}))
        answer = yard.pasted(told["command"], code=1)
        assert answer["code"] == "authorization_required", change
        assert states(yard.journal, op) == ("uncertain", "uncertain")
    path.write_text(json.dumps(good))
    # and it does not stand for the proof: what is known when it is used decides
    yard.extra.append(worker("d7", "ready", "live", yard.started[0][yard.started[0].index("--task") + 1]))
    assert yard.pasted(told["command"], code=1)["code"] == "may_have_started"
    yard.extra.pop()
    yard.pasted(told["command"])


@needs_opa
def test_nobody_authorizes_it_without_the_word_typed_on_a_terminal(yard):
    """A-30 and mutation 14"""
    op, _ = yard.refused()
    yard.older()
    before = yard.snapshot()
    for line in ("", "\n", "no\n", "authorize\n"):
        yard.unsettled(op, line, why="not authorized")
    for streams in ({"terminal": False}, {"screen": False}):
        assert yard.unsettled(op, why="there is none", **streams) == ""
    for hours in ("0", "9"):
        yard.unsettled(op, "AUTHORIZE\n", "--hours", hours, why="--hours")
    yard.unsettled("op_0", why="unknown operation")
    yard.extra.append(worker("d7", "ready", "live", yard.started[0][yard.started[0].index("--task") + 1]))
    assert yard.unsettled(op, why="may_have_started") == ""  # nothing is asked of who could not close it
    yard.extra.pop()
    assert yard.snapshot() == before
    code, told, _ = yard.settle(op, "AUTHORIZE\n", "--hours", "8")
    path = yard.path / "host/settle.json"
    assert code == 0 and stat.S_IMODE(os.stat(path).st_mode) == 0o600
    grant, kept = json.loads(path.read_text()), path.read_bytes()
    assert set(grant) == {"approved", "authority_id", "expires_at", "profile", "target", "capabilities", "parameters_digest"}
    assert grant["authority_id"] == told["authority_id"] and grant["capabilities"] == ["settle_not_started"]
    code, out, _ = yard.settle(op)
    assert code == 1 and "already exists" in out["message"] and path.read_bytes() == kept


@needs_opa
def test_a_journal_that_is_not_there_is_not_made(yard, tmp_path):
    other = tmp_path / "elsewhere"
    yard.unsettled("op_0", "AUTHORIZE\n", "--state-dir", str(other), why="journal could not be read")
    assert not other.exists()


@needs_opa
def test_only_an_attempt_without_a_receipt_says_how_it_is_closed(yard):
    yard.refuses = False
    yard.reshape = lambda told: {**told, "dispatchId": None}  # an answer that names no dispatch is no receipt either
    assert "grants settle" in yard.refused()[1]["note"]
    out = yard.dispatch(*argv("nothing"))[1]
    assert out["status"] == "error" and out["note"] == "Inspect the journal and the executor before retrying."
