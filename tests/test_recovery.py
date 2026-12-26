"""S-1b3: the receipt of an attempt ``uncertain`` without one, recovered only for the dispatch a human names.

S1B3-01 to S1B3-14 and the scenarios R01 to R16. Orca answers from fixtures that fail if anything is started;
nothing chooses a dispatch by itself.
"""
from __future__ import annotations

import ast
import inspect
import json
import subprocess
import textwrap
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from decision_tables import C, K, RECOVERY as TABLES
from orca_fixtures import listing, workers_answer, worker
from sawe import journal as journal_module, recovery
from sawe.authorization import parameters_digest
from sawe.journal import Journal, JournalError, JournalReading, StaleError
from sawe.profile import ProjectProfile
from sawe.qualification import APPROVED, compare
from sawe.rules import Module, Rules
from sawe_orca import adapter, recovery as orca_recovery
from sawe_orca.adapter import worktree_ref
from sawe_orca.github import GitHub
from sawe_orca.orca import Orca
from sawe_orca.runtime import OrcaRuntime, recovery_material
from test_dispatch_contracts_and_pilot import TASK, Yard, argv, needs_opa

ROOT = Path(__file__).resolve().parents[1]
TARGET, HOST, TREE = "demo/repo#1", "local", "/w/abc"
FORBIDDEN = ("token", "password", "secret", "credential", "authorization_header", "bearer")


# --- fixtures ------------------------------------------------------------------------------------------------------

def stamp(delta=0.0):
    return (datetime.now(timezone.utc) + timedelta(seconds=delta)).strftime("%Y-%m-%d %H:%M:%S")


def full(dispatch, *, task="task_1", directory=TREE, run="run_1", started=0.0, state="ready", liveness="live",
         host=HOST, agent="codex", model="model-a"):
    """What ``worker-show --full`` answers of one dispatch."""
    return {"dispatch": {"id": dispatch, "runId": run, "taskId": task, "hostScope": {"kind": "local", "hostId": host},
                         "dispatchedAt": stamp(started)},
            "worker": {"state": state, "worktreeId": f"repo::{directory}",
                       "startOptions": {"launch": {"requested": {"agent": agent, "model": model},
                                                   "effective": {"agent": agent, "model": model}}}},
            "projection": {"liveness": {"verdict": liveness}}}


class Fake:
    """Orca that lists and shows its workers, counts what it is asked, and fails if anything is started."""

    def __init__(self, **records):
        self.records, self.asked, self.scope, self.on_show = dict(records), [], "all", None

    def __call__(self, args):
        assert "worker-start" not in args, "a worker was started"
        self.asked.append(args[1:3])
        if "worker-show" in args:
            dispatch = args[args.index("--dispatch") + 1]
            shown = sum(1 for a in self.asked if a == ["orchestration", "worker-show"])
            if self.on_show:
                self.on_show(dispatch, shown)
            found = self.records.get(dispatch)
            return {"ok": True, "result": found} if found else {"ok": False, "error": {"code": "dispatch_not_found"}}
        listed = [worker(d, r["worker"]["state"], r["projection"]["liveness"]["verdict"], r["dispatch"]["taskId"])
                  for d, r in self.records.items()]
        return workers_answer(args, listed, scope=self.scope)


def uncertain(journal, *, precall=True, task="task_1", known=(), key="k1", target=TARGET, directory=TREE):
    """A legacy dispatch_developer whose start timed out: uncertain, without a receipt."""
    row, _ = journal.reserve(operation_key=key, capability="dispatch_developer", target=target, executor="orca",
                             profile="p", resource=worktree_ref(HOST, directory),
                             expectation={"execution": {"task": task, "worktree": "identity:abc"}})
    op = row["operation_id"]
    told = {"executor": "orca", "dispatch_ids": list(known), "complete": True} if precall else None
    attempt = journal.begin_attempt(op, **({"precall": told} if told else {}))
    journal.record_failure(op, attempt, "TimeoutExpired: worker-start")
    return op


PROFILE = ProjectProfile(name="p", file=Path("p.json"), domain="d", config={"repository": "demo/repo"})


def grant(journal, op, record, **change):
    material = {k: v for k, v in recovery_material(journal.get(op), record).items()}
    return {"approved": True, "authority_id": "human-1", "expires_at": "2999-01-01T00:00:00Z", "profile": "p",
            "target": journal.get(op)["target"], "capabilities": ["recover_receipt"],
            "parameters_digest": parameters_digest(material), **change}


def observed(fake, dispatch):
    return Orca(runner=fake).worker(dispatch)


def recover(journal, fake, op, dispatch=None, *, authorization=None, dry_run=False, reading=None, reason="it is mine"):
    runtime = OrcaRuntime(orca=Orca(runner=fake), github=GitHub(runner=lambda args: pytest.fail("GitHub was asked")))
    return runtime.recover(journal, PROFILE, journal.get(op), dispatch, reason if dispatch else None,
                           authorization or {}, dry_run=dry_run, reading=reading)


def verdicts(answer):
    return {c["dispatch"]: (c["row"], c.get("code")) for c in answer["candidates"]}


def refuted(journal, fake, op, dispatch, row, code):
    """Refuted by its row, and naming it, with a valid authorization, writes nothing (K06), as R02 does."""
    [found] = [c for c in recover(journal, fake, op)["candidates"] if c["dispatch"] == dispatch]
    assert (found["row"], found["verdict"], found.get("code")) == (row, "refuted", code)
    before = (journal.get(op), journal.events(op))
    named = recover(journal, fake, op, dispatch, authorization=grant(journal, op, observed(fake, dispatch)))
    assert (named["row"], named["code"]) == ("K06", "dispatch_not_candidate")
    assert (journal.get(op), journal.events(op)) == before


# --- S1B3-01 · Part 0 -----------------------------------------------------------------------------------------------

def test_s1b3_01_the_s2b_is_in_main_and_its_decisions_ratified():
    page = (ROOT / "docs/architecture/f06-planning-shadow.md").read_text()
    section = page.split('<a id="s2b"></a>', 1)[1].split("<a id=", 1)[0]
    assert "Em `main` desde [#81]" in section and "pendente de ratificação" not in section
    assert section.count("ratificada pelo mantenedor no merge da #81") == 5
    assert "S-2b, em `main` desde [#81]" in (ROOT / "docs/architecture/roadmap.md").read_text()


# --- S1B3-02, 03 · Part A: the inventory before the call ------------------------------------------------------------

def test_s1b3_02_begin_attempt_records_the_precall_sorted_and_refuses_a_malformed_one(tmp_path):
    journal = Journal(tmp_path / "j.db")
    op = journal.reserve(operation_key="k", capability="c", target="t#1")[0]["operation_id"]
    for bad in ({"executor": "orca", "dispatch_ids": ["a", "a"], "complete": True},
                {"executor": "orca", "dispatch_ids": ["a"], "complete": False},
                {"executor": "orca", "dispatch_ids": [""], "complete": True}, {"dispatch_ids": []}):
        before = journal.events(op)
        with pytest.raises(JournalError):
            journal.begin_attempt(op, precall=bad)
        assert journal.events(op) == before and journal.attempts(op) == []
    attempt = journal.begin_attempt(op, precall={"executor": "orca", "dispatch_ids": ["d2", "d1"], "complete": True})
    detail = json.loads(journal.events(op)[-1]["detail"])
    assert detail == {"attempt_id": attempt, "number": 1,
                      "precall": {"executor": "orca", "dispatch_ids": ["d1", "d2"], "complete": True}}
    other = journal.reserve(operation_key="k2", capability="c", target="t#2")[0]["operation_id"]
    plain = journal.begin_attempt(other)
    assert json.loads(journal.events(other)[-1]["detail"]) == {"attempt_id": plain, "number": 1}  # as in main


def test_s1b3_03_execute_records_every_listed_dispatch_without_another_reading(tmp_path):
    from test_reliability import cfg, github_runner
    calls = []
    known = [worker("old1", "succeeded", "exited"), worker("live1", "running", "live")]

    def run(args):
        calls.append(args[1:3])
        if "worker-start" in args:
            return {"ok": True, "result": {"dispatchId": "d1", "taskId": "task_abc"}}
        if "worktree" in args:
            from orca_fixtures import shown
            return shown(args)
        return workers_answer(args, known)
    journal = Journal(tmp_path / "j.db")
    domain = adapter.OrcaDomain(cfg(), journal, Orca(runner=run), GitHub(runner=github_runner))
    from sawe import Action
    domain.execute(Action("dispatch_developer", "demo/repo#1"))
    op = journal.pending()[0]["operation_id"]
    precall = next(json.loads(e["detail"])["precall"] for e in journal.events(op) if e["kind"] == "attempt")
    assert precall == {"executor": "orca", "dispatch_ids": ["live1", "old1"], "complete": True}  # exited one too
    assert calls.count(["orchestration", "worker-list"]) == 2  # execute and its recheck, as before


@needs_opa
def test_s1b3_03_the_pilot_records_every_listed_dispatch(tmp_path, capsys):
    yard = Yard(tmp_path, capsys)
    before = yard.host.dispatch(7, "reviewer")
    yard.host.finish(before, "succeeded")
    dispatch = yard.reviewed()
    op = yard.record(dispatch)["operation_id"]
    precall = next(json.loads(e["detail"])["precall"] for e in yard.journal.events(op) if e["kind"] == "attempt")
    assert before in precall["dispatch_ids"] and dispatch not in precall["dispatch_ids"]


# --- S1B3-04 · parity of sawe.recovery with tables C and K ------------------------------------------------------------

def judged(rules, *, together=True):
    """Every candidate and every operation of the tables, and all that ``rules`` conclude, of whoever it is.

    An answer is of the run that gave it: what one says of a fact that only another was given is of nobody."""
    given = [(template, table, f"{name}{i}", case) for template, table, name in (("candidate", C, "c"), ("operation", K, "k"))
             for i, case in enumerate(table.combinations())]
    kinds = {"judged": ("candidate", "verdict"), "decided": ("operation", "kind")}
    due, told = ({wanted: [] for wanted in kinds} for _ in range(2))
    for run, batch in enumerate([given] if together else [[one] for one in given]):
        found = rules.conclude([(template, {"id": i, **case}) for template, _, i, case in batch], tuple(kinds))
        of = {i: case for _, _, i, case in batch}
        for wanted, (asked, what) in kinds.items():
            due[wanted] += [([run, i, case], [table.row(case)["says"][k] for k in ("row", what, "code")])
                            for template, table, i, case in batch if template == asked]
            told[wanted] += [([run, d["id"], of.get(d["id"])], [d["row"], d[what], d["code"]]) for d in found[wanted]]
    return [compare(due[wanted], told[wanted]) for wanted in kinds]


@pytest.mark.parametrize("together", [False, True])
def test_s1b3_04_recovery_clp_concludes_what_the_tables_say(together):
    found = judged(recovery.RULES, together=together)
    assert [f.status for f in found] == [APPROVED, APPROVED], [f.violations[:3] for f in found]
    assert [f.counts["cases"] for f in found] == [144, 288]


FIRST_RULE = "(defrule C01"


@pytest.mark.parametrize("old, new, wrong", [
    ('(code "start_unknown")', '(code "execution_unknown")', [{("different", "C08")}, set()]),
    ('(row "K07") (kind "refused")', '(row "K07") (kind "recover")', [set(), {("different", "K07")}]),
    (FIRST_RULE, '(defrule again (logical (candidate (id ?x) (bound "elsewhere") (reading "complete")))\n'
          '  => (assert (judged (id ?x) (row "C01") (verdict "refuted"))))\n' + FIRST_RULE, [{("repeated", "C02")}, set()]),
    (FIRST_RULE, '(defrule ghost (logical (operation (id ?x)))\n'
          '  => (assert (decided (id "ghost") (row "K01") (kind "list"))))\n' + FIRST_RULE, [set(), {("stranger", None)}])],
    ids=["C", "K", "said twice", "of no operation"])
def test_q1_09_a_rule_that_says_something_else_is_found(tmp_path, old, new, wrong):
    text = recovery.MODULE.file.read_text(encoding="utf-8")
    assert text.count(old) == 1
    (tmp_path / "changed.clp").write_text(text.replace(old, new), encoding="utf-8")
    found = judged(Rules(Module("sawe.recovery", 1, tmp_path / "changed.clp")))
    assert [{(v["kind"], v["expected"][0] if "expected" in v else None) for v in f.violations} for f in found] == wrong


def test_r127_01_an_answer_of_another_run_is_of_nobody(tmp_path):
    """Two candidates of C01, each with the ID of the other. Together nothing tells them apart: their answers are equal."""
    one, other = [f"c{i}" for i, case in enumerate(C.combinations()) if C.row(case)["says"]["row"] == "C01"][:2]
    text, old = recovery.MODULE.file.read_text(encoding="utf-8"), '(judged (id ?x) (row "C01")'
    assert text.count(old) == 1
    swapped = f'(judged (id (if (eq ?x "{one}") then "{other}" else (if (eq ?x "{other}") then "{one}" else ?x))) (row "C01")'
    (tmp_path / "changed.clp").write_text(text.replace(old, swapped), encoding="utf-8")
    rules = Rules(Module("sawe.recovery", 1, tmp_path / "changed.clp"))
    assert [f.status for f in judged(rules)] == [APPROVED, APPROVED]
    c, k = judged(rules, together=False)
    assert sorted(v["kind"] for v in c.violations) == ["missing", "missing", "stranger", "stranger"] and k.status == APPROVED


@pytest.mark.parametrize("together", [False, True])
def test_r127_01_a_conclusion_that_the_run_did_not_ask_for_is_of_nobody(tmp_path, together):
    text, old = recovery.MODULE.file.read_text(encoding="utf-8"), '(assert (judged (id ?x) (row "C10")'
    assert text.count(old) == 1
    (tmp_path / "changed.clp").write_text(text.replace(old, '(assert (decided (id ?x) (row "K05") (kind "list")) (judged (id ?x) (row "C10")'),
                                          encoding="utf-8")
    c, k = judged(Rules(Module("sawe.recovery", 1, tmp_path / "changed.clp")), together=together)
    assert c.status == APPROVED and {v["kind"] for v in k.violations} == {"stranger"}


def test_s1b3_04_k05_lists_and_never_recovers():
    assert {k["kind"] for k in TABLES["k_cases"] if k["row"] == "K05"} == {"list"}


# --- S1B3-05, 06, 07 · Journal.recover_receipt ----------------------------------------------------------------------

def _recovered(journal, op, dispatch="d9", **change):
    attempt = journal.attempts(op)[-1]["attempt_id"]
    _, revision = journal.current(op)
    how = {"dispatch_id": dispatch, "evidence": {"row_c": "C10"}, "authority": {"id": "human-1"}, "revision": revision,
           **change}
    return journal.recover_receipt(op, change.pop("attempt_id", attempt), {"dispatchId": dispatch}, **how)


def test_s1b3_05_recover_receipt_refuses_and_writes_nothing(tmp_path):
    journal = Journal(tmp_path / "j.db")
    op = uncertain(journal)
    other = uncertain(journal, key="k2", target="demo/repo#2", directory="/w/two")
    journal.adopt(operation_key="r", capability="c", target="demo/repo#3", dispatch_id="taken", expectation={},
                  executor="orca")
    before = (journal.get(op), journal.attempts(op), journal.events(op))
    with pytest.raises(JournalError, match="already bound"):
        _recovered(journal, op, "taken")
    with pytest.raises(StaleError):
        _recovered(journal, op, revision=0)
    with pytest.raises(JournalError, match="not the current attempt"):
        journal.recover_receipt(op, journal.attempts(other)[-1]["attempt_id"], {}, dispatch_id="d9", evidence={},
                                authority={}, revision=journal.current(op)[1])
    assert (journal.get(op), journal.attempts(op), journal.events(op)) == before
    submitted = journal.reserve(operation_key="s", capability="c", target="demo/repo#4", executor="orca")[0]["operation_id"]
    with pytest.raises(JournalError, match="not uncertain"):
        journal.recover_receipt(submitted, "at_x", {}, dispatch_id="d9", evidence={}, authority={},
                                revision=journal.current(submitted)[1])
    received = uncertain(journal, key="k5", target="demo/repo#5", directory="/w/five")
    journal.mark(received, "failed")  # an attempt with a receipt, then uncertain again, is no recovery
    journal.reopen(received, "again")
    attempt = journal.begin_attempt(received)
    journal.record_receipt(received, attempt, {"dispatchId": "dr"}, dispatch_id="dr")
    journal.mark(received, "uncertain")
    with pytest.raises(JournalError, match="with a receipt"):
        _recovered(journal, received, "d8")


def test_s1b3_06_mark_still_cannot_take_uncertain_to_submitted(tmp_path):
    journal = Journal(tmp_path / "j.db")
    op = uncertain(journal)
    with pytest.raises(JournalError, match="invalid transition"):
        journal.mark(op, "submitted")
    assert journal_module._TRANSITIONS["uncertain"] == {"committed", "failed", "not_committed", "abandoned",
                                                        "worker_completed"}


def test_s1b3_05_07_recover_receipt_records_one_event_with_its_evidence(tmp_path):
    journal = Journal(tmp_path / "j.db")
    op = uncertain(journal)
    row = _recovered(journal, op, evidence={"row_c": "C10", "reason": "mine"})
    assert (row["state"], row["dispatch_id"], row["detail"]) == ("submitted", "d9", "receipt_recovered")
    assert journal.attempts(op)[-1]["state"] == "submitted" and row["resource"] == worktree_ref(HOST, TREE).key
    event = journal.events(op)[-1]
    assert event["kind"] == "receipt_recovered"
    assert set(json.loads(event["detail"])) == {"attempt_id", "dispatch_id", "evidence", "authority"}


# --- R01 to R16 ---------------------------------------------------------------------------------------------------------

def test_r01_a_lost_start_lists_its_one_candidate_and_recovers_only_when_named(tmp_path):
    journal, fake = Journal(tmp_path / "j.db"), Fake(old=full("old", started=-3600))
    op = uncertain(journal, known=["old"])
    fake.records["d9"] = full("d9")
    listed = recover(journal, fake, op)
    assert (listed["row"], listed["kind"]) == ("K05", "list") and verdicts(listed)["d9"] == ("C10", None)
    assert journal.get(op)["state"] == "uncertain"  # a single candidate is only listed
    done = recover(journal, fake, op, "d9", authorization=grant(journal, op, observed(fake, "d9")))
    assert (done["row"], done["kind"]) == ("K10", "recover")
    assert (journal.get(op)["state"], journal.get(op)["dispatch_id"]) == ("submitted", "d9")
    evidence = json.loads(journal.events(op)[-1]["detail"])["evidence"]
    assert evidence["row_c"] == "C10" and evidence["precall"] == "recorded" and evidence["reason"] == "it is mine"
    assert len(evidence["readings"]) == 2 and evidence["rules"]["sawe.recovery"] == 1
    assert not any(word in json.dumps(evidence).lower() for word in FORBIDDEN)  # S1B3-07


def test_r02_a_dispatch_listed_before_the_call_is_refuted(tmp_path):
    journal, fake = Journal(tmp_path / "j.db"), Fake(d9=full("d9"))
    op = uncertain(journal, known=["d9"])
    assert verdicts(recover(journal, fake, op))["d9"] == ("C04", "existed_before_attempt")
    named = recover(journal, fake, op, "d9", authorization=grant(journal, op, observed(fake, "d9")))
    assert (named["row"], named["code"]) == ("K06", "dispatch_not_candidate") and journal.get(op)["state"] == "uncertain"


def test_r03_the_same_task_in_another_workspace_is_refuted(tmp_path):
    journal, fake = Journal(tmp_path / "j.db"), Fake(d9=full("d9", directory="/w/other"))
    op = uncertain(journal)
    refuted(journal, fake, op, "d9", "C03", "execution_differs")


def test_r04_a_dispatch_of_another_operation_is_refuted(tmp_path):
    journal, fake = Journal(tmp_path / "j.db"), Fake(d9=full("d9"))
    op = uncertain(journal)
    journal.adopt(operation_key="r", capability="c", target="demo/repo#3", dispatch_id="d9", expectation={},
                  executor="orca")
    refuted(journal, fake, op, "d9", "C02", "dispatch_bound_elsewhere")


def test_r05_a_start_long_after_the_attempt_is_refuted(tmp_path):
    journal, fake = Journal(tmp_path / "j.db"), Fake(d9=full("d9", started=600))
    op = uncertain(journal)
    refuted(journal, fake, op, "d9", "C06", "started_after_window")


def test_r05_a_start_before_the_attempt_is_refuted(tmp_path):
    journal, fake = Journal(tmp_path / "j.db"), Fake(d9=full("d9", started=-600))
    op = uncertain(journal)
    refuted(journal, fake, op, "d9", "C05", "started_before_attempt")


def test_r06_an_incomplete_inventory_makes_every_candidate_unverifiable(tmp_path):
    journal, fake = Journal(tmp_path / "j.db"), Fake(d9=full("d9"))
    fake.scope = "run"  # Orca listed one Run, not all
    op = uncertain(journal)
    listed = recover(journal, fake, op, "d9", authorization=grant(journal, op, observed(fake, "d9")))
    assert verdicts(listed) == {"d9": ("C01", "inventory_incomplete")}
    assert (listed["row"], listed["code"]) == ("K06", "dispatch_not_candidate")


def test_r07_an_older_attempt_without_precall_is_a_weaker_candidate_and_says_so(tmp_path):
    journal, fake = Journal(tmp_path / "j.db"), Fake(d9=full("d9"))
    op = uncertain(journal, precall=False)
    assert verdicts(recover(journal, fake, op))["d9"] == ("C09", "precall_unknown")
    done = recover(journal, fake, op, "d9", authorization=grant(journal, op, observed(fake, "d9")))
    assert done["kind"] == "recover"
    evidence = json.loads(journal.events(op)[-1]["detail"])["evidence"]
    assert (evidence["precall"], evidence["code_c"]) == ("unknown", "precall_unknown")


def test_r08_two_candidates_are_listed_and_the_one_named_keeps_the_other_as_alternative(tmp_path):
    journal, fake = Journal(tmp_path / "j.db"), Fake(d8=full("d8"), d9=full("d9"))
    op = uncertain(journal)
    assert {d: v[0] for d, v in verdicts(recover(journal, fake, op)).items()} == {"d8": "C10", "d9": "C10"}
    done = recover(journal, fake, op, "d9", authorization=grant(journal, op, observed(fake, "d9")))
    assert done["kind"] == "recover"
    assert [a["dispatch"] for a in done["evidence"]["alternatives"]] == ["d8"]


def test_r09_a_change_while_it_is_read_abstains(tmp_path):
    journal, fake = Journal(tmp_path / "j.db"), Fake(d9=full("d9"))
    op = uncertain(journal)
    fake.on_show = lambda dispatch, n: n == 2 and journal.record_observation(op, {"tracked": True})
    answer = recover(journal, fake, op, "d9", authorization=grant(journal, op, observed(Fake(d9=full("d9")), "d9")))
    assert (answer["row"], answer["code"]) == ("K04", "journal_changed") and journal.get(op)["state"] == "uncertain"


def test_r09_a_change_between_the_decision_and_the_writing_is_stale(tmp_path, monkeypatch):
    journal, fake = Journal(tmp_path / "j.db"), Fake(d9=full("d9"))
    op = uncertain(journal)
    decide = recovery.decide

    def late(*args, **kwargs):
        found = decide(*args, **kwargs)
        journal.record_observation(op, {"late": True})
        return found
    monkeypatch.setattr(recovery, "decide", late)
    answer = recover(journal, fake, op, "d9", authorization=grant(journal, op, observed(fake, "d9")))
    assert (answer["row"], answer["kind"]) == ("K04", "abstain") and journal.get(op)["state"] == "uncertain"


def test_r10_r11_an_operation_with_a_receipt_or_submitted_is_not_recovered(tmp_path):
    journal, fake = Journal(tmp_path / "j.db"), Fake(d9=full("d9"))
    received = journal.reserve(operation_key="k", capability="c", target=TARGET, executor="orca")[0]["operation_id"]
    journal.record_receipt(received, journal.begin_attempt(received), {"dispatchId": "dr"}, dispatch_id="dr")
    assert (recover(journal, fake, received)["row"]) == "K02"  # R11: submitted
    journal.mark(received, "uncertain")
    assert recover(journal, fake, received, "d9")["row"] == "K03"  # R10: uncertain with its receipt


def test_r12_dry_run_would_recover_and_the_file_is_unchanged(tmp_path):
    path = tmp_path / "j.db"
    journal, fake = Journal(path), Fake(d9=full("d9"))
    op = uncertain(journal)
    before = path.read_bytes()
    with _copy(path) as copy:
        answer = recover(journal, fake, op, "d9", dry_run=True, reading=copy)
    assert (answer["row"], answer["kind"]) == ("K08", "would_recover") and path.read_bytes() == before
    assert answer["expectation"]["contract"] is None  # R82-01: a legacy operation has no contract to decide


def _copy(path):
    from contextlib import closing
    return closing(JournalReading(path))


@pytest.mark.parametrize("change", [{"approved": False}, {"authority_id": None}, {"grant_mode": "scoped"},
                                    {"capabilities": ["abandon_operation"]}, {"parameters_digest": "x"}])
def test_r13_s1b3_11_without_an_exact_human_authorization_nothing_is_recovered(tmp_path, change):
    journal, fake = Journal(tmp_path / "j.db"), Fake(d9=full("d9"))
    op = uncertain(journal)
    authorization = {k: v for k, v in grant(journal, op, observed(fake, "d9"), **change).items() if v is not None}
    answer = recover(journal, fake, op, "d9", authorization=authorization)
    assert (answer["row"], answer["code"]) == ("K09", "authorization_required") and journal.get(op)["state"] == "uncertain"


def test_r15_two_readings_that_differ_are_unverifiable(tmp_path):
    journal, fake = Journal(tmp_path / "j.db"), Fake(d9=full("d9"))
    op = uncertain(journal)

    def change(dispatch, n):
        if n == 2:
            fake.records[dispatch] = full(dispatch, run="run_2")
    fake.on_show = change
    assert verdicts(recover(journal, fake, op))["d9"] == ("C01", "inventory_incomplete")


def test_r16_a_dispatch_orca_does_not_know_is_no_candidate(tmp_path):
    journal, fake = Journal(tmp_path / "j.db"), Fake()
    op = uncertain(journal)
    answer = recover(journal, fake, op, "ghost", authorization={"approved": True})
    assert (answer["row"], answer["code"]) == ("K06", "dispatch_not_candidate") and answer["candidates"] == []


# --- R14, S1B3-10 · the expectation: one function, from what was recorded ----------------------------------------------

class Lost(Yard):
    """A pilot whose ``worker-start`` reaches Orca and starts the worker, but whose answer never arrives."""

    lost = False

    def orca(self, args):
        answer = super().orca(args)
        if self.lost and args[1:3] == ["orchestration", "worker-start"]:
            raise subprocess.TimeoutExpired("orca", 90)
        return answer


def _lost(tmp_path, capsys):
    yard = Lost(tmp_path, capsys)
    yard.authorize()
    yard.lost = True
    code, _ = yard.dispatch(*argv())
    [row] = [r for r in yard.journal.pending() if r["state"] == "uncertain"]
    dispatch = next(d for d in yard.host.workers if d not in json.loads(
        next(e["detail"] for e in yard.journal.events(row["operation_id"]) if e["kind"] == "attempt"))["precall"]["dispatch_ids"])
    return yard, row, dispatch


@needs_opa
def test_r14_s1b3_10_the_recovered_expectation_is_the_one_the_start_would_have_bound(tmp_path, capsys):
    normal = Yard(tmp_path / "a", capsys)
    dispatch = normal.reviewed()
    row = normal.record(dispatch)
    record = Orca(runner=normal.orca).worker(dispatch)
    profile = ProjectProfile(name="p", file=Path("p.json"), domain="d",
                             config=json.loads((normal.path / "profiles/p.json").read_text())["config"])
    fact, recovered = orca_recovery.recovered_expectation(row, record, profile.config)
    assert fact == "bound" and recovered == json.loads(row["expectation"])
    # Without the frozen revisions the contract needs, nothing is bound (K07).
    preliminary = json.loads(row["expectation"])
    preliminary["snapshot"] = {"head": None, "base": None, "source": "no_pull_request"}
    assert orca_recovery.recovered_expectation({**row, "expectation": json.dumps(preliminary)}, record,
                                               profile.config) == ("unbindable", None)


def test_s1b3_10_one_expectation_function_for_both_paths():
    source = textwrap.dedent(inspect.getsource(adapter.PurposedDispatch.execute))
    assert "bound_expectation(" in source and "copy.deepcopy(preliminary)" not in source
    assert "bound_expectation(" in inspect.getsource(orca_recovery.recovered_expectation)
    tree = ast.parse(inspect.getsource(orca_recovery))
    assert not {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)} & {"sawe_orca.github", ".github"}


@needs_opa
def test_r01_r14_s1b3_12_a_lost_start_of_the_pilot_is_recovered_by_cli_tracked_and_reconciled(tmp_path, capsys):
    yard, row, dispatch = _lost(tmp_path, capsys)
    op = row["operation_id"]
    listed = yard.run("operation", "recover", op, "--profile", "p")
    assert (listed["row"], listed["kind"]) == ("K05", "list") and dispatch in {c["dispatch"] for c in listed["candidates"]}
    record = Orca(runner=yard.orca).worker(dispatch)
    path = yard.path / "host/recover.json"
    path.write_text(json.dumps(grant(yard.journal, op, record)))
    dry = yard.run("operation", "recover", op, "--profile", "p", "--dispatch", dispatch, "--reason", "it is the one",
                   "--dry-run")
    assert dry["kind"] == "would_recover" and yard.journal.get(op)["state"] == "uncertain"
    done = yard.run("operation", "recover", op, "--profile", "p", "--dispatch", dispatch, "--reason", "it is the one",
                    "--authorization", str(path))
    assert done["kind"] == "recover" and yard.journal.get(op)["state"] == "submitted"
    assert json.loads(yard.journal.get(op)["expectation"])["execution"]["dispatch"] == dispatch
    refused = yard.run("operation", "recover", op, "--profile", "p", code=1)
    assert refused["row"] == "K02"
    yard.host.finish(dispatch, "succeeded")
    from sawe_orca.adapter import reconcile_operations
    [seen] = [o for o in reconcile_operations(yard.journal, Orca(runner=yard.orca)) if o["operation_id"] == op]
    assert (seen["row"], yard.journal.get(op)["state"]) == ("O13", "worker_completed")  # S1B3-12, by the S-1b2


# --- S1B3-09, 14 ---------------------------------------------------------------------------------------------------------

def test_s1b3_09_nothing_is_started_in_any_reading(tmp_path):
    journal, fake = Journal(tmp_path / "j.db"), Fake(d8=full("d8"), d9=full("d9"))
    op = uncertain(journal)
    recover(journal, fake, op)
    recover(journal, fake, op, "d9", authorization=grant(journal, op, observed(fake, "d9")))
    assert {tuple(a) for a in fake.asked} <= {("orchestration", "worker-list"), ("orchestration", "worker-show")}


def test_s1b3_14_the_core_knows_no_executor():
    package = Path(recovery.__file__).parent
    tree = ast.parse((package / "__init__.py").read_text())
    imported = {n.module or "" for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)} | {
        a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    assert not any(m.split(".")[0] in ("sawe_dev", "sawe_orca", "examples") for m in imported)
    import re
    code = re.sub(r";[^\n]*", "", (package / "rules/recovery.clp").read_text())
    assert not re.search(r"\b(orca|github|task|worktree)\b", code, re.I)


# --- R82-01 · the decision to bind a contract is said, and where it comes from ------------------------------------------

@needs_opa
def test_r82_01_the_decision_to_bind_a_contract_is_the_profile_s_at_the_recovery_and_is_said(tmp_path, capsys):
    """The reservation records no contract: only ``bind`` adds one. So the profile at the recovery decides, and says so.

    (A reviewer is never reserved without a contract: the pilot's policy refuses it, CONTRACT_UNSUPPORTED.)"""
    yard, row, dispatch = _lost(tmp_path, capsys)
    op = row["operation_id"]
    assert "contract" not in json.loads(row["expectation"])
    config = json.loads((yard.path / "profiles/p.json").read_text())["config"]
    asked_for = config["operations"]["contracts"]
    yard.with_config(operations={**config["operations"], "contracts": []})  # the profile no longer asks for it
    dry = yard.run("operation", "recover", op, "--profile", "p", "--dispatch", dispatch, "--reason", "mine", "--dry-run")
    assert dry["expectation"]["contract"] == {"decided_by": "profile_at_recovery", "asked": False, "contracts": []}
    yard.with_config(operations={**config["operations"], "contracts": asked_for})  # and then it does
    asked = {"decided_by": "profile_at_recovery", "asked": True, "contracts": asked_for}
    dry = yard.run("operation", "recover", op, "--profile", "p", "--dispatch", dispatch, "--reason", "mine", "--dry-run")
    assert (dry["row"], dry["expectation"]["contract"]) == ("K08", asked)
    listed = yard.run("operation", "recover", op, "--profile", "p")
    assert (listed["row"], listed["expectation"]["contract"]) == ("K05", asked)
    path = yard.path / "host/recover.json"
    path.write_text(json.dumps(grant(yard.journal, op, Orca(runner=yard.orca).worker(dispatch))))
    done = yard.run("operation", "recover", op, "--profile", "p", "--dispatch", dispatch, "--reason", "mine",
                    "--authorization", str(path))
    assert done["kind"] == "recover"
    assert json.loads(yard.journal.events(op)[-1]["detail"])["evidence"]["contract"] == asked
    assert "contract" in json.loads(yard.journal.get(op)["expectation"])  # bound, from what the reservation recorded
