"""``sawe operation recover OP --not-started`` (#114, PR A of 1.2.0): A-20 to A-28 of docs/specs/1.2.0/especificacao.md.

An attempt without a receipt is settled ``not_committed`` only if Orca proves, in two equal readings, that it started
nothing. Orca answers from fixtures, in the forms read in Orca 1.4.322, and fails if anything else is asked of it.
"""
import json
import shlex
import time
from copy import deepcopy

import pytest

from orca_fixtures import not_materialized, transferred, worker, workers_answer
from sawe.journal import Journal, JournalReading
from sawe_orca import recovery
from sawe_orca.orca import Orca, OrcaError, OrcaMismatch
from sawe_orca.runtime import OrcaRuntime
from test_dispatch_contracts_and_pilot import Yard, argv, known_finding, material
from test_documents import needs_opa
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


def settles(journal, op, lists, now=LATER, **more):
    return recovery.not_started(journal, Orca(runner=lists), journal.get(op), reason=WHY, now=time.time() + now, **more)


def abstains(journal, op, lists, code, **more):
    """It says why, and nothing is written."""
    before = journal.events(op)
    answer = settles(journal, op, lists, **more)
    assert (answer["kind"], answer["code"]) == ("abstain", code), answer
    assert journal.events(op) == before and journal.get(op)["state"] == "uncertain"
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
    assert (done["kind"], done["state"], journal.get(op)["state"]) == ("not_started", "not_committed", "not_committed")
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
    evidence = json.loads(last["detail"])["evidence"]
    assert last["kind"] == "not_committed" and evidence == {
        "source": "orca", "attempt_id": journal.attempts(op)[-1]["attempt_id"], "failure": "TimeoutExpired: worker-start",
        "read": {"task": "task_1", "dispatch": "d0", "workers": 2, "of_task": []}, "at": evidence["at"], "reason": WHY}


def test_what_changed_while_it_was_judged_is_not_written_over(journal):
    op, lists = uncertain(journal), Lists()

    def recorded(_):
        if lists.asked.count("dispatch-show") == 2:
            journal.mark(op, "uncertain", detail="seen by another")
    lists.then = recorded
    answer = settles(journal, op, lists)
    assert answer["code"] == "journal_changed" and journal.get(op)["state"] == "uncertain"
    assert not any(e["kind"] == "not_committed" for e in journal.events(op))


# --- A-27, A-28 · a dispatch whose brief was never delivered ------------------------------------------------------------------

def test_one_whose_brief_was_not_delivered_is_settled_only_if_a_human_names_it(tmp_path, journal):
    op = uncertain(journal)
    told = abstains(journal, op, of(failed()), "brief_not_delivered")
    assert told["dispatch"] == "d1" and told["cause"] == "Agent could not take the brief: model not found: x/y"
    copy = JournalReading(tmp_path / "journal.db")
    assert settles(journal, op, of(failed()), dispatch="d1", reading=copy)["kind"] == "would_settle"
    copy.close()
    lists = of(failed())
    assert settles(journal, op, lists, dispatch="d1")["kind"] == "not_started"
    assert lists.asked == ["worker-list", "dispatch-show", "worker-show"] * 2
    evidence = json.loads(journal.events(op)[-1]["detail"])["evidence"]
    assert (evidence["cause"], evidence["read"]["undelivered"], evidence["reason"]) == (told["cause"], "d1", WHY)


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
    for named in ("d1", None):
        abstains(journal, op, of(case), "may_have_started", dispatch=named)


@pytest.mark.parametrize("other", [failed("d2")["listed"], not_materialized("d2", task="task_1"), worker("d2", "ready", "live", "task_1")])
def test_it_has_to_be_the_only_new_dispatch_of_the_task(journal, other):
    """Mutation 12"""
    op = uncertain(journal)
    for named in ("d1", "d2", None):
        abstains(journal, op, of(failed(), other), "may_have_started", dispatch=named)


def test_one_of_before_the_call_does_not_count_against_it(journal):
    op = uncertain(journal, known=("d0",))
    assert settles(journal, op, of(failed(), worker("d0", task="task_1")), dispatch="d1")["kind"] == "not_started"


@pytest.mark.parametrize("lists, known", [
    (lambda: of(failed()), ()), (lambda: Lists(), ()), (lambda: Lists(worker("d9", "failed", "exited", "task_1"), shown="d9"), ("d9",))])
def test_a_name_that_is_not_of_a_new_dispatch_of_the_task_settles_nothing(journal, lists, known):
    abstains(journal, uncertain(journal, known=known), lists(), "dispatch_not_candidate", dispatch="d9")


def test_the_text_of_the_failure_is_shown_and_decides_nothing(journal):
    texts = iter(["one", "another", None, 7, "x" * 5000])
    case, op = failed(), uncertain(journal)
    lists = of(case, then=lambda lists: lists.shown.update(last_failure=next(texts)))
    assert settles(journal, op, lists, dispatch="d1")["kind"] == "not_started"  # two readings, with two texts
    for text, told in ((None, "of the worker"), (7, "of the worker"), ("x" * 5000, "x" * 300), (" \n", "of the worker")):
        case["record"]["last_failure"], case["full"]["worker"]["lastError"] = text, "of the worker"
        other = Journal(journal.path.parent / f"{len(told)}-{text!r:.4}.db")
        assert settles(other, uncertain(other), of(case))["cause"] == told
    case["record"]["last_failure"] = case["full"]["worker"]["lastError"] = None
    other = Journal(journal.path.parent / "none.db")
    assert settles(other, uncertain(other), of(case))["cause"] is None


def test_another_dispatch_than_the_one_asked_for_proves_nothing(journal):
    case = failed()
    case["full"]["dispatch"]["id"] = "d2"
    abstains(journal, uncertain(journal), of(case), "orca_unavailable", dispatch="d1")
    case = failed()
    case["full"]["worker"]["dispatchId"] = "d2"
    other = Journal(journal.path.parent / "other.db")
    abstains(other, uncertain(other), of(case), "orca_unavailable", dispatch="d1")


# --- the command line, from a dispatch that Orca refused to the one that supersedes it -------------------------------------------

class Refuses(Yard):
    """A pilot whose Orca refuses ``worker-start``: with nothing made of it, or with a dispatch that got no brief."""

    refuses, undelivered = True, False

    def orca(self, args):
        if args[1:3] == ["orchestration", "dispatch-show"]:
            return {"ok": True, "result": {"dispatch": self.case["record"] if self.undelivered else None}}
        if self.undelivered and args[1:3] == ["orchestration", "worker-show"] and args[args.index("--dispatch") + 1] == "d1":
            return {"ok": True, "result": self.case["full"]}
        if self.refuses and args[1:3] == ["orchestration", "worker-start"]:
            self.started.append(args)
            if self.undelivered:
                self.case = failed(task=args[args.index("--task") + 1])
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


@pytest.fixture
def yard(tmp_path, capsys):
    return Refuses(tmp_path, capsys)


@needs_opa
def test_a_refused_dispatch_says_how_it_is_closed_and_its_work_is_dispatched_again(yard):
    """A-20, A-24, A-25 and A-26."""
    op, out = yard.refused()
    assert f"operation recover {op} --profile p --not-started --reason TEXT" in out["note"]
    command = out["note"].partition("closes it: ")[2]
    early = yard.pasted(command, code=1)
    assert early["code"] == "too_early" and early["seconds"] > 0
    yard.older()
    assert yard.pasted(command + " --dry-run")["kind"] == "would_settle" and yard.journal.get(op)["state"] == "uncertain"
    assert yard.pasted(command)["kind"] == "not_started" and yard.journal.get(op)["state"] == "not_committed"
    assert yard.pasted(command, code=1)["code"] == "terminal"
    yard.refuses = False
    yard.authorize(asked=material(supersedes=op))
    code, again = yard.dispatch(*argv(**{"--supersedes": op}))
    assert code == 0 and again["status"] == "submitted"


@needs_opa
def test_the_worktree_of_a_developer_that_did_not_start_is_free_again(yard):
    key = known_finding(yard)
    asked = material("correction", findings=[key])
    yard.serves = "developer"
    yard.authorize("dispatch_developer", asked=asked)
    assert yard.dispatch(*argv("correction", findings=[key]))[0] == 1
    held, = yard.journal.pending()
    assert held["state"] == "uncertain" and held["resource"]
    yard.older()
    yard.run("operation", "recover", held["operation_id"], "--profile", "p", "--not-started", "--reason", WHY)
    yard.refuses = False
    yard.authorize("dispatch_developer", asked={**asked, "supersedes": held["operation_id"]})
    code, again = yard.dispatch(*argv("correction", findings=[key], **{"--supersedes": held["operation_id"]}))
    assert code == 0 and yard.record(again["receipt"]["dispatchId"])["resource"] == held["resource"]


@needs_opa
def test_a_brief_that_was_not_delivered_is_closed_by_the_command_it_says(yard):
    """A-28: the whole command, that names the dispatch, keeps the reason, and stays dry if it was asked dry."""
    yard.undelivered = True
    op, _ = yard.refused()
    yard.older()
    asked = ("operation", "recover", op, "--profile", "p", "--not-started", "--reason", "the model isn't there")
    dry = yard.run(*asked, "--dry-run", code=1)
    assert dry["code"] == "brief_not_delivered" and dry["command"].endswith("--dry-run")
    assert yard.pasted(dry["command"])["kind"] == "would_settle"
    told = yard.run(*asked, code=1)
    assert (told["code"], told["dispatch"]) == ("brief_not_delivered", "d1") and "model not found" in told["cause"]
    assert yard.journal.get(op)["state"] == "uncertain"
    done = yard.pasted(told["command"])
    assert done["kind"] == "not_started" and done["cause"] == told["cause"] and yard.journal.get(op)["state"] == "not_committed"
    assert json.loads(yard.journal.events(op)[-1]["detail"])["evidence"]["reason"] == "the model isn't there"


@needs_opa
def test_it_needs_a_reason_and_no_authorization(yard):
    op, _ = yard.refused()
    yard.older()
    for reason in ((), ("--reason", ""), ("--reason", "  ")):
        out = yard.run("operation", "recover", op, "--profile", "p", "--not-started", *reason, code=1)
        assert out["status"] == "error" and "reason" in out["message"]
    with pytest.raises(ValueError, match="reason"):
        OrcaRuntime(**yard.transports()).not_started(yard.journal, None, yard.journal.get(op), " ")
    assert yard.journal.get(op)["state"] == "uncertain"
    listed = yard.run("operation", "recover", op, "--profile", "p")  # without it, the command is what it was
    assert listed["kind"] == "list"


@needs_opa
def test_only_an_attempt_without_a_receipt_says_how_it_is_closed(yard):
    yard.refuses = False
    yard.reshape = lambda told: {**told, "dispatchId": None}  # an answer that names no dispatch is no receipt either
    assert "--not-started" in yard.refused()[1]["note"]
    out = yard.dispatch(*argv("nothing"))[1]
    assert out["status"] == "error" and out["note"] == "Inspect the journal and the executor before retrying."
