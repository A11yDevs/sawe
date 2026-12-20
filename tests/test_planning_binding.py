"""S-2a: what each planning action is bound to, as the host composed it (B01-B12).

The kernel is exercised with the lamp of ``test_planning``; the two hosts through
``sawe plan --bindings``, with the registries they compose in code. Nothing is
instantiated, asked, authorized or run.
"""
from __future__ import annotations

import ast
import json
import random
from pathlib import Path

import pytest

from sawe import planning, planning_binding
from sawe.transitions import evaluate
from test_planning import HUMAN, LAMP, Documents, Software, canonical, demo, facts, files, lamp_catalog, needs_opa, strips
from test_planning_basis import PROPOSAL, CAPABILITIES, reassessment

DECLARED = {"plug_in": "hands", "switch": "hands", "look": "eyes", "replace": "shop"}
INSTALLED = {(adapter, capability) for capability, adapter in DECLARED.items()}
FORBIDDEN = ("authorized", "authorization", "ready_to_execute", "executable", "allowed")


def shadow(observed=None, *, data=None, transitions=LAMP, bindings=None, **how):
    return planning.shadow(data or lamp_catalog(), transitions, facts() if observed is None else observed, PROPOSAL,
                           capabilities=CAPABILITIES, human=HUMAN, snapshot="s1",
                           coverage={"complete": True, "gaps": []}, bindings=bindings, **how)


def bound(declared=DECLARED, installed=INSTALLED):
    return {"declared": dict(declared), "installed": set(installed)}


def bare(result):
    return {k: v for k, v in result.items() if not k.startswith("action_bindings")}


def refused(result, code):
    assert result["status"] == "invalid_model" and result["steps"] == [], result
    assert "action_bindings" not in result
    [reason] = result["reasons"]
    assert reason["code"] == code, reason
    return reason


# --- B01: declared and installed, in both domains; the plan is the one F06 made ---

def test_b01_kernel_every_action_bound_and_the_plan_unchanged():
    plain, checked = shadow(), shadow(bindings=bound())
    assert bare(checked) == plain and "action_bindings" not in plain
    assert [(b["action"], b["adapter"], b["status"]) for b in checked["action_bindings"]] == [
        ("inspect", "eyes", "bound"), ("plug", "hands", "bound"), ("replace_bulb", "shop", "bound"),
        ("switch_on", "hands", "bound")]
    assert checked["action_bindings_sha256"] == planning_binding.digest(checked["action_bindings"])


@pytest.mark.parametrize("goal", ["validated", "accessible_export"])
def test_b01_documents_bound_to_the_tools_of_the_host(tmp_path, capsys, goal):
    docs = Documents(tmp_path, capsys)
    before = files(docs.path)
    plain, checked = docs.plan("--goal", goal, "--pddl"), docs.plan("--goal", goal, "--pddl", "--bindings")
    assert bare(checked) == plain  # status, steps, PDDL bytes and digests, comparison
    assert {(b["action"], b["capability"], b["adapter"], b["status"]) for b in checked["action_bindings"]} == {
        ("extract", "extract_structure", "local", "bound"), ("validate", "validate_structure", "local", "bound"),
        ("correct", "correct_structure", "local", "bound"), ("decide_export", "export_document", "local", "bound")}
    assert files(docs.path) == before and docs.calls == []


# --- B02, B03: not installed, or installed under another adapter ---

def test_b02_documents_tool_not_installed_is_invalid_and_nothing_runs(tmp_path, capsys):
    docs = Documents(tmp_path, capsys)
    tools = {k: v for k, v in docs.tools().items() if k != "export_document"}
    host = demo.DocumentsHost(tools)
    reason = refused(docs.plan("--bindings", host=host), "capability_not_installed")
    assert reason["path"] == "catalog.actions[3].capability" and reason["action"] == "decide_export"
    assert reason["expected"] == ["local", "export_document"] and reason["found"] == []
    # Without the opt-in, F06 answers as before: what PRODUCES declares is what it checked.
    assert docs.plan(host=demo.DocumentsHost(tools))["status"] != "invalid_model"
    assert docs.calls == []


def test_b03_documents_same_name_under_another_adapter_is_not_it(tmp_path, capsys):
    docs = Documents(tmp_path, capsys)
    host = demo.DocumentsHost(docs.tools())
    host.capabilities = {("remote" if name == "extract_structure" else a, name) for a, name in host.capabilities}
    reason = refused(docs.plan("--bindings", host=host), "adapter_mismatch")
    assert (reason["action"], reason["expected"], reason["found"]) == (
        "extract", ["local", "extract_structure"], [["remote", "extract_structure"]])


@needs_opa
def test_b03_software_dispatcher_under_another_adapter_is_not_it(tmp_path, capsys):
    class Elsewhere(Software):
        def runtime(self):
            runtime = super().runtime()  # the same dispatcher, registered under another adapter
            runtime.capabilities = {("not-orca" if a == "orca" else a, c): f for (a, c), f in runtime.capabilities.items()}
            # A publisher it does have, by its declared pair: the domain is still served here.
            runtime.capabilities["github", "publish_review"] = lambda *args: None
            return runtime
    software = Elsewhere(tmp_path, capsys, reassessment())
    domain = tmp_path / "domains/d/domain.json"
    data = json.loads(domain.read_text())
    data["capabilities"]["publish_review"] = {"adapter": "github"}
    domain.write_text(json.dumps(data))
    reason = refused(software.plan("--bindings"), "adapter_mismatch")
    assert (reason["action"], reason["expected"]) == ("request_correction", ["orca", "dispatch_developer"])
    assert software.orca == []


def test_b02_b03_kernel_by_the_exact_pair():
    missing = refused(shadow(bindings=bound(installed=INSTALLED - {("eyes", "look")})), "capability_not_installed")
    assert (missing["path"], missing["expected"]) == ("catalog.actions[2].capability", ["eyes", "look"])
    elsewhere = refused(shadow(bindings=bound(installed=INSTALLED - {("eyes", "look")} | {("hands", "look")})),
                        "adapter_mismatch")
    assert elsewhere["found"] == [["hands", "look"]]


# --- B04, B05: what F06 already refused stays refused, with its own code ---

@pytest.mark.parametrize("change, code", [
    (lambda: dict(data=lamp_catalog(actions=[{"transition": "plug", "capability": "switch", "effects": {"plugged": True}}])),
     "capability_mismatch"),
    (lambda: dict(data=lamp_catalog(actions=[{"transition": "plug", "contract": "lamp.plug@2", "effects": {"plugged": True}}]),
                  contracts={"lamp.plug@1": "plug_in"}), "unknown_contract"),
    (lambda: dict(data=lamp_catalog(actions=[{"transition": "plug", "contract": "lamp.look@1", "effects": {"plugged": True}}]),
                  contracts={"lamp.look@1": "look"}), "contract_capability"),
    (lambda: dict(bindings=bound(declared={k: v for k, v in DECLARED.items() if k != "switch"})), "capability_undeclared"),
])
def test_b04_b05_undeclared_mismatched_or_unknown_contract(change, code):
    how = change()
    how.setdefault("bindings", bound())
    refused(shadow(**how), code)


def test_b05_documents_contract_bound_is_named_not_proven(tmp_path, capsys):
    docs = Documents(tmp_path, capsys)
    result = docs.plan("--bindings")
    export = next(b for b in result["action_bindings"] if b["action"] == "decide_export")
    assert export["contract"] == "documents.export@1"
    assert result["observation"]["facts"]["export_proven"] is False  # a contract installed proves no effect


# --- B06: an action of software without a capability of its own ---

@needs_opa
def test_b06_software_recommendations_have_no_direct_capability(tmp_path, capsys):
    software = Software(tmp_path, capsys, reassessment())
    plain, checked = software.plan("--pddl"), software.plan("--pddl", "--bindings")
    assert bare(checked) == plain and checked["status"] == "plan_found"
    assert checked["steps"][0]["action"] == "request_reassessment"
    by = {b["action"]: (b["capability"], b["adapter"], b["status"]) for b in checked["action_bindings"]}
    assert by == {"request_correction": ("dispatch_developer", "orca", "bound"),
                  "request_reassessment": (None, None, "no_direct_capability"),
                  "request_revalidation": (None, None, "no_direct_capability"),
                  "request_consolidation": (None, None, "no_direct_capability"),
                  "request_additional_review": (None, None, "no_direct_capability")}
    assert software.orca == [] and not (tmp_path / "state").exists()


# --- B07, B11: installed is neither a human decision nor an authorization ---

def test_b07_b11_documents_decide_export_stays_human_and_no_policy_is_asked(tmp_path, capsys, monkeypatch):
    import sawe.cli

    def asked(*args, **kwargs):
        raise AssertionError("policy was asked")
    docs = Documents(tmp_path, capsys)
    for capability in ("extract_structure", "validate_structure", "correct_structure", "validate_structure"):
        docs.dispatch(capability)  # dispatching asks the policy; planning, after it, does not
    monkeypatch.setattr(sawe.cli, "OPA", asked)
    calls = len(docs.calls)
    plain, checked = docs.plan(), docs.plan("--bindings")
    assert bare(checked) == plain
    export = next(b for b in checked["action_bindings"] if b["action"] == "decide_export")
    assert export["human_only"] is True and export["status"] == "bound"
    step = next(s for s in checked["steps"] if s["action"] == "decide_export")
    assert step == next(s for s in plain["steps"] if s["action"] == "decide_export")
    assert not any(k in json.dumps(checked["action_bindings"]) for k in FORBIDDEN)
    assert len(docs.calls) == calls  # nothing ran


# --- B08: one source of preconditions ---

def test_b08_a_changed_requirement_is_in_evaluate_and_in_the_pddl_alike():
    changed = tuple({**t, "requires": {**t["requires"], "powered": True}} if t["name"] == "plug" else t for t in LAMP)
    for powered, eligible in ((True, True), (False, False), (None, False)):
        observed = facts(powered=powered)
        [plug] = [t for t in evaluate(observed, changed, human=HUMAN) if t["name"] == "plug"]
        assert plug["eligible"] is eligible
        result = shadow(observed, transitions=changed, bindings=bound())
        actions, init, _ = strips(result)
        assert "known-true-powered" in actions["plug"][0]  # read back from the exported text, not searched for
        assert ("known-true-powered" in init) is (powered is True)
        assert ("known-false-powered" in init) is (powered is False)  # None is neither
        assert (bool(result["steps"]) and result["steps"][0]["action"] == "plug") is eligible
    plain = shadow(bindings=bound())
    assert strips(plain)[0]["plug"][0] == strips(shadow())[0]["plug"][0]
    assert plain["pddl"] == shadow()["pddl"]


def test_b08_a_catalog_cannot_require_on_its_own():
    data = lamp_catalog(actions=[{"transition": "plug", "requires": {"plugged": True}, "effects": {"plugged": True}}])
    reason = refused(shadow(data=data, bindings=bound()), "unknown_key")
    assert reason["path"] == "catalog.actions[0]"
    duplicate = lamp_catalog(actions=[{"transition": "plug", "effects": {"plugged": True}},
                                      {"transition": "plug", "effects": {"lit": True}}])
    refused(shadow(data=duplicate, bindings=bound()), "duplicate_action")


# --- B09: held, prevented, guards and predicted effects are what they were ---

def test_b09_held_prevented_and_guards_are_kept():
    for how in ({"held": {"plug": ["op1"]}, "prevented": {"switch_on": ["overlap"]}, "goal": "inspected"},
                {"observed": facts(conflicting_operation_pending=None)}, {"goal": "inspected"}):
        observed = how.pop("observed", None)
        plain, checked = shadow(observed, **how), shadow(observed, bindings=bound(), **how)
        assert bare(checked) == plain
        assert checked["comparison"] == plain["comparison"]


# --- B10: order, collisions and types ---

def test_b10_the_order_of_registries_changes_nothing():
    pairs = sorted(INSTALLED | {("shop", "look"), ("eyes", "plug_in")})  # the same names under other adapters too
    answers = set()
    for seed in range(5):
        random.Random(seed).shuffle(pairs)
        declared = dict(sorted(DECLARED.items(), key=lambda _: random.Random(seed).random()))
        result = shadow(bindings={"declared": declared, "installed": list(pairs)})
        answers.add((canonical(result["action_bindings"]), result["action_bindings_sha256"]))
        assert {b["action"]: b["adapter"] for b in result["action_bindings"]}["inspect"] == "eyes"
    assert len(answers) == 1


@pytest.mark.parametrize("bindings, path", [
    ({"declared": {"plug_in": 1}, "installed": INSTALLED}, "bindings.declared.plug_in"),
    ({"declared": ["plug_in"], "installed": INSTALLED}, "bindings.declared"),
    ({"declared": DECLARED, "installed": "hands"}, "bindings.installed"),
    ({"declared": DECLARED, "installed": [("hands",)]}, "bindings.installed[0]"),
    ({"declared": DECLARED, "installed": [("hands", 2)]}, "bindings.installed[0]"),
    ({"declared": DECLARED, "installed": None}, "bindings.installed"),
])
def test_b10_malformed_registries_are_invalid_saying_where(bindings, path):
    assert refused(shadow(bindings=bindings), "type")["path"] == path


def test_b10_a_malformed_pair_is_said_at_the_same_place_in_any_order():
    pairs = [("hands", "plug_in"), ("hands",), ("eyes", "look")]
    paths = {refused(shadow(bindings={"declared": DECLARED, "installed": order}), "type")["path"]
             for order in (pairs, pairs[::-1], pairs[1:] + pairs[:1])}
    assert len(paths) == 1


# --- B12: the kernel knows no domain, and the query writes and runs nothing ---

def test_b12_the_kernel_knows_no_domain():
    tree = ast.parse(Path(planning_binding.__file__).read_text())
    imported = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)} | {
        a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    assert imported <= {"__future__", "hashlib", "json", "typing", "planning"}
    tree.body = tree.body[1:]
    code = ast.unparse(tree).lower()
    for name in ("orca", "github", "document", "local", "toolbox", "opa", "export"):
        assert name not in code, name


def test_b12_the_answer_carries_no_raw_object():
    result = shadow(bindings=bound())
    json.dumps(result)  # plain data only
    assert set(result["action_bindings"][0]) == {"action", "stage", "capability", "human_only", "contract",
                                                 "definition", "adapter", "status"}
