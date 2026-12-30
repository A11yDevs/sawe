"""For which consumer something was recorded, and the reasons that an answer by name tells (SEP-0006, D-CG-4 and 6; AJ-15 and 16)."""
from __future__ import annotations

import ast
import json
import re
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from sawe import capabilities, context
from sawe.journal import REQUESTED, Journal, JournalError, RequestedJournal, attributed
from sawe_orca.reasons import REASONS
from test_consumers import EVERY, TRACK, codes, room  # noqa: F401 - fixture
from test_documents import demo, needs_opa
from test_journal import files

ROOT = Path(__file__).resolve().parents[1]
OLD = ROOT / "tests/fixtures/journals/1.3.0.sql"  # what SAWE 1.3.0 wrote: three operations of the example of documents
BY = {"consumer": "coordinator", "assurance": "declared"}


def events(path, operation=None):
    with closing(sqlite3.connect(path)) as db:
        return [(kind, None if detail is None else json.loads(detail)) for kind, detail in db.execute(
            "select kind, detail from events where ? is null or operation_id=? order by id", (operation, operation))]


def named(path, consumer="coordinator", capability=TRACK):
    return RequestedJournal(path, consumer=consumer, capability=capability)


def adopt(journal, name="d", **more):
    return journal.adopt(**{"operation_key": f"k:{name}", "capability": "c", "target": "t", "dispatch_id": name, "expectation": {}, "executor": "x", **more})


# --- D-CG-4 · the event -------------------------------------------------------------------------------------------------------------

def test_what_a_name_records_says_for_which_consumer_beside_what_was_always_written(tmp_path):
    plain, asked = Journal(tmp_path / "plain.db"), named(tmp_path / "asked.db")
    for journal in (plain, asked):
        operation = adopt(journal)[0]["operation_id"]
        journal.record_observation(operation, {"a": 1}, states=("worker_completed", "committed"))
        journal.record_observation(operation, {"a": 1})  # nothing new
    told = events(asked.path)
    assert [e for e in told if e[0] != REQUESTED] == events(plain.path)
    assert [detail for kind, detail in told if kind == REQUESTED] == [
        {"by": BY, "capability": TRACK, "of": ["adopted"]}, {"by": BY, "capability": TRACK, "of": ["observed", "worker_completed", "committed"]}]
    assert [kind for kind, _ in told] == ["adopted", REQUESTED, "observed", "worker_completed", "committed", REQUESTED]
    assert Journal.compatible(asked.path)  # the format is the one of 1.3.0


def test_each_operation_of_a_transaction_has_its_own(tmp_path):
    journal = named(tmp_path / "j.db")
    one, two = (adopt(journal, name)[0]["operation_id"] for name in "ab")
    with journal.transaction() as db:
        for operation, kind in ((one, "x"), (two, "y"), (one, "z")):
            journal._event(db, operation, kind)
    assert [d["of"] for k, d in events(journal.path, one) if k == REQUESTED] == [["adopted"], ["x", "z"]]
    assert [d["of"] for k, d in events(journal.path, two) if k == REQUESTED] == [["adopted"], ["y"]]
    assert [by for by in attributed(journal.events(one))] == [BY] * 5


@needs_opa
def test_a_record_by_name_is_told_with_its_consumer_and_what_came_before_with_none(room):  # noqa: F811
    operation = room.submitted()
    before = len(room.journal.events(operation))
    room.declares({"panel": ["workflow.operation@1"], "one": EVERY})
    assert room.call(TRACK, {"operation": operation}, allows=None, consumer="one")[0] == 0
    code, out = room.call("workflow.operation@1", {"operation": operation}, allows=None, consumer="panel")
    told = out["result"]["events"]
    assert code == 0 and [e["by"] for e in told] == [None] * before + [{"consumer": "one", "assurance": "declared"}] * (len(told) - before)
    assert told[-1]["kind"] == REQUESTED and all(set(e) == {"at", "kind", "by"} for e in told)
    [detail] = [d for k, d in events(room.path / "state/journal.db", operation) if k == REQUESTED]
    assert detail == {"by": {"consumer": "one", "assurance": "declared"}, "capability": TRACK, "of": [e["kind"] for e in told[before:-1]]}
    assert not [d for k, d in events(room.path / "state/journal.db") if k != REQUESTED and "consumer" in json.dumps(d)]


@needs_opa
def test_what_came_first_is_attributed_in_its_own_transaction(room):  # noqa: F811
    operation = room.submitted()
    room.cut(operation)
    assert room.call(TRACK, {"operation": operation})[0] == 0
    asked = [d["of"] for k, d in events(room.path / "state/journal.db", operation) if k == REQUESTED]
    assert len(asked) == 2 and asked[0][-1] == "submitted" and asked[1][-1] == "committed"


@needs_opa
def test_workflow_next_records_a_work_and_no_event_and_its_card_says_so(room):  # noqa: F811
    assert room.call("workflow.next@1", {"target": "report"})[0] == 0
    assert events(room.path / "state/journal.db") == [] and room.journal.unit(demo.DOMAIN, "report")
    shown = room.call("reflect.describe@1", {"capability": "workflow.next@1"})[1]["result"]["capability"]
    assert "names no consumer" in shown["description"]


def test_nothing_is_made_before_there_is_something_to_write(tmp_path):
    journal = named(tmp_path / "state/journal.db")
    assert journal.by_dispatch("d") is None and journal.every() == [] and journal.current("o") == (None, 0) and journal.unit("d", "u") is None
    assert not (tmp_path / "state").exists()
    empty = tmp_path / "empty.db"
    empty.write_bytes(b"")
    assert named(empty).every() == [] and empty.read_bytes() == b""
    adopt(journal)
    assert [k for k, _ in events(journal.path)] == ["adopted", REQUESTED]


@pytest.mark.parametrize("detail", [
    None, "text", [], {}, {"by": BY}, {"by": BY, "of": []}, {"by": BY, "of": "a"}, {"by": BY, "of": ["b"]}, {"by": BY, "of": ["a", "a"]}, {"by": BY, "of": ["x", "a"]},
    {"by": {"consumer": "c"}, "of": ["a"]}, {"by": {**BY, "assurance": "proven"}, "of": ["a"]}, {"by": {**BY, "who": "x"}, "of": ["a"]},
    {"by": {**BY, "consumer": 1}, "of": ["a"]}, {"by": "coordinator", "of": ["a"]}, {"by": None, "of": ["a"]}])
def test_one_that_does_not_say_what_is_before_it_attributes_nothing(detail):
    told = lambda d: {"kind": REQUESTED, "detail": json.dumps(d)}  # noqa: E731
    first = [{"kind": "z", "detail": None}, {"kind": "a", "detail": None}]
    assert attributed([*first, told(detail)]) == [None] * 3 == attributed([*first, {"kind": REQUESTED, "detail": "{"}])
    good = told({"by": BY, "of": ["a"]})
    assert attributed([*first, good, {"kind": "b", "detail": None}]) == [None, BY, BY, None]
    assert attributed([*first, good, good]) == [None, BY, BY, None]  # it is of nothing twice


# --- AJ-16 · both or neither -------------------------------------------------------------------------------------------------------------

@needs_opa
def test_aj_16_a_failure_between_the_event_and_its_attribution_leaves_neither(room, monkeypatch):  # noqa: F811
    operation, real = room.submitted(), Journal._event
    before, seen = room.recorded, []

    def fails(connection, operation_id, kind, detail=None):
        if kind == REQUESTED:
            seen.extend(k for k, in connection.execute("select kind from events where operation_id=?", (operation_id,)))
            raise sqlite3.OperationalError("disk full")
        real(connection, operation_id, kind, detail)
    monkeypatch.setattr(Journal, "_event", staticmethod(fails))
    code, out = room.call(TRACK, {"operation": operation})
    assert "committed" in seen and room.recorded == before  # the events were there, and are not
    assert (code, codes(out)) == (1, ["REQUEST_FAILED"])  # it is known that nothing stayed
    monkeypatch.undo()
    assert room.call(TRACK, {"operation": operation})[0] == 0


def test_a_record_that_fails_leaves_no_attribution(tmp_path):
    journal = named(tmp_path / "j.db")
    operation = adopt(journal)[0]["operation_id"]
    before = events(journal.path)
    with pytest.raises(JournalError, match="invalid transition"):
        journal.record_observation(operation, {"a": 1}, states=("worker_completed", "submitted"))
    assert events(journal.path) == before


# --- AJ-15 · a journal of 1.3.0 -------------------------------------------------------------------------------------------------------------

@needs_opa
def test_aj_15_a_journal_of_1_3_0_is_read_as_it_is_and_nobody_is_said_to_have_asked(room):  # noqa: F811
    file = room.path / "state/journal.db"
    file.parent.mkdir()
    with closing(sqlite3.connect(file)) as db:
        db.executescript(OLD.read_text(encoding="utf-8"))
    assert {type(d) for _, d in events(file)} == {dict, str, type(None)}  # an object, a text and none
    was, before = files(file.parent), room.recorded
    with closing(sqlite3.connect(file)) as db:
        operations = [o for o, in db.execute("select operation_id from operations")]
    assert len(operations) == 3
    for operation in operations:
        code, out = room.call("workflow.operation@1", {"operation": operation})
        told = out["result"]["events"]
        assert code == 0 and [e["kind"] for e in told] == [k for k, _ in events(file, operation)] and {e["by"] for e in told} == {None}
    assert files(file.parent) == was and room.recorded == before  # byte for byte
    [last] = [o for o in operations if [k for k, _ in events(file, o)] == ["adopted", "uncertain"]]
    named(file).record_observation(last, {"a": 1}, states=("worker_completed",))
    told = room.call("workflow.operation@1", {"operation": last})[1]["result"]["events"]
    assert [(e["kind"], e["by"]) for e in told] == [("adopted", None), ("uncertain", None), ("observed", BY), ("worker_completed", BY), (REQUESTED, BY)]
    assert events(file)[:len(events(file)) - 3] == [e for e in events(file) if e[0] != REQUESTED][:len(events(file)) - 3]
    assert room.run("operation", "show", last)["state"] == "worker_completed"  # and the command still reads it


# --- D-CG-6 · the reasons -------------------------------------------------------------------------------------------------------------------

def cleaned(value):
    return capabilities._cleaned(value, {}, set(), set(), frozenset({"a_code", "other_code", "a phrase"}))


@pytest.mark.parametrize("why, told", [
    ("a_code", {"why": "a_code"}), ("a phrase", {"why": "a phrase"}), (None, {"why": None}), ("a_code,other_code", {"why": "a_code,other_code"}),
    ("a_code: token at /home/x", {"why_withheld": True}), ("a_code,/home/x", {"why_withheld": True}), ("", {"why_withheld": True}), (3, {"why_withheld": True}),
    ({"why": "a_code"}, {"why_withheld": True}), ([], {"why": []}), (["a_code", "other_code"], {"why": ["a_code", "other_code"]}),
    (["a_code", "secret"], {"why": ["a_code"], "why_withheld": True}), (["secret", ["a_code"]], {"why_withheld": True})])
def test_d_cg_6_a_reason_is_told_if_the_domain_has_it_and_otherwise_that_there_is_one(why, told):
    assert cleaned({"x": [{"n": 1, "why": why}]}) == {"x": [{"n": 1, **told}]}


@needs_opa
def test_d_cg_6_a_failure_that_was_read_says_that_a_reason_was_withheld(room):  # noqa: F811
    room.submitted()
    code, out = room.call("workflow.context@1", {"target": "report"})
    assert code == 0 and {g["why"] for g in out["result"]["gaps"]} <= context.REASONS | demo.DocumentsHost.reasons and "why_withheld" not in json.dumps(out)
    room.log.write_text("{ secret-text")
    code, out = room.call("workflow.context@1", {"target": "report"})
    assert code == 0 and out["result"]["sources"]["executor"]["why_withheld"] is True and "secret-text" not in json.dumps(out)
    assert "why" not in out["result"]["sources"]["executor"]


def told_in(text, *calls):
    """Every reason that the code writes: what it assigns to one, and the second argument of a gap."""
    found = set()
    for node in ast.walk(ast.parse(text)):
        if isinstance(node, ast.Assign):
            targets = [n.id for t in node.targets for n in ast.walk(t) if isinstance(n, ast.Name)]
            if {"why", "reason"} & set(targets):
                found |= {n.value for n in ast.walk(node.value) if isinstance(n, ast.Constant) and isinstance(n.value, str)}
        elif isinstance(node, ast.Call) and getattr(node.func, "attr", getattr(node.func, "id", None)) in ("gap", "EvidenceGap", *calls):
            first = node.args[0 if getattr(node.func, "id", None) == "EvidenceGap" else 1]
            found |= {n.value for n in ast.walk(first) if isinstance(n, ast.Constant)}
    return {w for w in found if isinstance(w, str) and re.fullmatch(r"[a-z]+(_[a-z]+)+", w)}


def test_the_domain_of_software_has_every_reason_that_its_code_writes():
    source = {name: (ROOT / "src" / name).read_text(encoding="utf-8") for name in (
        "sawe_dev/findings.py", "sawe_dev/operations.py", "sawe_dev/context.py", "sawe_dev/effect_verification/reviews.py", "sawe_dev/published.py",
        "sawe_orca/acp.py", "sawe_orca/evidence.py", "sawe_orca/runtime.py")}
    written = set().union(*(told_in(source[name]) for name in ("sawe_dev/findings.py", "sawe_dev/operations.py", "sawe_dev/context.py", "sawe_orca/acp.py")))
    known = {"operation_in_progress", "operation_overlap_unknown", "supersedes"}
    assert len(written) >= 25 and written - known <= REASONS, written - known - REASONS
    everything = "\n".join(source.values())
    composed = {"comments_not_read", "reviews_not_read"}
    assert not [r for r in REASONS - composed if f'"{r}"' not in everything]  # and none that is not there
