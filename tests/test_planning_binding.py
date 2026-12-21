"""S-2a: what each planning action is bound to, as the host composed it (B01-B20).

The kernel is exercised with the lamp of ``test_planning``; the two hosts through
``sawe plan --bindings``, with the registries they compose in code. Nothing is
instantiated, asked, authorized or run.

Bindings are a dimension of their own (R79-02, option A, proposed by the Architect and
pending ratification): a divergence is said by the action and by ``bindings_status``,
and what is planned is what F06 plans without them. Only registries of the wrong type,
or a catalog F06 refuses, are ``invalid_model``.
"""
from __future__ import annotations

import ast
import json
import random
from pathlib import Path

import pytest

from sawe import planning, planning_binding
from sawe.transitions import evaluate
from sawe.cli import main
from test_planning import HUMAN, LAMP, Documents, Software, canonical, demo, facts, files, lamp_catalog, needs_opa, strips
from test_planning_basis import PROPOSAL, CAPABILITIES, reassessment

DECLARED = {"plug_in": "hands", "switch": "hands", "look": "eyes", "replace": "shop"}
INSTALLED = {(adapter, capability) for capability, adapter in DECLARED.items()}
# S-2b: every installed pair of the lamp has a versioned implementation, so table V is the S-2a's (B40).
VERSIONS = {pair: f"lamp.{pair[1]}@1" for pair in INSTALLED}
FORBIDDEN = ("authorized", "authorization", "ready_to_execute", "executable", "allowed")


def shadow(observed=None, *, data=None, transitions=LAMP, bindings=None, contracts=None, **how):
    """What a host does: check the bindings before reading anything, then plan with them joined."""
    data = data or lamp_catalog()
    checked = None
    if bindings is not None:
        try:
            checked = planning_binding.check(data, transitions, capabilities=CAPABILITIES, contracts=contracts,
                                             declared=bindings.get("declared"), installed=bindings.get("installed"),
                                             implementations=bindings.get("implementations", VERSIONS),
                                             verifiers=bindings.get("verifiers", {}),
                                             observers=bindings.get("observers", {}))
        except planning.PlanningError as exc:
            return planning.invalid_model(exc, data, PROPOSAL, goal=how.get("goal"))
    return planning.shadow(data, transitions, facts() if observed is None else observed, PROPOSAL,
                           capabilities=CAPABILITIES, contracts=contracts, human=HUMAN, snapshot="s1",
                           coverage={"complete": True, "gaps": []}, checked=checked, **how)


def bound(declared=DECLARED, installed=INSTALLED, **registries):
    return {"declared": dict(declared), "installed": set(installed), **registries}


def bare(result):
    return {k: v for k, v in result.items()
            if not k.startswith(("action_bindings", "bindings_status", "observability_status", "binding_rules"))}


def diverged(result, plain, action, status):
    """A divergence is said by its action; the plan is the one without bindings."""
    assert bare(result) == plain and result["bindings_status"] == "broken", result
    [entry] = [b for b in result["action_bindings"] if b["action"] == action]
    assert entry["status"] == status, entry
    return entry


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
    assert checked["bindings_status"] == "complete"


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

def test_b02_documents_tool_not_installed_is_said_and_nothing_runs(tmp_path, capsys):
    docs = Documents(tmp_path, capsys)
    tools = {k: v for k, v in docs.tools().items() if k != "export_document"}
    plain = docs.plan(host=demo.DocumentsHost(tools))
    # Without the opt-in, F06 answers as before: the catalog knows what the domain declares, not what is installed.
    assert plain["status"] != "invalid_model"
    entry = diverged(docs.plan("--bindings", host=demo.DocumentsHost(tools)), plain, "decide_export",
                     "capability_not_installed")
    assert entry["expected"] == ["local", "export_document"] and entry["found"] == []
    assert docs.calls == []


def test_b03_documents_same_name_under_another_adapter_is_not_it(tmp_path, capsys):
    docs = Documents(tmp_path, capsys)
    host = demo.DocumentsHost(docs.tools())
    host.capabilities = {("remote" if name == "extract_structure" else a, name) for a, name in host.capabilities}
    entry = diverged(docs.plan("--bindings", host=host), docs.plan(host=host), "extract", "adapter_mismatch")
    assert (entry["expected"], entry["found"]) == (["local", "extract_structure"], [["remote", "extract_structure"]])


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
    entry = diverged(software.plan("--bindings"), software.plan(), "request_correction", "adapter_mismatch")
    assert (entry["expected"], entry["found"]) == (["orca", "dispatch_developer"], [["not-orca", "dispatch_developer"]])
    assert software.orca == []


def test_b02_b03_kernel_by_the_exact_pair():
    missing = diverged(shadow(bindings=bound(installed=INSTALLED - {("eyes", "look")})), shadow(), "inspect",
                       "capability_not_installed")
    assert missing["expected"] == ["eyes", "look"]
    elsewhere = diverged(shadow(bindings=bound(installed=INSTALLED - {("eyes", "look")} | {("hands", "look")})),
                         shadow(), "inspect", "adapter_mismatch")
    assert elsewhere["found"] == [["hands", "look"]]


# --- B04, B05: what F06 already refused stays refused, with its own code ---

@pytest.mark.parametrize("change, code", [
    (lambda: dict(data=lamp_catalog(actions=[{"transition": "plug", "capability": "switch", "effects": {"plugged": True}}])),
     "capability_mismatch"),
    (lambda: dict(data=lamp_catalog(actions=[{"transition": "plug", "contract": "lamp.plug@2", "effects": {"plugged": True}}]),
                  contracts={"lamp.plug@1": "plug_in"}), "unknown_contract"),
    (lambda: dict(data=lamp_catalog(actions=[{"transition": "plug", "contract": "lamp.look@1", "effects": {"plugged": True}}]),
                  contracts={"lamp.look@1": "look"}), "contract_capability"),
])
def test_b04_b05_mismatched_or_unknown_contract(change, code):
    how = change()
    how.setdefault("bindings", bound())
    refused(shadow(**how), code)


def test_b04_kernel_a_capability_the_registry_does_not_declare():
    # A host gives the catalog what its domain declares, so it does not get here; the kernel still says it.
    entry = diverged(shadow(bindings=bound(declared={k: v for k, v in DECLARED.items() if k != "switch"})), shadow(),
                     "switch_on", "capability_undeclared")
    assert entry["expected"] == [None, "switch"] and entry["adapter"] is None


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
    assert imported <= {"__future__", "dataclasses", "hashlib", "json", "pathlib", "re", "typing", "planning", "rules", None}
    tree.body = tree.body[1:]
    code = ast.unparse(tree).lower()
    for name in ("orca", "github", "document", "local", "toolbox", "opa", "export"):
        assert name not in code, name


def test_b12_the_answer_carries_no_raw_object():
    result = shadow(bindings=bound())
    json.dumps(result)  # plain data only
    assert set(result["action_bindings"][0]) == {"action", "stage", "capability", "human_only", "contract",
                                                 "definition", "adapter", "status", "row", "implementation",
                                                 "verification", "observable", "observer", "observable_row"}


# --- B13: bindings are checked before anything is read, and said whatever the status ---

@needs_opa
@pytest.mark.parametrize("state", ["MERGED", "CLOSED"])
def test_b13_software_a_finished_pr_abstains_with_its_bindings(tmp_path, capsys, state):
    from test_planning import reviewed
    open_pr = Software(tmp_path / "open", capsys, reassessment()).plan("--bindings")
    pull, _ = reviewed()
    pull.state = state
    if state == "MERGED":
        pull.merged_at = "2026-12-19T00:00:00Z"
    result = Software(tmp_path / "done", capsys, pull).plan("--bindings")
    assert result["status"] == "abstain" and result["steps"] == []
    assert result["action_bindings"] == open_pr["action_bindings"]
    assert result["action_bindings_sha256"] == open_pr["action_bindings_sha256"]
    assert result["bindings_status"] == "complete"
    assert "action_bindings" not in Software(tmp_path / "plain", capsys, pull).plan()


def test_b13_documents_a_reading_that_cannot_be_planned_with_keeps_its_bindings(tmp_path, capsys, monkeypatch):
    from sawe import planning_basis
    docs = Documents(tmp_path, capsys)
    expected = docs.plan("--bindings")

    def unreadable(told):
        raise planning.PlanningError("type", "reading.facts", "not a reading")
    monkeypatch.setattr(planning_basis, "reading", unreadable)
    result = docs.plan("--bindings")
    assert result["status"] == "invalid_model" and result["reasons"][0]["path"] == "reading.facts"
    assert result["action_bindings"] == expected["action_bindings"]
    assert result["bindings_status"] == "complete"


# --- B14: what cannot be checked is refused before anything is read ---

def test_b14_documents_malformed_registry_is_refused_before_any_reading(tmp_path, capsys, monkeypatch):
    docs = Documents(tmp_path, capsys)

    def read(*args, **kwargs):
        raise AssertionError("a file was read")

    def observer(row, attempt):
        raise AssertionError("the observer was asked")
    host = demo.DocumentsHost(docs.tools(), execution_observer=observer)
    host.capabilities = {*host.capabilities, ("local",)}
    for name in ("_revisions", "_seen"):
        monkeypatch.setattr(demo, name, read)
    monkeypatch.setattr(demo.DocumentsHost, "_state", read)
    reason = refused(docs.plan("--bindings", host=host), "type")
    assert reason["path"].startswith("bindings.installed[")
    assert docs.calls == []


@needs_opa
def test_b14_software_malformed_registry_is_refused_without_github(tmp_path, capsys):
    class Malformed(Software):
        def runtime(self):
            runtime = super().runtime()
            runtime.capabilities[("orca",)] = None
            return runtime
    pull = reassessment()
    software = Malformed(tmp_path, capsys, pull)
    calls = len(pull.calls)
    reason = refused(software.plan("--bindings"), "type")
    assert reason["path"].startswith("bindings.installed[")
    assert pull.calls[calls:] == [] and software.orca == []


# --- B15: the planner does not know bindings ---

def test_b15_planning_does_not_import_planning_binding():
    tree = ast.parse(Path(planning.__file__).read_text())
    imported = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)} | {
        a.name for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) for a in n.names} | {
        a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    assert not any(name and "planning_binding" in name for name in imported)


# --- B16, B17: every action is checked, and the plan is what it was ---

def test_b16_every_divergence_is_said_in_a_stable_order():
    installed = INSTALLED - {("eyes", "look"), ("shop", "replace")} | {("hands", "replace")}
    answers = set()
    for order in (sorted(installed), sorted(installed, reverse=True)):
        result = shadow(bindings={"declared": DECLARED, "installed": order})
        told = [(b["action"], b["status"], b.get("expected"), b.get("found")) for b in result["action_bindings"]]
        assert [t for t in told if t[1] not in ("bound", "no_direct_capability")] == [
            ("inspect", "capability_not_installed", ["eyes", "look"], []),
            ("replace_bulb", "adapter_mismatch", ["shop", "replace"], [["hands", "replace"]])]
        answers.add((canonical(result["action_bindings"]), result["action_bindings_sha256"]))
    assert len(answers) == 1


def test_b17_a_divergence_does_not_change_the_plan():
    for how in ({}, {"goal": "inspected"}, {"observed": facts(plugged=None)}):
        observed = how.pop("observed", None)
        plain = shadow(observed, **how)
        broken = shadow(observed, bindings=bound(installed=INSTALLED - {("hands", "plug_in")}), **how)
        for key in ("status", "steps", "pddl", "comparison", "reasons"):
            assert broken[key] == plain[key], key
        assert broken["bindings_status"] == "broken"
        assert not any(r["code"] in planning_binding.DIVERGENCES for r in broken["reasons"])
        assert shadow(observed, bindings=bound(), **how)["bindings_status"] == "complete"


def test_b17_the_digest_covers_the_divergences():
    complete = shadow(bindings=bound())
    broken = shadow(bindings=bound(installed=INSTALLED - {("hands", "plug_in")}))
    assert complete["action_bindings_sha256"] != broken["action_bindings_sha256"]
    assert broken["action_bindings_sha256"] == planning_binding.digest(broken["action_bindings"])


# --- B18: the catalog knows what the domain declares; only bindings check what is installed ---

@needs_opa
def test_b18_software_without_a_dispatcher_says_not_installed(tmp_path, capsys):
    class Publishing(Software):
        def runtime(self):
            from sawe_orca.github import GitHub
            from sawe_orca.orca import Orca
            from sawe_orca.runtime import OrcaRuntime

            def orca(args):
                raise AssertionError(f"Orca was asked: {args}")
            return OrcaRuntime(orca=Orca(runner=orca), github=GitHub(runner=self.pull.gh), validator=lambda r: True,
                               allow_dispatch=False, capabilities={("github", "publish_review"): lambda *args: None})
    software = Publishing(tmp_path, capsys, reassessment())
    domain = tmp_path / "domains/d/domain.json"
    data = json.loads(domain.read_text())
    data["capabilities"]["publish_review"] = {"adapter": "github"}
    domain.write_text(json.dumps(data))
    plain = software.plan()
    assert plain["status"] == "plan_found"  # not unknown_capability: the domain declares it
    entry = diverged(software.plan("--bindings"), plain, "request_correction", "capability_not_installed")
    assert entry["expected"] == ["orca", "dispatch_developer"] and entry["found"] == []


# --- B19: a runtime that does not support bindings is refused, without reading ---

def test_b19_a_runtime_without_bindings_is_refused_before_reading(tmp_path, capsys):
    class Earlier(demo.DocumentsHost):
        supports_bindings = False

        def plan(self, journal, profile, target, *, goal=None, limits=planning.Limits()):
            self.planned.append(target)
            return {"status": "plan_found", "steps": []}
    docs = Documents(tmp_path, capsys)
    host = Earlier(docs.tools())
    host.planned = []
    got = main(["--config-dir", str(docs.path), "--state-dir", str(docs.path / "state"),
                "plan", "report", "--profile", "documents", "--bindings"], runtimes=[host],
               extensions=[demo.DocumentCommands()])
    out = capsys.readouterr()
    assert got != 0 and "does not support --bindings" in out.out + out.err and "TypeError" not in out.out + out.err
    assert host.planned == [] and docs.calls == []
    assert docs.plan(host=host)["status"] == "plan_found" and host.planned == ["report"]


# --- B20: a reason says its code, path and message once, and is built in one place ---

@pytest.mark.parametrize("key", ["code", "path", "message"])
def test_b20_detail_cannot_carry_a_reserved_key(key):
    with pytest.raises(ValueError, match=key):
        planning.PlanningError("x", "p", "m", detail={key: "y"})


def test_b20_one_builder_answers_invalid_model(tmp_path, capsys, monkeypatch):
    from sawe import planning_basis
    built = []
    original = planning.invalid_model

    def counted(exc, *args, **kwargs):
        built.append(exc.code)
        return original(exc, *args, **kwargs)
    monkeypatch.setattr(planning, "invalid_model", counted)
    shadow(data=lamp_catalog(actions=[{"transition": "nowhere", "effects": {"x": True}}]))  # the catalog
    docs = Documents(tmp_path, capsys)
    host = demo.DocumentsHost(docs.tools())
    host.capabilities = {*host.capabilities, ("local",)}
    docs.plan("--bindings", host=host)  # the check before reading
    monkeypatch.setattr(planning_basis, "reading", lambda told: (_ for _ in ()).throw(
        planning.PlanningError("type", "reading", "not one")))
    docs.plan()  # the reading
    assert len(built) == 3
    for module in (planning, planning_basis):
        text = Path(module.__file__).read_text()
        assert text.count('"plan_not_conclusive", "status": "invalid_model"') <= (module is planning)


def test_b20_the_transitions_read_have_to_bind_as_those_checked():
    """What was checked before reading is what is planned with: a transition read otherwise is refused."""
    checked = planning_binding.check(lamp_catalog(), LAMP, capabilities=CAPABILITIES, contracts=None,
                                     declared=DECLARED, installed=INSTALLED, implementations=VERSIONS, verifiers={},
                                     observers={})
    read = tuple({**t, "capability": "look"} if t["name"] == "switch_on" else t for t in LAMP)
    result = planning.shadow(lamp_catalog(), read, facts(), PROPOSAL, capabilities=CAPABILITIES, human=HUMAN,
                             snapshot="s1", coverage={"complete": True, "gaps": []}, checked=checked)
    assert result["status"] == "invalid_model" and result["steps"] == []
    assert result["reasons"][0]["code"] == "bindings_changed"
    assert result["action_bindings"] == list(map(dict, checked.bindings))
