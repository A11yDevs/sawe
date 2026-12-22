"""F06 in shadow mode: the acceptance matrix A01-A16 of the first planning cut (#73).

The kernel is exercised with a domain of its own (nothing of software or documents),
the documents example and the software runtime through the CLI and their hosts.
Nothing here executes, records or publishes: that is asserted, not presumed.
"""
import importlib.util
import json
import os
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from acp_fixtures import (H2, PASSED, PR, PROFILE, REPO, PullRequest, considers, define_domain, finding, proposal,
                          responds_to, supersedes)
from sawe import planning
from sawe.cli import main
from sawe.journal import Journal
from sawe.planning import Limits, PlanningError, catalog, plan, shadow
from sawe.profile import ProjectProfile
from sawe.transitions import evaluate, propose
from sawe.work_unit import ResourceRef

ROOT = Path(__file__).parents[1]
SOURCE = ROOT / 'examples/documents'
spec = importlib.util.spec_from_file_location('documents_demo_planning', SOURCE / 'documents_demo.py')
demo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(demo)

# --- a domain of the kernel's own: a lamp that has to be lit and then checked ---

LAMP = (
    {"name": "plug", "capability": "plug_in", "requires": {"plugged": False}},
    {"name": "switch_on", "capability": "switch", "requires": {"plugged": True, "lit": False}},
    {"name": "inspect", "capability": "look", "requires": {"lit": True, "inspected": False}},
    {"name": "replace_bulb", "capability": "replace", "human_only": True, "requires": {"broken": True}},
)
HUMAN = {"inspected": True}


def lamp_catalog(**changes):
    data = {"schema_version": 1, "id": "lamp.planning", "version": 1, "default_goal": "lit",
            "goals": {"lit": {"lit": True}, "inspected": {"inspected": True}, "fixed": {"broken": False}},
            "actions": [
                {"transition": "plug", "effects": {"plugged": True}},
                {"transition": "switch_on", "effects": {"lit": True}},
                # What an inspection finds is not known before: it may find the bulb broken.
                {"transition": "inspect", "effects": {"inspected": True, "broken": None}},
                {"transition": "replace_bulb", "effects": {"broken": False}},
            ]}
    data.update(changes)
    return data


def facts(**changes):
    return {"plugged": False, "lit": False, "inspected": False, "broken": False,
            "conflicting_operation_pending": False, "operation_outcome_unproven": False, **changes}


def lamp(observed=None, *, data=None, transitions=LAMP, **how):
    built = catalog(data or lamp_catalog(), transitions, capabilities={"plug_in", "switch", "look", "replace"})
    return plan(built, facts() if observed is None else observed, human=HUMAN, snapshot="s1", **how)


def canonical(result):
    return json.dumps(result, sort_keys=True)


# --- a reader of the exported PDDL, to check that it says what the search did (not a validation of PDDL) ---

def sexpr(text):
    tokens = text.replace("(", " ( ").replace(")", " ) ").split()

    def read(i):
        if tokens[i] != "(":
            return tokens[i], i + 1
        out, i = [], i + 1
        while tokens[i] != ")":
            item, i = read(i)
            out.append(item)
        return out, i + 1
    return read(0)[0]


def atoms(expr):
    body = expr[1:] if expr and expr[0] == "and" else [expr]
    add = {a[0] for a in body if a and a[0] != "not"}
    delete = {a[1][0] for a in body if a and a[0] == "not"}
    return add, delete


def strips(result):
    domain, problem = sexpr(result["pddl"]["domain"]), sexpr(result["pddl"]["problem"])
    actions = {}
    for part in domain[3:]:
        if part[0] == ":action":
            fields = dict(zip(part[2::2], part[3::2]))
            actions[part[1]] = (atoms(fields[":precondition"])[0], atoms(fields[":effect"]))
    init = {a[0] for a in next(p for p in problem if p[0] == ":init")[1:]}
    goal = atoms(next(p for p in problem if p[0] == ":goal")[1])[0]
    return actions, init, goal


def run_strips(result, names):
    actions, state, goal = strips(result)
    for name in names:
        pre, (add, delete) = actions[planning.symbol(name)]
        assert pre <= state, (name, pre - state)
        state = (state - delete) | add
    return state, goal


# --- A01 determinism ---

def test_a01_same_problem_same_bytes_digests_and_plan():
    first, second = lamp(goal="inspected"), lamp(goal="inspected")
    assert canonical(first) == canonical(second)
    assert first["status"] == "plan_found" and [s["action"] for s in first["steps"]] == ["plug", "switch_on", "inspect"]
    for kind in ("domain", "problem"):
        text = first["pddl"][kind]
        assert first["pddl"][f"{kind}_sha256"] == __import__("hashlib").sha256(text.encode()).hexdigest()


def test_a01_ties_are_broken_by_the_order_of_the_catalog():
    two = ({"name": "left", "requires": {"x": False}}, {"name": "right", "requires": {"x": False}})
    data = {"schema_version": 1, "id": "tie", "version": 1, "default_goal": "x", "goals": {"x": {"x": True}},
            "actions": [{"transition": "left", "effects": {"x": True}}, {"transition": "right", "effects": {"x": True}}]}
    observed = {"x": False, "conflicting_operation_pending": False, "operation_outcome_unproven": False}
    assert plan(catalog(data, two), observed)["steps"][0]["action"] == "left"
    data["actions"].reverse()
    assert plan(catalog(data, two), observed)["steps"][0]["action"] == "right"


# --- A02 unknown is never false, nor true ---

@pytest.mark.parametrize("fact,value", [("plugged", None), ("lit", None)])
def test_a02_unknown_satisfies_no_requirement(fact, value):
    result = lamp(facts(**{fact: value}))
    assert result["status"] == "abstain"
    assert {"code": "unknown_requirement", "fact": fact} in result["reasons"]
    _, init, _ = strips(result)
    assert not {f"known-true-{fact}", f"known-false-{fact}"} & init
    # The kernel's own evaluation agrees: neither a false nor a true requirement is met by an unknown.
    evaluated = {t["name"]: t for t in evaluate(facts(**{fact: value}), LAMP, human=HUMAN)}
    assert not evaluated["plug" if fact == "plugged" else "switch_on"]["eligible"]


def test_a02_unknown_goal_fact_is_not_satisfied_and_not_planned_around():
    result = lamp(facts(broken=None), goal="fixed")
    assert result["status"] == "abstain" and {"code": "unknown_requirement", "fact": "broken"} in result["reasons"]


# --- A03 goal already proven ---

def test_a03_proven_goal_is_satisfied_with_an_empty_plan():
    result = lamp(facts(plugged=True, lit=True))
    assert result["status"] == "goal_satisfied" and result["steps"] == []


# --- A08 guards, held and prevented stay at the snapshot ---

@pytest.mark.parametrize("guard", ["conflicting_operation_pending", "operation_outcome_unproven"])
@pytest.mark.parametrize("value", [True, None])
def test_a08_pending_or_unproven_operation_abstains(guard, value):
    result = lamp(facts(**{guard: value}))
    assert result["status"] == "abstain" and result["steps"] == []
    assert {"code": "guard_unproven", "fact": guard, "expected": False, "observed": value} in result["reasons"]


def test_a08_a_plan_never_changes_a_guard():
    data = lamp_catalog(actions=[{"transition": "plug", "effects": {"plugged": True, "operation_outcome_unproven": False}}])
    result = lamp(data=data)
    assert result["status"] == "invalid_model" and result["reasons"][0]["code"] == "effect_on_bound_fact"


@pytest.mark.parametrize("how", [{"held": {"switch_on": ["op_1"]}}, {"prevented": {"switch_on": ["in_progress"]}}])
def test_a08_held_or_prevented_transition_is_not_planned_with(how):
    result = lamp(**how)
    assert result["status"] == "abstain" and result["steps"] == []
    assert any(r["code"] == "not_allowed_at_snapshot" and r["action"] == "switch_on" for r in result["reasons"])
    assert "(allowed-switch-on)" not in result["pddl"]["problem"] and "(allowed-plug)" in result["pddl"]["problem"]


def test_a08_holds_of_the_domain_abstain():
    result = lamp(holds={"reconciliation_required": False}, observed=facts(reconciliation_required=True))
    assert result["status"] == "abstain"
    assert result["reasons"] == [{"code": "guard_unproven", "fact": "reconciliation_required", "expected": False,
                                  "observed": True}]


# --- A10 a limit is not insolubility ---

def test_a10_limit_and_exhaustion_are_distinct():
    assert lamp(goal="inspected", limits=Limits(max_depth=2))["status"] == "search_limit"
    assert lamp(goal="inspected", limits=Limits(max_states=2))["status"] == "search_limit"
    blind = lamp_catalog(actions=[{"transition": "plug", "effects": {"plugged": True}}])
    assert lamp(data=blind, goal="inspected")["status"] == "unsolvable_in_model"
    assert lamp(data=blind, goal="inspected", limits=Limits(max_depth=1))["status"] == "unsolvable_in_model"
    longer = lamp_catalog(actions=[{"transition": "plug", "effects": {"plugged": True}},
                                   {"transition": "switch_on", "effects": {"lit": True}}])
    cut = lamp(data=longer, goal="inspected", limits=Limits(max_depth=1))
    assert cut["status"] == "search_limit" and cut["search"]["exhausted"] is False
    whole = lamp(data=longer, goal="inspected")
    assert whole["status"] == "unsolvable_in_model" and whole["search"]["exhausted"] is True


def test_a10_limits_are_bounded():
    for bad in ({"max_depth": 0}, {"max_states": 0}, {"max_depth": 10 ** 6}, {"max_depth": True}):
        with pytest.raises(PlanningError):
            Limits(**bad)


# --- A11 invalid models fail closed, saying where ---

@pytest.mark.parametrize("change,code", [
    ({"extra": 1}, "unknown_key"),
    ({"schema_version": 2}, "schema_version"),
    ({"default_goal": "nowhere"}, "unknown_goal"),
    ({"goals": {"lit": {}}}, "goal_empty"),
    ({"actions": [{"transition": "fly", "effects": {"lit": True}}]}, "unknown_transition"),
    ({"actions": [{"transition": "plug", "effects": {"plugged": True}}] * 2}, "duplicate_action"),
    ({"actions": [{"transition": "plug", "capability": "switch", "effects": {"plugged": True}}]}, "capability_mismatch"),
    ({"actions": [{"transition": "plug", "contract": "lamp.lit@1", "effects": {"plugged": True}}]}, "unknown_contract"),
    ({"actions": [{"transition": "plug", "effects": {"plugged": "yes"}}]}, "effect_value"),
    ({"actions": [{"transition": "plug", "effects": {"plugged": True, "lit-up": True, "lit_up": False}}]}, "name_collision"),
    ({"actions": [{"transition": "plug", "effects": {"Plugged": True}}]}, "fact_name"),
    ({"actions": [{"transition": "plug", "effects": {}}]}, "type"),
])
def test_a11_invalid_catalog(change, code):
    result = shadow(lamp_catalog(**change), LAMP, facts(), {"snapshot": "s1"}, capabilities={"plug_in", "switch", "look", "replace"},
                    snapshot="s1")
    assert result["status"] == "invalid_model" and result["reasons"][0]["code"] == code, result["reasons"]
    assert result["reasons"][0]["path"].startswith(("catalog", "transitions"))
    assert result["comparison"]["result"] == "abstain" and result["steps"] == []


def test_a11_capability_and_contract_must_be_declared():
    with pytest.raises(PlanningError) as exc:
        catalog(lamp_catalog(), LAMP, capabilities={"plug_in"})
    assert exc.value.code == "unknown_capability"
    data = lamp_catalog(actions=[{"transition": "plug", "contract": "lamp.lit@1", "effects": {"plugged": True}}])
    with pytest.raises(PlanningError) as exc:
        catalog(data, LAMP, contracts={"lamp.lit@1": "switch"})
    assert exc.value.code == "contract_capability"
    assert catalog(data, LAMP, contracts={"lamp.lit@1": "plug_in"}).actions[0].contract == "lamp.lit@1"


def test_a11_a_fact_the_observation_does_not_tell_is_not_assumed():
    observed = facts()
    del observed["inspected"]
    result = lamp(observed)
    assert result["status"] == "invalid_model" and result["reasons"][0] == {
        "code": "unknown_fact", "path": "facts.inspected",
        "message": "facts.inspected: the observation does not tell it, not even as unknown"}


def test_a11_unknown_goal_and_opt_in():
    assert lamp(goal="nowhere")["status"] == "invalid_model"
    with pytest.raises(PlanningError) as exc:
        planning.enabled({}, {"lamp.planning@1": lamp_catalog()})
    assert exc.value.code == "not_enabled"
    with pytest.raises(PlanningError) as exc:
        planning.enabled({"planning": "lamp.planning@2"}, {"lamp.planning@1": lamp_catalog()})
    assert exc.value.code == "unknown_catalog"


# --- A16 adversarial: unknown is not false; expected is not observed ---

def test_a16_closed_world_would_enable_what_unknown_does_not():
    observed = facts(plugged=None)
    assert lamp(observed)["status"] == "abstain"
    closed = {k: (False if v is None else v) for k, v in observed.items()}  # what a closed world would assume
    assert lamp(closed)["status"] == "plan_found"


def test_a16_expected_effects_never_become_observations():
    observed = facts()
    frozen = dict(observed)
    result = lamp(observed, goal="inspected")
    assert observed == frozen and result["observation"]["facts"] == dict(sorted(frozen.items()))
    first, *rest = result["steps"]
    assert first["predicted_only"] is False and all(s["predicted_only"] for s in rest)
    assert rest[0]["relies_on_predicted"] == ["plugged"] and rest[1]["relies_on_predicted"] == ["lit"]
    assert all(s["expected_only"] for s in result["steps"])
    # An outcome nobody knows beforehand stays unknown: the inspection does not prove the bulb sound.
    after_inspection = lamp(facts(plugged=True, lit=True, inspected=False), goal="fixed")
    assert after_inspection["status"] == "goal_satisfied"  # broken=False was observed, not predicted
    unknown = lamp(facts(plugged=True, lit=True, broken=None), goal="fixed")
    assert unknown["status"] == "abstain"


def test_a16_eligible_is_never_authorized():
    for result in (lamp(goal="inspected"), lamp(facts(plugged=True, lit=True, inspected=True, broken=True), goal="fixed")):
        assert "authorized" not in canonical(result) and "authoriz" not in canonical(result)


def test_human_only_step_is_marked():
    result = lamp(facts(plugged=True, lit=True, inspected=True, broken=True), goal="fixed")
    assert result["status"] == "plan_found" and result["steps"][0]["human_only"] is True
    assert result["steps"][0]["requires"]["inspected"] is True  # the human condition of the domain


# --- the exported PDDL says what the search did ---

@pytest.mark.parametrize("observed,goal", [(facts(), "inspected"), (facts(), "lit"),
                                           (facts(plugged=True, lit=True, inspected=True, broken=True), "fixed")])
def test_exported_pddl_corresponds_to_the_search(observed, goal):
    result = lamp(observed, goal=goal)
    state, wanted = run_strips(result, [s["action"] for s in result["steps"]])
    assert wanted <= state
    actions, init, _ = strips(result)
    # In every state the search went through, PDDL applicability is the kernel's eligibility.
    simulated = dict(observed)
    for step in result["steps"]:
        eligible = {t["name"] for t in evaluate(simulated, LAMP, human=HUMAN) if t["eligible"]}
        symbols = {f"known-{'true' if v else 'false'}-{planning.symbol(f)}" for f, v in simulated.items() if v is not None}
        symbols |= {a for a in init if a.startswith("allowed-")}
        applicable = {name for name, (pre, _) in actions.items() if pre <= symbols}
        assert applicable == {planning.symbol(n) for n in eligible}
        simulated.update(step["expected_effects"])


def test_unknown_in_pddl_is_neither_symbol_and_effects_keep_them_exclusive():
    result = lamp(facts(broken=None), goal="inspected")
    _, init, _ = strips(result)
    assert not {"known-true-broken", "known-false-broken"} & init
    actions, _, _ = strips(result)
    _, (add, delete) = actions["inspect"]
    assert {"known-true-broken", "known-false-broken"} <= delete and not {"known-true-broken", "known-false-broken"} & add


# --- comparison with propose ---

def test_comparison_needs_the_same_snapshot():
    result = shadow(lamp_catalog(), LAMP, facts(), {"label": "plug", "kind": "action", "transition": "plug",
                                                    "stage": "plug", "capability": "plug_in", "snapshot": "s0"},
                    human=HUMAN, snapshot="s1")
    assert result["status"] == "plan_found" and result["comparison"]["result"] == "abstain"
    assert result["comparison"]["reasons"] == [{"code": "snapshot_mismatch"}]


def test_comparison_agrees_diverges_or_abstains():
    evaluated = evaluate(facts(), LAMP, human=HUMAN)
    label, kind = propose(evaluated, facts())
    proposal = planning.proposal_of(evaluated, label, kind, "s1")
    agreed = shadow(lamp_catalog(), LAMP, facts(), proposal, human=HUMAN, snapshot="s1")
    assert agreed["comparison"]["result"] == "agree" and agreed["comparison"]["first"] == "plug"
    other = {**proposal, "transition": "switch_on", "stage": "switch_on", "capability": "switch"}
    assert shadow(lamp_catalog(), LAMP, facts(), other, human=HUMAN, snapshot="s1")["comparison"]["result"] == "diverge"
    waiting = {**proposal, "kind": "waiting", "transition": None}
    assert shadow(lamp_catalog(), LAMP, facts(), waiting, human=HUMAN, snapshot="s1")["comparison"]["result"] == "abstain"
    limited = shadow(lamp_catalog(), LAMP, facts(), proposal, human=HUMAN, snapshot="s1", goal="inspected",
                     limits=Limits(max_depth=1))
    assert limited["status"] == "search_limit" and limited["comparison"]["result"] == "abstain"


# --- the documents domain, through the CLI ---

def files(path):
    return {p.relative_to(path).as_posix(): p.read_bytes() for p in sorted(path.rglob("*")) if p.is_file()}


class Documents:
    def __init__(self, path, capsys, planning_ref="documents.planning@1"):
        shutil.copytree(SOURCE, path / "d")
        self.path, self.capsys = path / "d", capsys
        profile = self.path / "profiles/documents.json"
        data = json.loads(profile.read_text())
        if planning_ref:
            data["config"]["planning"] = planning_ref
        profile.write_text(json.dumps(data))
        self.calls = []

    def run(self, *args, code=0, host=None):
        got = main(["--config-dir", str(self.path), "--state-dir", str(self.path / "state"), *args],
                   runtimes=[host or demo.DocumentsHost(self.tools())], extensions=[demo.DocumentCommands()])
        out = json.loads(self.capsys.readouterr().out)
        assert got == code, out
        return out

    def tools(self):
        def counted(name):
            def tool(*args, **kwargs):
                self.calls.append(name)
                return demo.TOOLS[name](*args, **kwargs)
            return tool
        return {name: counted(name) for name in demo.TOOLS}

    def plan(self, *extra, code=0, host=None):
        return self.run("plan", "report", "--profile", "documents", *extra, code=code, host=host)

    def dispatch(self, capability):
        out = self.run("dispatch", "report", "--profile", "documents", "--capability", capability, "--live")
        return self.run("operation", "track", out["receipt"]["execution"], "--profile", "documents")


needs_opa = pytest.mark.skipif(shutil.which("opa") is None and not os.environ.get("SAWE_REQUIRE_OPA"),
                               reason="opa is not installed")


def test_a05_a13_documents_extract_then_validate_is_predicted_and_nothing_is_written(tmp_path, capsys):
    docs = Documents(tmp_path, capsys)
    before = files(docs.path)
    result = docs.plan("--goal", "validated", "--pddl")
    assert result["shadow"] is True and result["status"] == "plan_found"
    assert [(s["action"], s["predicted_only"]) for s in result["steps"]] == [("extract", False), ("validate", True)]
    assert result["comparison"]["result"] == "agree" and result["comparison"]["propose"]["transition"] == "extract"
    assert result["snapshot"] == {"source": result["snapshot"]["source"], "structure": None}
    assert "(define (domain documents-planning-v1)" in result["pddl"]["domain"]
    assert files(docs.path) == before and not (docs.path / "state").exists() and docs.calls == []
    again = docs.plan("--goal", "validated")
    assert set(again["pddl"]) == {"domain_sha256", "problem_sha256"}
    assert again["pddl"]["problem_sha256"] == result["pddl"]["problem_sha256"]


@needs_opa
def test_a06_a07_validation_findings_are_unknown_until_read_and_export_is_human(tmp_path, capsys):
    docs = Documents(tmp_path, capsys)
    default = docs.plan()
    assert default["goal"]["name"] == "accessible_export" and default["status"] == "abstain"
    assert {"code": "unknown_requirement", "fact": "findings_open"} in default["reasons"]
    for capability in ("extract_structure", "validate_structure"):
        assert docs.dispatch(capability)["state"] == "committed"
    found = docs.plan()
    assert found["observation"]["facts"]["findings_open"] is True  # observed: the validation found something
    assert found["status"] == "abstain" and found["steps"] == []  # a correction and a new validation: unknown again
    for capability in ("correct_structure", "validate_structure"):
        assert docs.dispatch(capability)["state"] == "committed"
    journal = docs.path / "state/journal.db"
    before, calls = journal.read_bytes(), list(docs.calls)
    ready = docs.plan()
    assert ready["status"] == "plan_found" and [s["action"] for s in ready["steps"]] == ["decide_export"]
    step = ready["steps"][0]
    assert step["human_only"] is True and step["contract"] == "documents.export@1" and step["predicted_only"] is False
    assert ready["comparison"]["result"] == "agree"
    assert "authoriz" not in json.dumps(ready)
    assert journal.read_bytes() == before and docs.calls == calls  # nothing ran, nothing was recorded


@needs_opa
def test_a03_documents_goal_proven_by_its_operation(tmp_path, capsys):
    docs = Documents(tmp_path, capsys)
    for capability in ("extract_structure", "validate_structure", "correct_structure", "validate_structure"):
        docs.dispatch(capability)
    out = docs.run("next", "report", "--profile", "documents")
    decision = docs.path / "decision.json"
    from datetime import datetime, timedelta, timezone
    decision.write_text(json.dumps({
        "approved": True, "authority_id": "human-1", "profile": "documents", "target": "report",
        "capabilities": ["export_document"], "parameters_digest": out["decision"]["parameters_digest"],
        "expires_at": (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()}))
    exported = docs.run("--authorization", str(decision), "dispatch", "report", "--profile", "documents",
                        "--capability", "export_document", "--live")
    docs.run("operation", "track", exported["receipt"]["execution"], "--profile", "documents")
    result = docs.plan()
    assert result["status"] == "goal_satisfied" and result["steps"] == []
    # Exported but not by a proven operation of this document: the goal is not satisfied.
    other = Documents(tmp_path / "other", capsys)
    (other.path / "library/report").mkdir(exist_ok=True)
    for name in ("structure.json", "validation.json", "export.json"):
        shutil.copy(docs.path / "library/report" / name, other.path / "library/report" / name)
    assert other.plan()["status"] != "goal_satisfied"


@needs_opa
def test_a08_documents_pending_operation_abstains(tmp_path, capsys):
    docs = Documents(tmp_path, capsys)
    journal = Journal(docs.path / "state/journal.db")
    journal.reserve(operation_key="k1", capability="extract_structure", target="report",
                    resource=ResourceRef(demo.NAMESPACE, "document", "report"), unit=(demo.DOMAIN, "report"))
    result = docs.plan()
    assert result["status"] == "abstain" and result["comparison"]["result"] == "abstain"
    assert any(r["code"] == "guard_unproven" and r["fact"] == "conflicting_operation_pending" for r in result["reasons"])


def test_a09_documents_snapshot_changed_during_the_reading_abstains(tmp_path, capsys):
    docs = Documents(tmp_path, capsys)
    host = demo.DocumentsHost(docs.tools())
    original = host._state

    def moved(journal, profile, target):
        found = original(journal, profile, target)
        (docs.path / "library/report/source.txt").write_text("another text\n")
        return found
    host._state = moved
    result = docs.plan("--goal", "validated", host=host)
    assert result["status"] == "abstain" and {"code": "snapshot_changed"} in result["reasons"]
    assert result["comparison"]["result"] == "abstain"
    assert result["comparison"]["reasons"] == [{"code": "snapshot_mismatch"}]


def test_a12_a13_documents_without_catalog_or_journal(tmp_path, capsys):
    docs = Documents(tmp_path, capsys, planning_ref=None)
    refused = docs.plan(code=1)
    assert refused["status"] == "error" and "planning is not enabled" in refused["message"]
    assert not (docs.path / "state").exists()
    with_catalog = Documents(tmp_path / "b", capsys)
    assert docs.run("next", "report", "--profile", "documents") == with_catalog.run("next", "report", "--profile", "documents")


def test_a13_journal_kept_as_it_is_on_a_read_only_state_dir(tmp_path, capsys):
    docs = Documents(tmp_path, capsys)
    Journal(docs.path / "state/journal.db")  # one that exists, of the format of this SAWE
    state = docs.path / "state"
    before = {p.name: p.read_bytes() for p in state.iterdir()}
    with sqlite3.connect(state / "journal.db") as db:
        version = db.execute("pragma user_version").fetchone()[0]
    os.chmod(state / "journal.db", 0o444)
    os.chmod(state, 0o555)
    try:
        result = docs.plan("--goal", "validated")
    finally:
        os.chmod(state, 0o755)
        os.chmod(state / "journal.db", 0o644)
    assert result["status"] == "plan_found"
    assert {p.name: p.read_bytes() for p in state.iterdir() if not p.name.endswith(("-shm", "-wal"))} == {
        k: v for k, v in before.items() if not k.endswith(("-shm", "-wal"))}
    with sqlite3.connect(state / "journal.db") as db:
        assert db.execute("pragma user_version").fetchone()[0] == version == 1


def test_a14_documents_plan_imports_nothing_of_software(tmp_path, capsys):
    docs = Documents(tmp_path, capsys)
    script = (
        "import json, runpy, sys\n"
        f"sys.argv = ['documents_demo.py', '--config-dir', {str(docs.path)!r}, '--state-dir', {str(docs.path / 'state')!r},"
        " 'plan', 'report', '--profile', 'documents', '--goal', 'validated']\n"
        f"try:\n    runpy.run_path({str(docs.path / 'documents_demo.py')!r}, run_name='__main__')\n"
        "except SystemExit as exc:\n    assert exc.code == 0\n"
        "print(json.dumps(sorted(n for n in sys.modules if n.split('.')[0] in ('sawe_dev', 'sawe_orca'))))\n")
    out = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, check=True,
                         env={**os.environ, "PYTHONPATH": str(ROOT / "src")})
    planned, modules = out.stdout.strip().splitlines()
    assert json.loads(planned)["status"] == "plan_found" and json.loads(modules) == []


def test_a14_the_kernel_module_knows_no_domain():
    text = (ROOT / "src/sawe/planning.py").read_text()
    for word in ("sawe_dev", "sawe_orca", "github", "orca", "acp", "review", "pull request", "document"):
        assert word not in text.lower(), word


# --- the software domain, through its host and the CLI ---

class Software:
    """``sawe plan`` over the real runtime, with GitHub as fixtures and an Orca that must not be asked."""

    def __init__(self, path, capsys, pull, planning_ref="dev.review-cycle@1", capabilities=None):
        self.path, self.capsys, self.pull, self.orca = path, capsys, pull, []
        define_domain(path, **({"capabilities": capabilities} if capabilities is not None else {}))
        (path / "profiles").mkdir()
        config = {**PROFILE, **({"planning": planning_ref} if planning_ref else {})}
        (path / "profiles/p.json").write_text(json.dumps({"schema_version": 1, "name": "p", "domain": "d",
                                                          "config": config}))
        self.profile = ProjectProfile(name="p", file=path / "profiles/p.json", domain="d", config=config)

    def runtime(self):
        from sawe_orca.github import GitHub
        from sawe_orca.orca import Orca
        from sawe_orca.runtime import OrcaRuntime

        def orca(args):
            self.orca.append(args)
            raise AssertionError(f"Orca was asked: {args}")
        return OrcaRuntime(orca=Orca(runner=orca), github=GitHub(runner=self.pull.gh), validator=lambda report: True)

    def run(self, *args, code=0):
        got = main(["--config-dir", str(self.path), "--state-dir", str(self.path / "state"), *args],
                   runtimes=[self.runtime()])
        out = json.loads(self.capsys.readouterr().out)
        assert got == code, out
        return out

    def plan(self, *extra, code=0):
        return self.run("plan", f"{REPO}#{PR}", "--profile", "p", *extra, code=code)

    def next(self):
        return self.runtime().next(Journal(self.path / "state/journal.db"), self.profile, PR)


def reviewed():
    pull = PullRequest()
    pull.report("implementation-report")
    review = pull.report("technical-review", [finding()])
    architect = pull.report("architectural-review", [finding()], [considers(review)])
    return pull, architect


def test_a04_a13_software_reassessment_agrees_with_next_and_writes_nothing(tmp_path, capsys):
    pull, architect = reviewed()
    pull.head = H2
    pull.report("correction-report", [proposal()], [responds_to(architect)])
    software = Software(tmp_path, capsys, pull)
    calls = len(pull.calls)
    result = software.plan()
    assert result["status"] == "plan_found" and result["steps"][0]["action"] == "request_reassessment"
    assert result["comparison"]["result"] == "agree" and result["comparison"]["propose"]["label"] == "reassessment"
    assert result["snapshot"] == {"head": H2, "base": result["snapshot"]["base"]}
    assert not (tmp_path / "state").exists() and software.orca == []
    assert all(call[:2] == ["pr", "view"] or call[0] == "api" for call in pull.calls[calls:])  # reads only
    # The same facts as ``next``, which does record its Work Unit.
    told = software.next()
    assert told["next"] == "reassessment" and told["selected_transition"] == "request_reassessment"
    assert "basis" not in told
    assert result["observation"]["facts"]["reassessment_required"] is told["findings"]["reassessment_required"] is True


def test_a04_software_blocking_findings_diverge_on_the_goal_with_a_reason(tmp_path, capsys):
    pull, _ = reviewed()
    result = Software(tmp_path, capsys, pull).plan()
    assert result["status"] == "goal_satisfied"  # no review is owed: what is owed is a correction
    assert result["comparison"]["result"] == "diverge"
    assert result["comparison"]["reasons"] == [{"code": "goal_satisfied_but_propose_acts", "label": "corrections"}]


def test_a07_software_merge_decision_is_not_planned_nor_granted(tmp_path, capsys):
    pull, architect = reviewed()
    pull.head = H2
    correction = pull.report("correction-report", [proposal()], [responds_to(architect)])
    pull.report("architectural-reassessment", [finding(status="RESOLVED")], [supersedes(architect), considers(correction)])
    pull.checks = PASSED
    result = Software(tmp_path, capsys, pull).plan()
    assert result["status"] == "goal_satisfied"
    assert result["comparison"]["result"] == "abstain"
    assert result["comparison"]["reasons"] == [{"code": "no_equivalent_action", "label": "maintainer_review"}]
    assert "request_merge_decision" not in {a["name"] for a in result["actions"]}
    assert "authoriz" not in json.dumps(result)


def test_a08_software_running_correction_abstains_and_keeps_the_reservation(tmp_path, capsys):
    pull, _ = reviewed()
    software = Software(tmp_path, capsys, pull)
    pull.closing = [595]
    journal = Journal(tmp_path / "state/journal.db")
    reserved = journal.reserve(operation_key="w07", capability="dispatch_developer", target=f"{REPO}#595",
                               resource=ResourceRef("n", "k", "a"))[0]
    before = (tmp_path / "state/journal.db").read_bytes()
    result = software.plan()
    assert result["status"] == "abstain" and result["comparison"]["result"] == "abstain"
    assert {"code": "guard_unproven", "fact": "correction_in_progress", "expected": False, "observed": True} in result["reasons"]
    assert (tmp_path / "state/journal.db").read_bytes() == before
    assert Journal(tmp_path / "state/journal.db").get(reserved["operation_id"])["state"] == reserved["state"]


def test_a12_software_profile_without_catalog_refuses_and_next_is_unchanged(tmp_path, capsys):
    pull, _ = reviewed()
    plain = Software(tmp_path / "a", capsys, pull, planning_ref=None)
    (tmp_path / "a").mkdir(exist_ok=True)
    refused = plain.plan(code=1)
    assert "planning is not enabled" in refused["message"] and not (tmp_path / "a/state").exists()
    opted = Software(tmp_path / "b", capsys, pull)
    first, second = plain.next(), opted.next()
    assert {k: v for k, v in first.items() if k not in ("profile", "work_unit_record")} == {
        k: v for k, v in second.items() if k not in ("profile", "work_unit_record")}


def test_a12_plan_is_a_command_only_where_a_runtime_plans():
    class Plain:
        domain = "plain"
        capabilities = ()

    from sawe.cli import _parser
    from sawe.composition import Composition
    from sawe.cli import COMMANDS
    names = lambda c: set(next(a for a in _parser(c, None)._actions if a.dest == "cmd").choices)  # noqa: E731
    assert "plan" not in names(Composition([Plain()], [], COMMANDS))
    assert "plan" in names(Composition([demo.DocumentsHost()], [], COMMANDS))


def test_software_terminal_or_unknown_snapshot_abstains(tmp_path, capsys):
    pull, _ = reviewed()
    pull.state = "MERGED"
    pull.merged_at = "2026-12-19T00:00:00Z"
    result = Software(tmp_path, capsys, pull).plan()
    assert result["status"] == "abstain" and result["steps"] == []
    assert result["comparison"]["result"] == "abstain"


# --- A15: the exported PDDL under a real external planner, when one is given ---

FAST_DOWNWARD = os.environ.get("SAWE_FAST_DOWNWARD")


@pytest.mark.skipif(not FAST_DOWNWARD, reason="SAWE_FAST_DOWNWARD (path to fast-downward.py) is not set; "
                                              "the export is validated outside the required CI")
@pytest.mark.parametrize("case", ["lamp-three-steps", "lamp-unknown", "documents-two-steps", "documents-unknown",
                                  "lamp-human"])
def test_a15_fast_downward_parses_and_plans_the_same(tmp_path, case):
    cases = {
        "lamp-three-steps": lambda: lamp(goal="inspected"),
        "lamp-unknown": lambda: lamp(facts(plugged=None)),
        "lamp-human": lambda: lamp(facts(plugged=True, lit=True, inspected=True, broken=True), goal="fixed"),
        "documents-two-steps": lambda: documents_plan("validated"),
        "documents-unknown": lambda: documents_plan(None),
    }
    result = cases[case]()
    (tmp_path / "domain.pddl").write_text(result["pddl"]["domain"])
    (tmp_path / "problem.pddl").write_text(result["pddl"]["problem"])
    python = os.environ.get("SAWE_FAST_DOWNWARD_PYTHON", sys.executable)
    run = subprocess.run([python, FAST_DOWNWARD, "--plan-file", str(tmp_path / "plan"), str(tmp_path / "domain.pddl"),
                          str(tmp_path / "problem.pddl"), "--search", "astar(blind())"],
                         capture_output=True, text=True, cwd=tmp_path)
    if result["status"] == "plan_found":
        assert run.returncode == 0, run.stdout[-2000:]
        found = [line.strip("() \n").split()[0] for line in (tmp_path / "plan").read_text().splitlines()
                 if line.startswith("(")]
        assert found == [planning.symbol(s["action"]) for s in result["steps"]]
    else:  # the model says no way is known: the planner proves none in the exported task
        assert result["status"] == "abstain"
        assert run.returncode in (10, 11, 12), run.stdout[-2000:]  # no solution, when translating or searching
        assert "no solution" in run.stdout or "unsolvable" in run.stdout.lower()


def documents_plan(goal):
    facts = {"source_available": True, "structure_available": False, "validated": False, "findings_open": None,
             "exported": False, "export_proven": False, "conflicting_operation_pending": False,
             "operation_outcome_unproven": False}
    built = catalog(demo.PLANNING, demo.TRANSITIONS, capabilities=demo.PRODUCES,
                    contracts={"documents.export@1": "export_document"})
    return plan(built, facts, goal=goal, human=demo.HUMAN, snapshot="s1")


# --- R76: every predicate used is declared; goal names are PDDL names; malformed catalogs fail closed ---

def declared_and_used(result):
    """The predicates the domain declares, and every atom the domain and problem use."""
    domain, problem = sexpr(result["pddl"]["domain"]), sexpr(result["pddl"]["problem"])
    declared = {p[0] for p in next(part for part in domain if part[0] == ":predicates")[1:]}

    def walk(expr):
        if isinstance(expr, list):
            if expr and isinstance(expr[0], str) and expr[0].startswith(("known-", "allowed-")) and len(expr) == 1:
                yield expr[0]
            for item in expr:
                yield from walk(item)
    used = set(walk([p for p in domain if p[0] == ":action"])) | set(walk([p for p in problem if p[0] in (":init", ":goal")]))
    return declared, used


def test_r76_01_a_hold_is_declared_when_the_problem_states_it():
    result = lamp(facts(reconciliation_required=False), holds={"reconciliation_required": False}, goal="inspected")
    assert result["status"] == "plan_found"
    declared, used = declared_and_used(result)
    assert used <= declared and "known-false-reconciliation-required" in used
    assert result["observation"]["facts"]["reconciliation_required"] is False
    assert all("reconciliation_required" not in s["expected_effects"] for s in result["steps"])


@pytest.mark.parametrize("value", [True, None])
def test_r76_01_a_hold_not_proven_abstains_and_its_pddl_stays_whole(value):
    observed = facts() if value is None else facts(reconciliation_required=value)  # untold is unknown, as None
    result = lamp(observed, holds={"reconciliation_required": False})
    assert result["status"] == "abstain"
    assert result["reasons"] == [{"code": "guard_unproven", "fact": "reconciliation_required", "expected": False,
                                  "observed": value}]
    declared, used = declared_and_used(result)
    assert used <= declared
    _, init, _ = strips(result)
    assert ("known-true-reconciliation-required" in init) is (value is True)
    assert "known-false-reconciliation-required" not in init


@pytest.mark.parametrize("holds,observed,code", [
    ({"plugged_in": False, "plugged-in": False}, {"plugged_in": False, "plugged-in": False}, "name_collision"),
    ({"Bad": False}, {"Bad": False}, "fact_name"),
    ({"reconciliation_required": None}, {"reconciliation_required": False}, "fact_value"),
    ({"reconciliation_required": False}, {"reconciliation_required": "no"}, "fact_value"),
])
def test_r76_01_malformed_holds_are_invalid(holds, observed, code):
    result = lamp(facts(**observed), holds=holds)
    assert result["status"] == "invalid_model" and result["reasons"][0]["code"] == code, result["reasons"]
    assert "pddl" not in result


@pytest.mark.parametrize("goals,code", [
    ({"review.done": {"lit": True}}, "goal_name"),
    ({"lit-up": {"lit": True}, "lit_up": {"lit": True}}, "name_collision"),
])
def test_r76_02_goal_names_are_pddl_names(goals, code):
    result = shadow(lamp_catalog(goals=goals, default_goal=next(iter(goals))), LAMP, facts(), {"snapshot": "s1"},
                    snapshot="s1")
    assert result["status"] == "invalid_model" and result["comparison"]["result"] == "abstain"
    assert result["reasons"][0]["code"] == code and result["reasons"][0]["path"].startswith("catalog.goals.")
    assert "pddl" not in result


def test_r76_02_a_valid_goal_names_the_problem():
    result = lamp(data=lamp_catalog(goals={"lit_up-2": {"lit": True}}, default_goal="lit_up-2"))
    assert result["status"] == "plan_found"
    assert result["pddl"]["problem"].startswith("(define (problem lamp-planning-v1-lit-up-2)")


@pytest.mark.parametrize("change,path", [
    ({"actions": [{"transition": [], "effects": {"lit": True}}]}, "catalog.actions[0].transition"),
    ({"actions": [{"transition": "plug", "contract": [], "effects": {"plugged": True}}]}, "catalog.actions[0].contract"),
    ({"actions": [{"transition": "plug", "capability": [], "effects": {"plugged": True}}]}, "catalog.actions[0].capability"),
    ({"default_goal": []}, "catalog.default_goal"),
    ({"default_goal": {"lit": True}}, "catalog.default_goal"),
])
def test_r76_03_malformed_types_are_invalid_not_a_crash(change, path):
    result = shadow(lamp_catalog(**change), LAMP, facts(), {"snapshot": "s1", "kind": "action", "transition": "plug"},
                    snapshot="s1")
    assert result["status"] == "invalid_model" and result["steps"] == []
    assert result["reasons"][0]["code"] == "type" and result["reasons"][0]["path"] == path
    assert result["comparison"]["result"] == "abstain"


def software_reassessment(tmp_path, capsys):
    pull, architect = reviewed()
    pull.head = H2
    pull.report("correction-report", [proposal()], [responds_to(architect)])
    return Software(tmp_path, capsys, pull)


def test_r76_01_software_pddl_declares_everything_it_uses(tmp_path, capsys):
    software = software_reassessment(tmp_path, capsys)
    result = software.plan("--pddl")
    assert result["status"] == "plan_found"
    declared, used = declared_and_used(result)
    assert used <= declared, used - declared
    _, init, goal = strips(result)
    assert "known-false-reconciliation-required" in init and "known-false-conflicting-operation-pending" in init
    assert goal == {"known-false-reassessment-required", "known-false-revalidation-required",
                    "known-false-consolidation-required"}
    state, wanted = run_strips(result, [s["action"] for s in result["steps"]])
    assert wanted <= state
    again = software.plan("--pddl")
    assert again["pddl"] == result["pddl"]
    assert not (tmp_path / "state").exists() and software.orca == []


@pytest.mark.skipif(not FAST_DOWNWARD, reason="SAWE_FAST_DOWNWARD (path to fast-downward.py) is not set; "
                                              "the export is validated outside the required CI")
def test_a15_fast_downward_on_the_software_catalog(tmp_path, capsys):
    result = software_reassessment(tmp_path / "w", capsys).plan("--pddl")
    (tmp_path / "domain.pddl").write_text(result["pddl"]["domain"])
    (tmp_path / "problem.pddl").write_text(result["pddl"]["problem"])
    python = os.environ.get("SAWE_FAST_DOWNWARD_PYTHON", sys.executable)
    run = subprocess.run([python, FAST_DOWNWARD, "--plan-file", str(tmp_path / "plan"), str(tmp_path / "domain.pddl"),
                          str(tmp_path / "problem.pddl"), "--search", "astar(blind())"],
                         capture_output=True, text=True, cwd=tmp_path)
    assert run.returncode == 0, run.stdout[-2000:]
    found = [line.strip("() \n").split()[0] for line in (tmp_path / "plan").read_text().splitlines() if line.startswith("(")]
    assert found == [planning.symbol(s["action"]) for s in result["steps"]]
