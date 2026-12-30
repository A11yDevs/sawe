"""What a consumer records by name of the domain of software (SEP-0006, E1-a; SEP-0004, E3a): what ``dev.follow`` admits, the revision
that is expected, and what is read. GitHub, Orca and the agents are simulated; no worker is started."""
from __future__ import annotations

import json
import shutil
import sqlite3
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace

import pytest

from acp_fixtures import BASE, H1, H2, PR, REPO
from orca_fixtures import worker, workers_answer
from sawe import capabilities
from sawe.consumers import CAPABILITIES, LOCAL
from sawe.journal import StaleError
from sawe.machine import ADMITTED, REFUSED, UNKNOWN
from sawe.qualification import APPROVED, Table, compare
from sawe.mediation import Prepared
from sawe_orca import dispatch_pilot
from sawe_orca.opencode import OpenCode
from sawe_orca.orca import Orca
from sawe_orca.pi import Pi
from sawe_orca.runtime import FOLLOW, OrcaRuntime
from test_dispatch_contracts_and_pilot import AGENT, SELECTOR, TASK
from test_consumers import EVERY, TRACK, codes
from test_documents import needs_opa
from test_acquisition import Hall
from test_failure_text import begun, breaks, graphql, text, unmarked  # noqa: F401
from test_managed import ISSUE, MODEL, TARGET, Desk
from test_review_receipt import Press
from test_software_guided_step import GuidedYard

POLICY = Path(__file__).parent / "fixtures/domains/orca-pilot/policies/consumer.rego"


class Coordinated:
    """What a consumer asks of the desk. It is a runtime of its own each time, as every invocation is."""

    def composed(self, kind=OrcaRuntime):
        self.host.save_pi()
        return kind(**self.transports(), validator=lambda report: True,
                    runtimes={"opencode": OpenCode(runner=self.host.opencode), "pi": Pi(self.host.pi)})

    def declares(self, consumers):
        """The profile gives each consumer these capabilities."""
        file = self.path / "profiles/p.json"
        told = json.loads(file.read_text())
        told["config"].setdefault("operations", {})["consumers"] = {n: {"capabilities": list(c)} for n, c in consumers.items()}
        file.write_text(json.dumps(told))

    def call(self, name, value=None, *, runtime=None, allows=EVERY, execute=None, consumer="coordinator", profile="p"):
        """(how the process ends, its answer). What records is asked to be executed, unless it is said that it is not."""
        if allows is not None:
            self.declares({"coordinator": allows})
        folder = self.path / "domains/d/policies"
        if not (folder / POLICY.name).exists():
            folder.mkdir(exist_ok=True)
            shutil.copy(POLICY, folder)
        execute = CAPABILITIES[name].kind == LOCAL if execute is None and name in CAPABILITIES else execute
        code = capabilities.main(["--profile", profile, *(["--consumer", consumer] if consumer else []), *(["--mode", "execute"] if execute else []),
                                  name, json.dumps(value or {})], runtimes=[runtime or self.composed()], config_dir=self.path,
                                 state_dir=self.path / "state")
        out, self.err = self.capsys.readouterr()
        return code, json.loads(out)

    def dump(self):
        with closing(sqlite3.connect(self.path / "state/journal.db")) as db:
            return "\n".join(db.iterdump())


class Table_(Coordinated, Desk):
    """A desk whose Orca also lists its workers, which ``status`` asks for."""

    def transports(self):
        def orca(args):
            if args[1:3] != ["orchestration", "worker-list"]:
                return self.host.orca(args)
            return workers_answer(args, [worker(d, w["worker"]["state"], w["projection"]["liveness"]["verdict"], w["dispatch"]["taskId"])
                                         for d, w in self.host.workers.items()])
        return {**super().transports(), "orca": Orca(runner=orca)}


class Review(Coordinated, Press):
    pass


class Open(Coordinated, Hall):
    """Its operations are without a contract, so what they owe is no matter."""


class Pilot(Coordinated, GuidedYard):
    pass


@pytest.fixture
def desk(tmp_path, capsys):
    return Table_(tmp_path, capsys)


@pytest.fixture
def review(tmp_path, capsys):
    return Review(tmp_path, capsys)


# --- D-E3A-4 and E3A-11 · what the machine admits, and what is read for it -----------------------------------------------------

STATES = ("intended", "submitted", "worker_completed", "uncertain")
CONTRACT = Table({"state": STATES, "owes": (True, False), "worker": ("running", "succeeded", "failed", "cancelled", "unknown"),
                  "pr": ("same", "moved", "not read")}, [
    {"id": "R1", "when": {"state": ["intended", "uncertain"]}, "track": ADMITTED, "reconcile": ADMITTED},
    {"id": "R2", "when": {"state": ["submitted", "worker_completed"], "owes": [False]}, "track": ADMITTED, "reconcile": ADMITTED},
    {"id": "R3", "when": {"state": ["submitted"], "owes": [True], "worker": ["running"]}, "track": REFUSED, "reconcile": REFUSED},
    {"id": "R4", "when": {"state": ["submitted"], "owes": [True], "worker": ["succeeded"], "pr": ["same"]}, "track": REFUSED, "reconcile": REFUSED},
    {"id": "R5", "when": {"state": ["submitted"], "owes": [True], "worker": ["succeeded"], "pr": ["moved"]}, "track": ADMITTED, "reconcile": REFUSED},
    {"id": "R6", "when": {"state": ["submitted"], "owes": [True], "worker": ["succeeded"], "pr": ["not read"]}, "track": UNKNOWN, "reconcile": REFUSED},
    {"id": "R7", "when": {"state": ["submitted"], "owes": [True], "worker": ["failed", "cancelled"]}, "track": ADMITTED, "reconcile": ADMITTED},
    {"id": "R8", "when": {"state": ["submitted"], "owes": [True], "worker": ["unknown"]}, "track": UNKNOWN, "reconcile": UNKNOWN},
    {"id": "R9", "when": {"state": ["worker_completed"], "owes": [True]}, "track": REFUSED, "reconcile": REFUSED}])


def test_e3a_11_a_record_is_of_what_the_specification_says_in_every_case():
    assert CONTRACT.check().status == APPROVED
    expected, observed = [], []
    for case in CONTRACT.combinations():
        for event in ("track", "reconcile"):
            runtime, read = OrcaRuntime(orca=object(), github=object()), []
            runtime._worker_told = lambda *_: read.append("worker") or case["worker"]
            runtime._publication = lambda *_: read.append("publication") or {"possible": {"same": True, "moved": False}.get(case["pr"])}
            record = {"operation_id": "o", "state": case["state"], "expectation": json.dumps({"writes": False, "contract": {"id": "c"}})}
            journal = SimpleNamespace(get=lambda _: record, calls=lambda _: [] if case["owes"] else [{"unsent": None}])
            said = runtime.record_machine.decide(case["state"], event, runtime.record_facts(journal, None, record, event))
            looks = case["owes"] and case["state"] == "submitted"  # nothing that does not change the answer is read
            reads = ["worker"] * looks + ["publication"] * (looks and event == "track" and case["worker"] == "succeeded")
            expected.append(([*case.values(), event], [CONTRACT.row(case)[event], reads]))
            observed.append(([*case.values(), event], [said.kind, read]))
    report = compare(expected, observed)
    assert report.status == APPROVED and report.counts["cases"] == 240, report.violations[:3]


def test_e3a_11_who_answers_by_name_is_not_who_guides():
    assert OrcaRuntime.record_machine is FOLLOW is dispatch_pilot.FOLLOW and FOLLOW.name == "dev.follow@2"
    assert not getattr(OrcaRuntime, "supports_guided", False) and not hasattr(OrcaRuntime, "guided_operations")
    assert "associate" not in dispatch_pilot._EVENTS.values()  # ``step`` never tells it


def test_e3a_12_to_associate_is_admitted_in_every_state_that_is_not_the_end():
    runtime = OrcaRuntime(orca=object(), github=object())
    assert runtime.record_facts(None, None, {"operation_id": "o", "state": "submitted"}, "associate") == {}  # and nothing is read
    assert {s for s in FOLLOW.states if FOLLOW.decide(s, "associate", {}).kind == ADMITTED} == set(STATES) == {*FOLLOW.states} - {*FOLLOW.terminal}


@needs_opa
def test_e3a_11_a_review_that_owes_its_publication_is_left_to_a_person(review):
    dispatch = review.starts()
    before = review.dump()
    code, out = review.call(TRACK, {"operation": dispatch})
    assert (code, codes(out), out["details"]) == (2, ["NOT_ADMITTED"], {"unmet": ["owes_publication", "worker"], "state": "submitted"})
    review.host.finish(dispatch)
    for name in (TRACK, "workflow.reconcile@1"):
        assert codes(review.call(name, {"operation": dispatch})[1]) == ["NOT_ADMITTED"]
    assert review.dump() == before
    review.pull.head = H2  # its report is of another revision: nothing is waited for
    code, out = review.call(TRACK, {"operation": dispatch})
    assert (code, out["result"]["state"]) == (0, "worker_completed"), out


# --- E3A-07, E3A-08 and D-E3A-7 · the three that record -----------------------------------------------------------------------

@needs_opa
def test_e3a_08_the_pr_it_created_is_recorded_first_and_then_it_is_judged_again(desk, monkeypatch):
    dispatch = desk.host.dispatch(1, "developer")
    desk.register(dispatch, target=f"{REPO}#{ISSUE}")
    desk.open_pull(dispatch)
    desk.deliver(dispatch)
    desk.host.finish(dispatch)
    looks, facts = [], OrcaRuntime.record_facts
    monkeypatch.setattr(OrcaRuntime, "record_facts", lambda self, journal, profile, record, event: looks.append(
        journal.current(record["operation_id"])[1]) or facts(self, journal, profile, record, event))
    code, out = desk.call(TRACK, {"operation": dispatch})
    assert (code, out["result"]["state"], out["result"]["observation"]["pr"], out["result"]["observation"]["association"]) == (
        0, "committed", PR, "created_by_operation")
    assert len(looks) == 2 and looks[0] < looks[1]
    kinds = [e["kind"] for e in desk.run("operation", "show", dispatch)["events"]]
    assert kinds.count("associated") == 1 and kinds.index("associated") < kinds.index("observed")


@needs_opa
def test_e3a_08_what_changed_after_the_first_record_is_not_passed_over(desk, monkeypatch):
    dispatch = desk.host.dispatch(1, "developer")
    operation = desk.register(dispatch, target=f"{REPO}#{ISSUE}")["operation_id"]
    desk.open_pull(dispatch)
    looks = []

    def facts(self, journal, profile, record, event):
        looks.append(event)
        return {"owes_publication": len(looks) > 1, "worker": "running" if len(looks) > 1 else None}
    monkeypatch.setattr(OrcaRuntime, "record_facts", facts)
    code, out = desk.call(TRACK, {"operation": dispatch})
    assert (code, codes(out), out["details"]["prepared"]) == (2, ["NOT_ADMITTED"], True)
    kinds = [e["kind"] for e in desk.run("operation", "show", operation)["events"]]
    assert "associated" in kinds and "observed" not in kinds


@needs_opa
def test_e3a_07_each_one_is_on_the_revision_that_was_judged_or_on_none(desk):
    from sawe.journal import Journal
    from sawe.profile import load_profile
    dispatch = desk.host.dispatch(1, "developer")
    operation = desk.register(dispatch, target=f"{REPO}#{ISSUE}")["operation_id"]
    desk.host.finish(dispatch)
    runtime, journal, profile = desk.composed(), Journal(desk.path / "state/journal.db"), load_profile(desk.path / "profiles/p.json")
    record, revision = journal.current(operation)
    acts = {"track": lambda at: runtime.track(journal, profile, record, revision=at),
            "associate": lambda at: runtime.associate(journal, profile, record, PR, revision=at),
            "reconcile": lambda at: runtime.reconcile(journal, operation=operation, revision=at)}
    before = desk.dump()
    for name, act in acts.items():
        for other in (revision - 1, revision + 1):
            with pytest.raises(StaleError):
                act(other)
        assert desk.dump() == before, name
    real = desk.host.orca

    def meanwhile(args):  # somebody records between what was judged and what is written
        desk.host.orca = real
        journal.record_observation(operation, {"by": "another"})
        return real(args)
    for name in ("track", "reconcile"):
        desk.host.orca = meanwhile
        runtime, now = desk.composed(), journal.current(operation)[1]
        with pytest.raises(StaleError):
            acts[name](now)
        assert journal.get(operation)["state"] == "submitted" and json.loads(journal.get(operation)["observation"]) == {"by": "another"}
        journal.record_observation(operation, {"by": name})
    desk.host.orca = real
    runtime = desk.composed()
    found, = acts["reconcile"](journal.current(operation)[1])
    assert found["written"] is True and journal.get(operation)["state"] == "worker_completed"


@needs_opa
@pytest.mark.parametrize("last", [False, True], ids=["before it reads", "as it writes"])
def test_e3a_07_what_was_recorded_after_the_judgement_makes_reconcile_be_judged_again(desk, monkeypatch, last):
    from sawe import reconciliation
    from sawe.journal import Journal
    dispatch = desk.host.dispatch(1, "reviewer")
    operation = desk.register(dispatch, "technical_review")["operation_id"]
    desk.host.finish(dispatch)
    looks, facts, waiting = [], OrcaRuntime.record_facts, [1]
    monkeypatch.setattr(OrcaRuntime, "record_facts", lambda self, journal, profile, record, event: looks.append(
        journal.current(operation)[1]) or facts(self, journal, profile, record, event))
    where, name = (reconciliation, "settle") if last else (OrcaRuntime, "reconcile")
    real = getattr(where, name)

    def meanwhile(*args, **given):
        if waiting:
            waiting.pop()
            Journal(desk.path / "state/journal.db").record_observation(operation, {"by": "another"})
        return real(*args, **given)
    monkeypatch.setattr(where, name, meanwhile)
    code, out = desk.call("workflow.reconcile@1", {"operation": dispatch})
    assert (code, out["result"]["observations"][0]["written"]) == (0, True), out
    assert len(looks) == 2 and looks[0] < looks[1]


@needs_opa
def test_e3a_07_what_ended_after_the_judgement_is_not_told_as_reconciled(desk, monkeypatch):
    from sawe.journal import Journal
    dispatch = desk.host.dispatch(1, "reviewer")
    operation = desk.register(dispatch, "technical_review")["operation_id"]
    desk.host.finish(dispatch)
    real, asked = OrcaRuntime.reconcile, []

    def meanwhile(self, journal, **given):
        asked.append(given)
        Journal(desk.path / "state/journal.db").record_observation(operation, {"by": "another"}, states=("worker_completed", "committed"))
        return real(self, journal, **given)
    monkeypatch.setattr(OrcaRuntime, "reconcile", meanwhile)
    code, out = desk.call("workflow.reconcile@1", {"operation": dispatch})
    assert (code, out["status"], codes(out), out["details"]["state"]) == (2, "refused", ["NOT_ADMITTED"], "committed"), out
    assert len(asked) == 1 and "result" not in out


def test_e3a_07_a_first_record_that_was_there_already_is_no_first_record(desk):
    """The PR is known by then: ``track`` with a revision goes on, and tells no ``Prepared``."""
    from sawe.journal import Journal
    from sawe.profile import load_profile
    dispatch = desk.host.dispatch(1, "developer")
    operation = desk.register(dispatch, target=f"{REPO}#{ISSUE}")["operation_id"]
    desk.open_pull(dispatch)
    journal, profile = Journal(desk.path / "state/journal.db"), load_profile(desk.path / "profiles/p.json")
    with pytest.raises(Prepared):
        desk.composed().track(journal, profile, journal.get(operation), revision=journal.current(operation)[1])
    assert desk.composed().track(journal, profile, journal.get(operation), revision=journal.current(operation)[1])["observation"]["pr"] == PR


@needs_opa
def test_e3a_12_to_associate_by_name(desk):
    dispatch = desk.host.dispatch(1, "developer")
    operation = desk.register(dispatch, target=f"{REPO}#{ISSUE}")["operation_id"]
    code, out = desk.call("workflow.associate@1", {"operation": dispatch, "pr": PR})
    assert (code, out["result"]["unit_id"], out["result"]["pr"]) == (0, f"{REPO}#{ISSUE}", PR)
    assert codes(desk.call("workflow.associate@1", {"operation": dispatch})[1]) == ["INVALID_INPUT"]
    with closing(sqlite3.connect(desk.path / "state/journal.db")) as db, db:
        db.execute("update operations set state='committed' where operation_id=?", (operation,))
    before = desk.dump()
    assert codes(desk.call("workflow.associate@1", {"operation": dispatch, "pr": PR})[1]) == ["NOT_ADMITTED"] and desk.dump() == before


@needs_opa
def test_e3a_07_to_reconcile_is_of_one_operation_of_the_profile(desk):
    profiles = desk.path / "profiles"
    other = json.loads((profiles / "p.json").read_text())
    (profiles / "q.json").write_text(json.dumps({**other, "name": "q"}))
    mine, second = desk.host.dispatch(1, "reviewer"), desk.host.dispatch(2, "reviewer")
    ids = [desk.register(d, "technical_review")["operation_id"] for d in (mine, second)]
    third = desk.host.dispatch(3, "reviewer")
    ids.append(desk.run("operation", "register", TARGET, "--profile", "q", "--dispatch", third, "--purpose", "technical_review")["operation_id"])
    for dispatch in (mine, second, third):
        desk.host.finish(dispatch)
    before = desk.dump()
    code, out = desk.call("workflow.reconcile.preview@1", {"operation": mine})
    assert (code, out["result"]["dry_run"]) == (0, True)
    assert [o["operation_id"] for o in out["result"]["observations"]] == ids[:1] and desk.dump() == before
    for name, which in (("workflow.reconcile@1", third), ("workflow.reconcile.preview@1", third), ("workflow.reconcile@1", "none")):
        assert codes(desk.call(name, {"operation": which})[1]) == ["UNKNOWN_OPERATION"]
    result = desk.call("workflow.status@1")[1]["result"]
    assert [r["operation_id"] for r in result["pending"]] == ids[:2] and result["pending_elsewhere"] == 1 and desk.dump() == before
    code, out = desk.call("workflow.reconcile@1", {"operation": mine})
    assert code == 0 and [o["operation_id"] for o in out["result"]["observations"]] == ids[:1]
    states = {r["operation_id"]: r["state"] for r in desk.run("status")["pending"]}
    assert [states[i] for i in ids] == ["worker_completed", "submitted", "submitted"]


# --- E3A-16, E3A-17 and E3A-04 · what has no operation, texts of others, and queries ------------------------------------------

@needs_opa
def test_e3a_16_to_register_reads_the_authorization_that_is_always_read(desk):
    dispatch = desk.host.dispatch(1, "developer")
    execution = {"task": "task_000000000001", "worktree": desk.host.workers[dispatch]["worker"]["worktreeId"]}
    desk.authorize(execution, bound=("pr", PR))
    (desk.path / "a.json").rename(desk.path / "pilot.json")
    code, out = desk.call("workflow.register@1", {"target": TARGET, "dispatch": dispatch, "purpose": "implementation", "head": H1, "base": BASE})
    assert (code, out["result"]["created"]) == (0, True), out
    assert out["result"]["expectation"]["authority"]["status"] == "covered"
    assert out["result"]["expectation"]["snapshot"]["head"] == H1


@needs_opa
@pytest.mark.parametrize("source", ["orca", "gh"])
def test_e3a_17_what_another_program_says_is_neither_told_nor_recorded(tmp_path, capsys, monkeypatch, text, source):  # noqa: F811
    hall = Open(tmp_path, capsys)
    dispatch = begun(hall)
    breaks(hall, monkeypatch, source, text, graphql if source == "gh" else lambda _: True)
    code, out = hall.call(TRACK, {"operation": dispatch})
    assert code == 0 and not [mark for mark in ("MARKERONE", "MARKERTWO") if mark in json.dumps(out) + hall.err], out
    unmarked(hall)


@needs_opa
def test_e3a_04_what_step_says_by_name_is_what_the_command_line_says(tmp_path, capsys):
    yard = Pilot(tmp_path, capsys)
    yard.with_config(planning="dev.review-cycle@2")
    yard.authorize()
    asked = {"target": TARGET}
    runtime = yard.runtime()

    def same():
        code, out = yard.call("workflow.propose@1", asked, runtime=runtime)
        told = yard.step(runtime=runtime)[1]
        assert plain(out.get("result") or out["details"]) == plain(told)
        return code, out, told
    assert same()[1]["status"] in ("ok", "observed") and not (yard.path / "state").exists()
    dispatch = yard.reviewed()
    before = yard.dump()
    code, out, told = same()
    assert told["operations"][0]["awaits"] == out["details"]["operations"][0]["awaits"] == "publication"
    assert codes(yard.call(TRACK, {"operation": dispatch}, runtime=runtime)[1]) == ["NOT_ADMITTED"] and yard.dump() == before


def plain(value):
    """Without what goes out only with a code of its own."""
    if isinstance(value, dict):
        return {k: plain(v) for k, v in value.items() if k != "why"}
    return [plain(v) for v in value] if isinstance(value, list) else value
