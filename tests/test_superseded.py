"""An attempt without proof is superseded by evidence (1.4.0, E1-b): AJ-04 to AJ-10, SE-01 to SE-11, in the two domains.

Each row starts from a case that supersedes and changes one fact. What the domain itself can bring about is brought about; what it
records once, and would not record otherwise, is changed in the journal. Every answer is asked of ``next``, the context and the plan,
and has to be one (AJ-10, SE-04). The rule alone, without a domain, is in ``test_supersession.py``."""
from __future__ import annotations

import json
import re
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta
from hashlib import sha256
from pathlib import Path

import pytest

from acp_fixtures import H1, H2, H3, PR, REPO
from sawe import supersession
from sawe.journal import Journal
from sawe.transitions import NOT_ACCEPTED
from sawe_dev import operations
from sawe_dev.operations import RESOLVABLE
from sawe_orca.github import GitHubError
from sawe_orca.orca import OrcaError
from test_consumers import EVERY, TRACK, codes
from test_consumers_software import Coordinated
from test_context import Room as Desk
from test_documents import demo, needs_opa
from test_managed import ISSUE, TARGET
from test_register import REGISTER
from test_register import Documents as Shelf

ROOT = Path(__file__).parents[1]
OUTCOME, PLAN = "operation_outcome_unproven", "operation_pending"


class Place:
    """Two attempts at the same: ``a`` ends and proves nothing, ``b`` proves it."""

    def change(self, operation, column, *path):
        """What the journal has of one, but for one fact: the last of ``path`` is put where the others say."""
        with closing(sqlite3.connect(self.path / "state/journal.db")) as db, db:
            if len(path) == 1:
                db.execute(f"update operations set {column}=? where operation_id=?", (path[0], operation))
                return
            told = of = json.loads(db.execute(f"select {column} from operations where operation_id=?", (operation,)).fetchone()[0])
            for name in path[:-2]:
                of = of[name]
            of[path[-2]] = path[-1]
            db.execute(f"update operations set {column}=? where operation_id=?", (json.dumps(told), operation))

    def told(self, operation, column="observation"):
        return json.loads(Journal(self.path / "state/journal.db").get(operation)[column])

    def configured(self, *where, value):
        file = self.path / f"profiles/{self.main}.json"
        profile = json.loads(file.read_text())
        of = profile["config"]
        for name in where[:-1]:
            of = of[name]
        of[where[-1]] = value
        file.write_text(json.dumps(profile))

    def dumped(self, operation=None):
        """Everything of the journal, or every row of one operation."""
        with closing(sqlite3.connect(self.path / "state/journal.db")) as db:
            return [line for line in db.iterdump() if operation is None or operation in line and "idempotency" not in line]

    def answer(self, operation):
        """(what is told of it, whether its outcome holds, whether it holds the plan, the transitions its compliance holds): the same by all."""
        found = self.run("next", self.target, "--profile", self.main)
        before = self.dumped()
        context = self.run("context", self.target, "--profile", self.main)
        plan = self.run("plan", self.target, "--profile", self.main)
        assert self.dumped() == before  # asking writes nothing (SE-03)
        said = [{k: one[k] for k in supersession.FIELDS if k in one} for one in (
            next((o for o in found["operations"] if o["operation_id"] == operation), {}),
            next(o for o in context["operations"]["items"] if o["id"] == operation))]
        assert said[0] == said[1]
        holds = self.facts(found)[OUTCOME]
        assert (OUTCOME in json.dumps([t["unmet"] for t in found["transitions"]])) is holds
        assert plan["observation_basis"]["facts"][OUTCOME]["value"] is holds
        pending = {"code": PLAN, "operation": operation, "state": "worker_completed"} in plan["reasons"]
        kept = next(o for o in plan["observation_basis"]["operations"] if o["id"] == operation)
        assert ("superseded_by" in kept) is (not pending) and kept.get("superseded_by") in (None, said[0].get("superseded_by"))
        assert (context["now"]["next"], context["now"]["next_kind"]) == (found["next"], found["next_kind"])
        return said[0], holds, pending, [t["name"] for t in found["transitions"] if NOT_ACCEPTED in t["unmet"]]

    def lets_go(self, a, b):
        assert self.answer(a) == ({"superseded_by": b, "releases": [OUTCOME, PLAN]}, False, False, [])

    def holds(self, a, *why):
        """``why``: the codes of the candidates; none if there is no candidate."""
        said, outcome, pending, _ = self.answer(a)
        assert (outcome, pending) == (True, True)
        assert [one["why"] for one in said.get("not_superseded_by", ())] == list(why) and set(said) <= {"not_superseded_by"}, said


class Documents(Place, Shelf):
    check = "executor"
    kind = "extract_structure"

    def __init__(self, path, capsys):
        super().__init__(path, capsys)
        self.declares({"coordinator": EVERY}, planning="documents.planning@1")
        self.count = 0

    @staticmethod
    def facts(found):
        return found["facts"]

    def declared(self, *checks):
        self.configured("resolved_by_substitute", value=list(checks))

    def execution(self):
        self.count += 1
        return f"made-{self.count}"

    def record(self, execution):
        return self.run("operation", "register", "report", "--profile", "documents", "--dispatch", execution, "--purpose", self.kind)["operation_id"]

    def track(self, operation):
        return self.run("operation", "track", operation, "--profile", "documents")

    def fails(self, track=True):
        """It said that it did it, and what is there is of somebody else."""
        execution = self.runs(self.kind, self.execution())
        self.runs(self.kind, "somebody")
        operation = self.record(execution)
        if track:
            assert self.track(operation)["state"] == "worker_completed"
        return operation

    def proves(self):
        operation = self.record(self.runs(self.kind, self.execution()))
        assert self.track(operation)["state"] == "committed"
        return operation

    def dated(self, operation, **dates):
        """What the record of an execution says of when it was. None takes it away."""
        file = self.document / f"executions/{self.journal.get(operation)['dispatch_id']}.json"
        told = {**json.loads(file.read_text()), **dates}
        file.write_text(json.dumps({k: v for k, v in told.items() if v is not None}))

    def log(self, operation):
        return json.loads((self.document / f"executions/{self.journal.get(operation)['dispatch_id']}.json").read_text())


class Software(Place, Coordinated, Desk):
    main, target, check = "p", TARGET, "profile"

    def __init__(self, path, capsys):
        super().__init__(path, capsys, planning="dev.review-cycle@1")
        self.count = 0
        self.kind = "implementation"

    @staticmethod
    def facts(found):
        return found["findings"]

    def declared(self, *checks):
        self.configured("operations", "resolved_by_substitute", value=list(checks))

    def starts(self, at, target=TARGET, role="developer"):
        self.count += 1
        execution = self.host.dispatch(self.count, role)
        if at:
            self.dated(execution, dispatchedAt=at)
        return self.register(execution, self.kind, target=target)["operation_id"], execution

    def fails(self, track=True, at="2026-01-02 10:00:00", **how):
        operation, execution = self.starts(at, **how)
        self.host.finish(execution)
        if track:
            assert self.track(operation)["state"] == "worker_completed"
        return operation

    def proves(self, at=None, opens=False, **how):
        operation, execution = self.starts(at, **how)
        if opens:
            self.open_pull(execution)
        self.deliver(execution)
        self.host.finish(execution)
        assert self.track(operation)["state"] == "committed"
        return operation

    def dated(self, execution, **dates):
        execution = Journal(self.path / "state/journal.db").get(execution)["dispatch_id"] if execution.startswith("op_") else execution
        self.host.workers[execution]["dispatch"].update(dates)

    @property
    def publication(self):
        return self.pull.comments[-1]


@pytest.fixture(params=[Documents, Software], ids=["documents", "software"])
def place(request, tmp_path, capsys):
    return request.param(tmp_path, capsys)


@pytest.fixture
def shelf(tmp_path, capsys):
    return Documents(tmp_path, capsys)


@pytest.fixture
def desk(tmp_path, capsys):
    return Software(tmp_path, capsys)


# --- AJ-04 · what supersedes, and one fact less ---------------------------------------------------------------------------------------

def test_aj_04_se_03_one_that_proved_the_same_later_supersedes_and_nothing_of_the_first_changes(place):
    a = place.fails()
    place.holds(a)
    before = place.dumped(a)
    b = place.proves()
    place.lets_go(a, b)
    assert place.dumped(a) == before
    item = next(o for o in place.run("context", place.target, "--profile", place.main)["operations"]["items"] if o["id"] == a)
    assert item["recorded_state"] == "worker_completed" and item["recorded"]["objective"] in ("unproven", "unmet") and item["open"] is True


def test_aj_07_se_08_nothing_is_told_of_one_that_is_still_open_or_of_none(place, monkeypatch):
    def no(*_):
        raise AssertionError("the events were read")
    monkeypatch.setattr(Journal, "events", no)
    b = place.proves()
    found = place.run("next", place.target, "--profile", place.main)
    assert not any(k in json.dumps(found) for k in supersession.FIELDS)
    a = place.fails(track=False)
    said, _, pending, _ = place_open(place, a)
    assert said == {} and pending is True and b


def place_open(place, operation):
    """The same for one that has not ended: it holds as what may still be running."""
    found = place.run("next", place.target, "--profile", place.main)
    plan = place.run("plan", place.target, "--profile", place.main)
    said = {k: v for o in found["operations"] if o["operation_id"] == operation for k, v in o.items() if k in supersession.FIELDS}
    return said, None, any(r["code"] == PLAN and r["operation"] == operation for r in plan["reasons"]), None


@pytest.mark.parametrize("state", ["intended", "submitted", "uncertain"])
def test_aj_07_one_that_has_not_ended_is_not_superseded(place, state):
    a = place.fails()
    place.proves()
    place.change(a, "state", state)
    found = place.run("next", place.target, "--profile", place.main)
    assert not any(k in o for o in found["operations"] for k in supersession.FIELDS)
    assert found["next_kind"] in ("waiting", "reconciliation") and not any(t["eligible"] for t in found["transitions"])


@pytest.mark.parametrize("path", [("worker", "status", "running"), ("worker", "status", "unknown"), ("unread", {"comments": "HTTP 502"}),
                                  ("calls", [{"call_id": "c", "unresolved": "no_receipt"}]), ("integrity", "an answer of another one")])
def test_aj_07_nor_one_whose_end_or_effect_may_still_be_told(place, path):
    a = place.fails()
    place.proves()
    place.change(a, "observation", *path)
    place.holds(a)


@pytest.mark.parametrize("column, path", [
    ("state", ("abandoned",)), ("observation", ("objective", "status", "unproven")), ("observation", ("delivery", "status", "associated")),
    ("observation", ("worker", "status", "unknown")), ("capability", ("another",)), ("unit_id", ("another",)), ("profile", ("another",))])
def test_aj_04_se_07_one_that_did_not_prove_it_or_is_of_something_else_is_not_even_named(place, column, path):
    a, b = place.fails(), place.proves()
    place.change(b, column, *path)
    place.holds(a)


def test_aj_04_what_was_delivered_on_a_revision_that_was_not_the_one_of_then(shelf, desk):
    a, b = shelf.fails(), shelf.proves()
    shelf.change(b, "observation", "snapshots", "current", "source", "0" * 64)
    shelf.holds(a, "not_current_then")
    for value in (False, None):
        a, b = desk.fails(), desk.proves()
        desk.change(b, "observation", "snapshots", "applies_to_current", value)
        desk.holds(a, "not_current_then")
        desk.change(a, "state", "abandoned")
        desk.change(b, "state", "abandoned")


def again(desk, *, base=None, mine=True, more=None, **report):
    """The real case of 1.4.0: the worker that replaces the first publishes its report, pushes again, says so in another, and ends."""
    a = desk.fails(target=f"{REPO}#{ISSUE}")
    b, execution = desk.starts(None, target=f"{REPO}#{ISSUE}")
    desk.open_pull(execution)
    desk.pull.head = H2
    desk.commits.append(H2)
    desk.host.push(execution, H2)
    for said in (report, *([] if more is None else [more])):  # ``more``: it publishes the report that it was asked for twice
        desk.pull.report("implementation-report", **said)
        desk.host.publish(execution, desk.pull)
    desk.pull.head = H3
    desk.commits.append(H3)
    if mine:
        desk.host.push(execution, H3)
        desk.pull.report("correction-report")
        desk.host.publish(execution, desk.pull)
    desk.pull.base = base or desk.pull.base
    desk.host.finish(execution)
    assert desk.track(b)["state"] == "committed"
    return a, b


def test_e3_one_that_pushed_again_after_its_report_supersedes(desk):
    a, b = again(desk)
    seen = desk.told(b)["snapshots"]
    assert (seen["delivered"], seen["applies_to_current"]) == ({"head": H3, "base": None, "source": "git"}, None)
    desk.lets_go(a, b)  # by what was recorded before: nobody has to follow it again
    desk.pull.head = H1
    desk.lets_go(a, b)  # and a new revision does not bring it back


@pytest.mark.parametrize("how", [{"base": "e" * 40}, {"mine": False}])
def test_e3_nor_if_the_base_moved_or_the_last_push_is_of_somebody_else(desk, how):
    a, _ = again(desk, **how)
    desk.holds(a, "not_current_then")


@pytest.mark.parametrize("said, why", [
    ({"more": {}}, None), ({"more": {"base": {"ref": "develop", "sha": "e" * 40}}}, "not_current_then")])
def test_r203_02_the_base_is_the_only_one_that_its_reports_say(desk, said, why):
    a, b = again(desk, **said)
    assert len(desk.told(b)["delivery"]["confirmed"]) == (2 if "more" in said else 1)
    desk.holds(a, why) if why else desk.lets_go(a, b)


def test_r203_02_a_report_that_says_no_base_tells_none(desk):
    a, b = again(desk)
    record = Journal(desk.path / "state/journal.db").get(b)
    report = desk.pull.reports[0]
    said = {"report_id": report["report_id"], "report_type": report["report_type"], "role": report["role"], "head_sha": report["head_sha"],
            "artifacts": [{"snapshot": "2999-01-01T00:00:00Z"}]}
    assert operations.current_then(record, [{**said, "content": report}]) is True
    for base in (None, {}, {"ref": "develop"}):
        assert operations.current_then(record, [{**said, "content": {**report, "base": base}}]) is None


def test_r203_01_evidence_that_is_gone_or_was_not_read_is_told_as_such(desk):
    """The base is read in the reports of now: without them it is not known, and that is not why this one does not supersede."""
    a, b = again(desk)
    said = desk.pull.comments[0]
    desk.pull.comments.remove(said)
    desk.holds(a, "evidence_contradicted")
    desk.pull.comments.insert(0, said)
    desk.lets_go(a, b)
    told, validate = desk.pull.published, desk.validate

    def failing(asked, size=100):
        if " comments(" in asked["query"]:
            raise GitHubError("HTTP 502")
        return told(asked, size)
    for name, of, value, back in (("published", desk.pull, failing, told), ("validate", desk, None, validate)):
        setattr(of, name, value)
        entry = next(o for o in desk.run("next", TARGET, "--profile", "p")["operations"] if o["operation_id"] == a)
        assert entry["not_superseded_by"] == [{"operation": b, "why": "evidence_not_read"}], name
        setattr(of, name, back)
    desk.lets_go(a, b)


def test_e3_a_head_that_is_not_known_from_git_or_of_then_is_no_answer(desk):
    a, b = again(desk)
    told = desk.told(b)["snapshots"]
    desk.change(b, "observation", "snapshots", "delivered", "source", "report")
    desk.holds(a, "not_current_then")
    desk.change(b, "observation", "snapshots", {**told, "current": None})
    desk.holds(a, "not_current_then")


@pytest.mark.parametrize("path", [("purpose", "reassessment"), ("findings", [])])
def test_aj_04_aj_09_in_software_another_purpose_or_fewer_findings(desk, path):
    a, b = desk.fails(), desk.proves()
    desk.change(a, "expectation", "findings", ["r:F1", "r:F2"])
    desk.change(b, "expectation", "findings", ["r:F1", "r:F2", "r:F3"])
    desk.lets_go(a, b)
    desk.change(b, "expectation", *path)
    desk.holds(a, "another_work" if path[0] == "purpose" else "not_covered")


def test_aj_09_part_of_the_findings_or_of_the_effects_is_not_all_of_them(desk, shelf):
    a, b = desk.fails(), desk.proves()
    desk.change(a, "expectation", "findings", ["r:F1", "r:F2"])
    desk.change(b, "expectation", "findings", ["r:F1"])
    desk.holds(a, "not_covered")
    desk.change(a, "expectation", "findings", [])
    for of in (desk, shelf):
        if of is shelf:
            a, b = shelf.fails(), shelf.proves()
        of.lets_go(a, b)
        of.change(a, "expectation", "effects", [*of.told(a, "expectation")["effects"], "findings_answered"])
        of.holds(a, "effects_not_proven")
        of.change(a, "expectation", "effects", [])
        of.holds(a, "effects_not_proven")


def test_d_se_7_in_software_what_has_a_contract_is_not_compared(desk):
    a, b = desk.fails(), desk.proves()
    contract = {"id": "dev.technical-review", "version": 1}
    desk.change(b, "expectation", "contract", contract)
    desk.holds(a, "contract_not_compared")
    desk.change(a, "expectation", "contract", contract)
    desk.holds(a, "contract_not_compared")


def test_documents_compare_the_contract_of_an_export(shelf):
    for capability in ("extract_structure", "validate_structure", "correct_structure", "validate_structure"):
        shelf.runs(capability, f"first-{capability}")
    shelf.kind = "export_document"
    a, b = shelf.fails(), shelf.record(shelf.runs("export_document", shelf.execution()))
    assert shelf.track(b)["observation"]["objective"]["status"] == "proven"
    assert shelf.track(b)["state"] == "committed"
    shelf.lets_go(a, b)
    shelf.change(a, "expectation", "contract", "version", 2)
    shelf.holds(a, "another_contract")


# --- the issue and its PR: the same work only by a link that is more than a statement -------------------------------------------------

def linked(desk):
    """An attempt on the issue, before there was a PR, and one on the PR, which somebody says is of that issue."""
    a = desk.fails(target=f"{REPO}#{ISSUE}")
    desk.run("operation", "associate", a, "--profile", "p", "--pr", str(PR))
    return a, desk.proves()


def test_aj_04_an_issue_and_its_pr_are_the_same_work_only_if_the_link_is_verified(desk):
    a, b = linked(desk)
    desk.holds(a, "another_work")  # declared
    desk.pull.closing = [ISSUE]
    desk.lets_go(a, b)
    desk.pull.closing = []
    desk.holds(a, "another_work")


def test_the_attempt_that_opened_the_pr_supersedes_the_one_before_it_on_the_issue(desk):
    a, b = desk.fails(target=f"{REPO}#{ISSUE}"), desk.proves(target=f"{REPO}#{ISSUE}", opens=True)
    desk.lets_go(a, b)


# --- AJ-05 and AJ-06 · compliance is held apart ---------------------------------------------------------------------------------------

@pytest.mark.parametrize("value", ["violated", "conditional"])
def test_aj_05_aj_06_a_check_goes_only_if_the_profile_says_so_and_the_substitute_satisfied_it(place, value):
    a, b = place.fails(), place.proves()
    place.change(a, "observation", "compliance", "checks", place.check, value)
    said, outcome, pending, held = place.answer(a)
    assert (said, outcome, pending) == ({"superseded_by": b, "releases": [OUTCOME]}, False, True) and held  # by it, and not by the lack of proof
    place.declared(place.check)
    assert place.answer(a) == ({"superseded_by": b, "releases": [OUTCOME, PLAN, place.check]}, False, False, [])
    assert place.told(a)["compliance"]["checks"][place.check] == value
    for other in ("unknown", "conditional", "violated"):
        place.change(b, "observation", "compliance", "checks", place.check, other)
        assert place.answer(a)[1:3] == (False, True) and place.answer(a)[3] == held


def test_r190_01_another_that_satisfied_what_the_first_could_not_lets_it_go(place):
    a, first = place.fails(), place.proves()
    place.change(a, "observation", "compliance", "checks", place.check, "violated")
    place.change(first, "observation", "compliance", "checks", place.check, "unknown")
    place.declared(place.check)
    assert place.answer(a)[:3] == ({"superseded_by": first, "releases": [OUTCOME]}, False, True)
    second = place.proves()
    assert place.answer(a) == ({"superseded_by": second, "releases": [OUTCOME, PLAN, place.check]}, False, False, [])
    place.declared()
    assert place.answer(a)[:3] == ({"superseded_by": first, "releases": [OUTCOME]}, False, True)


def test_r190_01_a_check_that_the_project_accepts_unknown_of_everybody_is_not_asked_of_the_substitute(desk):
    a, first, second = desk.fails(), desk.proves(), desk.proves()
    for operation, runtime in ((a, "violated"), (first, "unknown"), (second, "satisfied")):
        desk.change(operation, "observation", "compliance", "checks", "runtime", runtime)
        desk.change(operation, "observation", "compliance", "checks", "model", "unknown")
    desk.configured("operations", "compliance", "*", "model", value=["satisfied", "unknown"])
    desk.declared("runtime", "model")
    assert desk.answer(a) == ({"superseded_by": second, "releases": [OUTCOME, PLAN, "runtime"]}, False, False, [])
    desk.change(a, "observation", "compliance", "checks", "runtime", "satisfied")  # nothing holds it: the first concluded
    assert desk.answer(a) == ({"superseded_by": first, "releases": [OUTCOME, PLAN]}, False, False, [])


def test_d_se_5_one_that_proved_it_under_another_profile_is_done_again_as_asked(desk):
    a, execution = desk.starts("2026-01-02 10:00:00", role="reviewer")
    desk.deliver(execution)
    desk.host.finish(execution)
    assert desk.track(a)["state"] == "worker_completed"
    assert desk.answer(a)[:3] == ({}, False, True)
    b = desk.proves()
    assert desk.answer(a)[0] == {"superseded_by": b, "releases": []} and desk.answer(a)[2] is True and desk.answer(a)[3]
    desk.declared("profile")
    assert desk.answer(a) == ({"superseded_by": b, "releases": [PLAN, "profile"]}, False, False, [])
    item = next(o for o in desk.run("context", TARGET, "--profile", "p")["operations"]["items"] if o["id"] == a)
    assert (item["recorded"]["compliance"], item["detail"]["checks"]["profile"]) == ("non_compliant", "violated")


@pytest.mark.parametrize("value", ["profile", ["authorization"], ["permissions"], ["other"], ["CHECK", "CHECK"], [1], {"CHECK": True}])
def test_se_09_a_declaration_that_is_not_one_is_an_error_of_the_profile_whatever_there_is(place, value):
    value = json.loads(json.dumps(value).replace("CHECK", place.check))
    place.configured(*(("operations",) if place.main == "p" else ()), "resolved_by_substitute", value=value)
    for command in ("next", "context", "plan"):
        assert "resolved_by_substitute must list" in place.run(command, place.target, "--profile", place.main, code=1)["message"]


# --- AJ-08 · the order ----------------------------------------------------------------------------------------------------------------

def test_aj_08_an_older_one_does_not_supersede_whichever_was_recorded_first(shelf, desk):
    old = shelf.runs(shelf.kind, "made-0")
    a = shelf.fails()
    shelf.runs(shelf.kind, "made-0b")
    b = shelf.record(old)  # recorded after it, and of before it
    (shelf.document / "structure.json").write_text(json.dumps({
        **json.loads((shelf.document / "structure.json").read_text()), "producer": old}))
    assert shelf.track(b)["state"] == "committed"
    shelf.holds(a, "not_after")

    b = desk.proves(at="2026-01-01 10:00:00")  # recorded first, and what it delivered is of before the other began
    a = desk.fails(at=None)
    assert desk.answer(a)[0] == {"not_superseded_by": [{"operation": b, "why": "not_after"}]}


def test_aj_08_overlapping_it_is_the_end_of_the_first_that_counts(shelf):
    a, b = shelf.fails(), shelf.proves()
    began, ended = (shelf.log(b)[k] for k in ("started_at", "ended_at"))
    shelf.dated(a, started_at=began - 5, ended_at=ended)  # the first ended while the second was at work
    shelf.lets_go(a, b)
    shelf.dated(a, started_at=(began + ended) / 2, ended_at=ended)  # and began while it was
    shelf.lets_go(a, b)
    shelf.dated(a, started_at=began - 5, ended_at=ended + 3600)  # but it ended after the proof was judged
    shelf.holds(a, "end_known_after_the_proof")


@pytest.mark.parametrize("dates, why", [({"started_at": None}, "order_unknown"), ({"started_at": "yesterday"}, "order_unknown"),
                                        ({"ended_at": "today"}, "order_unknown"), ({"ended_at": 5}, "order_unknown"),
                                        ({"started_at": 10**400}, "order_unknown"), ({"ended_at": 10**400}, "order_unknown"), ({"ended_at": None}, None)])
def test_aj_08_a_date_that_is_not_there_or_is_none_is_not_known(shelf, dates, why):
    a, b = shelf.fails(), shelf.proves()
    shelf.dated(a, **dates)
    shelf.lets_go(a, b) if why is None else shelf.holds(a, why)  # without the end of the executor, it is when the journal knew


def test_d_se_4_a_record_without_dates_is_still_the_record_of_an_execution(shelf):
    a, b = shelf.fails(), shelf.record(shelf.runs(shelf.kind, "made-9"))
    shelf.dated(b, started_at=None, ended_at=None)
    assert shelf.track(b)["state"] == "committed"
    shelf.holds(a, "order_unknown")
    log = shelf.log(shelf.proves())
    assert log["started_at"] <= log["ended_at"]


def test_aj_08_one_followed_only_after_the_other_concluded(shelf, desk):
    a, b = shelf.fails(track=False), None
    b = shelf.proves()
    shelf.track(a)
    shelf.lets_go(a, b)  # its record says when it ended

    a, b = desk.fails(track=False), desk.proves()
    desk.track(a)
    desk.holds(a, "end_known_after_the_proof")  # nobody dated its end, and the journal knew it late


@pytest.mark.parametrize("completed, why", [("2026-01-02T11:00:00Z", None), ("2026-01-02 11:00:00", None), (None, "end_known_after_the_proof"),
                                            ("2999-01-01T00:00:00Z", "end_known_after_the_proof"), ("soon", "order_unknown"),
                                            (7, "order_unknown"), ("2026-01-02T09:00:00Z", "order_unknown")])
def test_d_se_4_the_end_that_orca_dates_is_the_one_that_counts(desk, completed, why):
    a, b = desk.fails(track=False), desk.proves()
    desk.dated(a, completedAt=completed)
    desk.asked = []
    desk.track(a)
    assert [one[:2] for one in desk.asked] == [("orchestration", "worker-show")]  # and nothing more is asked of Orca for it
    assert ("ended_at" in desk.told(a)["worker"]) is (completed is not None)
    desk.lets_go(a, b) if why is None else desk.holds(a, why)


def test_d_se_4_the_date_of_an_end_is_kept_while_orca_does_not_answer_and_no_longer(desk):
    a = desk.fails(track=False)
    execution = Journal(desk.path / "state/journal.db").get(a)["dispatch_id"]
    desk.dated(a, completedAt="2026-01-02T11:00:00Z")
    desk.track(a)
    dated = desk.told(a)["worker"]["ended_at"]
    desk.broken["orca"] = OrcaError("timeout")
    desk.track(a)
    assert desk.told(a)["worker"]["ended_at"] == dated
    del desk.broken["orca"]
    desk.change(a, "state", "worker_completed")  # it was settled as failed
    desk.host.workers[execution]["projection"]["liveness"]["verdict"] = "live"
    desk.track(a)
    assert "ended_at" not in desk.told(a)["worker"]


def test_aj_08_seen_running_again_its_end_is_the_new_one(desk):
    a = desk.fails()
    execution = Journal(desk.path / "state/journal.db").get(a)["dispatch_id"]
    b = desk.proves()
    desk.lets_go(a, b)
    desk.host.workers[execution]["projection"]["liveness"]["verdict"] = "live"
    desk.track(a)
    desk.holds(a)
    desk.host.finish(execution)
    desk.track(a)
    desk.holds(a, "end_known_after_the_proof")


def test_aj_08_in_software_a_delivery_within_a_minute_of_the_beginning_is_not_later(desk):
    a, b = desk.fails(), desk.proves()
    published = datetime.fromisoformat(desk.publication["createdAt"].replace("Z", "+00:00")).timestamp()
    desk.change(b, "expectation", "started_at", published - 7200)  # it began before the first
    desk.change(a, "expectation", "started_at", published - 61)
    desk.lets_go(a, b)
    desk.change(a, "expectation", "started_at", published - 60)
    desk.holds(a, "not_after")


def test_aj_08_of_several_deliveries_it_is_the_first_that_tells_when(desk):
    a = desk.fails()
    b, execution = desk.starts(None)
    desk.deliver(execution)
    desk.deliver(execution)
    desk.host.finish(execution)
    assert desk.track(b)["state"] == "committed" and len(desk.told(b)["delivery"]["confirmed"]) == 2
    now = datetime.fromisoformat(desk.publication["createdAt"].replace("Z", "+00:00"))
    desk.pull.comments[0]["createdAt"] = (now - timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M:%SZ")
    desk.change(b, "expectation", "started_at", now.timestamp() - 7200)
    desk.change(a, "expectation", "started_at", now.timestamp() - 300)  # between the two
    desk.holds(a, "not_after")


# --- SE-A · the evidence of now -------------------------------------------------------------------------------------------------------

def test_se_a_a_publication_that_is_edited_or_taken_away_supersedes_nothing_until_it_is_back(desk):
    a, b = desk.fails(), desk.proves()
    said = dict(desk.publication)
    for change, why in (({"includesCreatedEdit": True}, "evidence_contradicted"), ({"body": said["body"] + "."}, "evidence_contradicted"),
                        ({"includesCreatedEdit": None}, "evidence_not_read")):
        desk.publication.update(change)
        desk.holds(a, why)
        desk.publication.update(said)
        desk.lets_go(a, b)
    desk.pull.comments.remove(desk.publication)
    desk.holds(a, "evidence_contradicted")
    desk.pull.comments.append(said)
    desk.lets_go(a, b)


def reviewed(desk, publishes=True):
    """An assessment that the worker published as a review, as whoever is dispatched for one does."""
    operation, execution = desk.starts(None if publishes else "2026-01-02 10:00:00", role="reviewer")
    if publishes:
        desk.pull.report("technical-review")
        desk.host.publish(execution, desk.pull)
    desk.host.finish(execution)
    assert desk.track(operation)["state"] == ("committed" if publishes else "worker_completed")
    return operation


def test_ce_05_a_review_that_was_dismissed_supersedes_nothing_until_it_is_back(desk):
    """D-CE-1: evidence that is contested does not stand, and what was published was published all the same."""
    desk.kind = "technical_review"
    a, b = reviewed(desk, publishes=False), reviewed(desk)
    review = desk.pull.reviews[-1]
    was, recorded = review["state"], desk.dumped(b)
    for state in ("APPROVED", "CHANGES_REQUESTED", "COMMENTED"):
        review["state"] = state
        desk.lets_go(a, b)
    review["state"] = "DISMISSED"
    desk.holds(a, "evidence_contradicted")
    assert desk.track(b)["state"] == "committed" and desk.dumped(b) == recorded
    desk.pull.head = H3  # a new revision neither brings the first back nor makes this one stand
    desk.holds(a, "evidence_contradicted")
    review["state"] = was
    desk.lets_go(a, b)


def test_ce_05_what_was_dismissed_before_it_was_followed_is_still_what_was_published(desk):
    """The operation did what it was asked for, and its evidence does not stand for another."""
    desk.kind = "technical_review"
    a = reviewed(desk, publishes=False)
    operation, execution = desk.starts(None, role="reviewer")
    desk.pull.report("technical-review")
    desk.host.publish(execution, desk.pull)
    desk.host.finish(execution)
    desk.pull.reviews[-1]["state"] = "DISMISSED"
    assert desk.track(operation)["state"] == "committed"
    desk.holds(a, "evidence_contradicted")


@pytest.mark.parametrize("unknown", [{"includesCreatedEdit": None}, {"commit": None}])
def test_ce_05_a_dismissal_is_seen_also_when_the_rest_of_the_review_is_not_known(desk, unknown):
    """R191-05: what is not known of it would be ``evidence_not_read``; that it was dismissed is known."""
    desk.kind = "technical_review"
    a, _ = reviewed(desk, publishes=False), reviewed(desk)
    review = desk.pull.reviews[-1]
    review.update(unknown)
    desk.holds(a, "evidence_not_read")
    review["state"] = "DISMISSED"
    desk.holds(a, "evidence_contradicted")


def test_ce_05_a_dismissal_is_seen_also_when_nobody_judged_the_report(desk):
    """R192-01."""
    desk.kind = "technical_review"
    a, b = reviewed(desk, publishes=False), reviewed(desk)
    desk.validate = None
    entry = next(o for o in desk.run("next", TARGET, "--profile", "p")["operations"] if o["operation_id"] == a)
    assert entry["not_superseded_by"] == [{"operation": b, "why": "evidence_not_read"}]
    desk.pull.reviews[-1]["state"] = "DISMISSED"
    entry = next(o for o in desk.run("next", TARGET, "--profile", "p")["operations"] if o["operation_id"] == a)
    assert entry["not_superseded_by"] == [{"operation": b, "why": "evidence_contradicted"}]


def twice(desk, b, first):
    """The report that proved it, published once more, with a proof of each; ``first``: whether the new one comes first."""
    one = desk.pull.reviews[-1]
    desk.pull.post(one["body"], "review")
    twin = desk.pull.reviews[-1]
    twin.update({k: v for k, v in one.items() if k not in ("id", "fullDatabaseId", "url")})
    proof, = desk.told(b)["delivery"]["proofs"]
    other = {**proof, "publication": {**proof["publication"], "number": int(twin["id"].partition("_")[2]), "node": twin["id"]}}
    desk.change(b, "observation", "delivery", "proofs", [proof, other][::-1 if first else 1])
    return twin


@pytest.mark.parametrize("first", [0, 1])
def test_ce_05_one_dismissed_proof_is_enough_whichever_comes_first(desk, first):
    """R191-05: the same report was published twice, both prove it, and only one was dismissed."""
    desk.kind = "technical_review"
    a, b = reviewed(desk, publishes=False), reviewed(desk)
    twin = twice(desk, b, first)
    desk.lets_go(a, b)
    twin["state"] = "DISMISSED"
    desk.holds(a, "evidence_contradicted")


@pytest.mark.parametrize("text", ["No report here.", ""])
@pytest.mark.parametrize("first", [0, 1])
def test_ce_05_a_dismissal_is_seen_also_when_the_text_is_no_report_any_more(desk, first, text):
    """R192-04: what was contested is the publication, whatever is read in it now; the other copy does not stand for it."""
    desk.kind = "technical_review"
    a, b = reviewed(desk, publishes=False), reviewed(desk)
    twin = twice(desk, b, first)
    twin.update(body=text, includesCreatedEdit=True)
    desk.lets_go(a, b)  # the one that was edited proves nothing now, and nobody contested the other
    twin["state"] = "DISMISSED"
    desk.holds(a, "evidence_contradicted")
    twin["state"] = "COMMENTED"
    desk.lets_go(a, b)


@pytest.mark.parametrize("state, why", [("PENDING", "evidence_contradicted"), (None, "evidence_not_read"), ("NEW", "evidence_not_read")])
def test_ce_05_a_review_that_nobody_sees_or_in_a_state_that_is_not_known(desk, state, why):
    desk.kind = "technical_review"
    a, _ = reviewed(desk, publishes=False), reviewed(desk)
    desk.pull.reviews[-1]["state"] = state
    desk.holds(a, why)


@pytest.mark.parametrize("channel", ["comments", "reviews"])
def test_se_a_what_was_not_all_read_says_nothing_of_the_evidence(desk, channel):
    a, b = desk.fails(), desk.proves()
    told = desk.pull.published

    def failing(asked, size=100):
        if f" {channel}(" in asked["query"]:
            raise GitHubError("HTTP 502")
        return told(asked, size)
    desk.pull.published = failing
    entry = next(o for o in desk.run("next", TARGET, "--profile", "p")["operations"] if o["operation_id"] == a)
    assert entry["not_superseded_by"] == [{"operation": b, "why": "evidence_not_read"}]
    desk.pull.published = told
    desk.lets_go(a, b)


def test_se_a_a_report_that_is_there_and_nobody_judged_is_not_a_contradiction(desk):
    a, b = desk.fails(), desk.proves()
    desk.validate = None
    entry = next(o for o in desk.run("next", TARGET, "--profile", "p")["operations"] if o["operation_id"] == a)
    assert entry["not_superseded_by"] == [{"operation": b, "why": "evidence_not_read"}]


def test_se_a_what_was_proven_on_another_pr_is_not_told_by_this_one(desk):
    a, b = desk.fails(), desk.proves()
    desk.change(b, "observation", "delivery", "proofs", 0, "publication", "pr", PR + 1)
    desk.holds(a, "evidence_not_read")


def test_se_a_an_artifact_that_was_changed_or_is_gone_supersedes_nothing_until_it_is_back(shelf):
    a, b = shelf.fails(), shelf.proves()
    file = shelf.document / "structure.json"
    said = file.read_text()
    told = json.loads(said)
    for content, why in ((json.dumps({**told, "blocks": []}), "evidence_contradicted"), (None, "evidence_contradicted"),
                         ("not one", "evidence_not_read"), (json.dumps({**told, "producer": None}), "evidence_contradicted"),
                         (json.dumps({**told, "producer": "nobody"}), "evidence_contradicted"),
                         (json.dumps({**told, "producer": "../structure"}), "evidence_contradicted"),
                         (json.dumps({**told, "producer": "a\0b"}), "evidence_contradicted"),
                         (json.dumps({**told, "producer": "a" * 5000}), "evidence_not_read")):
        file.unlink() if content is None else file.write_text(content)
        entry = next(o for o in shelf.next()["operations"] if o["operation_id"] == a)
        assert entry.get("not_superseded_by") == [{"operation": b, "why": why}], (content, entry)
        assert shelf.next()["facts"][OUTCOME] is True
        for command in ("context", "plan"):
            shelf.run(command, "report", "--profile", "documents")
        file.write_text(said)
        shelf.lets_go(a, b)
    shelf.runs("extract_structure", "later")  # another execution did it again: nothing of the second is denied
    shelf.lets_go(a, b)


def test_r190_03_what_says_it_is_of_another_execution_is_so_only_by_the_receipt_of_this_content(shelf):
    a, b = shelf.fails(), shelf.proves()
    file, record = shelf.document / "structure.json", shelf.document / "executions/other.json"
    row = shelf.dumped(a)
    file.write_text(json.dumps({**json.loads(file.read_text()), "blocks": [], "producer": "other"}))
    receipt = {"artifact": "structure", "producer": "other", "revision": sha256(file.read_bytes()).hexdigest()}
    log = {"execution": "other", "outcome": "succeeded", "wrote": receipt}
    for told, why in ((None, "evidence_contradicted"), ({"execution": "other", "outcome": "failed"}, "evidence_contradicted"),
                      *(({**log, "wrote": {**receipt, **wrong}}, "evidence_contradicted") for wrong in (
                          {"artifact": "validation"}, {"producer": b}, {"revision": "0" * 64}, {"revision": None})),
                      ({**log, "wrote": {}}, "evidence_contradicted"),
                      ({"execution": "other", "outcome": None}, "evidence_not_read"),  # it may not have ended
                      ({"execution": "other", "outcome": "succeeded"}, "evidence_not_read"),
                      ({**log, "execution": "another"}, "evidence_not_read"), ([], "evidence_not_read")):
        record.unlink(missing_ok=True) if told is None else record.write_text(json.dumps(told))
        shelf.holds(a, why)
        record.write_text(json.dumps(log))  # and one that did write it, that nobody registered
        shelf.lets_go(a, b)
    assert shelf.dumped(a) == row


@pytest.mark.parametrize("which", ["first", "second", "later"])
@pytest.mark.parametrize("change, code", [(lambda f: f.write_text(json.dumps({**json.loads(f.read_text()), "ended_at": 9e9})), "source_stale"),
                                          (lambda f: f.unlink(), "source_stale"), (lambda f: (f.unlink(), f.mkdir()), "freshness_unknown")])
def test_r190_05_a_record_that_changed_while_it_was_planned_is_no_basis(shelf, monkeypatch, which, change, code):
    a, b = shelf.fails(), shelf.proves()
    shelf.runs(shelf.kind, "later")
    execution = "later" if which == "later" else shelf.journal.get({"first": a, "second": b}[which])["dispatch_id"]
    names = {f"execution:{one}" for one in ("later", *(shelf.journal.get(o)["dispatch_id"] for o in (a, b)))}
    plan = shelf.run("plan", "report", "--profile", "documents")
    basis = plan["observation_basis"]
    assert {s["id"] for s in basis["sources"] if s["id"].startswith("execution:")} == names
    assert all(s["current"] is True and s["revision"] for s in basis["sources"])
    assert set(basis["facts"][OUTCOME]["sources"]) == {"journal", "structure", *names}
    assert basis["facts"]["conflicting_operation_pending"]["sources"] == ["journal"]
    assert "consulted" not in shelf.next()

    real = demo.DocumentsHost._state

    def moved(*args):
        found = real(*args)
        change(shelf.document / f"executions/{execution}.json")
        return found
    monkeypatch.setattr(demo.DocumentsHost, "_state", moved)
    plan = shelf.run("plan", "report", "--profile", "documents")
    assert plan["status"] == "abstain" and [(r["code"], r["source"]) for r in plan["reasons"] if "source" in r] == [(code, f"execution:{execution}")]


def test_r190_05_no_record_is_read_if_there_is_nothing_to_tell(shelf, monkeypatch):
    shelf.fails()
    read, real = [], demo._execution
    monkeypatch.setattr(demo, "_execution", lambda *args: read.append(args) or real(*args))
    basis = shelf.run("plan", "report", "--profile", "documents")["observation_basis"]
    assert read == [] and [s["id"] for s in basis["sources"]] == ["source", "structure", "validation", "export", "journal"]


def test_se_a_a_new_revision_does_not_bring_it_back(shelf, desk):
    a, b = shelf.fails(), shelf.proves()
    (shelf.document / "source.txt").write_text("# Another\n")
    shelf.lets_go(a, b)
    a, b = desk.fails(), desk.proves()
    desk.pull.head = H3
    desk.lets_go(a, b)
    assert H1 != H3


# --- one answer, from one calculation (AJ-10, SE-04) ----------------------------------------------------------------------------------

def test_se_04_it_is_calculated_once_for_each_reading(place, monkeypatch):
    a, b = place.fails(), place.proves()
    asked, real = [], supersession.superseded
    monkeypatch.setattr(supersession, "superseded", lambda *args, **how: asked.append(1) or real(*args, **how))
    for command, readings in (("next", 1), ("context", 1), ("plan", 2 if place.main == "p" else 1)):  # GitHub is read again by the plan
        asked.clear()
        place.run(command, place.target, "--profile", place.main)
        assert len(asked) == readings, command
    place.lets_go(a, b)


def test_nobody_is_told_to_give_an_operation_up(desk):
    """D-CE-9: nothing in SAWE gives one up any more, so it does not suggest it, whether another one superseded it or not."""
    decisions = lambda: [d["decision"] for d in desk.run("context", TARGET, "--profile", "p")["decisions"]]  # noqa: E731
    desk.fails()
    assert "abandon_operation" not in decisions()
    desk.proves()
    assert "abandon_operation" not in decisions()


def test_the_compact_answer_of_next_tells_it_too(desk):
    a = desk.fails()
    assert not set(desk.next("--compact")["followed"][a]) & set(supersession.FIELDS)
    b = desk.proves()
    assert desk.next("--compact")["followed"][a]["superseded_by"] == b


# --- by name --------------------------------------------------------------------------------------------------------------------------

@needs_opa
def test_se_01_se_06_se_07_by_name_it_is_recorded_and_told_and_nothing_of_another_profile_is(place):
    a = place.fails(track=False)
    execution = place.runs(place.kind, place.execution()) if place.main == "documents" else None
    if execution is None:
        place.count += 1
        execution = place.host.dispatch(place.count, "developer")
    code, out = place.call(REGISTER, {"target": place.target, "dispatch": execution, "purpose": place.kind})
    assert code == 0, out
    b = out["result"]["operation_id"]
    if place.main == "p":
        place.deliver(execution)
        place.host.finish(execution)
    code, out = place.call(TRACK, {"operation": b})
    assert (code, out["result"]["state"]) == (0, "committed"), (codes(out), out)

    def seen():
        items = place.call("workflow.context@1", {"target": place.target})[1]["result"]["operations"]["items"]
        return {k: v for k, v in next(o for o in items if o["id"] == a).items() if k in supersession.FIELDS}
    assert place.call(TRACK, {"operation": a})[0] == 0
    if place.main == "p":  # it was followed too late: the code is told, and nothing is withheld
        assert seen() == {"not_superseded_by": [{"operation": b, "why": "end_known_after_the_proof"}]}
        place.dated(a, completedAt="2026-01-02T11:00:00Z")
        assert place.call(TRACK, {"operation": a})[0] == 0
    assert seen() == {"superseded_by": b, "releases": [OUTCOME, PLAN]}
    place.change(b, "profile", "another")
    assert seen() == {}
    place.change(a, "profile", "another")
    assert seen() == {} and b not in json.dumps(seen())


def test_se_06_every_code_is_one_that_the_skill_explains():
    skill = (ROOT / "integration/SKILL.md").read_text(encoding="utf-8")
    assert {code for code in supersession.REASONS if f"`{code}`" not in skill} == set()
    assert re.search(r"track[^.]*before", skill, re.I)


def test_what_a_profile_may_declare_is_what_does_not_belong_to_one_execution():
    assert RESOLVABLE == ("profile", "runtime", "model") and demo.CHECKS == ("executor",)
