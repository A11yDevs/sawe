"""S-1b2: ``sawe reconcile`` records, of an observed execution, only that its identified worker ended.

S1B2-01 to S1B2-28, the scenarios C01 to C22 of the tables and the rules P01 to P10 of the projection. Operations are
recorded through the journal's own transitions; Orca answers from fixtures, and the documents' observer is a fixture
too. Nothing is dispatched, started or published.
"""
from __future__ import annotations

import ast
import json
import random
import sqlite3
import threading
from contextlib import closing
from pathlib import Path

import pytest

from orca_fixtures import listing, worker
from sawe import reconciliation, stateful_observation
from sawe.cli import main
from sawe.journal import Journal, JournalError, JournalReading
from sawe.rules import Rules
from sawe.work_unit import ResourceRef
from sawe_orca import reconciliation as orca_reconciliation
from sawe_orca.adapter import reconcile_operations
from sawe_orca.github import GitHub
from sawe_orca.orca import Orca
from sawe_orca.runtime import OrcaRuntime
from test_stateful_observation import UNIT, Observer, submitted
from test_planning import Documents, demo

ROOT = Path(__file__).resolve().parents[1]
TARGET = "demo/repo#1"
TREE = ResourceRef("local", "worktree", "/w/abc")
WRITERS = ("begin_attempt", "reopen", "record_receipt", "record_call", "record_failure", "abandon")


# --- fixtures ------------------------------------------------------------------------------------------------------

def orca_op(journal, key="k1", dispatch="d1", *, followed=True, target=TARGET, resource=None, task=None, run=None):
    """An operation dispatched through Orca, with an attempt and its receipt. ``followed``: with a purpose.

    ``task``: the receipt bound its execution (dispatch, run and task), as a dispatch with a contract does."""
    expectation = ({"purpose": "technical_review", "execution": {"task": task, "run": run, "dispatch": dispatch if task else None}}
                   if followed else {"execution": {"task": "task_abc"}})
    row, _ = journal.reserve(operation_key=key, capability="dispatch_developer", target=target, executor="orca",
                             expectation=expectation, resource=resource, unit=("dev", f"unit-{key}"))
    attempt = journal.begin_attempt(row["operation_id"])
    journal.record_receipt(row["operation_id"], attempt, {"dispatchId": dispatch}, dispatch_id=dispatch)
    return row["operation_id"]


def registered(journal, dispatch="d9", key="r1"):
    return journal.adopt(operation_key=key, capability="dispatch_reviewer", target=TARGET, dispatch_id=dispatch,
                         expectation={"execution": {"task": "t"}}, executor="orca")[0]["operation_id"]


def retried(journal, dispatch="d1", key="k1", target=TARGET):
    """RC-1: attempt 1 received ``dispatch`` and failed; attempt 2, reopened, timed out after it started."""
    op = orca_op(journal, key, dispatch, resource=TREE, target=target)
    journal.mark(op, "failed", detail="attempt 1 failed")
    journal.reopen(op, "try again")
    journal.record_failure(op, journal.begin_attempt(op), "timeout after the start")
    return op


def orca(workers=(), *, calls=None, on_show=None):
    """Orca answering ``worker-show`` from ``workers``; ``on_show(n)`` runs at its n-th call, before it answers."""
    answer, shows = listing(list(workers)), []

    def run(args):
        if "worker-start" in args:
            raise AssertionError("a worker was started")
        if "worker-show" in args:
            shows.append(args)
            if calls is not None:
                calls.append(args[args.index("--dispatch") + 1])
            if on_show:
                on_show(len(shows))
        return answer(args)
    return Orca(runner=run)


def by_op(observations):
    return {o["operation_id"]: o for o in observations}


def kinds(journal, op):
    return [e["kind"] for e in journal.events(op)]


def last_detail(journal, op):
    return json.loads(journal.events(op)[-1]["detail"])


def frozen(journal, op):
    """What reconcile never touches: observation, receipt, expectation and the attempts."""
    row = journal.get(op)
    return ({k: row[k] for k in ("observation", "receipt", "expectation")}, journal.attempts(op))


def core(journal, observer, **how):
    return by_op(reconciliation.reconcile(journal, journal.pending(), observer, unit_of=lambda r: r["unit_id"], **how))


# --- S1B2-01 / C06 · RC-1: only the execution of the current attempt is asked of ----------------------------------

def test_s1b2_01_c06_an_end_of_an_earlier_attempt_is_not_the_end_of_this_one(tmp_path):
    journal, calls = Journal(tmp_path / "j.db"), []
    op = retried(journal)
    [seen] = reconcile_operations(journal, orca([worker("d1")], calls=calls))
    assert calls == [] and journal.get(op)["state"] == "uncertain"
    assert (seen["row"], seen["outcome"], seen["written"]) == ("O04", "identity_unknown", False)
    assert seen["reasons"] == [{"code": "execution_identity_unknown", "missing": ["receipt"]}] and "reconciled" not in seen
    with pytest.raises(JournalError):  # the barrier of the target and the resource still hold
        journal.reserve(operation_key="k2", capability="dispatch_developer", target=TARGET, resource=TREE)


# --- S1B2-02 / C07 · RC-2: one operation does not stop the others ----------------------------------------------------

def test_s1b2_02_c07_an_intended_one_with_an_old_dispatch_is_left_and_the_next_is_reconciled(tmp_path):
    journal = Journal(tmp_path / "j.db")
    first = orca_op(journal, "k1", "d0")
    journal.mark(first, "failed")
    journal.reopen(first, "again")  # intended, still with d0
    second = orca_op(journal, "k2", "d2", target="demo/repo#2")
    seen = by_op(reconcile_operations(journal, orca([worker("d0"), worker("d2")])))
    assert (seen[first]["row"], journal.get(first)["state"]) == ("O02", "intended")
    assert (seen[second]["row"], seen[second]["reconciled"], journal.get(second)["state"]) == (
        "O13", "worker_completed", "worker_completed")


# --- S1B2-03 / C14 / C15 · RC-3: what changed while it was judged is not written, and not tried again -------------------

def test_s1b2_03_c14_a_change_between_the_two_readings_is_journal_changed(tmp_path):
    journal = Journal(tmp_path / "j.db")
    op, _ = submitted(tmp_path / "j.db")
    observer = Observer("ended", shape=lambda r, n: (journal.record_observation(op, {"n": n}) if n == 2 else None, [r])[1])
    seen = core(journal, observer)[op]
    events = kinds(journal, op)
    assert (seen["row"], seen["outcome"], seen["written"]) == ("O05", "journal_changed", False)
    assert len(observer.calls) == 2 and journal.get(op)["state"] == "submitted" and "worker_completed" not in events


def test_s1b2_03_c15_a_change_between_the_judgment_and_the_writing_is_journal_changed_once(tmp_path, monkeypatch):
    journal = Journal(tmp_path / "j.db")
    op, _ = submitted(tmp_path / "j.db")
    judged, marks = reconciliation.judge, []

    def judge(*args, **kwargs):
        found = judged(*args, **kwargs)
        journal.record_observation(op, {"tracked": True})  # a track, right after the judgment
        return found
    real = Journal.mark
    monkeypatch.setattr(reconciliation, "judge", judge)
    monkeypatch.setattr(Journal, "mark", lambda self, *a, **k: (marks.append(a), real(self, *a, **k))[1])
    observer = Observer("ended")
    seen = core(journal, observer)[op]
    assert (seen["row"], seen["outcome"], seen["reasons"]) == ("O13", "journal_changed", [{"code": "journal_changed"}])
    assert len(marks) == 1 and len(observer.calls) == 2 and journal.get(op)["state"] == "submitted"


# --- S1B2-04 · track: no end of an earlier attempt is the end of the current one --------------------------------------

def test_s1b2_04_track_does_not_take_the_end_of_an_earlier_attempt(yard):
    dispatch = yard.reviewed()
    op = yard.record(dispatch)["operation_id"]
    journal = yard.journal
    journal.mark(op, "failed", detail="attempt 1 failed")
    journal.reopen(op, "again")
    journal.record_failure(op, journal.begin_attempt(op), "timeout after the start")
    yard.host.finish(dispatch, "succeeded")  # the worker of attempt 1 ended
    tracked = yard.track(dispatch)
    assert journal.get(op)["state"] == "uncertain"  # before the gate: worker_completed
    assert tracked["observation"]["worker"]["identity"] == "unknown"
    assert tracked["observation"]["worker"]["status"] != "ended"


# --- S1B2-05, 06 / C02, C08 · what is written, and with what ------------------------------------------------------

def test_s1b2_05_c02_an_ended_worker_is_recorded_with_its_evidence_and_nothing_else(tmp_path):
    journal = Journal(tmp_path / "j.db")
    op = orca_op(journal)
    attempt = journal.attempts(op)[0]["attempt_id"]
    before = frozen(journal, op)
    [seen] = reconcile_operations(journal, orca([worker("d1")]))
    assert (seen["row"], seen["reconciled"], seen["written"]) == ("O13", "worker_completed", True)
    assert journal.get(op)["state"] == "worker_completed" and frozen(journal, op) == before
    told = last_detail(journal, op)
    assert told["detail"] == reconciliation.DETAIL
    evidence = told["evidence"]
    assert (evidence["row"], evidence["attempt_id"], evidence["attempt_number"], evidence["external_execution_id"]) == (
        "O13", attempt, 1, "d1")
    assert [s["source"] for s in evidence["sources"]] == ["orca"] and evidence["sources"][0]["revision"]
    assert evidence["evidence_refs"] == ["orca:dispatch:d1"]


def test_s1b2_06_c08_uncertain_after_its_receipt_is_reconciled(tmp_path):
    journal = Journal(tmp_path / "j.db")
    op = orca_op(journal)
    journal.mark(op, "uncertain", detail="interrupted after the receipt")
    [seen] = reconcile_operations(Journal(tmp_path / "j.db"), orca([worker("d1")]))
    assert (seen["row"], journal.get(op)["state"]) == ("O13", "worker_completed")


# --- S1B2-07 / C09 / C10 · D-R2: a registered operation is identified by what it was registered with ----------------------

def test_s1b2_07_c09_a_registered_operation_is_reconciled(tmp_path):
    journal = Journal(tmp_path / "j.db")
    op = registered(journal)
    [seen] = reconcile_operations(journal, orca([worker("d9")]))
    assert (seen["row"], seen["attempt"], journal.get(op)["state"]) == ("O13", None, "worker_completed")
    assert last_detail(journal, op)["evidence"]["attempt_id"] is None


def test_s1b2_07_c10_a_reading_that_names_an_attempt_of_a_registered_one_is_a_conflict(tmp_path):
    path = tmp_path / "j.db"
    journal = Journal(path)
    op = journal.adopt(operation_key="r", capability="extract_structure", target="report", dispatch_id="job-9",
                       expectation={}, executor=demo.EXECUTOR, unit=UNIT)[0]["operation_id"]
    named = Observer("ended", shape=lambda r, n: [{**r, "attempt_id": "at_x", "attempt_number": 1}])
    seen = core(journal, named)[op]
    assert (seen["row"], journal.get(op)["state"]) == ("O08", "submitted")
    assert seen["reasons"][0]["code"] == "execution_identity_conflict"


# --- S1B2-08 / C01 · a running worker is waited for ------------------------------------------------------------------

def test_s1b2_08_c01_running_is_waited_for(tmp_path):
    journal = Journal(tmp_path / "j.db")
    op = orca_op(journal)
    [seen] = reconcile_operations(journal, orca([worker("d1", "running", "live")]))
    assert (seen["row"], seen["outcome"], journal.get(op)["state"]) == ("O11", "wait", "submitted")
    assert kinds(journal, op)[-1] == "submitted"


# --- S1B2-09 · whatever is not attributed to the execution abstains, with the code of the S-1b1 ----------------------------

def _second(change):
    return lambda r, n: [r] if n == 1 else change(r)


@pytest.mark.parametrize("observer, row, code", [
    (Observer("ended", shape=lambda r, n: [{**r, "complete": False}]), "O08", "execution_incomplete"),
    (Observer("ended", shape=_second(lambda r: [{**r, "revision": "other"}])), "O08", "source_stale"),
    (Observer("ended", shape=lambda r, n: [{**r, "revision": None}]), "O08", "freshness_unknown"),
    (Observer("ended", shape=lambda r, n: [{**r, "external_execution_id": "job-2"}]), "O08", "execution_identity_conflict"),
    (Observer("ended", shape=lambda r, n: [r, {**r, "source": "logs", "revision": "l1", "worker_status": "running"}]),
     "O10", "executions_disagree"),
    (Observer("ended", shape=lambda r, n: [r, {**r, "source": "logs", "revision": f"l{n}"}]), "O08", "source_stale"),
    (Observer("ended", shape=lambda r, n: (_ for _ in ()).throw(RuntimeError("down"))), "O06", "execution_unobserved"),
])
def test_s1b2_09_what_is_not_attributed_abstains_and_writes_nothing(tmp_path, observer, row, code):
    journal = Journal(tmp_path / "j.db")
    op, _ = submitted(tmp_path / "j.db")
    before = journal.events(op)
    seen = core(journal, observer)[op]
    assert (seen["row"], seen["written"]) == (row, False) and code in {r["code"] for r in seen["reasons"]}
    assert journal.events(op) == before


# --- S1B2-10 · D-R1: nothing but the end of the worker, whatever is read ------------------------------------------------

def test_s1b2_10_the_core_only_leaves_the_state_or_records_the_end(tmp_path):
    states = ("queued", "running", "ended", "unknown")
    rng = random.Random(10)
    for n in range(60):
        path = tmp_path / f"j{n}.db"
        journal = Journal(path)
        op, _ = submitted(path)
        status, result = rng.choice(states), rng.choice(("known", "unknown"))
        change = rng.choice([lambda r: r, lambda r: {**r, "complete": False}, lambda r: {**r, "revision": None},
                             lambda r: {**r, "attempt_number": 2}])
        core(journal, Observer(status, result, shape=lambda r, k, c=change: [c(r)]))
        assert journal.get(op)["state"] in ("submitted", "worker_completed")
        assert not set(kinds(journal, op)) & {"committed", "failed", "not_committed", "abandoned"}


def test_s1b2_10_a_known_result_changes_nothing(tmp_path):
    answers = []
    for result in ("unknown", "known"):
        path = tmp_path / f"{result}.db"
        journal = Journal(path)
        op, _ = submitted(path)
        seen = core(journal, Observer("ended", result))[op]
        answers.append((seen["row"], seen["outcome"], journal.get(op)["state"]))
    assert answers[0] == answers[1] == ("O13", "end_observed", "worker_completed")


# --- S1B2-11 · nothing is started, resent, reopened, receipted or abandoned ----------------------------------------------

def test_s1b2_11_reconcile_calls_no_writer_of_attempts_and_starts_nothing(tmp_path, monkeypatch):
    journal = Journal(tmp_path / "j.db")
    orca_op(journal, "k1", "d1")
    retried_op = retried(Journal(tmp_path / "j.db"), "d5", "k5", "demo/repo#5")
    registered(journal)
    for name in WRITERS:
        monkeypatch.setattr(Journal, name, lambda *a, n=name, **k: pytest.fail(f"{n} was called"))
    seen = by_op(reconcile_operations(journal, orca([worker("d1"), worker("d5"), worker("d9", "failed")])))
    assert seen[retried_op]["row"] == "O04" and {o["row"] for o in seen.values()} == {"O04", "O13"}


# --- S1B2-12 / C03, C04, C05 · D-R3: the legacy rule of the Orca host -------------------------------------------------

@pytest.mark.parametrize("followed, claim, row, state", [
    (False, "failed", "O14", "failed"), (False, "cancelled", "O14", "failed"),       # C03: H03
    (False, "succeeded", "O13", "worker_completed"),                                    # C04: H02
    (True, "failed", "O13", "worker_completed"), (True, "cancelled", "O13", "worker_completed"),  # C05: H01
])
def test_s1b2_12_c03_c04_c05_one_without_a_purpose_that_failed_is_failed(tmp_path, followed, claim, row, state):
    journal = Journal(tmp_path / "j.db")
    op = orca_op(journal, followed=followed)
    [seen] = reconcile_operations(journal, orca([worker("d1", claim)]))
    assert (seen["row"], seen["reconciled"], journal.get(op)["state"]) == (row, state, state)
    evidence = last_detail(journal, op)["evidence"]
    assert evidence["row"] == row and evidence["rules"] == {"sawe.reconciliation": 1, "sawe_orca.reconciliation": 1}
    assert evidence.get("host_row") == ("H03" if row == "O14" else None)


def test_s1b2_12_the_legacy_failed_is_also_written_only_at_the_revision_read(tmp_path):
    journal = Journal(tmp_path / "j.db")
    op = orca_op(journal, followed=False)
    [seen] = reconcile_operations(journal, orca([worker("d1", "failed")], on_show=lambda n: n == 2 and journal.record_observation(op, {})))
    assert (seen["outcome"], journal.get(op)["state"]) == ("journal_changed", "submitted")


# --- S1B2-13 / C11, C12, C13 · the Orca observer, table W ---------------------------------------------------------------

@pytest.mark.parametrize("state, liveness, status", [
    ("succeeded", "exited", "ended"), ("failed", "exited", "ended"), ("cancelled", "exited", "ended"),   # W01
    ("running", "live", "running"), ("succeeded", "running", "running"),                                  # W02
    ("ready", "exited", "unknown"), ("succeeded", "unverifiable", "unknown"),                             # W03
])
def test_s1b2_13_table_w(state, liveness, status):
    assert orca_reconciliation.worker_of({"state": state, "liveness": liveness})[0] == status


def test_s1b2_13_c13_exited_without_a_terminal_state_writes_nothing(tmp_path):
    journal = Journal(tmp_path / "j.db")
    op = orca_op(journal)
    [seen] = reconcile_operations(journal, orca([worker("d1", "ready", "exited")]))
    assert (seen["row"], journal.get(op)["state"]) == ("O12", "submitted")


def test_s1b2_13_c11_another_dispatch_is_a_conflict_and_orca_says_so_as_before(tmp_path):
    journal = Journal(tmp_path / "j.db")
    op = orca_op(journal)
    another = {"dispatchId": "d2", "taskId": "t2", "state": "failed", "liveness": "exited"}
    [seen] = reconcile_operations(journal, Orca(runner=lambda args: {"ok": True, "result": another}))
    assert (seen["row"], seen["orca"], journal.get(op)["state"]) == ("O08", "unavailable", "submitted")
    assert "another dispatch" in seen["detail"] and seen["reasons"][0]["code"] == "execution_identity_conflict"


def whole(dispatch="d1", run="run_1", task="task_abc", state="succeeded", liveness="exited"):
    """What ``worker-show --full`` answers of a dispatch, run and task."""
    return {"ok": True, "result": {
        "dispatch": {"id": dispatch, "runId": run, "taskId": task, "hostScope": {"hostId": "local"},
                     "dispatchedAt": "2026-12-20T00:00:00Z"},
        "worker": {"state": state, "worktreeId": "repo::/w/abc",
                   "startOptions": {"launch": {"requested": {"agent": "a", "model": "m"},
                                               "effective": {"agent": "a", "model": "m"}}}},
        "projection": {"liveness": {"verdict": liveness}}}}


@pytest.mark.parametrize("told, row, state", [
    (whole(), "O13", "worker_completed"),                       # the execution the receipt bound
    (whole(run="run_2"), "O08", "submitted"),                   # C23: another run under the dispatch bound
    (whole(task="task_other"), "O08", "submitted"),             # another task under it
])
def test_s1b2_13_c23_of_an_execution_the_receipt_bound_dispatch_run_and_task_are_checked(tmp_path, told, row, state):
    journal = Journal(tmp_path / "j.db")
    op = orca_op(journal, task="task_abc", run="run_1")
    asked = []
    [seen] = reconcile_operations(journal, Orca(runner=lambda args: (asked.append(args), told)[1]))
    assert (seen["row"], journal.get(op)["state"]) == (row, state)
    assert all("--full" in args for args in asked) and len(asked) == 2  # the same two readings, of the whole record
    if row == "O08":
        assert seen["reasons"][0]["code"] == "execution_identity_conflict" and "not of run_1 and task_abc" in seen["detail"]


@pytest.mark.parametrize("answer, orca_said", [
    ({"ok": False, "error": {"code": "dispatch_not_found"}}, "not_found"),
    ({"ok": False, "error": {"code": "runtime_unavailable"}}, "unavailable"),
])
def test_s1b2_13_c12_orca_that_does_not_know_or_cannot_answer_writes_nothing(tmp_path, answer, orca_said):
    journal = Journal(tmp_path / "j.db")
    op = orca_op(journal)
    [seen] = reconcile_operations(journal, Orca(runner=lambda args: answer))
    assert (seen["row"], seen["orca"], journal.get(op)["state"]) == ("O06", orca_said, "submitted")


def test_s1b2_13_the_revision_is_of_the_projection():
    one = {"dispatchId": "d1", "taskId": "t", "state": "running", "liveness": "live"}
    assert orca_reconciliation.revision(one) == orca_reconciliation.revision(dict(one))
    assert orca_reconciliation.revision(one) != orca_reconciliation.revision({**one, "liveness": "exited"})
    assert orca_reconciliation.revision(one) != orca_reconciliation.revision({**one, "state": "succeeded"})


# --- S1B2-14 · the answer is the one it was, with more -------------------------------------------------------------------

def test_s1b2_14_the_answer_keeps_its_keys_and_says_more(tmp_path):
    journal = Journal(tmp_path / "j.db")
    ended, running = orca_op(journal, "k1", "d1"), orca_op(journal, "k2", "d2", target="demo/repo#2")
    seen = by_op(reconcile_operations(journal, orca([worker("d1"), worker("d2", "running", "live")])))
    for o in seen.values():
        assert {"operation_id", "state", "dispatch_id", "orca", "attempt", "outcome", "row", "reasons", "written"} <= set(o)
    assert seen[ended]["orca"] == {"state": "succeeded", "liveness": "exited"} and seen[ended]["reconciled"] == "worker_completed"
    assert "reconciled" not in seen[running] and seen[running]["written"] is False


# --- S1B2-15 / C21 · D-R4: --dry-run decides the same and writes nothing ---------------------------------------------

def test_s1b2_15_c21_dry_run_decides_the_same_and_writes_nothing(tmp_path, capsys):
    state = tmp_path / "state"
    state.mkdir()
    path = state / "journal.db"
    journal = Journal(path)
    op = orca_op(journal)
    before = path.read_bytes()

    def run(*extra):
        runtime = OrcaRuntime(orca=orca([worker("d1")]), github=GitHub(runner=lambda args: {}))
        code = main(["--config-dir", str(tmp_path / "config"), "--state-dir", str(state), "reconcile", *extra],
                    runtimes=[runtime])
        return code, json.loads(capsys.readouterr().out)
    code, dry = run("--dry-run")
    assert code == 0 and dry["dry_run"] is True and path.read_bytes() == before
    [seen] = dry["observations"]
    assert (seen["row"], seen["would_reconcile"], seen["written"]) == ("O13", "worker_completed", False)
    assert "reconciled" not in seen
    with sqlite3.connect(path) as db:
        assert db.execute("pragma user_version").fetchone()[0] == 1
    code, wrote = run()
    [done] = wrote["observations"]
    assert code == 0 and done["row"] == seen["row"] and done["reconciled"] == seen["would_reconcile"]
    assert Journal(path).get(op)["state"] == "worker_completed"


# --- S1B2-16 / C19 · the core, with the documents' observer --------------------------------------------------------------

@pytest.mark.parametrize("shape, row, written", [
    (lambda r, n: [r, {**r, "source": "logs", "revision": "l1"}], "O13", True),
    (lambda r, n: [r, {**r, "source": "logs", "revision": f"l{n}"}], "O08", False),
    (lambda r, n: [r, {**r, "source": "logs", "revision": "l1", "worker_status": "running"}], "O10", False),
])
def test_s1b2_16_c19_two_sources_of_documents(tmp_path, shape, row, written):
    journal = Journal(tmp_path / "j.db")
    op, _ = submitted(tmp_path / "j.db")
    seen = core(journal, Observer("ended", shape=shape))[op]
    assert (seen["row"], seen["written"]) == (row, written)
    assert journal.get(op)["state"] == ("worker_completed" if written else "submitted")
    if written:
        assert last_detail(journal, op)["evidence"]["rules"] == {"sawe.reconciliation": 1}


def test_s1b2_16_the_core_knows_no_domain():
    file = ROOT / "src/sawe/reconciliation/__init__.py"
    tree = ast.parse(file.read_text())
    imported = {n.module or "" for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)} | {
        a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    assert not any(m.split(".")[0] in ("sawe_dev", "sawe_orca", "examples") for m in imported)
    tree.body = tree.body[1:]
    code = ast.unparse(tree).lower()
    for word in ("orca", "github", "dispatch_developer"):
        assert word not in code, word
    documents = (ROOT / "examples/documents/documents_demo.py").read_text()
    assert "sawe_dev" not in documents and "sawe_orca" not in documents


# --- S1B2-17 · sawe plan still writes nothing, and still abstains of what is not proven --------------------------------

def test_s1b2_17_after_reconcile_plan_writes_nothing_and_abstains(tmp_path, capsys):
    docs = Documents(tmp_path, capsys)
    path = docs.path / "state/journal.db"
    op, _ = submitted(path)
    core(Journal(path), Observer("ended"))
    assert Journal(path).get(op)["state"] == "worker_completed"
    before = path.read_bytes()
    result = docs.plan("--goal", "validated")
    assert result["status"] == "abstain" and result["steps"] == []
    assert {"code": "operation_pending", "operation": op, "state": "worker_completed"} in result["reasons"]
    assert path.read_bytes() == before


# --- S1B2-18 · E1.1: reconciled, then tracked until proven ------------------------------------------------------------

@pytest.mark.usefixtures("needs_opa_or_skip")
def test_s1b2_18_e1_reconciled_and_then_tracked_until_proven(yard):
    from test_dispatch_contracts_and_pilot import COMMITTED, told, written
    dispatch = yard.reviewed()
    code, out = yard.publish(dispatch, written())  # as in T3: the review is published while the worker runs
    assert code == 0 and out["receipt"]["outcome"] == "answered"
    yard.host.finish(dispatch, "succeeded")
    [seen] = [o for o in reconcile_operations(yard.journal, Orca(runner=yard.orca)) if o["dispatch_id"] == dispatch]
    assert seen["reconciled"] == "worker_completed" and yard.record(dispatch)["state"] == "worker_completed"
    assert told(yard.ends(dispatch)) == COMMITTED  # track judges the effect, from worker_completed


def test_e1_2_rc1_scenario_keeps_the_barrier(tmp_path):
    journal = Journal(tmp_path / "j.db")
    retried(journal)
    reconcile_operations(journal, orca([worker("d1")]))
    with pytest.raises(JournalError):
        journal.reserve(operation_key="other", capability="dispatch_developer", target=TARGET, resource=TREE)


def test_e1_3_documents_reconciled_then_tracked(tmp_path, capsys):
    docs = Documents(tmp_path, capsys)
    out = docs.run("dispatch", "report", "--profile", "documents", "--capability", "extract_structure", "--live")
    path = docs.path / "state/journal.db"
    op = out["receipt"]["operation_id"] if "operation_id" in out.get("receipt", {}) else Journal(path).pending()[0]["operation_id"]
    seen = core(Journal(path), Observer("ended", scope="report"))[op]
    assert seen["row"] == "O13" and Journal(path).get(op)["state"] == "worker_completed"
    tracked = docs.run("operation", "track", out["receipt"]["execution"], "--profile", "documents")
    assert tracked["state"] == "committed"


# --- S1B2-19 / C22 · two at once: one writes ----------------------------------------------------------------------------

def test_s1b2_19_c22_two_reconciles_at_once_write_one_end(tmp_path):
    path = tmp_path / "j.db"
    op = orca_op(Journal(path))
    barrier, answers = threading.Barrier(2, timeout=10), []

    def one():
        answers.append(reconcile_operations(Journal(path), orca([worker("d1")], on_show=lambda n: n == 2 and barrier.wait())))
    threads = [threading.Thread(target=one) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert kinds(Journal(path), op).count("worker_completed") == 1
    outcomes = sorted(a[0]["outcome"] for a in answers)
    assert outcomes in (["end_observed", "journal_changed"], ["already_ended", "end_observed"])


# --- S1B2-20 / C16 / S1B2-28 · once is enough -----------------------------------------------------------------------------

def test_s1b2_20_c16_s1b2_28_a_second_reconcile_writes_nothing_and_asks_nothing(tmp_path):
    journal, calls = Journal(tmp_path / "j.db"), []
    op = orca_op(journal)
    reconcile_operations(journal, orca([worker("d1")]))
    events, calls = journal.events(op), []
    [seen] = reconcile_operations(journal, orca([worker("d1")], calls=calls))
    assert (seen["row"], seen["outcome"], seen["written"]) == ("O03", "already_ended", False)
    assert calls == [] and journal.events(op) == events


# --- C17, C18, C20 ------------------------------------------------------------------------------------------------------

def test_c17_live_then_exited_between_the_readings_is_stale(tmp_path):
    journal = Journal(tmp_path / "j.db")
    op = orca_op(journal)
    states = iter([{"ok": True, "result": worker("d1", "running", "live")}, {"ok": True, "result": worker("d1")}])
    [seen] = reconcile_operations(journal, Orca(runner=lambda args: next(states)))
    assert (seen["row"], journal.get(op)["state"]) == ("O08", "submitted")
    assert seen["reasons"][0]["code"] == "source_stale"


def test_c18_a_terminal_operation_is_not_active(tmp_path):
    journal = Journal(tmp_path / "j.db")
    op = orca_op(journal)
    journal.mark(op, "committed")
    projected = reconciliation.project(journal, journal.get(op), None, None, unit=None, revisions=(1, 1))
    [verdict] = reconciliation.judge([projected])
    assert (verdict.row, verdict.outcome, verdict.state) == ("O01", "not_active", None)


def test_c20_a_malformed_reading_writes_nothing(tmp_path):
    journal = Journal(tmp_path / "j.db")
    op, _ = submitted(tmp_path / "j.db")
    seen = core(journal, Observer("ended", shape=lambda r, n: [{**r, "worker_status": "done"}]))[op]
    assert (seen["row"], seen["outcome"], journal.get(op)["state"]) == ("O07", "abstain", "submitted")


# --- S1B2-26 · the projection, rule by rule (P01 to P10), without CLIPS -------------------------------------------------

def _project(journal, op, first=None, second=None, revisions=(1, 1)):
    return reconciliation.project(journal, journal.get(op), first, second, unit="report", revisions=revisions)


def _reading(row, attempt, **change):
    return {**Observer("ended")(row, attempt)[0], **change}


@pytest.mark.parametrize("state, told", [("committed", "terminal"), ("failed", "terminal"), ("not_committed", "terminal"),
                                         ("abandoned", "terminal"), ("submitted", "submitted"), ("uncertain", "uncertain"),
                                         ("worker_completed", "worker_completed"), ("intended", "intended")])
def test_p01_the_state(state, told):
    assert reconciliation.state_of(state) == told


def test_p02_p03_p04_the_identity(tmp_path):
    journal = Journal(tmp_path / "j.db")
    op, _ = submitted(tmp_path / "j.db")
    assert _project(journal, op).identity == "attempt_receipt"                        # P02
    adopted = journal.adopt(operation_key="r", capability="c", target="report", dispatch_id="job-9", expectation={},
                            executor=demo.EXECUTOR, unit=UNIT)[0]["operation_id"]
    assert _project(journal, adopted).identity == "registered"                         # P03
    reserved = journal.reserve(operation_key="i", capability="c", target="other")[0]["operation_id"]
    journal.begin_attempt(reserved)
    assert _project(journal, reserved).identity == "none"                              # P04: no receipt
    assert _project(journal, reserved).missing == ("receipt", "external_execution_id")


def test_p05_the_revision(tmp_path):
    journal = Journal(tmp_path / "j.db")
    op, _ = submitted(tmp_path / "j.db")
    assert _project(journal, op, revisions=(3, 3)).revision_changed is False
    assert _project(journal, op, revisions=(3, 4)).revision_changed is True


def test_p06_the_observer(tmp_path):
    journal = Journal(tmp_path / "j.db")
    op, attempt = submitted(tmp_path / "j.db")
    row, at = journal.get(op), journal.attempts(op)[0]
    good = [_reading(row, {"attempt_id": at["attempt_id"], "number": 1})]
    assert _project(journal, op, None, None).observer == "unobserved"
    assert _project(journal, op, [], []).observer == "unobserved"
    assert _project(journal, op, [{**good[0], "worker_status": "x"}], good).observer == "invalid"
    assert _project(journal, op, good, [{**good[0], "worker_status": "running"}]).observer == "invalid"  # contradiction
    assert _project(journal, op, good, good).observer == "readings"


def test_p07_the_identity_of_a_reading(tmp_path):
    journal = Journal(tmp_path / "j.db")
    op, _ = submitted(tmp_path / "j.db")
    row, at = journal.get(op), journal.attempts(op)[0]
    good = _reading(row, {"attempt_id": at["attempt_id"], "number": 1})
    one = lambda **change: _project(journal, op, [{**good, **change}], [{**good, **change}]).sources[0].identity  # noqa: E731
    assert one() == "match" and one(attempt_number=2) == "conflict" and one(attempt_id=None) == "unknown"
    adopted = journal.adopt(operation_key="r", capability="c", target="report", dispatch_id="job-9", expectation={},
                            executor=demo.EXECUTOR, unit=UNIT)[0]["operation_id"]
    reg = _reading(journal.get(adopted), stateful_observation.REGISTERED)
    named = {**reg, "attempt_id": "at_x"}
    assert _project(journal, adopted, [reg], [reg]).sources[0].identity == "match"     # null is the identity there
    assert _project(journal, adopted, [named], [named]).sources[0].identity == "conflict"


def test_p08_p09_complete_and_current(tmp_path):
    journal = Journal(tmp_path / "j.db")
    op, _ = submitted(tmp_path / "j.db")
    row, at = journal.get(op), journal.attempts(op)[0]
    good = _reading(row, {"attempt_id": at["attempt_id"], "number": 1})
    current = lambda first, second: _project(journal, op, [first], second).sources[0].current  # noqa: E731
    assert current(good, [good]) is True
    assert current(good, [{**good, "revision": "r2"}]) is False
    assert current(good, None) is None and current(good, []) is None
    assert current({**good, "revision": None}, [{**good, "revision": None}]) is None
    partial_ = _project(journal, op, [{**good, "complete": False}], [{**good, "complete": False}]).sources[0]
    assert (partial_.complete, partial_.current) == (False, None)


def test_p10_the_facts_of_the_orca_host(tmp_path):
    journal = Journal(tmp_path / "j.db")
    followed, not_followed = orca_op(journal, "k1", "d1"), orca_op(journal, "k2", "d2", followed=False, target="demo/repo#2")
    observer = orca_reconciliation.Observer(orca([worker("d1"), worker("d2", "failed")]))
    for op in (followed, not_followed):
        observer(journal.get(op), stateful_observation.identity(journal.get(op), journal.attempts(op))[0])
    assert observer.facts(journal.get(followed), None) == [("orca-end", {"operation": followed, "followed": "true",
                                                                          "claim": "succeeded"})]
    assert observer.facts(journal.get(not_followed), None)[0][1]["claim"] == "failed"
    assert observer.facts(journal.get(not_followed), None)[0][1]["followed"] == "false"


def test_s1b2_26_the_projection_never_makes_what_cannot_be(tmp_path):
    """Neither S04 (a partial reading with a currency) nor O09 (readings, none attributed, no reason)."""
    journal = Journal(tmp_path / "j.db")
    op, _ = submitted(tmp_path / "j.db")
    row, at = journal.get(op), journal.attempts(op)[0]
    good = _reading(row, {"attempt_id": at["attempt_id"], "number": 1})
    rng = random.Random(26)
    for _ in range(300):
        first = [{**good, "complete": rng.choice((True, False)), "revision": rng.choice(("r1", None)),
                  "attempt_number": rng.choice((1, None, 2))}]
        second = rng.choice((None, [], [{**first[0], "revision": rng.choice(("r1", "r2", None))}]))
        p = _project(journal, op, first, second)
        if p.observer != "readings":
            continue
        assert p.sources
        for e in p.sources:
            assert e.complete or e.current is None


# --- S1B2-27 · what wrote it is recorded with it, and rules that fail write nothing ---------------------------------------

def test_s1b2_27_the_event_says_the_row_the_rules_and_their_digest(tmp_path):
    journal = Journal(tmp_path / "j.db")
    op = orca_op(journal)
    reconcile_operations(journal, orca([worker("d1")]))
    evidence = last_detail(journal, op)["evidence"]
    both = Rules(reconciliation.MODULE, orca_reconciliation.MODULE).conclude([], ()).trace["digest"]
    assert evidence["rules"] == {"sawe.reconciliation": 1, "sawe_orca.reconciliation": 1} and evidence["digest"] == both


def test_s1b2_27_rules_that_fail_write_nothing_of_any_operation(tmp_path, monkeypatch):
    journal = Journal(tmp_path / "j.db")
    ops = [orca_op(journal, "k1", "d1"), orca_op(journal, "k2", "d2", target="demo/repo#2")]
    conclude = Rules.conclude
    monkeypatch.setattr(Rules, "conclude", lambda self, facts, wanted, **k: conclude(self, facts, wanted, limit=1))
    seen = reconcile_operations(journal, orca([worker("d1"), worker("d2")]))
    assert {o["outcome"] for o in seen} == {"rules_failed"} and not any(o["written"] for o in seen)
    assert [journal.get(op)["state"] for op in ops] == ["submitted", "submitted"]


def test_s1b2_27_settle_writes_only_what_the_tables_write(tmp_path):
    journal = Journal(tmp_path / "j.db")
    op, _ = submitted(tmp_path / "j.db")
    p = _project(journal, op)
    rogue = reconciliation.Verdict(op, "O13", "end_observed", None, (), "committed", 1, {"rules": {}, "digest": ""})
    with pytest.raises(Exception, match="does not write"):
        reconciliation.settle(journal, rogue, p)
    assert journal.get(op)["state"] == "submitted"


# --- D-R4 · the core on a copy of the journal ----------------------------------------------------------------------------

def test_s1b2_15_the_core_on_a_copy_decides_and_writes_nothing(tmp_path):
    path = tmp_path / "j.db"
    op, _ = submitted(path)
    with closing(JournalReading(path)) as copy:
        seen = by_op(reconciliation.reconcile(copy, copy.pending(), Observer("ended"), unit_of=lambda r: r["unit_id"],
                                              dry_run=True))[op]
    assert (seen["row"], seen["would_settle"], seen["written"]) == ("O13", "worker_completed", False)
    assert Journal(path).get(op)["state"] == "submitted"


@pytest.fixture
def yard(tmp_path, capsys):
    from test_dispatch_contracts_and_pilot import Yard
    return Yard(tmp_path, capsys)


@pytest.fixture
def needs_opa_or_skip():
    import os
    import shutil
    if shutil.which("opa") is None and not os.environ.get("SAWE_REQUIRE_OPA"):
        pytest.skip("opa is not installed")



def test_s1b2_02_an_error_of_one_operation_does_not_stop_the_others(tmp_path):
    journal = Journal(tmp_path / "j.db")
    op, _ = submitted(tmp_path / "j.db")
    gone = {**journal.get(op), "operation_id": "op_gone"}  # a row the journal does not have
    seen = by_op(reconciliation.reconcile(journal, [gone, journal.get(op)], Observer("ended"),
                                          unit_of=lambda r: r["unit_id"]))
    assert seen["op_gone"]["outcome"] == "error" and seen[op]["row"] == "O13"
    assert journal.get(op)["state"] == "worker_completed"


def test_s1b2_27_a_host_that_asks_what_is_not_admitted_writes_nothing(tmp_path):
    from sawe.rules import Module
    journal = Journal(tmp_path / "j.db")
    op, _ = submitted(tmp_path / "j.db")
    rogue = tmp_path / "rules" / "rogue.clp"
    rogue.parent.mkdir()
    rogue.write_text('(defrule ask-committed (logical (end-observed (operation ?o))) => '
                     '(assert (host-settles (operation ?o) (state "committed") (row "X"))))\n')
    host = reconciliation.Host((Module("rogue", 1, rogue),))
    seen = core(journal, Observer("ended"), host=host)[op]
    assert (seen["outcome"], seen["written"], journal.get(op)["state"]) == ("impossible", False, "submitted")
    assert "worker_completed" not in kinds(journal, op)


def test_s1b2_32_a_locked_journal_in_one_operation_does_not_stop_the_others(tmp_path, monkeypatch):
    journal = Journal(tmp_path / "j.db")
    first, _ = submitted(tmp_path / "j.db")
    second, _ = submitted(tmp_path / "j.db", key="validate", capability="validate_structure", job="job-2")
    current = Journal.current

    def locked(self, op):
        if op == first:
            raise sqlite3.OperationalError("database is locked")
        return current(self, op)
    monkeypatch.setattr(Journal, "current", locked)
    seen = core(journal, Observer("ended"))
    assert seen[first]["outcome"] == "error" and "database is locked" in seen[first]["reasons"][0]["detail"]
    assert seen[second]["row"] == "O13" and journal.get(second)["state"] == "worker_completed"


def test_s1b2_32_a_locked_journal_at_the_writing_is_an_error_of_that_operation(tmp_path, monkeypatch):
    journal = Journal(tmp_path / "j.db")
    op, _ = submitted(tmp_path / "j.db")
    monkeypatch.setattr(Journal, "mark", lambda *a, **k: (_ for _ in ()).throw(sqlite3.OperationalError("database is locked")))
    seen = core(journal, Observer("ended"))[op]
    assert (seen["outcome"], seen["written"]) == ("error", False) and journal.get(op)["state"] == "submitted"


# --- S1B2-29 to S1B2-34 · R80-01 to R80-05 ------------------------------------------------------------------------------

@pytest.mark.usefixtures("needs_opa_or_skip")
def test_s1b2_29_c23_another_run_under_the_bound_dispatch_is_not_its_end_for_reconcile_nor_track(yard):
    dispatch = yard.reviewed()
    bound = json.loads(yard.record(dispatch)["expectation"])["execution"]
    yard.host.workers[dispatch]["dispatch"]["runId"] = "run_other"  # Orca tells of another run under this dispatch
    yard.host.finish(dispatch, "succeeded")
    [seen] = [o for o in reconcile_operations(yard.journal, Orca(runner=yard.orca)) if o["dispatch_id"] == dispatch]
    assert (seen["row"], seen["written"], yard.record(dispatch)["state"]) == ("O08", False, "submitted")
    assert seen["orca"] == {"state": "succeeded", "liveness": "exited"} and "run_other" in seen["detail"]
    assert seen["reasons"][0]["code"] == "execution_identity_conflict" and bound["run"] != "run_other"
    tracked = yard.track(dispatch)
    assert tracked["observation"]["worker"]["identity"] == "another_execution"  # the two agree


def test_s1b2_30_c24_a_legacy_operation_is_still_reconciled_by_its_summary(tmp_path):
    journal = Journal(tmp_path / "j.db")
    op = orca_op(journal, followed=False)
    asked, answer = [], listing([worker("d1")])
    [seen] = reconcile_operations(journal, Orca(runner=lambda args: (asked.append(args), answer(args))[1]))
    assert (seen["row"], journal.get(op)["state"]) == ("O13", "worker_completed")
    assert len(asked) == 2 and not any("--full" in args for args in asked)


def test_s1b2_31_the_revision_covers_the_run():
    one = {"dispatchId": "d1", "taskId": "t1", "run": "r1", "state": "succeeded", "liveness": "exited"}
    assert orca_reconciliation.revision(one) != orca_reconciliation.revision({**one, "run": "r2"})


@pytest.mark.usefixtures("needs_opa_or_skip")
def test_s1b2_33_without_identity_track_records_nothing_proven(yard):
    from test_dispatch_contracts_and_pilot import written
    dispatch = yard.reviewed()
    code, out = yard.publish(dispatch, written())  # attempt 1 published its review
    assert code == 0 and out["receipt"]["outcome"] == "answered"
    op = yard.record(dispatch)["operation_id"]
    journal = yard.journal
    journal.mark(op, "failed", detail="attempt 1 failed")
    journal.reopen(op, "again")
    journal.record_failure(op, journal.begin_attempt(op), "timeout after the start")
    yard.host.finish(dispatch, "succeeded")
    objective = yard.track(dispatch)["observation"]["objective"]
    assert objective["status"] == "unproven" and objective["attribution"] == "execution_unidentified"
    assert journal.get(op)["state"] == "uncertain"


def test_s1b2_34_after_reconcile_the_plan_still_says_the_effect_awaits_its_verdict(tmp_path, capsys):
    docs = Documents(tmp_path, capsys)
    path = docs.path / "state/journal.db"
    op, _ = submitted(path)
    core(Journal(path), Observer("ended"))
    assert Journal(path).get(op)["state"] == "worker_completed"
    result = docs.plan("--goal", "validated", host=demo.DocumentsHost(docs.tools(), execution_observer=Observer("ended")))
    assert any(r["code"] == "reconciliation_required" and r["operation"] == op for r in result["reasons"])
    assert result["execution_observation"][0]["state"] == "worker_completed"  # the end is recorded
