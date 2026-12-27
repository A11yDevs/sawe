"""Q3-A (SEP-0003): the boundaries with Orca and with GitHub. What is asked before a dispatch, and what a start answers, each
with a table of its own; an authorization that expires, and an answer that does not come, at every point of a dispatch and of
a publication (``boundary_points``); and two that publish at once.

The tables are written from the requirements B-02 to B-07 of ``docs/specs/1.2.0/especificacao.md`` and from the scenarios
CQ-08 to CQ-18 and CQ-20 of the SEP, and not from the code. ``TRACE``, at the end, says which test is of each scenario."""
from __future__ import annotations

import ast
import itertools
import json
import re
import shutil
import sqlite3
import subprocess
from pathlib import Path

import pytest

from boundary_points import FAILS, MARK, SECRET, Plain, Point, Publication, Purposed, end_of, written_in
from orca_fixtures import of_run
from sawe import coordination
from sawe.journal import Journal
from sawe.qualification import APPROVED, Table, compare, interleave
from sawe_orca import preflight
from sawe_orca.antigravity import Antigravity
from sawe_orca.opencode import OpenCode
from sawe_orca.orca import Orca, OrcaError
from sawe_orca.permissions import AGY, OPENCODE
from sawe_orca.publishing import CAPABILITY
from sawe_orca.runtime import OrcaRuntime
from sawe_orca.transcript import RuntimeEvidenceError
from test_documents import needs_opa
from test_kernel_orders import Gated, quietly
from test_orca import cfg  # noqa: F401 - a fixture
from test_review_pilot import Line
from test_review_receipt import press  # noqa: F401 - a fixture


def judged(table, real, many):
    """The table is whole, and what is real answers as it says, case by case."""
    checked = table.check()
    assert checked.status == APPROVED, checked.violations[:3]
    cases = list(table.combinations())
    found = compare([(c, table.row(c)["is"]) for c in cases], [(c, real(c)) for c in cases])
    assert (found.status, found.counts["cases"]) == (APPROVED, many), found.violations[:3]


# --- Q3A-01: what is asked before a dispatch (CQ-09, CQ-10, CQ-11) --------------------------------------------------------

RIGHT, REFUSED, WARNED, NOT_VERIFIED = "right", "refused", "warned", "not verified"

# B-02, B-03. ``run``: the one of the terminal. ``list``: the tasks, that say of which Run they are (``of``), whether the task
# is there, and whether they come with a page, and there may then be others.
TERMINAL = Table({"run": ["bound", "none", "unread"], "list": ["read", "unread"], "of": ["same", "another", "unsaid"],
                  "task": ["listed", "absent"], "page": [False, True]}, [
    {"id": "T1", "when": {"run": ["none"]}, "is": REFUSED},
    {"id": "T2", "when": {"run": ["unread"]}, "is": NOT_VERIFIED},
    {"id": "T3", "when": {"run": ["bound"], "list": ["unread"]}, "is": NOT_VERIFIED},
    {"id": "T4", "when": {"run": ["bound"], "list": ["read"], "of": ["another", "unsaid"]}, "is": NOT_VERIFIED},
    {"id": "T5", "when": {"run": ["bound"], "list": ["read"], "of": ["same"], "task": ["listed"]}, "is": RIGHT},
    {"id": "T6", "when": {"run": ["bound"], "list": ["read"], "of": ["same"], "task": ["absent"], "page": [False]}, "is": REFUSED},
    {"id": "T7", "when": {"run": ["bound"], "list": ["read"], "of": ["same"], "task": ["absent"], "page": [True]}, "is": NOT_VERIFIED}])

# B-06, B-07 and D-120-6: only the list of OpenCode has every model it takes.
MODELS = Table({"agent": [OPENCODE, AGY, "another"], "directory": ["known", "unknown"], "list": ["has it", "is without it", "empty", "unread"]}, [
    {"id": "L1", "when": {"agent": ["another"]}, "is": NOT_VERIFIED},
    {"id": "L2", "when": {"agent": [OPENCODE, AGY], "directory": ["unknown"]}, "is": NOT_VERIFIED},
    {"id": "L3", "when": {"agent": [OPENCODE, AGY], "directory": ["known"], "list": ["empty", "unread"]}, "is": NOT_VERIFIED},
    {"id": "L4", "when": {"agent": [OPENCODE, AGY], "directory": ["known"], "list": ["has it"]}, "is": RIGHT},
    {"id": "L5", "when": {"agent": [OPENCODE], "directory": ["known"], "list": ["is without it"]}, "is": REFUSED},
    {"id": "L6", "when": {"agent": [AGY], "directory": ["known"], "list": ["is without it"]}, "is": WARNED}])


def said(checked):
    if checked.refusal is not None:
        return REFUSED
    return RIGHT if checked.note is None else NOT_VERIFIED if checked.note.startswith("not verified") else WARNED


def test_q3a_01_whether_the_terminal_is_of_the_run_of_the_task():
    def real(case):
        def runner(args):
            asked = "run" if args[2] == "run-current" else "list"
            if case[asked] == "unread":
                raise OrcaError("it failed")
            if asked == "run":
                return of_run(args, None if case["run"] == "none" else "run_1")
            answer = of_run(args, "run_1" if case["of"] == "same" else "run_2", ["t"] if case["task"] == "listed" else ["another"])
            if case["of"] == "unsaid":
                del answer["result"]["runId"]
            if case["page"]:
                answer["result"]["page"] = {"total": 1, "hasMore": False, "nextCursor": None}
            return answer
        return said(preflight.terminal(Orca(runner=runner), "t"))
    judged(TERMINAL, real, 72)


def test_q3a_01_whether_the_agent_lists_the_model():
    def real(case):
        def names():
            if case["list"] == "unread":
                raise RuntimeEvidenceError("it failed")
            return {"has it": ["p/other", "p/m"], "is without it": ["p/other"], "empty": []}[case["list"]]
        readers = {OPENCODE: OpenCode(runner=lambda args, directory: "".join(f"{n}\n" for n in names())),
                   AGY: Antigravity(runner=lambda args: "".join(f"{n}\tA name\n" for n in names()))}
        return said(preflight.model(readers, case["agent"], "p/m", "/w" if case["directory"] == "known" else None))
    judged(MODELS, real, 24)


# --- Q3A-02: what ``worker-start`` answers (CQ-12, CQ-13) -----------------------------------------------------------------

# B-04: (the operation, its attempt, who says that nothing started). Only the ``false`` of JSON says it, where it is said.
UNCERTAIN = ["uncertain", "uncertain", None]
NOTHING = ["not_committed", "not_committed", {"source": "orca", "effects_applied": False, "code": "busy"}]
ABSENT = "absent"
START = Table({"exit": [0, 1], "ok": [False, True, 0, None, "false", ABSENT], "applied": [False, True, 0, None, "false", ABSENT],
               "where": ["error.data", "error", "result"]}, [
    {"id": "W1", "when": {"ok": [True]}, "is": UNCERTAIN},  # it says that it started, and not what
    {"id": "W2", "when": {"ok": [False], "applied": [False], "where": ["error.data"]}, "is": NOTHING},
    {"id": "W3", "when": {"ok": [False], "applied": [False], "where": ["error", "result"]}, "is": UNCERTAIN},
    {"id": "W4", "when": {"ok": [False], "applied": [True, 0, None, "false", ABSENT]}, "is": UNCERTAIN},
    {"id": "W5", "when": {"ok": [0, None, "false", ABSENT]}, "is": UNCERTAIN}])


@pytest.fixture
def started(tmp_path, monkeypatch):
    """What a start leaves in the journal, if the program of Orca exits with a code and prints a text; and what is ``told``."""
    journal, number = Journal(tmp_path / "j.db"), itertools.count()

    def start(code, printed):
        key = str(next(number))
        monkeypatch.setattr(subprocess, "run", lambda args, **how: subprocess.CompletedProcess(args, code, printed, ""))
        with pytest.raises((OrcaError, coordination.NotStarted)) as raised:
            coordination.submit(journal, key=key, capability="c", target=key, parameters={}, recheck=list, identify=lambda r: r["dispatchId"],
                                start=lambda _: preflight.start(Orca("orca"), lambda: True, task="t", worktree="w", agent="a"))
        start.told.append(str(raised.value))
        row = journal.by_key(key)
        last = json.loads(journal.events(row["operation_id"])[-1]["detail"])
        return [row["state"], journal.attempts(row["operation_id"])[-1]["state"], last.get("evidence") if isinstance(last, dict) else None]
    start.told = []
    return start


def test_q3a_02_what_a_start_that_failed_leaves(started):
    def real(case):
        applied = {} if case["applied"] == ABSENT else {"effectsApplied": case["applied"]}
        error = {"error.data": {"data": applied}, "error": applied, "result": {}}[case["where"]]
        return started(case["exit"], json.dumps({
            **({} if case["ok"] == ABSENT else {"ok": case["ok"]}), "error": {"code": "busy", **error},
            "result": applied if case["where"] == "result" else {}}))
    judged(START, real, 216)


@pytest.mark.parametrize("code", [0, 1])
@pytest.mark.parametrize("printed", ["", "it broke", "null", "false", "[]", '[{"ok": false}]', '{"ok": false}', '{"ok": false, "error": null}',
                                     '{"ok": false, "error": {"data": [{"effectsApplied": false}]}}'])
def test_q3a_02_what_is_no_refusal_proves_nothing(started, code, printed):
    assert started(code, printed) == UNCERTAIN


@pytest.mark.parametrize("code", [0, 1])
@pytest.mark.parametrize("applied, state", [(False, "not_committed"), (True, "uncertain")])
def test_q3a_06_what_orca_says_as_it_refuses_a_start_is_told_and_not_kept(started, tmp_path, code, applied, state):
    """Its message, and a code that was never read of it, which is a text like any other."""
    printed = json.dumps({"ok": False, "error": {"code": f"{MARK}_code", "message": f"{MARK} said", "data": {"effectsApplied": applied}}})
    assert started(code, printed)[:2] == [state, state]
    assert f"{MARK}_code" in started.told[-1] and f"{MARK} said" in started.told[-1]
    assert MARK.encode() not in written_in(tmp_path / "j.db")


# --- Q3A-03: the points ---------------------------------------------------------------------------------------------------

@pytest.fixture(params=["plain", pytest.param("purposed", marks=needs_opa)])
def dispatch(request, tmp_path, cfg, capsys):  # noqa: F811
    return Plain(tmp_path, cfg) if request.param == "plain" else Purposed(tmp_path, capsys)


@pytest.fixture(params=["answered", "doubt"])
def publication(request, press):  # noqa: F811
    """A publication, by how it ends: with its answer, or with it lost."""
    made = Publication(press, lost=request.param == "doubt")
    made.done = request.param
    return made


def points_of(boundary, monkeypatch, end):
    """What is asked if nothing goes wrong, which is what the other runs are made of. It is the same each time, and it has a
    question to each of those who are asked: a transport that nobody wrapped would be missed."""
    ran, again = (boundary.run(monkeypatch, boundary.fresh()) for _ in range(2))
    assert ran.asked == again.asked and {point.of for point in ran.asked} == boundary.kinds
    assert (ran.acted, ran.left) == end
    return ran.asked


def failing_or_late(boundary, monkeypatch, asked, **when):
    """One run with something at one point, that got there as the others do; and its journal."""
    journal, (n,) = boundary.fresh(), when.values()
    ran = boundary.run(monkeypatch, journal, **when)
    assert ran.asked[:n + 1] == asked[:n + 1], (when, ran.asked)
    return ran, journal


def last(asked, *point):
    return len(asked) - 1 - asked[::-1].index(Point(*point))


ENDING = [Point("journal", "begin_attempt"), Point("orca", "orchestration worker-start"), Point("journal", "record_receipt")]
SENDING = [Point("connect"), Point("journal", "begin_call"), Point("credential"), Point("encoding"), Point("send"), Point("journal", "record_call")]
STARTED, SENT = ([False], ("submitted", 1)), [False]  # once, in time


def test_q3a_03_everybody_who_may_be_asked_is_asked_somewhere():
    assert Plain.kinds | Purposed.kinds | Publication.kinds == FAILS.keys()


# --- Q3A-04: an authorization that expires at each point (CQ-08, CQ-14, CQ-15, CQ-16) --------------------------------------

def test_q3a_04_wherever_it_expires_nothing_is_started_after_it(dispatch, monkeypatch):
    asked = points_of(dispatch, monkeypatch, STARTED)
    assert asked[-3:] == ENDING  # nobody else is asked from the attempt to its receipt
    begins, starts = len(asked) - 3, len(asked) - 2
    # The policy is told that it is valid before the journal is asked for the work. Without a purpose, there is no policy here.
    decided = asked.index(Point("journal", "by_key")) if isinstance(dispatch, Purposed) else 0
    for late, point in enumerate(asked):
        ran, _ = failing_or_late(dispatch, monkeypatch, asked, late=late)
        if late < decided:
            end, why = ([], (None, 0)), "UNAUTHORIZED_TARGET"
        elif late < begins:  # it is reserved, and what is checked before the attempt refuses it
            end, why = ([], ("not_committed", 0)), "preconditions failed: .*expired"
        elif late == begins:  # there is an attempt, and Orca is not asked for it
            end, why = ([], ("not_committed", 1)), "the authorization expired before the start"
        else:
            end, why = STARTED, "dispatchId"
        assert (ran.acted, ran.left) == end and re.search(why, ran.told), (late, point, ran)
        assert (ENDING[1] in ran.asked) is (late >= starts), (late, point)


def test_q3a_04_wherever_it_expires_nothing_is_sent_after_it(publication, monkeypatch):
    asked = points_of(publication, monkeypatch, (SENT, [publication.done]))
    assert asked[-6:] == SENDING
    connects, looked = len(asked) - 6, last(asked, "orca", "orchestration worker-show")
    for late, point in enumerate(asked):
        ran, _ = failing_or_late(publication, monkeypatch, asked, late=late)
        if late <= connects:  # nothing is reserved, neither before the connection nor as it is made
            end, why = ([], []), "nothing was reserved or sent: the authorization expired" if late >= looked else "not published: authorized"
        elif late < asked.index(Point("send")):
            end, why = ([], ["authorization_expired"]), "nothing was sent \\(authorization_expired\\)"
        else:
            end, why = (SENT, [publication.done]), "call_id"
        assert (ran.acted, ran.left) == end and re.search(why, ran.told), (late, point, ran)
        assert (Point("credential") in ran.asked) is (late > connects + 1), (late, point)  # nobody gives it for what expired


# --- Q3A-05 and Q3A-06: a question that is not answered (CQ-10, CQ-16, CQ-18, CQ-20) ---------------------------------------

def test_q3a_06_what_is_only_in_the_wal_is_seen(tmp_path):
    """Otherwise not finding it would say nothing."""
    path = tmp_path / "j.db"
    Journal(path)
    connection = sqlite3.connect(path)
    connection.execute("insert into events(operation_id, at, kind, detail) values ('op', 0, 'x', ?)", (MARK,))
    connection.commit()
    assert MARK.encode() not in path.read_bytes() and MARK.encode() in written_in(path)
    connection.close()


def failed(boundary, monkeypatch, asked, n, unmade):
    """The run whose question ``n`` is not answered. Nothing of what was said is kept; and whoever asks again acts only if the
    first one is known not to have, which is what ``unmade`` says of what it left."""
    ran, journal = failing_or_late(boundary, monkeypatch, asked, fails=n)
    kept = written_in(journal)
    assert kept and not [word for word in (MARK, SECRET) if word.encode() in kept], (n, asked[n])
    again = boundary.run(monkeypatch, journal)
    assert len(ran.acted) + len(again.acted) <= 1 and (again.acted == [False]) is unmade(ran.left), (n, asked[n], ran, again)
    return ran


def not_needed(point):
    """What of GitHub says nothing that this work is decided on: the lists of what was published, and the rules of a branch."""
    return point.of == "github" and ("graphql" in point.what or "/branches/" in point.what)


def test_q3a_05_whatever_is_not_answered_is_no_start(dispatch, monkeypatch):
    asked = points_of(dispatch, monkeypatch, STARTED)
    begins, starts, reserves = len(asked) - 3, len(asked) - 2, last(asked, "journal", "reserve")
    executes = asked.index(Point("agent")) + 1 if isinstance(dispatch, Purposed) else 0  # before it, the policy is told
    for n, point in enumerate(asked):
        ran = failed(dispatch, monkeypatch, asked, n, lambda left: left == (None, 0))
        end, why = ([], (None, 0) if n <= reserves else ("not_committed", 0)), MARK
        # Whether the terminal and the model are right may not be known (D-120-8). The worktree is asked for the model too.
        unknown = point.of == "agent" or point.what in ("orchestration run-current", "orchestration task-list") or (
            point.what == "worktree show" and asked[n + 1].of == "agent")
        if n == starts:  # nobody knows
            end = [], ("uncertain", 1)
        elif n > starts:  # it started, and what is recorded is that it was going to
            end = [False], ("intended", 1)
        elif unknown:  # it is said of the last time they were looked at
            end, why = STARTED, "not verified" if n > reserves else "dispatchId"
        elif not_needed(point) or point.what == "_open":  # a journal that is not opened is tried again
            end, why = STARTED, "dispatchId"
        elif n < executes:  # the policy is told what is not known, never that it is so
            why = {"journal": "OBSERVATION_OR_POLICY_UNAVAILABLE", "orca": "ORCA_UNAVAILABLE", "github": "PR_NOT_OPEN"}[point.of]
        assert (ran.acted, ran.left) == end and why in ran.told, (n, point, ran)
    assert begins > reserves > executes - 1


def test_q3a_05_whatever_is_not_answered_is_no_publication(publication, monkeypatch):
    asked = points_of(publication, monkeypatch, (SENT, [publication.done]))
    sends, executes = asked.index(Point("send")), asked.index(Point("connect")) + 1
    # What each one says that does not pass on the text: the kind of the failure, or the fact that is lacking.
    kinds = {"validator": "report_admissible", "connect": "OSError", "credential": "no_credential", "encoding": "ValueError",
             "send": "ConnectionResetError"}
    for n, point in enumerate(asked):
        ran = failed(publication, monkeypatch, asked, n, lambda left: left in ([], ["no_credential"]))
        end, why = ([], []), kinds.get(point.of, MARK)
        if n > sends:  # it was sent, and nothing more is known of it
            end = SENT, ["open"]
        elif point.of in ("encoding", "send"):  # it may have been sent: only the transport may say that it was not
            end = [], ["doubt"]
        elif point.of == "credential":
            end = [], ["no_credential"]
        elif not_needed(point) or n < executes and point.of != "journal":  # everything is looked at again before it is sent
            end, why = (SENT, [publication.done]), "call_id"
        elif n < executes:
            why = "OBSERVATION_OR_POLICY_UNAVAILABLE"
        assert (ran.acted, ran.left) == end and why in ran.told, (n, point, ran)


# --- Q3A-07: two that publish at once (CQ-17) -----------------------------------------------------------------------------

@pytest.mark.parametrize("expires", [False, True])
def test_q3a_07_of_two_that_publish_in_any_order_one_is_sent(press, expires):  # noqa: F811
    """``expires``: the authorization of A does, as it takes its call. Both looked at everything before, and were allowed."""
    made, number, ends = Publication(press), itertools.count(), []
    operation = made.action.parameters["operation"]

    def scene(stage):
        path = press.path / f"order{next(number)}"
        shutil.copytree(made.kept, path)
        press.posted.clear()  # what another order published is not of this one
        press.pull.reviews.clear()
        sent, run = [], {}
        ends.append(run)

        def publishes(name):
            journal, line, grant = Gated(path / "journal.db", stage), Line(press), dict(made.authorization)
            begin, send = journal.begin_call, line.send

            def begins(*args, **kwargs):
                taken = begin(*args, **kwargs)
                if expires and name == "A":
                    grant["expires_at"] = "2000-01-01T00:00:00Z"
                return taken

            def sends(*request, ready):
                sent.append(name)
                return send(*request, ready=ready)
            journal.begin_call, line.send = begins, sends
            runtime = OrcaRuntime(**press.transports(), validator=press.validate, runtimes={}, publisher=line.publisher())
            publishing = runtime.capability("github", CAPABILITY, {}, profile=made.profile, parameters={}, authorization=grant,
                                            journal=journal).execute.__self__
            publishing.authorization = grant  # the very one that expires
            facts = publishing._examined(made.action)
            publishing._examined = lambda _: facts
            return quietly(lambda: publishing._execute(made.action))

        def kept():
            calls = [end_of(c) for c in Journal(path / "journal.db").calls(operation)]
            assert len(sent) <= 1, f"sent twice: {sent}"
            assert not (expires and "A" in sent), "sent after it expired"
            assert sum(c != "authorization_expired" for c in calls) <= 1, f"two calls that may have been sent: {calls}"
            run["end"] = tuple(sent), tuple(calls)
        return {"A": publishes("A"), "B": publishes("B")}, kept
    found = interleave(scene)
    assert found.status == APPROVED, found
    # Each one publishes in some order; or B does after the call of A that was not sent, or finds it still there and does not.
    assert {run["end"] for run in ends} == ({(("B",), ("answered",)), (("B",), ("authorization_expired", "answered")), ((), ("authorization_expired",))}
                                            if expires else {(("A",), ("answered",)), (("B",), ("answered",))})


# --- Q3A-10: which test is of each scenario --------------------------------------------------------------------------------

TRACE = {
    "CQ-08": ["test_boundaries::test_q3a_04_wherever_it_expires_nothing_is_started_after_it"],
    "CQ-09": ["test_boundaries::test_q3a_01_whether_the_terminal_is_of_the_run_of_the_task",
              "test_before_dispatch::test_B02_a_terminal_of_another_run_dispatches_nothing_and_nothing_is_recorded"],
    "CQ-10": ["test_boundaries::test_q3a_01_whether_the_terminal_is_of_the_run_of_the_task",
              "test_boundaries::test_q3a_01_whether_the_agent_lists_the_model",
              "test_boundaries::test_q3a_05_whatever_is_not_answered_is_no_start",
              "test_before_dispatch::test_B03_what_could_not_be_verified_is_told_and_dispatched"],
    "CQ-11": ["test_boundaries::test_q3a_01_whether_the_agent_lists_the_model"],
    "CQ-12": ["test_boundaries::test_q3a_02_what_a_start_that_failed_leaves",
              "test_before_dispatch::test_B04_what_orca_says_it_did_not_start_is_not_committed_and_its_work_dispatched_again"],
    "CQ-13": ["test_boundaries::test_q3a_02_what_a_start_that_failed_leaves", "test_boundaries::test_q3a_02_what_is_no_refusal_proves_nothing",
              "test_before_dispatch::test_B04_what_another_command_did_not_change_says_nothing_of_the_start"],
    "CQ-14": ["test_boundaries::test_q3a_04_wherever_it_expires_nothing_is_sent_after_it"],
    "CQ-15": ["test_boundaries::test_q3a_04_wherever_it_expires_nothing_is_sent_after_it",
              "test_review_pilot::test_R124_13_what_expired_before_the_request_is_not_sent_and_is_no_doubt"],
    "CQ-16": ["test_boundaries::test_q3a_04_wherever_it_expires_nothing_is_sent_after_it",
              "test_boundaries::test_q3a_05_whatever_is_not_answered_is_no_publication"],
    "CQ-17": ["test_boundaries::test_q3a_07_of_two_that_publish_in_any_order_one_is_sent",
              "test_review_pilot::test_R124_13_one_call_is_taken_after_one_that_was_not_sent"],
    "CQ-18": ["test_boundaries::test_q3a_05_whatever_is_not_answered_is_no_start",
              "test_boundaries::test_q3a_05_whatever_is_not_answered_is_no_publication"],
    "CQ-20": ["test_boundaries::test_q3a_05_whatever_is_not_answered_is_no_start",
              "test_boundaries::test_q3a_05_whatever_is_not_answered_is_no_publication",
              "test_boundaries_tables::test_q3a_09_the_judgement_of_a_review_is_the_one_of_its_tables"]}


def test_q3a_10_each_scenario_has_a_test_that_is_there():
    assert list(TRACE) == [f"CQ-{n:02}" for n in (*range(8, 19), 20)]
    there = {name: {node.name for node in ast.parse((Path(__file__).parent / f"{name}.py").read_text(encoding="utf-8")).body
                    if isinstance(node, ast.FunctionDef)} for name in {test.partition("::")[0] for tests in TRACE.values() for test in tests}}
    assert not [test for tests in TRACE.values() for module, _, test in [test.partition("::") for test in tests] if test not in there[module]]
