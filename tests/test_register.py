"""What is asked by name before and after it is written (SEP-0006, E1-a: CG-01, CG-03 to CG-05, CG-08, CG-10 and CG-13; AJ-11 to AJ-14).

Each row of the table of section 4 is written by hand here, and compares what the journal says before and after. The two domains
answer the same; GitHub, Orca and the agents are simulated, and no worker is started."""
from __future__ import annotations

import json
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path

import pytest

from acp_fixtures import PR, REPO, considers, finding
from sawe.journal import Journal, JournalReading, RequestedJournal, StaleError
from sawe.opa import Decision, OPA
from sawe.work_unit import ResourceRef, WorkUnit
from test_consumers import EVERY, TRACK, Room, codes
from test_consumers_software import Table_
from test_documents import needs_opa
from test_managed import ISSUE, TARGET

ROOT = Path(__file__).parents[1]
REGISTER, OPERATION = "workflow.register@1", "workflow.operation@1"
pytestmark = needs_opa


class Documents(Room):
    """Somebody else ran a tool of the library: SAWE knows nothing of it until it is told."""
    main, target = "documents", "report"

    def __init__(self, path, capsys):
        super().__init__(path, capsys)
        self.value = {"target": "report", "dispatch": self.runs("extract_structure"), "purpose": "extract_structure"}
        self.wrong = {"no such execution": {"dispatch": "nobody"}, "a path": {"dispatch": "../report"}, "no such purpose": {"purpose": "translate"},
                      "another purpose": {"purpose": "validate_structure"}, "a purpose that is not told by its receipt": {"purpose": "correct_structure"},
                      "no such target": {"target": "../report"}}
        self.otherwise = {"purpose": "correct_structure"}
        self.state = self.path / "state"

    def runs(self, capability, execution="made-1"):
        self.host._run(capability, self.document, execution)
        return execution

    def another(self, n=2):
        self.runs("extract_structure", f"made-{n}")
        self.runs("extract_structure")  # and what is there is still of the first one
        return {**self.value, "dispatch": f"made-{n}"}

    def ends_badly(self):
        """The one that was registered ended, and nothing proves what it did."""
        self.runs("extract_structure", "somebody")



class Software(Table_):
    """Somebody else dispatched a worker of Orca."""
    main, target = "p", TARGET

    def __init__(self, path, capsys):
        super().__init__(path, capsys)
        self.value = {"target": TARGET, "dispatch": self.host.dispatch(1, "developer"), "purpose": "implementation"}
        self.wrong = {"no such execution": {"dispatch": "ctx_999999999999"}, "no such purpose": {"purpose": "translate"},
                      "no such finding": {"finding": ["nobody"]}, "a finding of an issue": {"target": f"{REPO}#{ISSUE}", "finding": ["nobody"]},
                      "no finding, where it is needed": {"purpose": "correction"}, "no such target": {"target": "other/repo#1"}}
        self.otherwise = {"purpose": "reassessment"}
        self.state = self.path / "state"

    @property
    def recorded(self):
        return self.dump() if (self.state / "journal.db").exists() else None

    def another(self, n=2):
        return {**self.value, "dispatch": self.host.dispatch(n, "developer")}

    def ends_badly(self):
        self.host.finish(self.value["dispatch"])



@pytest.fixture(params=[Documents, Software], ids=["documents", "software"])
def place(request, tmp_path, capsys):
    return request.param(tmp_path, capsys)


@pytest.fixture(params=[False, True], ids=["no journal", "a journal"])
def before(request, place):
    """What the journal said, with something in it already or with none at all, and whether what was done left it as it was."""
    place.operation = None
    if request.param:
        code, out = place.call(REGISTER, place.another(7))
        assert code == 0, (out, place.err)
        place.operation = out["result"]["operation_id"]
    was = place.recorded

    def same():
        return place.recorded == was and (was is not None or not place.state.exists())
    return same


def book(place):
    return Journal(place.path / "state/journal.db")


def other_profile(place):
    """Another profile over the same journal, that declares the same consumers."""
    place.declares({"coordinator": EVERY})
    file = place.path / f"profiles/{place.main}.json"
    file.with_name("other.json").write_text(json.dumps({**json.loads(file.read_text()), "name": "other"}))


def events(place, operation):
    return place.call(OPERATION, {"operation": operation}, allows=None)[1]["result"]["events"]


def kinds(place, operation):
    return [e["kind"] for e in place.run("operation", "show", operation)["events"]]


# --- section 4 · every "no" leaves the journal, or that there is none, as it was (AJ-11) ---------------------------------------------

def test_aj_11_who_is_not_declared_or_has_it_not_listed_is_told_that_there_is_no_such_capability(place, before):
    given = {"coordinator": EVERY, "panel": ["workflow.status@1"]}
    place.declares(given)
    answers = [place.call(REGISTER, place.value, allows=None, consumer=who)
               for who in (None, "nobody", "panel", "maintainer")] + [place.call("workflow.nosuch@1", place.value, allows=None, execute=True),
                                                                     place.call("workflow.dispatch@1", place.value, allows=None, execute=True)]
    assert all((code, codes(out)) == (1, ["UNKNOWN_CAPABILITY"]) for code, out in answers), answers
    assert len({json.dumps({**out, "capability": None}, sort_keys=True) for _, out in answers}) == 1 and before()


@pytest.mark.parametrize("execute", [False, True])
def test_aj_11_a_query_that_is_listed_answers_in_any_mode_and_writes_nothing(place, before, execute):
    asked = [("workflow.status@1", {}), *([(OPERATION, {"operation": place.operation})] if place.operation else ())]
    if place.main == "documents":  # the simulated Orca does not tell the worktrees that this one reads
        asked.append(("workflow.context@1", {"target": place.target}))
    for name, value in asked:
        code, out = place.call(name, value, execute=execute)
        assert (code, out["status"]) == (0, "ok") and before(), out


def test_aj_11_what_records_needs_to_be_asked_to_execute(place, before):
    code, out = place.call(REGISTER, place.value, execute=False)
    assert (code, codes(out)) == (2, ["EXECUTE_REQUIRED"]) and before()


@pytest.mark.parametrize("policy, said", [(Decision(False, ("NOT_NOW",)), "NOT_NOW"), (Decision(True, ("NOT_NOW",)), "POLICY_UNAVAILABLE"),
                                          (RuntimeError("private"), "POLICY_UNAVAILABLE")])
def test_aj_11_a_policy_that_denies_or_cannot_answer_lets_nothing_through(place, before, monkeypatch, policy, said):
    def evaluate(*_):
        if isinstance(policy, Exception):
            raise policy
        return policy
    monkeypatch.setattr(OPA, "evaluate", evaluate)
    for name, value in ((REGISTER, place.value), *([(TRACK, {"operation": place.operation})] if place.operation else ())):
        code, out = place.call(name, value)
        assert (code, out["status"], codes(out)) == (2, "denied", [said]) and "private" not in json.dumps(out) + place.err and before()


def test_aj_11_cg_08_an_operation_of_another_profile_is_as_one_that_is_not_there(place, before):
    if place.operation:
        file = place.path / f"profiles/{place.main}.json"
        file.with_name("other.json").write_text(json.dumps({**json.loads(file.read_text()), "name": "other"}))
    for name in (TRACK, OPERATION):
        nobody = place.call(name, {"operation": "nobody"})
        assert codes(nobody[1]) == ["UNKNOWN_OPERATION"] and before()
        if place.operation:
            assert place.call(name, {"operation": place.operation}, allows=None, profile="other") == nobody and before()


def test_cg_08_an_execution_that_another_profile_registered_is_as_one_that_is_not_there(place):
    assert place.call(REGISTER, place.value)[0] == 0
    was = place.recorded
    file = place.path / f"profiles/{place.main}.json"
    file.with_name("other.json").write_text(json.dumps({**json.loads(file.read_text()), "name": "other"}))
    mine = place.call(REGISTER, place.value, allows=None, profile="other"), place.err
    assert codes(mine[0][1]) == ["REQUEST_FAILED"] and "details" not in mine[0][1] and place.recorded == was


def test_aj_11_cg_04_what_cannot_be_registered_leaves_nothing_behind(place, before):
    for case, change in place.wrong.items():
        code, out = place.call(REGISTER, {**place.value, **change})
        assert (code, codes(out), "details" in out) == (1, ["REQUEST_FAILED"], False), (case, out)
        assert before(), case


def test_cg_04_nor_does_the_command_line_leave_a_work_behind(place):
    """The same order for a person: the unit is written after everything that can refuse."""
    place.call("workflow.next@1", {"target": place.target})
    was = place.recorded
    for case, change in place.wrong.items():
        value = {**place.value, **change}
        words = [w for key in value.get("finding", ()) for w in ("--finding", key)]
        place.run("operation", "register", value["target"], "--profile", place.main, "--dispatch", value["dispatch"],
                   "--purpose", value["purpose"], *words, code=1)
        assert place.recorded == was, case


# --- section 4 · what is recorded, once ---------------------------------------------------------------------------------------------

def test_cg_05_the_same_again_is_the_same_and_no_event(place):
    place.declares({"coordinator": EVERY, "other": EVERY})
    code, first = place.call(REGISTER, place.value, allows=None)
    assert (code, first["status"], first["result"]["created"]) == (0, "ok", True)
    operation = first["result"]["operation_id"]
    asked = [e for e in events(place, operation) if e["by"]]
    assert kinds(place, operation).count("requested") == 1 and {e["by"]["consumer"] for e in asked} == {"coordinator"}
    was = place.recorded
    for who in ("coordinator", "other"):  # whoever repeats it does not become the one that asked
        code, again = place.call(REGISTER, place.value, allows=None, consumer=who)
        assert (code, again["status"], again["result"]["created"], again["result"]["operation_id"]) == (0, "ok", False, operation)
        assert place.recorded == was


def test_cg_05_the_same_execution_in_another_way_is_refused_with_its_own_code(place):
    operation = place.call(REGISTER, place.value)[1]["result"]["operation_id"]
    was = place.recorded
    code, out = place.call(REGISTER, {**place.value, **place.otherwise})
    assert (code, out["status"], codes(out)) == (2, "refused", ["RECORDED_OTHERWISE"])
    assert out["details"] == {"operation": {"owner": "sawe", "id": operation, "observe": OPERATION}}
    assert place.recorded == was and place.err.startswith("RECORDED_OTHERWISE: ") and "nothing changed" in place.err


def test_cg_05_the_findings_are_part_of_how_it_was_recorded(tmp_path, capsys):
    place = Software(tmp_path, capsys)
    review = place.pull.report("technical-review", [finding("RV-01"), finding("RV-02")])
    place.pull.report("architectural-review", [finding("RV-01"), finding("RV-02")], [considers(review)])
    keys = [i["key"] for i in place.next()["findings"]["items"]]
    value = {**place.value, "purpose": "correction", "finding": keys}
    assert keys and place.call(REGISTER, value)[1]["result"]["created"] is True
    was = place.recorded
    for other in ({"finding": [*keys, "more"]}, {"target": f"{REPO}#{ISSUE}"}):
        assert codes(place.call(REGISTER, {**value, **other})[1]) == ["RECORDED_OTHERWISE"] and place.recorded == was
    assert place.call(REGISTER, {**value, "finding": [*reversed(keys), *keys]})[1]["result"]["created"] is False  # in any order


def test_cg_13_an_attempt_that_proved_nothing_does_not_keep_another_from_being_recorded(place):
    first = place.call(REGISTER, place.value)[1]["result"]["operation_id"]
    place.ends_badly()
    assert place.call(TRACK, {"operation": first})[1]["result"]["state"] not in ("committed", "failed")
    second = place.call(REGISTER, place.another())
    assert (second[0], second[1]["result"]["created"]) == (0, True)
    assert place.call(TRACK, {"operation": second[1]["result"]["operation_id"]})[0] == 0
    assert "superseded" not in kinds(place, first)


# --- 3.2 · the work is recorded first, and everything is judged again (AJ-12, AJ-13) ------------------------------------------------

def policy_that_changes(monkeypatch, later):
    """The first time the policy lets it be; ``later`` happens before the second."""
    asked, real = [], OPA.evaluate

    def evaluate(self, *args):
        asked.append(1)
        return real(self, *args) if len(asked) == 1 else later() or real(self, *args)
    monkeypatch.setattr(OPA, "evaluate", evaluate)
    return asked


def test_aj_13_a_policy_that_denies_after_the_work_was_recorded_leaves_only_the_work(place, monkeypatch):
    asked = policy_that_changes(monkeypatch, lambda: Decision(False, ("NOT_NOW",)))
    code, out = place.call(REGISTER, place.value)
    assert (code, codes(out), out["details"], len(asked)) == (2, ["NOT_NOW"], {"prepared": True}, 2)
    assert book(place).pending() == [] and place.recorded is not None
    monkeypatch.undo()
    assert place.call(REGISTER, place.value)[1]["result"]["created"] is True  # it was no conclusion


def test_what_is_recorded_between_the_two_is_looked_at_again(place, monkeypatch):
    def meanwhile():
        monkeypatch.undo()
        place.run("operation", "register", place.value["target"], "--profile", place.main, "--dispatch", place.value["dispatch"],
                   "--purpose", place.otherwise["purpose"] if place.main == "p" else place.value["purpose"])
    policy_that_changes(monkeypatch, meanwhile)
    code, out = place.call(REGISTER, place.value)
    if place.main == "p":
        assert (codes(out), out["details"]["prepared"]) == (["RECORDED_OTHERWISE"], True) and out["details"]["operation"]["observe"] == OPERATION
        assert "nothing changed" not in place.err and "The work was recorded before" in place.err
    else:
        assert (code, out["result"]["created"]) == (0, False)
    assert len(book(place).pending()) == 1


def test_a_request_that_stopped_being_possible_after_the_work_was_recorded_says_so(place, monkeypatch):
    def gone():
        if place.main == "p":
            place.host.workers.clear()
        else:
            (place.document / "executions/made-1.json").unlink()
    policy_that_changes(monkeypatch, gone)
    code, out = place.call(REGISTER, place.value)
    assert (code, out["status"], codes(out), out["details"]) == (1, "uncertain", ["AFTER_RECORD"], {"prepared": True})
    assert book(place).pending() == []


def test_a_work_that_is_there_already_needs_no_first_record(place, monkeypatch):
    place.call("workflow.next@1", {"target": place.target})
    asked = policy_that_changes(monkeypatch, lambda: pytest.fail("judged twice"))
    assert place.call(REGISTER, place.value)[1]["result"]["created"] is True and len(asked) == 1


def test_aj_12_a_receipt_that_is_recorded_first_and_then_not_admitted_leaves_only_the_receipt(tmp_path, capsys, monkeypatch):
    place = Room(tmp_path, capsys)
    operation = place.submitted()
    place.cut(operation)
    had = kinds(place, operation)
    real = OPA.evaluate  # the source changes once the first look at it is over
    monkeypatch.setattr(OPA, "evaluate", lambda self, *args: (place.document / "source.txt").write_text("another\n") and real(self, *args))
    code, out = place.call(TRACK, {"operation": operation})
    assert (code, codes(out), out["details"]["prepared"], out["details"]["operation"]["id"]) == (2, ["NOT_ADMITTED"], True, operation)
    now = kinds(place, operation)[len(had):]
    assert "requested" in now and "observed" not in now and book(place).get(operation)["state"] == "submitted"
    was = place.recorded
    assert codes(place.call(TRACK, {"operation": operation})[1]) == ["NOT_ADMITTED"] and place.recorded == was


@pytest.mark.parametrize("times, code, said", [(1, 0, []), (2, 1, ["CHANGED_MEANWHILE"])])
def test_aj_13_a_revision_that_is_not_the_one_that_was_judged_records_nothing(place, monkeypatch, times, code, said):
    operation = place.call(REGISTER, place.value)[1]["result"]["operation_id"]
    place.ends_badly()
    asked, real, left = [], OPA.evaluate, [times]

    def evaluate(self, *args):
        asked.append(1)
        if left[0]:  # somebody else records it after it was read
            left[0] -= 1
            touched(place, operation)
        return real(self, *args)
    monkeypatch.setattr(OPA, "evaluate", evaluate)
    got, out = place.call(TRACK, {"operation": operation})
    assert (got, codes(out), len(asked)) == (code, said, 2), out
    assert ("observed" in kinds(place, operation)) is (times == 1)
    assert kinds(place, operation).count("requested") == (2 if times == 1 else 1)


def test_aj_13_nor_is_a_receipt_recorded_on_a_revision_that_was_not_judged(tmp_path, capsys, monkeypatch):
    place = Room(tmp_path, capsys)
    operation = place.submitted()
    place.cut(operation)
    real = OPA.evaluate
    monkeypatch.setattr(OPA, "evaluate", lambda self, *args: touched(place, operation) or real(self, *args))
    code, out = place.call(TRACK, {"operation": operation})
    assert (code, codes(out), "details" in out) == (1, ["CHANGED_MEANWHILE"], False)
    assert book(place).get(operation)["state"] == "intended" and "requested" not in kinds(place, operation)


def touched(place, operation):
    with book(place).transaction() as connection:
        connection.execute("insert into events(operation_id, at, kind, detail) values (?, 0, 'touched', '{}')", (operation,))


# --- AJ-14 and CG-06 · two processes ------------------------------------------------------------------------------------------------

ASK = """
import json, sys
from pathlib import Path
sys.path[:0] = {paths!r}
import documents_demo
from sawe import capabilities
ready = Path(sys.argv[1])
(ready / sys.argv[2]).touch()
while len(list(ready.iterdir())) < 2:
    pass
sys.exit(capabilities.main(["--profile", "documents", "--consumer", sys.argv[2], "--mode", "execute", "workflow.register@1", sys.argv[3]],
                           runtimes=[documents_demo.DocumentsHost()], config_dir=Path(sys.argv[4]), state_dir=Path(sys.argv[4]) / "state"))
"""


@pytest.mark.parametrize("with_journal", [False, True])
def test_aj_14_two_consumers_that_register_the_same_execution_at_once_make_one_operation(tmp_path, capsys, with_journal):
    place = Documents(tmp_path, capsys)
    place.declares({"one": EVERY, "two": EVERY})
    if with_journal:
        place.run("next", "report", "--profile", "documents")
    ready = tmp_path / "ready"
    ready.mkdir()
    code = ASK.format(paths=[str(ROOT / "src"), str(ROOT / "examples/documents")])
    both = {who: subprocess.Popen([sys.executable, "-c", code, str(ready), who, json.dumps(place.value), str(place.path)], text=True,
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE) for who in ("one", "two")}
    told = {who: (json.loads(p.communicate(timeout=60)[0]), p.returncode) for who, p in both.items()}
    assert {code for _, code in told.values()} == {0}, told
    made = {who: out["result"]["created"] for who, (out, _) in told.items()}
    assert sorted(made.values()) == [False, True] and len({out["result"]["operation_id"] for out, _ in told.values()}) == 1
    operation = told["one"][0]["result"]["operation_id"]
    asked = [json.loads(e["detail"]) for e in JournalReading(place.state / "journal.db").events(operation) if e["kind"] == "requested"]
    assert [one["by"]["consumer"] for one in asked] == [who for who, created in made.items() if created]
    assert len(book(place).pending()) == 1


def test_cg_06_one_that_was_registered_after_everything_was_looked_at_is_not_registered_twice(place, monkeypatch):
    """The same as with two processes, in the one order that matters: the other adopts it right before this one does."""
    place.declares({"one": EVERY, "two": EVERY, "coordinator": EVERY})
    real, first = Journal.adopt, []

    def adopt(self, **more):
        if not first:
            first.append(None)
            first[0] = place.call(REGISTER, place.value, allows=None, consumer="one")[1]["result"], place.recorded
        return real(self, **more)
    monkeypatch.setattr(Journal, "adopt", adopt)
    second = place.call(REGISTER, place.value, allows=None, consumer="two")[1]["result"]
    made, was = first[0]
    assert (made["created"], second["created"], second["operation_id"]) == (True, False, made["operation_id"])
    assert place.recorded == was and {(e["by"] or {}).get("consumer") for e in events(place, made["operation_id"])} == {"one"}


def test_cg_08_an_execution_that_another_profile_registers_meanwhile_is_not_named(place, monkeypatch):
    """After the scope was looked at and before it is adopted: the ID of the operation of the other profile is not told."""
    other_profile(place)
    real, theirs = Journal.adopt, []

    def adopt(self, **more):
        if not theirs:
            theirs.append(None)
            theirs[0] = place.call(REGISTER, place.value, allows=None, profile="other")[1]["result"]["operation_id"], place.recorded
        return real(self, **more)
    monkeypatch.setattr(Journal, "adopt", adopt)
    code, out = place.call(REGISTER, place.value, allows=None)
    operation, was = theirs[0]
    assert (code, out["status"], codes(out)) == (1, "uncertain", ["AFTER_RECORD"]) and "operation" not in out and "operation" not in out["details"]
    assert operation not in json.dumps(out) + place.err and place.recorded == was


def test_a_work_that_another_profile_kept_is_prepared_once_for_the_one_that_asks(place, monkeypatch):
    other_profile(place)
    assert place.call("workflow.next@1", {"target": place.target}, allows=None, profile="other")[0] == 0

    def kept():
        with book(place).transaction() as connection:
            return [row["profile"] for row in connection.execute("select profile from units")]
    assert kept() == ["other"]
    between = []
    asked = policy_that_changes(monkeypatch, lambda: between.append((kept(), book(place).every())))
    code, out = place.call(REGISTER, place.value, allows=None)
    assert (code, out["result"]["created"], len(asked)) == (0, True, 2)
    assert between == [([place.main], [])] and kept() == [place.main]  # the first of the two recorded the work, and nothing else


def test_cg_06_a_journal_that_another_made_is_seen_by_one_that_began_before_it(tmp_path):
    """Two that began when there was none, with other values each: what one recorded is what the other reads and writes on."""
    path, unit = tmp_path / "state/journal.db", lambda profile: WorkUnit("d", "u", ResourceRef("n", "k", "u"), "g", profile)
    a, b = (RequestedJournal(path, consumer=who, capability=REGISTER) for who in ("a", "b"))
    assert b.by_dispatch("x", "e") is None and b.unit("d", "u") is None and not path.parent.exists()
    a.register_unit(unit("p1"), unless=("x", "e"))
    operation, created = a.adopt(operation_key="external:x", capability="one", target="u", dispatch_id="x", profile="p1", executor="e",
                                 unit=("d", "u"), expectation={}, kept=True)
    assert created and b.by_dispatch("x", "e") == operation and b.unit("d", "u")["profile"] == "p1"
    was = dump(path)
    with pytest.raises(StaleError):
        b.register_unit(unit("p2"), locator="other", reference={"ref": ResourceRef("n", "r", "1")}, unless=("x", "e"))
    with pytest.raises(StaleError):  # another execution, on a unit that is not of who adopts it
        b.adopt(operation_key="external:y", capability="one", target="u", dispatch_id="y", profile="p2", executor="e", unit=("d", "u"),
                expectation={}, kept=True)
    assert b.adopt(operation_key="external:x", capability="two", target="v", dispatch_id="x", profile="p2", executor="e", unit=("d", "u"),
                   expectation={}, kept=True) == (operation, False)
    assert dump(path) == was


@pytest.mark.parametrize("journal", [False, True])
@pytest.mark.parametrize("who", ["another profile", "another purpose"])
def test_cg_06_what_another_records_right_before_the_work_is_not_written_over(place, monkeypatch, who, journal):
    """It was looked at, and nothing was there; the other registers the same execution in another way; then the work would be written."""
    other_profile(place)
    if journal:
        assert place.call(REGISTER, place.another(7))[0] == 0
        with book(place).transaction() as connection:  # and its work is of nobody that asks here
            connection.execute("update units set profile='somebody'")
        other_profile(place)
    real, theirs = Journal.register_unit, []

    def register_unit(self, unit, **more):
        if not theirs:
            theirs.append(None)
            place.runs("extract_structure", "somebody") if place.main == "documents" else None  # so its receipt goes with both purposes
            value, profile = (place.value, "other") if who == "another profile" else ({**place.value, **place.otherwise}, place.main)
            theirs[0] = place.call(REGISTER, value, allows=None, profile=profile)[1]["result"]["operation_id"], place.recorded
        return real(self, unit, **more)
    monkeypatch.setattr(Journal, "register_unit", register_unit)
    code, out = place.call(REGISTER, place.value, allows=None)
    operation, was = theirs[0]
    assert place.recorded == was  # nor its unit, when it was seen or its PR, nor who asked
    if who == "another profile":
        assert codes(out) == ["AFTER_RECORD"] and operation not in json.dumps(out) + place.err
    else:
        assert (code, codes(out)) == (2, ["RECORDED_OTHERWISE"]) and out["details"]["operation"]["id"] == operation and "prepared" not in out["details"]


def test_a_work_that_another_profile_takes_right_before_the_adoption_is_prepared_again(place, monkeypatch):
    other_profile(place)
    real, taken = Journal.adopt, []

    def adopt(self, **more):
        if not taken:
            taken.append(place.call("workflow.next@1", {"target": place.target}, allows=None, profile="other")[0])
        return real(self, **more)
    monkeypatch.setattr(Journal, "adopt", adopt)
    code, out = place.call(REGISTER, place.value, allows=None)
    assert taken == [0] and (code, codes(out), out["details"]) == (1, ["CHANGED_MEANWHILE"], {"prepared": True})
    assert book(place).every() == []  # and asked again it is recorded, of the profile that asks
    assert place.call(REGISTER, place.value, allows=None)[1]["result"]["created"] is True
    with book(place).transaction() as connection:
        assert [row["profile"] for row in connection.execute("select profile from units")] == [place.main]


def dump(path):
    with closing(sqlite3.connect(path)) as db:
        return "\n".join(db.iterdump())


NAMES = ("structure", "validation", "export")


@pytest.mark.parametrize("journal", [False, True])
@pytest.mark.parametrize("name", [*NAMES, "made-9"])
def test_cg_04_a_receipt_is_judged_as_one_whatever_its_name_is(tmp_path, capsys, name, journal):
    place = Documents(tmp_path, capsys)
    if journal:
        assert place.call(REGISTER, place.value)[0] == 0
    was, value = place.recorded, {"target": "report", "dispatch": name, "purpose": "extract_structure"}
    file = place.document / f"executions/{name}.json"
    good = {"execution": name, "outcome": "succeeded"}
    wrong = [{}, [], None, "x", {"outcome": "succeeded"}, {**good, "execution": "another"}, {**good, "execution": None}, {**good, "outcome": "done"},
             {**good, "wrote": []}, {**good, "wrote": None}, {**good, "wrote": {"artifact": 1}}, {**good, "wrote": {"artifact": "export"}},
             {"producer": "x", "of": {}, "blocks": [], "findings": []}]  # the last one is a good artifact, and no receipt
    for told in (*map(json.dumps, wrong), "{", ""):
        file.write_text(told, encoding="utf-8")
        code, out = place.call(REGISTER, value)
        assert (code, codes(out), "details" in out) == (1, ["REQUEST_FAILED"], False), told
        assert place.recorded == was and (journal or not place.state.exists()), told
    place.runs("extract_structure", name)
    code, out = place.call(REGISTER, value)
    assert (code, out["result"]["created"]) == (0, True)
    operation = {"operation": out["result"]["operation_id"]}
    receipt = file.read_text(encoding="utf-8")
    file.write_text("{}", encoding="utf-8")  # it stops being one: nothing is concluded from it
    was = place.recorded
    assert codes(place.call(TRACK, operation)[1]) == ["STATE_UNKNOWN"] and place.recorded == was
    seen = place.call("workflow.context@1", {"target": "report"})[1]["result"]
    assert next(o for o in seen["operations"]["items"] if o["id"] == operation["operation"])["observed_now"]["answer"] == "unavailable"
    file.write_text(receipt, encoding="utf-8")
    assert place.call(TRACK, operation)[1]["result"]["state"] == "committed"


def test_the_context_looks_at_an_execution_that_somebody_else_made(tmp_path, capsys):
    place = Documents(tmp_path, capsys)
    other_profile(place)
    operation = place.call(REGISTER, place.value)[1]["result"]["operation_id"]

    def context(profile="documents"):
        found = place.call("workflow.context@1", {"target": "report"}, allows=None, profile=profile)[1]["result"]
        return next(o for o in found["operations"]["items"] if o["id"] == operation), found["sources"]["executor"]
    other_profile(place)
    seen, source = context()
    assert (seen["observed_now"]["answer"], seen["observed_now"]["claimed"], source["status"]) == ("found", "succeeded", "read")
    of_another, source = context("other")  # neither is it looked at for another profile, nor is it said that there is none
    assert "made-1" not in json.dumps(of_another) and not of_another.get("observed_now") and source["why"] == "no execution is known of what is open"
    (place.document / "executions/made-1.json").unlink()
    seen, source = context()
    assert seen["observed_now"] == {"answer": "not_found"} and source.get("why") != "no operation is open"


@pytest.mark.parametrize("made", [True, False])
def test_cg_06_a_journal_that_somebody_is_making_right_now_is_waited_for(tmp_path, monkeypatch, made):
    path, waited = tmp_path / "journal.db", []
    path.touch()  # it is there before what it is made of

    def sleep(_):
        waited.append(1)
        if made and len(waited) == 2:
            Journal(path)
    monkeypatch.setattr("sawe.journal.time.sleep", sleep)
    found = JournalReading(path)
    assert (found.available, len(waited)) == ((True, 2) if made else (False, 5))  # one that stays empty is still no journal
    found.close()


# --- CG-07 · what does not prove an effect ------------------------------------------------------------------------------------------

def test_cg_07_the_end_of_an_execution_is_not_its_effect(place):
    operation = place.call(REGISTER, place.value)[1]["result"]["operation_id"]
    place.ends_badly()
    code, out = place.call(TRACK, {"operation": operation})
    assert (code, out["result"]["state"]) == (0, "worker_completed")
    assert out["result"]["observation"]["objective"]["status"] != "proven"


def test_cg_07_what_it_made_of_a_revision_proves_nothing_of_another(tmp_path, capsys):
    place = Documents(tmp_path, capsys)
    first = place.call(REGISTER, place.value)[1]["result"]
    assert place.call(TRACK, {"operation": first["operation_id"]})[1]["result"]["state"] == "committed"  # its own work, of this source
    place.runs("validate_structure", "v")
    assert place.call(REGISTER, {"target": "report", "dispatch": "v", "purpose": "validate_structure"})[0] == 0
    (place.document / "source.txt").write_text("another\n")
    assert codes(place.call(TRACK, {"operation": "v"})[1]) == ["NOT_ADMITTED"]
    late = place.runs("extract_structure", "late")
    place.runs("extract_structure", "later")  # what is there now is of somebody else
    out = place.call(REGISTER, {"target": "report", "dispatch": late, "purpose": "extract_structure"})[1]["result"]
    assert place.call(TRACK, {"operation": out["operation_id"]})[1]["result"]["state"] == "worker_completed"


def test_a_correction_that_somebody_wrote_over_is_not_said_to_have_done_nothing(tmp_path, capsys):
    place = Documents(tmp_path, capsys)
    place.runs("validate_structure", "v")
    place.runs("correct_structure", "c")
    place.runs("extract_structure", "again")
    out = place.call(REGISTER, {"target": "report", "dispatch": "c", "purpose": "correct_structure"})[1]["result"]
    seen = place.call(TRACK, {"operation": out["operation_id"]})[1]["result"]["observation"]
    assert seen["objective"]["effects"] == {"findings_corrected": None}


def test_what_sawe_itself_dispatched_is_not_registered_as_of_somebody_else(tmp_path, capsys):
    place = Room(tmp_path, capsys)
    operation = place.submitted()
    execution = book(place).get(operation)["dispatch_id"]
    for cut in (False, True):  # also if whoever dispatched it was cut off before the receipt
        if cut:
            place.cut(operation)
        was = place.recorded
        out = place.call(REGISTER, {"target": "report", "dispatch": execution, "purpose": "extract_structure"})[1]
        assert codes(out) == ["RECORDED_OTHERWISE"] and out["details"]["operation"]["id"] == operation and place.recorded == was


# --- CG-10 · the session of who asks is nothing to SAWE ------------------------------------------------------------------------------

def test_cg_10_in_the_domain_of_software_everything_is_the_same_with_a_session_and_without(tmp_path, capsys, monkeypatch):
    def walk(path):
        path.mkdir()
        place, said = Software(path, capsys), []
        issue = {**place.value, "target": f"{REPO}#{ISSUE}"}
        said.append(place.call(REGISTER, issue))
        place.open_pull(issue["dispatch"])
        place.deliver(issue["dispatch"])
        place.host.finish(issue["dispatch"])
        operation = {"operation": issue["dispatch"]}
        said.append(place.call("workflow.associate@1", {**operation, "pr": PR}))
        said.append(place.call("workflow.reconcile@1", operation))
        said.append(place.call(TRACK, operation))
        return said, kinds(place, issue["dispatch"])
    monkeypatch.delenv("OPENCODE_SESSION_ID", raising=False)
    without, had = walk(tmp_path / "a")
    monkeypatch.setenv("OPENCODE_SESSION_ID", "ses_1")
    with_one, has = walk(tmp_path / "b")
    assert [code for code, _ in without] == [0, 0, 0, 0], without
    assert without[-1][1]["result"]["state"] == "committed" and had == has
    assert [(code, out["status"], codes(out)) for code, out in without] == [(code, out["status"], codes(out)) for code, out in with_one]
    assert [sorted(out["result"]) for _, out in without] == [sorted(out["result"]) for _, out in with_one]


# --- CG-09 · the whole path, for one that only has a command line and JSON -------------------------------------------------------------

SERVER = """
import sys
sys.path[:0] = {paths!r}
sys.modules["sawe_orca"] = sys.modules["sawe_dev"] = None  # they cannot be imported here
from pathlib import Path
import documents_demo as demo
from sawe import capabilities
if sys.argv[1] == "tool":  # another program, which only runs a tool of the library
    demo.DocumentsHost()._run(sys.argv[2], Path({path!r}) / "library/report", sys.argv[3])
else:
    code = capabilities.main(sys.argv[1:], runtimes=[demo.DocumentsHost()], config_dir=Path({path!r}), state_dir=Path({path!r}) / "state")
    assert not [n for n in sys.modules if n.startswith(("sawe_orca", "sawe_dev")) and sys.modules[n] is not None]
    sys.exit(code)
"""


def test_cg_09_the_whole_path_without_the_other_domain_for_a_client_that_only_has_json(tmp_path, capsys):
    place = Room(tmp_path, capsys)
    code = SERVER.format(paths=[str(ROOT / "src"), str(ROOT / "examples/documents")], path=str(place.path))
    blocked = subprocess.run([sys.executable, "-c", "import sys; sys.modules['sawe_orca'] = None; import sawe_orca"], capture_output=True, text=True)
    assert "ModuleNotFoundError" in blocked.stderr
    sawe = [sys.executable, "-c", code]
    done = subprocess.run([sys.executable, "-I", str(ROOT / "tests/consumer_client.py"), json.dumps(sawe), json.dumps([*sawe, "tool"])],
                          capture_output=True, text=True, timeout=120)
    assert done.returncode == 0, done.stderr
    assert json.loads(done.stdout) == [r["operation_id"] for r in book(place).every()]
    imported = {line.split()[1] for line in (ROOT / "tests/consumer_client.py").read_text().splitlines() if line.startswith(("import ", "from "))}
    assert imported == {"json", "subprocess", "sys"}
