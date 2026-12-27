"""Which commands an open operation is told to take next, in the answer of ``step`` (SEP-0004, E2-04 to E2-07 and E2-09).

``CONTRACT`` is written from the decisions, and not from the machine nor from the code that it replaced: D-G2-8 and D-G3-1 (a
review that owes its publication is published before it is tracked, unless its worker did not end well), D-120-1 and A-05 (a
tracked one may still be published, and one whose PR moved is not waited for). In any other case, what G-1 says (R95-04)."""
from __future__ import annotations

import itertools
import json
from types import SimpleNamespace

import pytest

from acp_fixtures import H3, REPO
from sawe.guided import operation_commands
from sawe.journal import Journal
from sawe.machine import ADMITTED, REFUSED, UNKNOWN, Machine
from sawe.qualification import APPROVED, Table, compare
from sawe_orca import dispatch_pilot
from sawe_orca.dispatch_pilot import guided_main, pilot_runtime
from sawe_orca.github import GitHubError
from test_dispatch_contracts_and_pilot import AGENT, SELECTOR, TARGET, TASK, architect, material
from test_documents import needs_opa
from test_guided_step import GuidedDocs, demo
from test_managed import MODEL
from test_software_guided_step import CORRECT, GuidedYard, blocking, corrected, verdict

TRACK, RECONCILE, RECOVER, CLOSE = "operation track", "reconcile", "operation recover", "operation close"
OFFERED = (TRACK, RECONCILE, RECOVER)
CONTRACT = Table({"state": ("intended", "submitted", "worker_completed", "uncertain"), "owes": (True, False),
                  "worker": ("running", "succeeded", "failed", "cancelled", "unknown"), "pr": ("same", "moved", "not read")}, [
    {"id": "G1", "when": {"state": ["intended"]}, "commands": [TRACK, RECONCILE], "awaits": None},
    {"id": "G2", "when": {"state": ["uncertain"]}, "commands": [TRACK, RECONCILE, RECOVER], "awaits": None},
    {"id": "G3", "when": {"state": ["submitted", "worker_completed"], "owes": [False]}, "commands": [TRACK, RECONCILE], "awaits": None},
    {"id": "S1", "when": {"state": ["submitted"], "owes": [True], "worker": ["running", "unknown"]}, "commands": [], "awaits": "publication"},
    {"id": "S2", "when": {"state": ["submitted"], "owes": [True], "worker": ["failed", "cancelled"]},
     "commands": [TRACK, RECONCILE], "awaits": None},
    {"id": "S3", "when": {"state": ["submitted"], "owes": [True], "worker": ["succeeded"], "pr": ["same", "not read"]},
     "commands": [], "awaits": "publication"},
    {"id": "S4", "when": {"state": ["submitted"], "owes": [True], "worker": ["succeeded"], "pr": ["moved"]},
     "commands": [TRACK], "awaits": "another_attempt"},
    {"id": "W1", "when": {"state": ["worker_completed"], "owes": [True], "worker": ["succeeded"], "pr": ["same", "not read"]},
     "commands": [CLOSE], "awaits": "publication"},
    {"id": "W2", "when": {"state": ["worker_completed"], "owes": [True], "worker": ["succeeded"], "pr": ["moved"]},
     "commands": [CLOSE], "awaits": "another_attempt"},
    {"id": "W3", "when": {"state": ["worker_completed"], "owes": [True], "worker": ["running", "failed", "cancelled", "unknown"]},
     "commands": [CLOSE], "awaits": "another_attempt"}])
PUBLICATION = {"same": {"possible": True, "reasons": [], "authorization": "in_time"},
               "moved": {"possible": False, "reasons": ["SNAPSHOT_CHANGED"], "authorization": "in_time"},
               "not read": {"possible": None, "reasons": ["GITHUB_UNAVAILABLE"], "authorization": "in_time"}}
REVIEW = {"writes": False, "contract": {"id": "c"}}
MAYBE, NOT_SENT = {"unsent": None}, {"unsent": "no_credential"}  # that it was sent, or may have been, is told alike
OWES = {True: [(REVIEW, []), (REVIEW, [NOT_SENT])],
        False: [(REVIEW, [MAYBE]), (REVIEW, [NOT_SENT, MAYBE]), ({**REVIEW, "writes": True}, []), ({"contract": {"id": "c"}}, []),
                ({"writes": False}, []), (None, []), ("no record", [])]}


def told(case, offered=OFFERED, operation="o"):
    """The operation as the answer has it, key by key in the order that is written."""
    row = CONTRACT.row(case)
    commands = [c for c in row["commands"] if c in offered or c == CLOSE]  # to close is told whatever is offered
    op = {"operation_id": operation, "state": case["state"], "commands": commands}
    if case["owes"] and case["state"] in ("submitted", "worker_completed"):
        read = {"worker": case["worker"]}
        awaits = {} if row["awaits"] is None else {"awaits": row["awaits"]}
        op |= {**awaits, **read} if case["state"] == "submitted" else {**read, **awaits}
        op |= {"publication": PUBLICATION[case["pr"]]} if case["worker"] == "succeeded" else {}
    return op


def answers(case, record, calls, offered):
    """What the real method answers, and what it read to say it."""
    runtime, asked = pilot_runtime(REPO, orca=object(), github=object()), []
    runtime._worker_told = lambda *_: asked.append("worker") or case["worker"]
    runtime._publication = lambda *_: asked.append("publication") or PUBLICATION[case["pr"]]
    row = None if record == "no record" else {"expectation": None if record is None else json.dumps(record)}
    journal = SimpleNamespace(get=lambda _: row, calls=lambda _: calls)
    op = {"operation_id": "o", "state": case["state"], "commands": operation_commands(case["state"], offered=offered)}
    return json.dumps(runtime.guided_operations(journal, [op])), asked


def test_e2_07_the_contract_has_every_case():
    report = CONTRACT.check()
    assert report.status == APPROVED and report.counts["combinations"] == 120


def test_e2_05_e2_07_the_answer_is_the_one_of_the_contract_in_every_case():
    subsets = [c for n in range(4) for c in itertools.combinations(OFFERED, n)]
    expected, observed = [], []
    for case in CONTRACT.combinations():
        for (n, (record, calls)), offered in itertools.product(enumerate(OWES[case["owes"]]), subsets):
            name = [*case.values(), n, offered]
            looked = case["owes"] and case["state"] in ("submitted", "worker_completed")
            reads = ["worker"] * looked + ["publication"] * (looked and case["worker"] == "succeeded")
            expected.append((name, [json.dumps([told(case, offered)]), reads]))
            observed.append((name, list(answers(case, record, calls, offered))))
    report = compare(expected, observed)
    assert report.status == APPROVED, report.violations[:3]
    assert report.counts["cases"] == 60 * (2 + 7) * 8


def test_e2_04_the_machine_says_what_is_not_known_and_what_does_not_serve():
    ask = dispatch_pilot.FOLLOW.decide
    waits = ask("submitted", "track", {"owes_publication": True})
    assert (waits.kind, waits.missing) == (UNKNOWN, ("still_applies", "worker"))
    unread = ask("submitted", "track", {"owes_publication": True, "worker": "succeeded", "still_applies": None})
    assert (unread.kind, unread.missing) == (UNKNOWN, ("still_applies",))
    runs = ask("submitted", "track", {"owes_publication": True, "worker": "running"})
    assert (runs.kind, runs.unmet) == (REFUSED, ("owes_publication", "worker"))
    # As A-05 says: of a PR that moved, only ``operation track`` is told.
    assert ask("submitted", "reconcile", {"owes_publication": True, "worker": "succeeded", "still_applies": False}).kind == REFUSED
    for state in dispatch_pilot.FOLLOW.terminal:
        assert {ask(state, e, {"owes_publication": False}).code for e in dispatch_pilot.FOLLOW.events} == {"terminal"}


def admits_only(monkeypatch, owner, event):
    """Gives ``owner`` a machine that admits ``event`` in ``uncertain``, and nothing else."""
    follow = owner.FOLLOW
    monkeypatch.setattr(owner, "FOLLOW", Machine({
        "schema": "sawe.machine@1", "id": "other", "version": 1, "states": list(follow.states), "terminal": list(follow.terminal),
        "facts": {k: list(v) for k, v in follow.facts.items()}, "events": list(follow.events),
        "transitions": [{"id": "T", "event": event, "from": ["uncertain"], "when": {}}]}))


def test_e2_05_who_decides_is_the_machine(monkeypatch):
    """Mutation 8: what it does not admit is not told, whatever the facts."""
    admits_only(monkeypatch, dispatch_pilot, "recover")
    for case in CONTRACT.combinations():
        op, = json.loads(answers(case, *OWES[case["owes"]][0], OFFERED)[0])
        assert op["commands"] == ([RECOVER] if case["state"] == "uncertain" else [])


def test_e2_05_a_command_that_the_machine_does_not_have_stays_and_none_is_told_twice():
    runtime = pilot_runtime(REPO, orca=object(), github=object())
    runtime._worker_told = lambda *_: "failed"
    journal = SimpleNamespace(get=lambda _: {"expectation": json.dumps(REVIEW)}, calls=lambda _: [])
    op, = runtime.guided_operations(journal, [{"operation_id": "o", "state": "worker_completed", "commands": ["operation show", TRACK, CLOSE]}])
    assert op["commands"] == ["operation show", CLOSE]


def test_e2_06_what_is_not_known_is_told_to_the_machine_as_not_known(monkeypatch):
    """The commands would be the same if a worker that nobody could read was told as one that runs, and the reason would not."""
    heard, follow = [], dispatch_pilot.FOLLOW
    monkeypatch.setattr(dispatch_pilot, "FOLLOW", SimpleNamespace(
        decide=lambda state, event, facts: heard.append(dict(facts)) or follow.decide(state, event, facts)))
    known = {"owes": True, "state": "submitted", "pr": "same"}
    for case, facts in (({**known, "worker": "unknown"}, {"worker": None, "still_applies": None}),
                        ({**known, "worker": "running"}, {"worker": "running", "still_applies": None}),
                        ({**known, "worker": "succeeded", "pr": "not read"}, {"worker": "succeeded", "still_applies": None}),
                        ({**known, "worker": "succeeded", "pr": "moved"}, {"worker": "succeeded", "still_applies": False})):
        heard.clear()
        answers(case, REVIEW, [], OFFERED)
        assert heard and all(told_of == {"owes_publication": True, **facts} for told_of in heard)


# --- through the command line, as it is printed (E2-07) -------------------------------------------------------------------

@pytest.fixture
def desk(tmp_path, capsys):
    d = architect(GuidedYard(tmp_path, capsys))
    d.with_config(planning="dev.review-cycle@2")
    d.grant.write_text("{}")
    d.journal
    return d


ENDS = {"running": ("ready", "live"), "succeeded": ("succeeded", "exited"), "failed": ("failed", "exited"),
        "cancelled": ("cancelled", "exited"), "unknown": ("failed", "unverifiable")}
WORKERS = [(w, p) for w in ENDS for p in (PUBLICATION if w == "succeeded" else ("same",))]
CLASSES = [("intended", False, "running", "same"), ("uncertain", True, "running", "same"),
           *((s, True, *found) for s in ("submitted", "worker_completed") for found in WORKERS),
           ("submitted", False, "succeeded", "same"), ("worker_completed", False, "succeeded", "same"),
           ("correction", False, "running", "same")]


def prepared(desk, monkeypatch, state, owes, worker, pr):
    """A real operation, dispatched through ``step``, and brought to be of this class."""
    if state == "correction":  # it writes: it owes no publication
        blocking(desk)
        asked = desk.step(*CORRECT)[1]["proposal"]["parameters"]
        desk.serves = "developer"
        desk.authorize("dispatch_developer", asked=material("correction", findings=asked["findings"]))
        return desk.live(*CORRECT)[1]["operation_id"]
    corrected(desk)
    if state == "intended":
        from sawe import coordination
        with monkeypatch.context() as patch:
            patch.setattr(coordination, "attempt", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("cut off")))
            assert desk.live()[0] == 1
        return desk.journal.pending()[0]["operation_id"]
    out = desk.live()[1]
    dispatch, operation = out["receipt"]["dispatchId"], out["operation_id"]
    if state == "uncertain":
        desk.journal.mark(operation, "uncertain", detail="lost receipt")
    if state == "worker_completed":
        assert desk.ends(dispatch)["state"] == "worker_completed"
    desk.host.finish(dispatch, *ENDS[worker])
    if not owes:  # a call that may have been sent
        binding = json.loads(desk.journal.get(operation)["expectation"])["contract"]["binding"]
        desk.journal.begin_call(operation, execution=binding["execution"], effect="review", intent={})
    if pr == "moved":
        desk.pull.head = H3
    return operation


@needs_opa
@pytest.mark.parametrize("state, owes, worker, pr", CLASSES)
def test_e2_07_each_class_is_printed_by_step_as_the_contract_says(desk, monkeypatch, state, owes, worker, pr):
    operation = prepared(desk, monkeypatch, state, owes, worker, pr)
    runtime = pilot_runtime(REPO, **desk.transports(), validator=desk.validate, runtimes={})
    if pr == "not read":  # GitHub stops answering after the plan was made
        guided = runtime.guided_operations

        def unread(*_):
            raise GitHubError("HTTP 502")

        def then(*given):
            with monkeypatch.context() as patch:
                patch.setattr(runtime, "_pull", unread)
                return guided(*given)
        monkeypatch.setattr(runtime, "guided_operations", then)
    case = {"state": "submitted" if state == "correction" else state, "owes": owes, "worker": worker, "pr": pr}
    before = desk.counts()
    for more, code, status in (((), 0, "blocked"), (("--confirm", "0" * 64, "--live"), 2, "refused")):
        got = guided_main([TARGET, "--task", TASK, "--worktree", SELECTOR, "--agent", AGENT, "--model", MODEL,
                           *(CORRECT if state == "correction" else ()), *more], config_dir=desk.path, state_dir=desk.path / "state",
                          authorization=desk.grant, profile="p", repository=REPO, runtime=runtime)
        text = desk.capsys.readouterr().out
        assert (got, json.loads(text)["status"]) == (code, status)
        assert f'"operations": {json.dumps([told(case, operation=operation)])}' in text
    assert desk.counts() == before


@needs_opa
def test_e2_07_after_the_publication_step_offers_to_track_again(desk):
    corrected(desk)
    out = desk.live()[1]
    desk.host.finish(out["receipt"]["dispatchId"], "succeeded", "exited")
    assert desk.publish(out["receipt"]["dispatchId"], verdict(desk))[0] == 0
    case = {"state": "submitted", "owes": False, "worker": "succeeded", "pr": "same"}
    assert desk.step()[1]["operations"] == [told(case, operation=out["operation_id"])]


# --- a second domain, with a machine of its own (E2-09) -------------------------------------------------------------------

def test_e2_09_the_machine_of_documents_admits_to_track_what_is_not_settled():
    follow = demo.FOLLOW
    assert follow.name == "documents.follow@1" and follow.digest != dispatch_pilot.FOLLOW.digest
    assert {s for s in follow.states if follow.decide(s, "track", {}).kind == ADMITTED} == {
        "intended", "submitted", "worker_completed", "uncertain"}


@needs_opa
def test_e2_09_documents_asks_its_own_machine_whether_to_offer_track(tmp_path, capsys, monkeypatch):
    docs = GuidedDocs(tmp_path, capsys)
    _, proposed = docs.step()
    operation = docs.step("--confirm", proposed["proposal_sha256"], "--live")[1]["operation_id"]

    def commands():
        op, = docs.step()[1]["operations"]
        return op["state"], op["commands"]
    assert commands() == ("submitted", [TRACK])
    with monkeypatch.context() as patch:
        admits_only(patch, demo, "track")
        assert commands() == ("submitted", [])
    Journal(docs.db_path).mark(operation, "uncertain", detail="lost receipt")
    assert commands() == ("uncertain", [TRACK])


def test_e2_09_documents_leaves_the_other_commands_as_they_are(monkeypatch):
    admits_only(monkeypatch, demo, "track")
    given = [{"operation_id": "o", "state": "submitted", "commands": [TRACK, RECONCILE], "more": 1}]
    assert demo.DocumentsHost().guided_operations(None, given) == [{**given[0], "commands": [RECONCILE]}]
