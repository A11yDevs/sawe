"""S-1b1: what a host's observer reads of a recorded execution, in the shadow plan (S1B-01..S1B-14).

Operations are recorded through the journal's own transitions, as a host would record them.
The observers are fixtures installed in code: they read a fake external state of the
identity they are given, and count what they are asked. Nothing runs or is written.
"""
from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from acp_fixtures import REPO, PR
from sawe import stateful_observation
from sawe.journal import Journal, JournalReading
from sawe.planning import PlanningError
from sawe.work_unit import ResourceRef
from test_planning import Documents, Software, demo, files, needs_opa
from test_planning_basis import moving, reassessment, during_second_reading, units_unit

UNIT = (demo.DOMAIN, "report")


class Observer:
    """Reads, for the identity it is given, what a fake executor says; ``shape(reading, call)`` changes it."""

    def __init__(self, status="running", result="unknown", *, scope="report", shape=None):
        self.status, self.result, self.scope, self.shape, self.calls = status, result, scope, shape, []

    def __call__(self, row, attempt):
        self.calls.append((row["operation_id"], attempt["attempt_id"]))
        reading = {"source": "jobs", "revision": f"job:{row['dispatch_id']}:{self.status}", "scope": self.scope,
                   "complete": True, "operation_id": row["operation_id"], "attempt_id": attempt["attempt_id"],
                   "attempt_number": attempt["number"], "executor": row["executor"],
                   "external_execution_id": row["dispatch_id"], "worker_status": self.status,
                   "result_status": self.result, "evidence_refs": [f"job:{row['dispatch_id']}"]}
        return self.shape(reading, len(self.calls)) if self.shape else [reading]


def submitted(path, key="extract", *, capability="extract_structure", target="report", unit=UNIT, job="job-1",
              executor=demo.EXECUTOR, resource=None):
    """An operation started and received by its executor: an attempt, its receipt and the job id."""
    journal = Journal(path)
    row = journal.reserve(operation_key=key, capability=capability, target=target, unit=unit, executor=executor,
                          resource=resource)[0]
    attempt = journal.begin_attempt(row["operation_id"])
    journal.record_receipt(row["operation_id"], attempt, {"execution": job}, dispatch_id=job)
    return row["operation_id"], attempt


def recorded(path):
    """What is recorded under ``path``: SQLite's own -shm and -wal, which a read-only reader may create, aside."""
    return {k: v for k, v in files(path).items() if not k.endswith(("-shm", "-wal"))}


def observed_plan(docs, observer, *extra):
    return docs.plan("--goal", "validated", *extra, host=demo.DocumentsHost(docs.tools(), execution_observer=observer))


def bare(result):
    return {k: v for k, v in result.items() if k != "execution_observation"}


def held(result, code):
    return [r for r in result["reasons"] if r["code"] == code]


@pytest.fixture
def docs(tmp_path, capsys):
    return Documents(tmp_path, capsys)


def journal_of(docs):
    return docs.path / "state/journal.db"


# --- S1B-01, 02, 05: a recorded execution, running or ended, still holds the plan ---

def test_s1b_01_running_job_holds_the_plan_and_starts_nothing(docs):
    op, attempt = submitted(journal_of(docs))
    before = recorded(docs.path)
    observer = Observer("running")
    result = observed_plan(docs, observer)
    assert result["status"] == "abstain" and result["steps"] == []
    assert {"code": "execution_running", "operation": op, "attempt": 1, "worker_status": "running"} in result["reasons"]
    assert {"code": "operation_pending", "operation": op, "state": "submitted"} in result["reasons"]
    [summary] = result["execution_observation"]
    assert summary["status"] == "wait" and summary["external_execution_id"] == "job-1"
    assert summary["sources"] == [{"id": "jobs", "revision": "job:job-1:running", "complete": True, "current": True,
                                   "worker_status": "running", "result_status": "unknown"}]
    assert observer.calls == [(op, attempt)] * 2  # once at the start, once at the end of the window
    assert recorded(docs.path) == before and docs.calls == []  # S1B-14: nothing written, nothing executed


@pytest.mark.parametrize("state", ["submitted", "worker_completed"])
def test_s1b_02_ended_with_success_is_not_a_proven_effect(docs, state):
    op, _ = submitted(journal_of(docs))
    if state == "worker_completed":
        Journal(journal_of(docs)).mark(op, "worker_completed")
    without = docs.plan("--goal", "validated")
    result = observed_plan(docs, Observer("ended", "known"))
    assert result["status"] == "abstain" and result["steps"] == []
    assert {"code": "reconciliation_required", "operation": op, "attempt": 1, "result_status": "known"} in result["reasons"]
    assert result["execution_observation"][0]["status"] == "reconcile"
    # What the files say is what it was: the worker's word is not a fact of the plan.
    assert result["observation"] == without["observation"]
    assert result["observation_basis"] == without["observation_basis"]


def test_s1b_05_after_a_restart_the_same_attempt_is_asked_and_nothing_is_committed(docs):
    op, attempt = submitted(journal_of(docs))
    Journal(journal_of(docs)).mark(op, "uncertain")  # the host lost track after the receipt
    answers = []
    for _ in range(2):  # each run is a new host, over the journal as it is
        observer = Observer("ended", "known")
        answers.append(observed_plan(docs, observer))
        assert {a for _, a in observer.calls} == {attempt}
    assert answers[0] == answers[1]
    assert {"code": "reconciliation_required", "operation": op, "attempt": 1, "result_status": "known"} in answers[0]["reasons"]
    assert {"code": "operation_uncertain", "operation": op, "attempt": 1} in answers[0]["reasons"]
    journal = JournalReading(journal_of(docs))
    assert journal.get(op)["state"] == "uncertain" and [a["number"] for a in journal.attempts(op)] == [1]


# --- S1B-03: a committed operation with its proven verdict, as before ---

def test_s1b_03_committed_with_its_verdict_is_planned_as_before_and_not_observed(docs):
    docs.dispatch("extract_structure")
    without = docs.plan("--goal", "validated", "--pddl")
    observer = Observer("ended", "known")
    result = observed_plan(docs, observer, "--pddl")
    assert bare(result) == without and result["execution_observation"] == []
    assert result["status"] == "plan_found" and result["steps"][0]["action"] == "validate"
    assert observer.calls == []  # it ended for good: its effect was judged where effects are


# --- S1B-04: a timeout after the start, without a receipt ---

def test_s1b_04_timeout_without_an_identity_abstains_and_asks_nobody(docs):
    journal = Journal(journal_of(docs))
    row = journal.reserve(operation_key="extract", capability="extract_structure", target="report", unit=UNIT,
                          executor=demo.EXECUTOR)[0]
    attempt = journal.begin_attempt(row["operation_id"])
    journal.record_failure(row["operation_id"], attempt, "timeout after the call started")
    before = recorded(docs.path)
    observer = Observer("ended", "known")
    result = observed_plan(docs, observer)
    assert result["status"] == "abstain" and result["steps"] == []
    assert {"code": "execution_identity_unknown", "operation": row["operation_id"], "attempt": 1,
            "missing": ["receipt", "external_execution_id"]} in result["reasons"]
    assert {"code": "operation_uncertain", "operation": row["operation_id"], "attempt": 1} in result["reasons"]
    assert result["execution_observation"][0]["status"] == "identity_unknown"
    assert observer.calls == []  # nothing to look it up by: nothing is chosen by time or by capability
    assert recorded(docs.path) == before and docs.calls == []
    assert [a["number"] for a in JournalReading(journal_of(docs)).attempts(row["operation_id"])] == [1]


# --- S1B-06: a reading of another identity ---

def older_attempt(path):
    """An operation whose first attempt failed and was reopened: the second one is the current one."""
    journal = Journal(path)
    row = journal.reserve(operation_key="extract", capability="extract_structure", target="report", unit=UNIT,
                          executor=demo.EXECUTOR)[0]
    op = row["operation_id"]
    first = journal.begin_attempt(op)
    journal.record_receipt(op, first, {"execution": "job-1"}, dispatch_id="job-1")
    journal.mark(op, "failed")
    journal.reopen(op, "proven not executed")
    second = journal.begin_attempt(op)
    journal.record_receipt(op, second, {"execution": "job-2"}, dispatch_id="job-2")
    return op, first, second


@pytest.mark.parametrize("change, fields", [
    # The executor reuses the job id: only the attempt says the answer is of the first one.
    (lambda r, first: {**r, "attempt_id": first, "attempt_number": 1}, ["attempt_id", "attempt_number"]),
    (lambda r, first: {**r, "external_execution_id": "job-9"}, ["external_execution_id"]),
    (lambda r, first: {**r, "executor": "another-executor"}, ["executor"]),
    (lambda r, first: {**r, "scope": "another-document"}, ["scope"]),
    (lambda r, first: {**r, "operation_id": "op_other"}, ["operation_id"]),
])
def test_s1b_06_a_reading_of_another_identity_is_a_conflict(docs, change, fields):
    op, first, second = older_attempt(journal_of(docs))
    observer = Observer("ended", "known", shape=lambda r, _: [change(r, first)])
    result = observed_plan(docs, observer)
    assert result["status"] == "abstain" and result["steps"] == []
    assert held(result, "execution_identity_conflict") == [
        {"code": "execution_identity_conflict", "operation": op, "source": "jobs", "fields": fields}]
    assert not held(result, "reconciliation_required")  # nothing of it is attributed to this attempt
    assert {a for _, a in observer.calls} == {second}


# --- R78-01: the external id is of the current attempt only once that attempt has its receipt ---

def reopened(path):
    """job-1 received for a1, a1 failed and reopened: the operation keeps job-1, of a1."""
    journal = Journal(path)
    row = journal.reserve(operation_key="extract", capability="extract_structure", target="report", unit=UNIT,
                          executor=demo.EXECUTOR)[0]
    op = row["operation_id"]
    first = journal.begin_attempt(op)
    journal.record_receipt(op, first, {"execution": "job-1"}, dispatch_id="job-1")
    journal.mark(op, "failed")
    journal.reopen(op, "proven not executed")
    return op, first


def test_r78_kernel_an_id_kept_from_an_earlier_attempt_identifies_nothing(tmp_path):
    path = tmp_path / "journal.db"
    op, first = reopened(path)
    journal = Journal(path)
    assert stateful_observation.identity(journal.get(op), journal.attempts(op)) == (None, ["receipt"])  # reopened
    second = journal.begin_attempt(op)
    row = journal.get(op)
    assert row["dispatch_id"] == "job-1" and row["attempt"] == 2  # the operation still says job-1
    assert stateful_observation.identity(row, journal.attempts(op)) == (None, ["receipt"])
    journal.record_receipt(op, second, {"execution": "job-2"}, dispatch_id="job-2")
    attempt, missing = stateful_observation.identity(journal.get(op), journal.attempts(op))
    assert missing == [] and attempt["attempt_id"] == second and journal.get(op)["dispatch_id"] == "job-2"


@pytest.mark.parametrize("timeout", [False, True])
def test_r78_a_b_an_attempt_without_its_receipt_is_not_observed_by_the_earlier_id(docs, timeout):
    op, _ = reopened(journal_of(docs))
    journal = Journal(journal_of(docs))
    second = journal.begin_attempt(op)
    if timeout:  # R78-B: the call started, and no receipt came
        journal.record_failure(op, second, "timeout before the receipt")
    before = recorded(docs.path)
    observer = Observer("ended", "known")
    result = observed_plan(docs, observer)
    assert observer.calls == []
    assert result["status"] == "abstain" and result["steps"] == []
    assert {"code": "execution_identity_unknown", "operation": op, "attempt": 2, "missing": ["receipt"]} in result["reasons"]
    [summary] = result["execution_observation"]
    assert summary["external_execution_id"] is None and summary["status"] == "identity_unknown"
    assert "job-1" not in str(result["execution_observation"])
    if timeout:
        assert {"code": "operation_uncertain", "operation": op, "attempt": 2} in result["reasons"]
    assert recorded(docs.path) == before and docs.calls == []
    assert [a["number"] for a in JournalReading(journal_of(docs)).attempts(op)] == [1, 2]  # no attempt of its own


def test_r78_c_the_receipt_of_the_current_attempt_is_what_is_observed(docs):
    op, first = reopened(journal_of(docs))
    journal = Journal(journal_of(docs))
    second = journal.begin_attempt(op)
    journal.record_receipt(op, second, {"execution": "job-2"}, dispatch_id="job-2")
    asked = []
    observer = Observer("running", shape=lambda r, n: (asked.append(r["external_execution_id"]), [r])[1])
    result = observed_plan(docs, observer)
    assert observer.calls == [(op, second)] * 2 and asked == ["job-2", "job-2"]
    assert result["execution_observation"][0]["external_execution_id"] == "job-2"
    assert {"code": "execution_running", "operation": op, "attempt": 2, "worker_status": "running"} in result["reasons"]
    assert result["status"] == "abstain" and result["steps"] == []
    attempts = JournalReading(journal_of(docs)).attempts(op)
    assert [(a["attempt_id"], a["number"]) for a in attempts] == [(first, 1), (second, 2)] and "job-1" in attempts[0]["receipt"]


# --- S1B-07: partial, unrevised, unreadable, or not read again ---

def failing_at(call):
    def shape(reading, n):
        if n == call:
            raise OSError("the executor did not answer")
        return [reading]
    return shape


@pytest.mark.parametrize("shape, code", [
    (lambda r, n: [{**r, "complete": False}], "execution_incomplete"),
    (lambda r, n: [{**r, "revision": None}], "freshness_unknown"),
    (failing_at(2), "freshness_unknown"),  # the recheck failed
    (failing_at(1), "execution_unobserved"),
    (lambda r, n: [], "execution_unobserved"),
])
def test_s1b_07_what_cannot_be_told_current_abstains_and_stays_unknown(docs, shape, code):
    op, _ = submitted(journal_of(docs))
    without = docs.plan("--goal", "validated")
    result = observed_plan(docs, Observer("ended", "known", shape=shape))
    assert result["status"] == "abstain" and result["steps"] == []
    assert any(r["code"] == code and r["operation"] == op for r in result["reasons"]), result["reasons"]
    assert not held(result, "reconciliation_required")
    assert all(s["current"] is not True for s in result["execution_observation"][0]["sources"])
    assert result["observation"] == without["observation"]  # None stays None, False stays False


# --- S1B-08: what changes during the query ---

def test_s1b_08_the_execution_changed_between_the_two_readings(docs):
    op, _ = submitted(journal_of(docs))
    shape = lambda r, n: [r if n == 1 else {**r, "revision": "job:job-1:ended", "worker_status": "ended"}]  # noqa: E731
    result = observed_plan(docs, Observer("running", shape=shape))
    assert result["status"] == "abstain" and result["steps"] == []
    assert {"code": "source_stale", "operation": op, "source": "jobs", "revision": "job:job-1:running"} in result["reasons"]
    assert result["execution_observation"][0]["sources"][0]["current"] is False


def test_s1b_08_an_attempt_recorded_differently_during_the_query_is_stale(docs):
    op, attempt = submitted(journal_of(docs))

    def rewrite():  # another writer, on the attempt only: its operation row does not change
        with closing(sqlite3.connect(journal_of(docs))) as connection, connection:
            connection.execute("update attempts set detail='seen by another host' where attempt_id=?", (attempt,))
    before = JournalReading(journal_of(docs)).get(op)
    host = moving(docs, rewrite)
    host.execution_observer = Observer("running")
    result = docs.plan("--goal", "validated", host=host)
    assert JournalReading(journal_of(docs)).get(op) == before
    journal = next(s for s in result["observation_basis"]["sources"] if s["id"] == "journal")
    assert journal["current"] is False and result["status"] == "abstain" and result["steps"] == []
    assert any(r["code"] == "source_stale" and r["source"] == "journal" for r in result["reasons"])


def test_s1b_08_the_worker_ending_on_the_journal_during_the_query_is_stale(docs):
    op, _ = submitted(journal_of(docs))
    host = moving(docs, lambda: Journal(journal_of(docs)).mark(op, "worker_completed"))
    host.execution_observer = Observer("running")
    result = docs.plan("--goal", "validated", host=host)
    assert any(r["code"] == "source_stale" and r["source"] == "journal" for r in result["reasons"])
    assert result["steps"] == []


# --- S1B-09: sources that contradict themselves, or each other ---

@pytest.mark.parametrize("shape", [
    lambda r, n: [r, {**r, "worker_status": "ended"}],  # one source, one revision, two things
    lambda r, n: [r if n == 1 else {**r, "worker_status": "ended"}],  # the same revision, read again, says another
])
def test_s1b_09_one_source_at_one_revision_saying_two_things_is_invalid(docs, shape):
    submitted(journal_of(docs))
    result = observed_plan(docs, Observer("running", shape=shape))
    assert result["status"] == "invalid_model" and result["steps"] == [] and "execution_observation" not in result
    assert result["reasons"][0]["code"] == "contradiction"


def test_s1b_09_independent_sources_that_disagree_need_reconciliation(docs):
    op, _ = submitted(journal_of(docs))
    shape = lambda r, n: [r, {**r, "source": "queue", "revision": "q1", "worker_status": "ended"}]  # noqa: E731
    result = observed_plan(docs, Observer("running", shape=shape))
    assert result["status"] == "abstain" and result["steps"] == []
    assert {"code": "executions_disagree", "operation": op, "sources": ["jobs", "queue"]} in result["reasons"]
    assert result["execution_observation"][0]["status"] == "reconcile"


# --- S1B-10: an extraction whose findings vary ---

def test_s1b_10_findings_stay_unknown_until_the_report_is_read(docs):
    docs.dispatch("extract_structure")
    op, _ = submitted(journal_of(docs), "validate", capability="validate_structure", job="ocr-7")
    result = observed_plan(docs, Observer("ended", "known"))
    assert result["observation"]["facts"]["findings_open"] is None
    assert result["observation"]["facts"]["validated"] is False
    assert result["observation_basis"]["facts"]["findings_open"]["value"] is None
    assert result["status"] == "abstain" and result["steps"] == []
    assert {"code": "reconciliation_required", "operation": op, "attempt": 1, "result_status": "known"} in result["reasons"]


# --- S1B-11: a resource whose lease looks expired ---

def test_s1b_11_a_resource_is_not_free_without_proof_of_its_release(docs):
    resource = ResourceRef(demo.NAMESPACE, "document", "report")
    op, _ = submitted(journal_of(docs), resource=resource)
    with closing(sqlite3.connect(journal_of(docs))) as connection, connection:  # recorded long ago
        connection.execute("update operations set updated_at=0, created_at=0 where operation_id=?", (op,))
    result = observed_plan(docs, Observer("unknown"))
    [summary] = result["execution_observation"]
    assert summary["resource"] == {"id": JournalReading(journal_of(docs)).get(op)["resource"], "released": None}
    assert result["status"] == "abstain" and result["steps"] == []
    assert {"code": "execution_unknown", "operation": op} in result["reasons"]
    assert {"code": "operation_pending", "operation": op, "state": "submitted"} in result["reasons"]


# --- S1B-12, 13: another Work Unit, and no observer ---

def test_s1b_12_an_operation_of_another_unit_is_not_observed_and_changes_nothing(docs):
    submitted(journal_of(docs), "other", target="another-document", unit=(demo.DOMAIN, "another-document"))
    without = docs.plan("--goal", "validated", "--pddl")
    observer = Observer("running")
    result = observed_plan(docs, observer, "--pddl")
    assert observer.calls == [] and result["execution_observation"] == []
    assert bare(result) == without and result["status"] == "plan_found"


@pytest.mark.parametrize("goal", ["validated", "accessible_export"])
def test_s1b_13_without_an_observer_the_answer_is_that_of_s1a(docs, goal):
    result = docs.plan("--goal", goal, "--pddl")
    assert "execution_observation" not in result
    observer = Observer("running")
    with_one = observed_plan(docs, observer, "--pddl") if goal == "validated" else docs.plan(
        "--goal", goal, "--pddl", host=demo.DocumentsHost(docs.tools(), execution_observer=observer))
    assert bare(with_one) == result and with_one["execution_observation"] == [] and observer.calls == []


# --- the software host ---

class Observed(Software):
    def __init__(self, path, capsys, pull, observer):
        super().__init__(path, capsys, pull)
        self.observer = observer

    def runtime(self):
        runtime = super().runtime()
        runtime.execution_observer = self.observer
        return runtime


def software_unit():
    from sawe_dev import DOMAIN, units
    return DOMAIN, units.unit_id(REPO, pr=PR)


@needs_opa
@pytest.mark.parametrize("status, code", [("running", "execution_running"), ("ended", "reconciliation_required")])
def test_s1b_01_02_software_review_dispatched_and_not_judged_holds_the_plan(tmp_path, capsys, status, code):
    pull = reassessment()
    observer = Observer(status, "known" if status == "ended" else "unknown", scope=software_unit()[1])
    software = Observed(tmp_path, capsys, pull, observer)
    path = tmp_path / "state/journal.db"
    Journal(path).register_unit(units_unit(software))
    op, attempt = submitted(path, "review", capability="dispatch_reviewer", target=f"{REPO}#{PR}",
                            unit=software_unit(), job="orca-dispatch-1", executor="orca")
    before = path.read_bytes()
    result = software.plan("--pddl")
    assert result["status"] == "abstain" and result["steps"] == []
    assert any(r["code"] == code and r["operation"] == op for r in result["reasons"])
    assert result["execution_observation"][0]["external_execution_id"] == "orca-dispatch-1"
    assert observer.calls == [(op, attempt)] * 2
    assert path.read_bytes() == before and software.orca == []


@needs_opa
def test_s1b_08_software_attempt_rewritten_while_github_is_read_again(tmp_path, capsys):
    pull = reassessment()
    software = Observed(tmp_path, capsys, pull, Observer("running", scope=software_unit()[1]))
    path = tmp_path / "state/journal.db"
    Journal(path).register_unit(units_unit(software))
    op, attempt = submitted(path, "review", capability="dispatch_reviewer", target=f"{REPO}#{PR}",
                            unit=software_unit(), job="orca-dispatch-1", executor="orca")

    def rewrite():
        with closing(sqlite3.connect(path)) as connection, connection:
            connection.execute("update attempts set detail='seen by another host' where attempt_id=?", (attempt,))
    during_second_reading(pull, rewrite)
    result = software.plan()
    by_id = {s["id"]: s["current"] for s in result["observation_basis"]["sources"]}
    assert by_id["journal"] is False and by_id["github.revision"] is True
    assert result["status"] == "abstain" and result["steps"] == []


@needs_opa
def test_s1b_13_software_without_an_operation_the_observer_changes_nothing(tmp_path, capsys):
    pull = reassessment()
    plain = Software(tmp_path / "a", capsys, pull)
    (tmp_path / "a").mkdir(exist_ok=True)
    observer = Observer("running")
    observed = Observed(tmp_path / "b", capsys, pull, observer)
    first = plain.plan("--pddl")
    second = observed.plan("--pddl")
    assert "execution_observation" not in first and second["execution_observation"] == [] and observer.calls == []
    assert bare(second) == first and first["status"] == "plan_found"
    assert first["steps"][0]["action"] == "request_reassessment"


# --- the kernel ---

def test_s1b_14_the_kernel_knows_no_domain():
    import ast
    tree = ast.parse(Path(stateful_observation.__file__).read_text())
    imported = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)} | {
        a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    assert imported <= {"__future__", "dataclasses", "types", "typing", None, "journal", "planning"}
    tree.body = tree.body[1:]  # the docstring says what it does not know
    code = ast.unparse(tree).lower()
    for name in ("orca", "github", "review", "document", "toolbox", "acessilia", "pdf"):
        assert name not in code, name


def test_s1b_kernel_a_malformed_reading_is_refused_saying_where():
    with pytest.raises(PlanningError) as raised:
        stateful_observation.execution({"source": "jobs", "revision": "r", "complete": True,
                                        "worker_status": "finished", "result_status": "unknown"}, "x")
    assert (raised.value.code, raised.value.path) == ("worker_status", "x.worker_status")
    with pytest.raises(PlanningError) as raised:
        stateful_observation.execution({"source": "jobs", "revision": "r", "complete": True, "worker_status": "ended",
                                        "result_status": "known", "payload": "raw"}, "x")
    assert raised.value.code == "unknown_key"


def test_s1b_kernel_malformed_observer_output_is_invalid_model(docs):
    submitted(journal_of(docs))
    result = observed_plan(docs, Observer("running", shape=lambda r, n: [{**r, "attempt_number": 0}]))
    assert result["status"] == "invalid_model" and result["steps"] == []
    assert (result["reasons"][0]["code"], result["reasons"][0]["path"]) == ("type", "execution.%s.first[0].attempt_number" % (
        JournalReading(journal_of(docs)).pending()[0]["operation_id"]))


# --- S1B2-07 (S-1b2, D-R2): a registered operation is observed by the external id it was registered with ---

def test_s1b2_07_a_registered_operation_is_observed_in_the_plan(docs):
    journal = Journal(journal_of(docs))
    op = journal.adopt(operation_key="registered", capability="extract_structure", target="report", dispatch_id="job-7",
                       expectation={}, executor=demo.EXECUTOR, unit=UNIT)[0]["operation_id"]
    observer = Observer("running")
    result = observed_plan(docs, observer)
    [summary] = result["execution_observation"]
    # Before D-R2 it was ``identity_unknown`` (no attempt), and nobody was asked.
    assert summary["status"] == "wait" and summary["external_execution_id"] == "job-7" and summary["attempt"] == 0
    assert observer.calls == [(op, None)] * 2
    assert not [r for r in result["reasons"] if r["code"] == "execution_identity_unknown"]
    assert result["status"] == "abstain" and result["steps"] == []
    named = observed_plan(docs, Observer("running", shape=lambda r, n: [{**r, "attempt_id": "at_x"}]))
    assert {"code": "execution_identity_conflict", "operation": op, "source": "jobs", "fields": ["attempt_id"]} in named["reasons"]
