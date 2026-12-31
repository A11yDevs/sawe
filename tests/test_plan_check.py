"""P3-a of 1.5.0: steps that somebody else proposes, judged over what is there now (VP-01 to VP-13), and the base of a plan.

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
from sawe.planning_basis import observed
from sawe.work_unit import ResourceRef
from sawe_dev import lifecycle
from sawe_dev import planning as dev_planning
from sawe_dev.findings import MERGE_READINESS
from sawe_dev.observation import reconstruct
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
SEQUENCES = [s for n in (0, 1, 2, 3) for s in itertools.product(ACTIONS, repeat=n)]


# One goal has two facts, so that at the end one may be contrary while the other is not known.
GOALS = {**lamp_catalog()["goals"], "sound": {"inspected": True, "broken": False}}


@pytest.mark.parametrize("goal", GOALS)
@pytest.mark.parametrize("plugged", [True, False, None])
def test_vp_01_every_sequence_from_every_state_is_what_the_table_says(goal, plugged):
    """Rows 5 to 9: 85 sequences of up to three actions from each of the 81 states, for each goal."""
    data, seen = lamp_catalog(goals=GOALS), set()
    built = planning.catalog(data, TRANSITIONS, capabilities=CAPS)
    for state in (s for s in READ if s["plugged"] is plugged):
        observed = facts(**state)
        for names in SEQUENCES:
            wanted = oracle.expected({"steps": steps(*names), "goal": goal}, catalog=data, transitions=TRANSITIONS, human=HUMAN,
                                     facts=observed, base=None)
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
                                         base=None, held={action})
                assert told_of(judged(*names, observed=observed, **how)) == wanted, (state, names, how)
                seen |= {r[0] for r in wanted[1]}
    assert {"not_allowed_at_snapshot", "requirement_unmet", "requirement_unknown"} <= seen


GOOD = {"plug": steps("plug", "switch_on"), "nothing": steps("fly"), "capability": [{"action": "plug", "capability": "switch"}],
        "purpose": [{"action": "inspect", "purpose": "repair"}], "declared": [{"action": "inspect", "capability": "look", "purpose": "routine"}],
        "none is declared": [{"action": "plug", "capability": "plug_in", "purpose": None}],
        "null for one that is declared": [{"action": "inspect", "capability": None, "purpose": None}], "undeclared": [{"action": "plug", "purpose": "routine"}], "none": [],
        "as long as may be": steps(*["plug"] * 64), "long": steps(*["plug"] * 65), "long and wrong": steps(*["plug"] * 64, "fly")}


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
                                 unsupported=codes_of)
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

def returned(found, ask):
    """The plan that was found, asked about on its base: it is valid, and what is predicted is the same in both (VP-02, VP-04)."""
    told = ask([{k: s[k] for k in ("action", "capability", "purpose") if k in s} for s in found["steps"]], found["base"]["sha256"])
    assert (told["status"], told["reasons"], told["base"]) == ("valid", [], found["base"]) and "search" not in told
    assert [(s["action"], s["admitted"], s["predicted_only"], s.get("relies_on_predicted")) for s in told["steps"]] == [
        (s["action"], True, s["predicted_only"], s.get("relies_on_predicted")) for s in found["steps"]]


@pytest.mark.parametrize("goal", GOALS)
def test_vp_02_vp_04_every_plan_that_is_found_is_valid_on_its_base_and_predicts_the_same(goal):
    data, seen = lamp_catalog(goals=GOALS), set()
    for state in READ:
        observed = facts(**state)
        found = lamp(observed, data=data, goal=goal)
        if found["status"] in ("plan_found", "goal_satisfied"):
            returned(found, lambda given, on: lamp(observed, {"steps": given, "based_on": on, "catalog": "lamp.planning@1"}, data=data, goal=goal))
            seen.add(len(found["steps"]))
    assert {0, 1} <= seen


@pytest.mark.parametrize("many, how", [(0, {}), (1, {}), (8, {}), (9, {"max_depth": 9}), (12, {"max_depth": 20}), (64, {"max_depth": 64})])
def test_vp_02_d_vp_8_a_plan_as_long_as_one_may_be_is_valid_with_no_depth_said(many, how):
    """A row of things to do, each after the one before it."""
    names = [f"do_{i}" for i in range(64)]
    row = [{"name": n, "requires": {f"done_{i - 1}": True} if i else {"ready": True}} for i, n in enumerate(names)]
    data = {**STOCK, "default_goal": "all", "goals": {"all": {f"done_{max(many, 1) - 1}": True}},
            "actions": [{"transition": n, "effects": {f"done_{i}": True}} for i, n in enumerate(names)]}
    observed = {**READY, **{f"done_{i}": many == 0 and i == 0 for i in range(64)}}
    # Each is held but the ones that are needed: otherwise the search is of every way to do the rest.
    how = {"held": {n: ["op_1"] for n in names[many:]}, "limits": Limits(**how)}
    built = planning.catalog(data, row, capabilities=())
    found = planning.plan(built, observed, **how)
    assert (found["status"], len(found["steps"])) == ("plan_found" if many else "goal_satisfied", many)
    returned(found, lambda given, on: planning.plan(built, observed, held=how["held"], proposed={
        "steps": steps(*(s["action"] for s in given)), "based_on": on}))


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


def test_vp_04_a_plan_says_predicted_of_a_fact_that_was_touched_as_the_judgement_does():
    """``ready`` was read true, and the first step leaves it true: from there on it is what is expected, and not what was read."""
    transitions = ({"name": "open", "requires": {"opened": False}}, {"name": "use", "requires": {"ready": True, "opened": True}})
    data = {**STOCK, "default_goal": "used", "goals": {"used": {"used": True}}, "actions": [
        {"transition": "open", "effects": {"ready": True, "opened": True}}, {"transition": "use", "effects": {"used": True}}]}
    how = {"data": data, "transitions": transitions, "observed": {**READY, "opened": False, "used": False}}
    for told in (stock(**how), stock("open", "use", **how)):
        assert [(s["predicted_only"], s.get("relies_on_predicted")) for s in told["steps"]] == [(False, None), (True, ["opened", "ready"])]


def test_the_second_time_is_judged_on_what_the_first_one_leaves():
    assert told_of(stock("spend", "spend")) == ("inadmissible", {("requirement_unmet", 1, "ready")}, [
        ("spend", True, []), ("spend", False, ["ready"])])


def test_a_step_that_undoes_the_goal_is_inadmissible_although_it_was_reached():
    assert stock()["status"] == "goal_satisfied"
    assert told_of(stock("spend")) == ("inadmissible", {("goal_not_reached", "ready")}, [("spend", True, [])])


def test_what_is_contrary_at_the_end_wins_over_what_is_not_known():
    told = judged("plug", observed=facts(broken=None), data=lamp_catalog(goals=GOALS), goal="sound")
    assert told_of(told) == ("inadmissible", {("goal_not_reached", "inspected")}, [("plug", True, [])])


@pytest.mark.parametrize("many, status", [(1, "valid"), (9, "valid"), (64, "valid"), (65, "limit")])
def test_as_many_steps_as_may_be_are_judged_and_one_more_is_the_limit(many, status):
    told = stock(*["renew"] * many)
    assert told["status"] == status
    assert status == "valid" or told["reasons"] == [{"code": "too_many_steps", "steps": 65, "max_depth": 64}]


@pytest.mark.parametrize("ready, wanted", [(True, ("valid", set(), [])), (False, ("inadmissible", {("goal_not_reached", "ready")}, [])),
                                           (None, ("unknown", {("goal_unknown", "ready")}, []))])
def test_d_vp_8_no_steps_ask_whether_the_goal_is_reached_already(ready, wanted):
    built = planning.catalog(STOCK, AGAIN)
    assert told_of(planning.plan(built, {**READY, "ready": ready}, proposed={"steps": []})) == wanted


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
                                           ({"steps": steps(*["plug"] * 65), "based_on": "0" * 64}, "limit"),
                                           ({"steps": steps(*["plug"] * 64)}, "unknown"), ({"steps": []}, "unknown")])
def test_when_no_transition_was_evaluated_there_is_no_base_and_the_first_two_rows_still_come_first(given, status):
    result = planning.abstention(lamp_catalog(), PROPOSAL, [{"code": "terminal"}], proposed=given, transitions=TRANSITIONS, capabilities=CAPS)
    assert (result["status"], result["base"]) == (status, None)
    assert status != "unknown" or result["reasons"] == [{"code": "terminal"}]
    assert planning.abstention(lamp_catalog(), PROPOSAL, [])["status"] == "abstain"


def test_when_no_transition_was_evaluated_a_catalog_with_effect_contracts_is_judged_too():
    data = lamp_catalog()
    data["actions"] = [{**a, "contract": "lamp.plugged@1"} if a["transition"] == "plug" else a for a in data["actions"]]

    def told(given, contracts):
        return planning.abstention(data, PROPOSAL, [{"code": "terminal"}], proposed={"steps": given}, transitions=TRANSITIONS,
                                   capabilities=CAPS, contracts=contracts)
    declared = {"lamp.plugged@1": "plug_in"}
    for given, status in ((steps("plug"), "unknown"), (steps("fly"), "invalid_proposal"), (steps(*["plug"] * 65), "limit")):
        found = told(given, declared)
        assert (found["status"], found["base"]) == (status, None)
    assert [r["code"] for r in told(steps("plug"), {})["reasons"]] == ["unknown_contract"]


def test_a_goal_without_a_name_is_told_as_it_was_asked_and_never_as_the_default():
    given = {"proposed": {"steps": steps("plug")}}
    how = {"transitions": TRANSITIONS, "capabilities": CAPS}
    wrong = planning.shadow(lamp_catalog(default_goal="nowhere"), TRANSITIONS, facts(), PROPOSAL, goal="", **given)
    for found in (lamp(goal="", **given), planning.abstention(lamp_catalog(), PROPOSAL, [], goal="", **how, **given)):
        assert found["goal"] == {"name": ""} == wrong["goal"]
        assert (found["status"], found["reasons"]) == ("invalid_proposal", [{"code": "unknown_goal", "goal": ""}])
    assert planning.abstention(lamp_catalog(), PROPOSAL, [])["goal"] == {"name": lamp_catalog()["default_goal"]}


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
        "work": None, "sources": None, "snapshot": "s1", "domain": model["domain"], "init": model["problem"]["init"], "allowed": model["problem"]["allowed"]}).encode()).hexdigest()}


SOURCE = {"id": "s", "kind": "acquisition", "revision": "r1", "scope": "u", "current": True}
MORE = {**SOURCE, "id": "a", "kind": "journal"}


def read_of(proposed=None, profile="p", **told_as):
    """A plan, or a judgement, over the qualified reading that every host makes."""
    return observed(lamp_catalog(), TRANSITIONS, {**told(sources=[SOURCE, MORE]), **told_as}, PROPOSAL, capabilities=CAPS, human=HUMAN,
                    profile=profile, proposed=proposed)


def test_vp_03_the_base_is_of_one_work_of_one_profile_and_of_the_revision_of_each_source():
    """The facts and the snapshot are the same in all of them, and so is the model."""
    first = read_of()
    of_another = {"work_unit": "another", "sources": [{**s, "scope": "another"} for s in (SOURCE, MORE)]}
    others = [read_of(**of_another), read_of(domain="another"), read_of(profile="q"), read_of(sources=[SOURCE]),
              read_of(sources=[SOURCE, {**MORE, "revision": "r2"}]), read_of(sources=[SOURCE, {**MORE, "kind": "acquisition"}]),
              read_of(sources=[SOURCE, {**MORE, "id": "b"}])]
    assert all(o["model"] == first["model"] and o["steps"] == first["steps"] for o in others)
    assert len({o["base"]["sha256"] for o in (first, *others)}) == 1 + len(others)
    given = {"steps": steps("plug", "switch_on"), "based_on": first["base"]["sha256"]}
    assert read_of(given)["status"] == "valid" and read_of(given, **of_another)["status"] == "stale"
    # Neither the order of the sources nor what was observed of executions is of the base.
    assert read_of(sources=[MORE, SOURCE])["base"] == first["base"]
    assert first["base"]["sha256"] == hashlib.sha256(planning_ir.canonical({
        "work": {"domain": "lamp", "work_unit": "u", "profile": "p"}, "snapshot": "s1", "domain": first["model"]["domain"],
        "sources": [{"id": "a", "kind": "journal", "revision": "r1"}, {"id": "s", "kind": "acquisition", "revision": "r1"}],
        "init": first["model"]["problem"]["init"], "allowed": first["model"]["problem"]["allowed"]}).encode()).hexdigest()


def test_what_was_observed_of_executions_is_not_of_the_base():
    seen = [observed(lamp_catalog(), TRANSITIONS, told(), PROPOSAL, capabilities=CAPS, human=HUMAN, executions=lambda found=found: found)
            for found in (([], []), ([{"operation": "op_1"}], [{"code": "execution_unknown"}]))]
    assert seen[0]["base"] == seen[1]["base"] and [s["status"] for s in seen] == ["plan_found", "abstain"]


def test_a_reading_that_changed_in_the_middle_does_not_sustain_a_judgement():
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
    unnamed = check(desk, "extract", goal="")
    assert ended(unnamed)[1:] == ("invalid_proposal", ["unknown_goal"]) and unnamed["details"]["goal"] == {"name": ""}
    other = desk.ask(CHECK, {"target": "report", "steps": [{"action": "extract", "capability": "export_document"}]})
    assert ended(other) == ("refused", "invalid_proposal", ["another_binding"])
    assert other["details"]["reasons"][0] | {"field": "capability", "told": "export_document", "declared": "extract_structure"} == other["details"]["reasons"][0]
    assert ended(check(desk, *["extract"] * 65)) == ("refused", "limit", ["too_many_steps"]) and desk.code == 2


@pytest.mark.parametrize("value", [
    {}, {"steps": "extract and then validate"}, {"steps": ["extract"]},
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
    assert shown["capability"]["examples"] == [card.example] and shown["input"]["schema"]["properties"]["steps"]["type"] == "array"
    file = json.loads((ROOT / "tests/fixtures/public_surface/surface-2.json").read_text(encoding="utf-8"))
    assert set(file["capabilities"][CHECK]["takes"]) == {
        "target", "steps[].action", "steps[].capability?", "steps[].purpose?", "goal?", "catalog?", "based_on?"}


def test_vp_02_documents_no_steps_are_valid_when_the_goal_is_reached(desk):  # noqa: F811
    assert ended(check(desk, goal="validated")) == ("blocked", "inadmissible", ["goal_not_reached"])
    demo.extract(desk.document, "a")
    demo.validate(desk.document, "b")
    plan = desk.ask(PLAN, {"target": "report", "goal": "validated"})
    assert ended(plan)[:2] == ("ok", "goal_satisfied") and plan["result"]["steps"] == []
    assert ended(check(desk, goal="validated", based_on=plan["result"]["base"]["sha256"])) == ("ok", "valid", [])


def test_vp_03_documents_the_base_of_one_document_or_profile_is_stale_in_another(desk):  # noqa: F811
    """The same content, and so the same facts and the same revision of each file."""
    shutil.copytree(desk.document, desk.document.parent / "other")
    again = json.loads((desk.path / "profiles/documents.json").read_text(encoding="utf-8"))
    (desk.path / "profiles/again.json").write_text(json.dumps({**again, "name": "again"}), encoding="utf-8")
    one, other = (desk.ask(PLAN, {"target": t, "goal": "validated"})["result"] for t in ("report", "other"))
    by = desk.ask(PLAN, {"target": "report", "goal": "validated"}, profile="again")["result"]
    assert one["snapshot"] == other["snapshot"] == by["snapshot"] and one["model"] == other["model"] == by["model"]
    assert len({r["base"]["sha256"] for r in (one, other, by)}) == 3
    given = {"goal": "validated", "based_on": one["base"]["sha256"], "steps": steps("extract", "validate")}
    assert ended(desk.ask(CHECK, {"target": "report", **given}))[1] == "valid"
    assert ended(desk.ask(CHECK, {"target": "other", **given})) == ("unknown", "stale", ["base_changed"])
    assert ended(desk.ask(CHECK, {"target": "report", **given}, profile="again"))[1] == "stale"


def test_vp_13_the_base_is_declared_and_a_plan_kept_from_before_it_is_still_verified(desk):  # noqa: F811
    gives = desk.ask("reflect.describe@1", {"capability": PLAN})["result"]["output"]["schema"]
    assert gives["properties"]["base"] == {"type": ["object", "null"], "properties": {"sha256": {"type": "string"}}, "required": ["sha256"]}
    assert "base" not in gives["required"]
    file = json.loads((ROOT / "tests/fixtures/public_surface/surface-2.json").read_text(encoding="utf-8"))
    assert file["capabilities"][PLAN]["gives"]["base?.sha256"] == "string"
    plan = desk.ask(PLAN, {"target": "report", "goal": "validated", "ir": True})["result"]
    before = {k: v for k, v in plan.items() if k != "base"}
    for kept in (plan, {**plan, "base": None}, before):
        assert desk.ask("planning.verify@1", kept)["result"]["status"] == "verified"
    assert codes(desk.ask("planning.verify@1", {**plan, "base": {}})) == ["INVALID_INPUT"]


def test_vp_13_a_plan_of_documents_always_has_its_base(desk, monkeypatch):  # noqa: F811
    def told(**given):
        answer = desk.ask(PLAN, {"target": "report", **given})
        return answer["result"] if answer["status"] == "ok" else answer["details"]
    assert told(goal="validated")["base"]["sha256"]  # a plan
    assert told(max_states=1)["base"]["sha256"]  # none, for want of states
    assert told(goal="nowhere")["base"] is None  # nothing was read for it
    monkeypatch.setitem(demo.PLANNING, "default_goal", "nowhere")
    assert told()["base"] is None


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
        (path / "profiles/q.json").write_text(json.dumps({**told, "name": "q"}), encoding="utf-8")

    def ask(self, name, profile="p", **value):
        """Its answer, and every call that it made to GitHub. Orca is never asked: it would fail."""
        before = len(self.pull.calls)
        capabilities.main(["--profile", profile, "--consumer", "planner", name, json.dumps({"target": f"{REPO}#{PR}", **value})],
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
    returned(plan, lambda given, on: software.ask(CHECK, steps=given, based_on=on)["result"])
    assert ended(software.check(*names, based_on=plan["base"]["sha256"], profile="q"))[1] == "stale"
    assert plan["steps"][1]["capability"] is None  # and that is what was copied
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
    assert ended(software.check(*["request_correction"] * 65, **on))[1] == "limit"
    unnamed = software.check("request_reassessment", goal="", **on)
    assert ended(unnamed)[1:] == ("invalid_proposal", ["unknown_goal"]) and unnamed["details"]["goal"] == {"name": ""}
    assert ended(software.check(**on)) == ended(answer)  # nor is it known that the goal is reached
    assert software.ask(PLAN)["details"]["base"] is None


@pytest.mark.parametrize("gone", [{"state": "MERGED", "mergedAt": "2026-12-19T00:00:00Z"}, {"state": "CLOSED"}, {"headRefOid": None}])
@pytest.mark.parametrize("with_facts", [True, False])
def test_the_domain_alone_answers_of_a_pr_with_nothing_to_evaluate(gone, with_facts):
    """``sawe_dev`` needs nothing but what its own ``reconstruct`` gives: no integration adds to it."""
    declared = lifecycle.default_transitions({}, {})
    result = reconstruct(repository=REPO, pr=PR, pull={"headRefOid": H2, "baseRefOid": "b" * 40, "state": "OPEN", **gone}, reports=[],
                         facts=dict.fromkeys([*MERGE_READINESS, *(f for t in declared for f in t["requires"])]) if with_facts else None,
                         transitions=declared, basis=True)
    assert result["basis"] is None and result["declared_transitions"] == declared

    def told(proposed=None, **how):
        return dev_planning.shadow(result, {}, {"planning": "dev.review-cycle@1"}, records=(), sources={}, proposed=proposed, **how,
                                   capabilities={t["capability"] for t in declared if t.get("capability")})
    plan, known = told(), told({"steps": steps("request_reassessment")})
    assert (plan["status"], known["status"], plan["base"], known["base"]) == ("abstain", "unknown", None, None)
    assert plan["reasons"] == known["reasons"] and plan["reasons"][-1]["code"] == "no_transition_applies"
    assert told({"steps": steps("fly")})["status"] == "invalid_proposal" == told({"steps": []}, goal="")["status"]


@needs_opa
def test_software_a_purpose_of_the_catalog_is_checked(tmp_path, capsys):
    software = Asked(tmp_path, capsys, reassessment(), planning_ref="dev.review-cycle@2", capabilities=("dispatch_developer", "dispatch_architect"))
    good = {"action": "request_reassessment", "capability": "dispatch_architect", "purpose": "reassessment"}
    assert ended(software.ask(CHECK, steps=[good, *steps("request_consolidation")]))[1] == "valid"
    wrong = software.ask(CHECK, steps=[{**good, "purpose": "correction"}])
    assert ended(wrong) == ("refused", "invalid_proposal", ["another_binding"]) and wrong["details"]["reasons"][0]["field"] == "purpose"
    for field in ("capability", "purpose"):  # null says that none is declared, and one is
        null = software.ask(CHECK, steps=[{**good, field: None}])
        assert ended(null) == ("refused", "invalid_proposal", ["another_binding"]) and null["details"]["reasons"][0]["field"] == field
    assert H2 == software.ask(PLAN)["result"]["base"]["snapshot"]["head"]
