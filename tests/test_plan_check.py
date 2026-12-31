"""P3-a of 1.5.0: steps that somebody else proposes, judged over what is there now (VP-01 to VP-12), and the base of a plan.

The rules are asked over the lamp of ``test_planning``, against an oracle that knows nothing of SAWE; what is told by name, over
the example of documents and over software, with GitHub simulated. Nothing here executes, records or publishes.
"""
from __future__ import annotations

import ast
import hashlib
import itertools
import json
import os
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

import plan_check_oracle as oracle
from acp_fixtures import H2, PR, REPO
from ctk.schema import problem
from sawe import capabilities, planning, planning_ir
from sawe.consumers import CAPABILITIES, QUERY
from sawe.journal import Journal
from sawe.planning import Limits
from sawe.work_unit import ResourceRef
from test_capabilities import desk  # noqa: F401
from test_consumers import EVERY, codes
from test_documents import demo, needs_opa
from test_planning import HUMAN, LAMP, Software, facts, lamp_catalog, reviewed
from test_planning_basis import PROPOSAL, reassessment, told

ROOT = Path(__file__).resolve().parents[1]
CHECK, PLAN = "workflow.plan.check@1", "workflow.plan@1"
CAPS = {"plug_in", "switch", "look", "replace"}
# One of them has a purpose, so that there is one to be wrong about.
TRANSITIONS = tuple({**t, "purpose": "routine"} if t["name"] == "inspect" else t for t in LAMP)
ACTIONS = tuple(t["name"] for t in TRANSITIONS)


def lamp(observed=None, proposed=None, *, data=None, transitions=TRANSITIONS, snapshot="s1", **how):
    built = planning.catalog(data or lamp_catalog(), transitions, capabilities=CAPS)
    return planning.plan(built, facts() if observed is None else observed, human=HUMAN, snapshot=snapshot, proposed=proposed, **how)


def steps(*names):
    return [{"action": n} for n in names]


def judged(*names, observed=None, based_on=None, catalog=None, **how):
    given = {"based_on": based_on, "catalog": catalog}
    return lamp(observed, {"steps": steps(*names), **{k: v for k, v in given.items() if v is not None}}, **how)


def reason(one):
    """A reason as the oracle tells it."""
    code = one["code"]
    if code in ("requirement_unmet", "requirement_unknown"):
        return code, one["step"], one["fact"]
    if code == "another_binding":
        return code, one["step"], one["field"]
    if code in ("goal_not_reached", "goal_unknown", "guard_unproven"):
        return code, one["fact"]
    return (code, one["step"]) if code in ("unknown_action", "not_allowed_at_snapshot") else (code,)


def told_of(result):
    return result["status"], {reason(r) for r in result["reasons"]}, [
        (s["action"], s["admitted"], s.get("relies_on_predicted", [])) for s in result["steps"]]


# --- VP-01 · the table, against an oracle that knows only the table ------------------------------------------------------------

def test_vp_01_the_oracle_imports_nothing_of_sawe():
    tree = ast.parse((ROOT / "tests/plan_check_oracle.py").read_text(encoding="utf-8"))
    imported = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)} | {
        a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    assert imported == {"__future__"}


READ = [dict(zip(("plugged", "lit", "inspected", "broken"), values)) for values in itertools.product((True, False, None), repeat=4)]
SEQUENCES = [s for n in (1, 2, 3) for s in itertools.product(ACTIONS, repeat=n)]


# One goal has two facts, so that at the end one may be contrary while the other is not known.
GOALS = {**lamp_catalog()["goals"], "sound": {"inspected": True, "broken": False}}


@pytest.mark.parametrize("goal", GOALS)
@pytest.mark.parametrize("plugged", [True, False, None])
def test_vp_01_every_sequence_from_every_state_is_what_the_table_says(goal, plugged):
    """Rows 5 to 9: 84 sequences of up to three actions from each of the 81 states, for each goal."""
    data, seen = lamp_catalog(goals=GOALS), set()
    built = planning.catalog(data, TRANSITIONS, capabilities=CAPS)
    for state in (s for s in READ if s["plugged"] is plugged):
        observed = facts(**state)
        for names in SEQUENCES:
            wanted = oracle.expected({"steps": steps(*names), "goal": goal}, catalog=data, transitions=TRANSITIONS, human=HUMAN,
                                     facts=observed, base=None, max_depth=8)
            got = told_of(planning.plan(built, observed, goal=goal, human=HUMAN, proposed={"steps": steps(*names)}))
            assert got == wanted, (state, names, goal)
            seen.add(got[0])
    assert seen == {"valid", "inadmissible", "unknown"}


def test_vp_01_a_transition_that_is_held_is_what_the_table_says():
    data, seen = lamp_catalog(), set()
    for action, state in itertools.product(ACTIONS, READ[::4]):
        for how in ({"held": {action: ["op_1"]}}, {"prevented": {action: ["in_progress"]}}):
            for names in SEQUENCES[:20]:
                observed = facts(**state)
                wanted = oracle.expected({"steps": steps(*names)}, catalog=data, transitions=TRANSITIONS, human=HUMAN, facts=observed,
                                         base=None, max_depth=8, held={action})
                assert told_of(judged(*names, observed=observed, **how)) == wanted, (state, names, how)
                seen |= {r[0] for r in wanted[1]}
    assert {"not_allowed_at_snapshot", "requirement_unmet", "requirement_unknown"} <= seen


GOOD = {"plug": steps("plug", "switch_on"), "nothing": steps("fly"), "capability": [{"action": "plug", "capability": "switch"}],
        "purpose": [{"action": "inspect", "purpose": "repair"}], "declared": [{"action": "inspect", "capability": "look", "purpose": "routine"}],
        "undeclared": [{"action": "plug", "purpose": "routine"}], "as long as may be": steps(*["plug"] * 8), "long": steps(*["plug"] * 9), "long and wrong": steps(*["plug"] * 8, "fly")}


def test_vp_01_the_rows_come_in_the_order_of_the_table():
    """Rows 1 to 4, in every combination of what makes each: the first that applies is the answer."""
    data, seen = lamp_catalog(), {}
    for (case, given), catalog, goal, on, (observed, how, codes_of) in itertools.product(
            GOOD.items(), (None, "lamp.planning@1", "lamp.planning@2"), (None, "inspected", "nowhere"), (None, "now", "0" * 64, "garbage"),
            ((facts(), {}, ()), (facts(conflicting_operation_pending=True), {}, ()), (facts(operation_outcome_unproven=None), {}, ()),
             (facts(), {"coverage": {"complete": False, "gaps": ["x"]}}, ("observation_incomplete",)),
             (facts(), {"abstain": [{"code": "source_stale"}]}, ("source_stale",)))):
        base = lamp(observed, **how)["base"]["sha256"]
        proposal = {"steps": given, "catalog": catalog, "based_on": base if on == "now" else on}
        wanted = oracle.expected({**proposal, "goal": goal}, catalog=data, transitions=TRANSITIONS, human=HUMAN, facts=observed, base=base,
                                 max_depth=8, unsupported=codes_of)
        got = lamp(observed, {k: v for k, v in proposal.items() if v is not None}, goal=goal, **how)
        assert told_of(got) == wanted, (case, catalog, goal, on, how)
        assert got["base"]["sha256"] == base  # whatever it is answered
        seen[got["status"]] = seen.get(got["status"], 0) + 1
    assert set(seen) == {"invalid_proposal", "limit", "stale", "unknown", "inadmissible", "valid"}


@pytest.mark.parametrize("status, envelope", [*oracle.ENVELOPE.items(), ("invalid_model", "error")])
def test_vp_01_d_vp_6_only_what_is_valid_is_ok(status, envelope):
    answer = {"status": status, "reasons": [{"code": "x"}], "steps": []}
    found = capabilities.OUTCOMES[CHECK](answer)
    assert (found is answer) == (envelope == "ok")
    if envelope != "ok":
        assert (found.status, found.details) == (envelope, answer)
        assert [r["code"] for r in found.reasons] == ["INVALID_MODEL" if envelope == "error" else "x"]


# --- the edges of §5, and VP-02, VP-04 and VP-05 -----------------------------------------------------------------------------------

@pytest.mark.parametrize("goal", ["lit", "inspected"])
def test_vp_02_the_plan_that_is_found_is_valid_on_its_base(goal):
    found = lamp(goal=goal)
    names = [s["action"] for s in found["steps"]]
    told = judged(*names, goal=goal, based_on=found["base"]["sha256"], catalog="lamp.planning@1")
    assert found["status"] == "plan_found" and told["status"] == "valid" and told["reasons"] == []
    assert [s["admitted"] for s in told["steps"]] == [True] * len(names) and "search" not in told
    assert [s["predicted_only"] for s in told["steps"]] == [s["predicted_only"] for s in found["steps"]]


# Two things that are done again and again: the second one asks for what the first one leaves, or for what it takes away.
AGAIN = ({"name": "renew", "requires": {"ready": True}}, {"name": "spend", "requires": {"ready": True}})
STOCK = {"schema_version": 1, "id": "stock", "version": 1, "default_goal": "ready", "goals": {"ready": {"ready": True}},
         "actions": [{"transition": "renew", "effects": {"ready": True}}, {"transition": "spend", "effects": {"ready": False}}]}
READY = {"ready": True, "conflicting_operation_pending": False, "operation_outcome_unproven": False}


def stock(*names, data=STOCK, transitions=AGAIN, observed=READY, **how):
    return planning.plan(planning.catalog(data, transitions), observed, proposed={"steps": steps(*names)} if names else None, **how)


def test_vp_04_a_fact_that_was_touched_is_predicted_also_with_the_value_that_was_read():
    told = stock("renew", "renew")
    assert told["status"] == "valid"
    assert [(s["predicted_only"], s.get("relies_on_predicted")) for s in told["steps"]] == [(False, None), (True, ["ready"])]
    refused = stock("spend", "spend")
    assert refused["reasons"] == [{"code": "requirement_unmet", "step": 1, "action": "spend", "fact": "ready", "expected": True,
                                   "found": False, "predicted": True}]


def test_the_second_time_is_judged_on_what_the_first_one_leaves():
    assert told_of(stock("spend", "spend")) == ("inadmissible", {("requirement_unmet", 1, "ready")}, [
        ("spend", True, []), ("spend", False, ["ready"])])


def test_a_step_that_undoes_the_goal_is_inadmissible_although_it_was_reached():
    assert stock()["status"] == "goal_satisfied"
    assert told_of(stock("spend")) == ("inadmissible", {("goal_not_reached", "ready")}, [("spend", True, [])])


def test_what_is_contrary_at_the_end_wins_over_what_is_not_known():
    told = judged("plug", observed=facts(broken=None), data=lamp_catalog(goals=GOALS), goal="sound")
    assert told_of(told) == ("inadmissible", {("goal_not_reached", "inspected")}, [("plug", True, [])])


@pytest.mark.parametrize("many, status", [(1, "valid"), (8, "valid"), (9, "limit")])
def test_as_many_steps_as_may_be_are_judged_and_one_more_is_the_limit(many, status):
    assert stock(*["renew"] * many)["status"] == status


def test_a_step_that_only_a_person_takes_may_be_valid_and_says_so():
    told = judged("replace_bulb", observed=facts(plugged=True, lit=True, inspected=True, broken=True), goal="fixed")
    assert told["status"] == "valid" and told["steps"][0]["human_only"] is True


def test_vp_05_unknown_is_not_false_and_what_is_contrary_in_the_same_step_wins():
    assert told_of(judged("switch_on", observed=facts(plugged=None)))[:2] == ("unknown", {("requirement_unknown", 0, "plugged")})
    told = judged("switch_on", observed=facts(plugged=None, lit=True))
    assert told_of(told) == ("inadmissible", {("requirement_unmet", 0, "lit")}, [("switch_on", False, [])])
    after = judged("inspect", observed=facts(plugged=True, lit=True, broken=False), goal="fixed")
    assert told_of(after)[:2] == ("unknown", {("goal_unknown", "broken")})  # what an inspection finds is not known before


@pytest.mark.parametrize("how, because", [({"held": {"plug": ["op_1"]}}, ["operation_not_accepted"]), ({"prevented": {"plug": ["in_progress"]}}, ["in_progress"])])
def test_what_is_held_when_it_was_read_ends_it_and_says_why(how, because):
    told = judged("plug", **how)
    assert told["status"] == "inadmissible" and told["reasons"] == [
        {"code": "not_allowed_at_snapshot", "step": 0, "action": "plug", "because": because}]


def test_a_catalog_that_is_wrong_is_an_invalid_model_also_of_a_proposal():
    result = planning.shadow(lamp_catalog(default_goal="nowhere"), TRANSITIONS, facts(), PROPOSAL, proposed={"steps": steps("plug")})
    assert result["status"] == "invalid_model"


def test_what_was_thought_on_garbage_is_stale_and_told_both():
    told = judged("plug", based_on="garbage")
    assert told["reasons"] == [{"code": "base_changed", "told": "garbage", "now": told["base"]["sha256"]}]


@pytest.mark.parametrize("given, status", [({"steps": steps("plug")}, "unknown"), ({"steps": steps("plug"), "based_on": "0" * 64}, "unknown"),
                                           ({"steps": steps("fly"), "based_on": "0" * 64}, "invalid_proposal"),
                                           ({"steps": steps(*["plug"] * 9), "based_on": "0" * 64}, "limit")])
def test_when_no_transition_was_evaluated_there_is_no_base_and_the_first_two_rows_still_come_first(given, status):
    result = planning.abstention(lamp_catalog(), PROPOSAL, [{"code": "terminal"}], proposed=given, transitions=TRANSITIONS, capabilities=CAPS)
    assert (result["status"], result["base"]) == (status, None)
    assert status != "unknown" or result["reasons"] == [{"code": "terminal"}]
    assert planning.abstention(lamp_catalog(), PROPOSAL, [])["status"] == "abstain"


# --- VP-03 · the base ----------------------------------------------------------------------------------------------------------------

def base(*args, **how):
    return lamp(*args, **how)["base"]["sha256"]


def test_vp_03_the_base_changes_with_what_was_read():
    changed = [base(), base(snapshot="s2"), base(facts(lit=True)), base(facts(lit=None)), base(facts(conflicting_operation_pending=True)),
               base(held={"plug": ["op_1"]}), base(prevented={"inspect": ["x"]}), base(data=lamp_catalog(version=2)),
               base(transitions=tuple({**t, "requires": {**t["requires"], "broken": False}} if t["name"] == "plug" else t for t in TRANSITIONS))]
    assert len(set(changed)) == len(changed)


def test_vp_03_the_base_does_not_change_with_the_goal_the_limits_or_another_reading_of_the_same():
    same = {base(), base(), base(goal="inspected"), base(goal="fixed"), base(limits=Limits(max_depth=2, max_states=2)),
            base(proposed={"steps": steps("fly")}), base(goal="nowhere", proposed={"steps": steps("plug")})}
    assert len(same) == 1


def test_vp_03_the_facts_of_every_goal_are_in_the_base_and_one_that_was_not_told_is_only_unknown():
    """Of two goals, one with a fact that no action uses: the model of each has another vocabulary, and the base is the same."""
    data = {**STOCK, "goals": {**STOCK["goals"], "painted": {"painted": True}}}
    seen = {**READY, "painted": False}
    one, other = (stock(data=data, observed=seen, goal=g) for g in ("ready", "painted"))
    assert one["model"]["domain_sha256"] != other["model"]["domain_sha256"] and one["base"] == other["base"]
    assert one["base"] != stock(data=data, observed={**seen, "painted": True}, goal="ready")["base"]
    untold = stock(data=data, observed=READY, goal="ready")
    assert untold["status"] == "goal_satisfied" and untold["base"] == stock(data=data, observed={**READY, "painted": None}, goal="painted")["base"]
    assert stock(data=data, observed=READY, goal="painted")["status"] == "invalid_model"  # as before: that one is asked for


def test_vp_03_the_base_is_the_digest_of_the_canonical_form_of_what_the_decision_says():
    found = lamp(held={"plug": ["op_1"]})
    model = found["model"]
    assert found["base"] == {"snapshot": "s1", "sha256": hashlib.sha256(planning_ir.canonical({
        "snapshot": "s1", "domain": model["domain"], "init": model["problem"]["init"], "allowed": model["problem"]["allowed"]}).encode()).hexdigest()}


def test_a_reading_that_changed_in_the_middle_does_not_sustain_a_judgement():
    from sawe.planning_basis import observed
    reading = told(sources=[{"id": "s", "kind": "acquisition", "revision": "r1", "scope": "u", "current": False}])
    found = observed(lamp_catalog(), TRANSITIONS, reading, PROPOSAL, capabilities=CAPS, human=HUMAN, proposed={"steps": steps("plug", "switch_on")})
    assert (found["status"], [r["code"] for r in found["reasons"]], found["steps"]) == ("unknown", ["source_stale"], [])


# --- by name, over documents -----------------------------------------------------------------------------------------------------------

def check(desk, *names, **given):  # noqa: F811
    return desk.ask(CHECK, {"target": "report", "steps": steps(*names), **given})


def ended(answer):
    """(how the envelope ends, what it is, its reasons)."""
    told = answer["result"] if answer["status"] == "ok" else answer["details"]
    return answer["status"], told["status"], [r["code"] for r in told["reasons"]]


def test_vp_01_vp_02_documents_the_scenarios_of_the_report(desk):  # noqa: F811
    demo.extract(desk.document, "a")
    plan = desk.ask(PLAN, {"target": "report", "goal": "validated"})["result"]
    on = {"goal": "validated", "based_on": plan["base"]["sha256"]}
    valid = check(desk, *(s["action"] for s in plan["steps"]), catalog="documents.planning@1", **on)
    assert [s["action"] for s in plan["steps"]] == ["validate"] and ended(valid) == ("ok", "valid", []) and desk.code == 0
    assert valid["result"]["base"] == plan["base"] and valid["result"]["work_unit"] == "report"
    unknown = check(desk, "validate", "decide_export")
    assert ended(unknown) == ("unknown", "unknown", ["requirement_unknown"]) and desk.code == 1
    assert unknown["details"]["reasons"][0]["fact"] == "findings_open" and unknown["details"]["steps"][1]["admitted"] is None
    alone = check(desk, "decide_export")
    assert ended(alone)[:2] == ("blocked", "inadmissible") and desk.code == 1
    assert {"code": "requirement_unmet", "step": 0, "action": "decide_export", "fact": "validated", "expected": True, "found": False,
            "predicted": False} in alone["details"]["reasons"]
    demo.validate(desk.document, "b")
    stale = check(desk, "validate", **on)
    assert ended(stale) == ("unknown", "stale", ["base_changed"]) and desk.code == 1
    assert stale["details"]["reasons"][0] == {"code": "base_changed", "told": on["based_on"], "now": stale["details"]["base"]["sha256"]}
    assert ended(check(desk, "validate", goal="validated"))[:2] == ("blocked", "inadmissible")


def test_vp_01_documents_what_is_not_of_the_catalog_is_refused_with_its_step(desk):  # noqa: F811
    assert ended(check(desk, "extract", "publish", based_on="old")) == ("refused", "invalid_proposal", ["unknown_action"]) and desk.code == 2
    assert ended(check(desk, "extract", goal="nowhere")) == ("refused", "invalid_proposal", ["unknown_goal"])
    other = desk.ask(CHECK, {"target": "report", "steps": [{"action": "extract", "capability": "export_document"}]})
    assert ended(other) == ("refused", "invalid_proposal", ["another_binding"])
    assert other["details"]["reasons"][0] | {"field": "capability", "told": "export_document", "declared": "extract_structure"} == other["details"]["reasons"][0]
    assert ended(check(desk, *["extract"] * 64)) == ("refused", "limit", ["too_many_steps"]) and desk.code == 2


@pytest.mark.parametrize("value", [
    {"steps": steps(*["extract"] * 65)}, {"steps": []}, {}, {"steps": "extract and then validate"}, {"steps": ["extract"]},
    {"steps": [{"action": "extract", "effects": {"validated": True}}]}, {"steps": [{"capability": "extract_structure"}]},
    {"steps": steps("extract"), "facts": {}}, {"steps": steps("extract"), "max_depth": 64}])
def test_d_vp_2_what_is_taken_is_closed(desk, value):  # noqa: F811
    answer = desk.ask(CHECK, {"target": "report", **value})
    assert (answer["status"], codes(answer)) == ("error", ["INVALID_INPUT"]) and not desk.judged


def test_vp_06_vp_08_nothing_is_written_and_nothing_is_authorized(desk):  # noqa: F811
    assert check(desk, "extract", "validate", goal="validated")["status"] == "ok"
    assert not (desk.path / "state").exists()
    desk.submitted()
    file = desk.path / "state/journal.db"
    with sqlite3.connect(file) as db:
        db.execute("pragma wal_checkpoint(truncate)")
    before = file.read_bytes(), {p.name for p in file.parent.iterdir() if not p.name.endswith(("-shm", "-wal"))}
    for answer in (check(desk, "extract", "validate"), check(desk, "decide_export"), check(desk, "fly")):
        assert "authoriz" not in json.dumps(answer) and "sawe " not in json.dumps(answer)
        assert "comparison" not in answer["details"] and "next" not in answer["details"]
    assert (file.read_bytes(), {p.name for p in file.parent.iterdir() if not p.name.endswith(("-shm", "-wal"))}) == before
    assert "authorizes nothing" in capabilities.CARDS[CHECK].description and CAPABILITIES[CHECK].kind == QUERY


def test_vp_06_a_journal_is_only_ever_read(desk, monkeypatch):  # noqa: F811
    desk.submitted()
    monkeypatch.setattr("sawe.journal.Journal.__init__", lambda *_: pytest.fail("the journal was opened to be written"))
    assert ended(check(desk, "extract"))[1] == "unknown"  # there is an operation that has not ended


def test_an_open_operation_is_told_and_a_plan_of_before_it_is_stale(desk):  # noqa: F811
    old = desk.ask(PLAN, {"target": "report", "goal": "validated"})["result"]["base"]["sha256"]
    operation = desk.submitted()
    answer = check(desk, "extract")
    assert ended(answer)[:2] == ("unknown", "unknown")
    assert any(r["code"] == "operation_pending" and r["operation"] == operation for r in answer["details"]["reasons"])
    assert ended(check(desk, "extract", based_on=old))[1] == "stale"


def test_vp_10_who_does_not_list_it_is_told_the_same_as_of_any_other(desk):  # noqa: F811
    desk.declares({"coordinator": [n for n in EVERY if n != CHECK]})
    answer, absent = check(desk, "extract"), desk.ask("workflow.nosuch@1", {"target": "report"})
    assert {**answer, "capability": absent["capability"]} == absent and not desk.judged
    desk.declares({"coordinator": [CHECK]})
    assert check(desk, "extract", "validate", goal="validated")["status"] == "ok"


def test_a_profile_without_a_catalog_is_answered_as_a_plan_is(desk):  # noqa: F811
    desk.declares({"coordinator": EVERY}, planning=None)
    plan = desk.ask(PLAN, {"target": "report"})
    answer = check(desk, "extract")
    assert codes(answer) == ["REQUEST_FAILED"] and {**answer, "capability": PLAN} == plan


def test_a_catalog_of_the_domain_that_is_wrong_is_an_invalid_model(desk, monkeypatch):  # noqa: F811
    monkeypatch.setitem(demo.PLANNING, "default_goal", "nowhere")
    answer = check(desk, "extract")
    assert (answer["status"], codes(answer), answer["details"]["base"]) == ("error", ["INVALID_MODEL"], None)


def test_an_answer_that_lacks_a_part_is_a_failure_and_not_an_answer(desk, monkeypatch):  # noqa: F811
    real = demo.DocumentsHost.plan

    def plan(self, *args, proposed=None, **more):
        return {k: v for k, v in real(self, *args, proposed=proposed, **more).items() if k != "steps"}
    monkeypatch.setattr(demo.DocumentsHost, "plan", plan)
    assert codes(check(desk, "extract")) == ["REQUEST_FAILED"]


def test_a_host_whose_plan_takes_no_proposal_does_not_have_it(desk):  # noqa: F811
    class Before(demo.DocumentsHost):
        def plan(self, journal, profile, target, *, declared, goal=None, limits=Limits()):
            return super().plan(journal, profile, target, declared=declared, goal=goal, limits=limits)
    given = {"target": "report", "goal": "validated"}
    assert codes(desk.ask(CHECK, {**given, "steps": steps("extract")}, host=Before())) == ["UNKNOWN_CAPABILITY"]
    assert desk.ask(PLAN, given, host=Before())["status"] == "ok"


def test_vp_12_what_is_taken_given_and_shown_is_of_the_register(desk):  # noqa: F811
    card = capabilities.CARDS[CHECK]
    assert problem(dict(card.example), card.takes) is None
    shown = desk.ask("reflect.describe@1", {"capability": CHECK})["result"]
    assert shown["capability"]["examples"] == [card.example] and shown["input"]["schema"]["properties"]["steps"]["maxItems"] == 64
    file = json.loads((ROOT / "tests/fixtures/public_surface/surface-2.json").read_text(encoding="utf-8"))
    assert set(file["capabilities"][CHECK]["takes"]) == {
        "target", "steps[].action", "steps[].capability?", "steps[].purpose?", "goal?", "catalog?", "based_on?"}


@needs_opa
def test_vp_09_documents_with_the_packages_of_software_blocked(tmp_path):
    room = tmp_path / "d"
    shutil.copytree(ROOT / "examples/documents", room, ignore=shutil.ignore_patterns("__pycache__", "state"))
    file = room / "profiles/documents.json"
    profile = json.loads(file.read_text(encoding="utf-8"))
    profile["config"]["planning"] = "documents.planning@1"
    file.write_text(json.dumps(profile), encoding="utf-8")
    script = ("import sys; sys.path.insert(0, sys.argv[1]); sys.modules['sawe_dev'] = sys.modules['sawe_orca'] = None\n"
              "from pathlib import Path\nimport documents_demo\nfrom sawe import capabilities\nroom = Path(sys.argv[1])\n"
              "sys.exit(capabilities.main(sys.argv[2:], runtimes=[documents_demo.DocumentsHost()], config_dir=room, state_dir=room / 'state'))")
    value = {"target": "report", "goal": "validated", "steps": steps("extract", "validate")}
    done = subprocess.run([sys.executable, "-c", script, str(room), "--profile", "documents", "--consumer", "coordinator", CHECK, json.dumps(value)],
                          capture_output=True, text=True, stdin=subprocess.DEVNULL, env={**os.environ, "PYTHONPATH": str(ROOT / "src")})
    assert done.returncode == 0, done.stdout + done.stderr
    assert json.loads(done.stdout)["result"]["status"] == "valid" and not (room / "state").exists()  # and by its own policy


# --- by name, over software --------------------------------------------------------------------------------------------------------------

class Asked(Software):
    """The PR of ``test_planning``, asked by name, with the policy that is distributed."""

    def __init__(self, path, capsys, pull, **how):
        super().__init__(path, capsys, pull, **how)
        shutil.copytree(ROOT / "src/sawe_orca/domains/software-development/policies", path / "domains/software-development/policies")
        file = path / "profiles/p.json"
        told = json.loads(file.read_text(encoding="utf-8"))
        told["config"]["operations"] = {"consumers": {"planner": {"capabilities": ["workflow.context@1", PLAN, CHECK]}}}
        file.write_text(json.dumps(told), encoding="utf-8")

    def ask(self, name, **value):
        """Its answer, and every call that it made to GitHub. Orca is never asked: it would fail."""
        before = len(self.pull.calls)
        capabilities.main(["--profile", "p", "--consumer", "planner", name, json.dumps({"target": f"{REPO}#{PR}", **value})],
                          runtimes=[self.runtime()], config_dir=self.path, state_dir=self.path / "state")
        self.made = self.pull.calls[before:]
        return json.loads(self.capsys.readouterr().out)

    def check(self, *names, **value):
        return self.ask(CHECK, steps=steps(*names), **value)


@needs_opa
def test_vp_02_vp_06_vp_07_software_its_own_plan_is_valid_with_the_same_calls_and_nothing_written(tmp_path, capsys):
    software = Asked(tmp_path, capsys, reassessment())
    plan = software.ask(PLAN)["result"]
    calls = software.made
    names = [s["action"] for s in plan["steps"]]
    assert names == ["request_reassessment", "request_consolidation"]
    answer = software.check(*names, based_on=plan["base"]["sha256"], catalog="dev.review-cycle@1")
    assert ended(answer) == ("ok", "valid", []) and answer["result"]["base"] == plan["base"]
    assert software.made == calls and len(calls) == 10 and software.orca == [] and not (tmp_path / "state").exists()
    half = software.check(names[0], based_on=plan["base"]["sha256"])  # what it leaves owed was read, and is no guess
    assert ended(half) == ("blocked", "inadmissible", ["goal_not_reached"])
    assert half["details"]["reasons"][0] == {"code": "goal_not_reached", "fact": "consolidation_required", "expected": False, "found": True,
                                             "predicted": False}


@needs_opa
def test_vp_01_software_the_scenarios_of_the_report(tmp_path, capsys):
    pull = reassessment()
    software = Asked(tmp_path, capsys, pull)
    old = software.ask(PLAN)["result"]["base"]["sha256"]
    early = software.check("request_correction")
    assert ended(early)[:2] == ("blocked", "inadmissible")
    assert {"code": "requirement_unmet", "step": 0, "action": "request_correction", "fact": "reassessment_required", "expected": False,
            "found": True, "predicted": False} in early["details"]["reasons"]
    after = software.check("request_reassessment", "request_correction")
    assert ended(after)[:2] == ("unknown", "unknown") and after["details"]["steps"][0]["admitted"] is True
    assert {(r["code"], r["fact"], r["predicted"]) for r in after["details"]["reasons"]} == {
        ("requirement_unknown", "correctable_blocking_findings_present", True)}
    assert ended(software.check("request_merge_decision")) == ("refused", "invalid_proposal", ["unknown_action"])
    assert ended(software.ask(CHECK, steps=[{"action": "request_correction", "capability": "dispatch_reviewer"}]))[2] == ["another_binding"]
    assert codes(software.ask(CHECK, steps="ask for a review")) == ["INVALID_INPUT"] and software.made == []
    pull.head = "f" * 40
    assert ended(software.check("request_reassessment", based_on=old)) == ("unknown", "stale", ["base_changed"])
    assert ended(software.check("request_reassessment"))[:2] == ("blocked", "inadmissible")  # none is owed any more


@needs_opa
def test_vp_06_software_an_open_operation_is_told_and_the_journal_is_the_same(tmp_path, capsys):
    software = Asked(tmp_path, capsys, reassessment())
    old = software.ask(PLAN)["result"]["base"]["sha256"]
    file = tmp_path / "state/journal.db"
    operation = Journal(file).reserve(operation_key="k", capability="dispatch_developer", target=f"{REPO}#{PR}",
                                      resource=ResourceRef("n", "k", "a"), profile="p", unit=("dev", f"{REPO}#pr{PR}"))[0]["operation_id"]
    before = file.read_bytes()
    answer = software.check("request_reassessment")
    assert ended(answer)[:2] == ("unknown", "unknown")
    assert any(r["code"] == "operation_pending" and r["operation"] == operation for r in answer["details"]["reasons"])
    assert ended(software.check("request_reassessment", based_on=old))[1] == "stale"
    assert file.read_bytes() == before


@needs_opa
@pytest.mark.parametrize("on", [{}, {"based_on": "0" * 64}])
def test_software_of_a_merged_pr_nothing_was_evaluated_and_it_is_unknown(tmp_path, capsys, on):
    pull, _ = reviewed()
    pull.state, pull.merged_at = "MERGED", "2026-12-19T00:00:00Z"
    software = Asked(tmp_path, capsys, pull)
    answer = software.check("request_reassessment", **on)
    assert ended(answer) == ("unknown", "unknown", ["terminal", "no_transition_applies"]) and answer["details"]["base"] is None
    assert ended(software.check("fly", **on)) == ("refused", "invalid_proposal", ["unknown_action"])
    assert ended(software.ask(CHECK, steps=[{"action": "request_correction", "capability": "x"}], **on))[2] == ["another_binding"]
    assert ended(software.check(*["request_correction"] * 9, **on))[1] == "limit"
    assert software.ask(PLAN)["details"]["base"] is None


@needs_opa
def test_software_a_purpose_of_the_catalog_is_checked(tmp_path, capsys):
    software = Asked(tmp_path, capsys, reassessment(), planning_ref="dev.review-cycle@2", capabilities=("dispatch_developer", "dispatch_architect"))
    good = {"action": "request_reassessment", "capability": "dispatch_architect", "purpose": "reassessment"}
    assert ended(software.ask(CHECK, steps=[good, *steps("request_consolidation")]))[1] == "valid"
    wrong = software.ask(CHECK, steps=[{**good, "purpose": "correction"}])
    assert ended(wrong) == ("refused", "invalid_proposal", ["another_binding"]) and wrong["details"]["reasons"][0]["field"] == "purpose"
    assert H2 == software.ask(PLAN)["result"]["base"]["snapshot"]["head"]
