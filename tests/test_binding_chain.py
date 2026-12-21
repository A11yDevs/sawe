"""S-2b: implementations, verifiers and observers in the binding of planning actions (B21-B39).

The kernel is exercised with the lamp of ``test_planning``, the two hosts through ``sawe plan --bindings``, and the
module ``sawe.binding`` against the tables V and Q of ``fixtures/binding/tables.json``. Nothing is instantiated,
asked or run for a binding.
"""
from __future__ import annotations

import ast
import inspect
import json
import re
import textwrap
from pathlib import Path

import pytest

from sawe import contracts, planning, planning_binding
from sawe.contracts import bind, definition_unsupported, unsupported
from sawe.rules import Module, Rules
from test_planning import HUMAN, LAMP, Documents, Software, demo, facts, lamp_catalog, needs_opa
from test_planning_basis import CAPABILITIES, PROPOSAL, reassessment
from test_planning_binding import DECLARED, INSTALLED, VERSIONS, bare, bound, shadow

ROOT = Path(__file__).resolve().parents[1]
TABLES = json.loads((Path(__file__).parent / "fixtures/binding/tables.json").read_text())
OBSERVABLE = {None: "none", True: "true", False: "false"}


def entry(result, action):
    [found] = [b for b in result["action_bindings"] if b["action"] == action]
    return found


# --- B21 · Part 0: the S-1b2 is in main ---------------------------------------------------------------------------

def test_b21_the_s1b2_is_not_said_in_review_any_more():
    for name in ("roadmap.md", "f06-planning-shadow.md"):
        text = (ROOT / "docs/architecture" / name).read_text()
        for line in text.splitlines():
            if "S-1b2" in line and ("#s1b2" in line or "Reconciliação com escrita" in line or line.startswith("- **S-1b2")):
                assert "em revisão no seu próprio PR" not in line.split("S-1b2", 1)[1][:200], (name, line[:160])
    section = (ROOT / "docs/architecture/f06-planning-shadow.md").read_text().split('<a id="s1b2"></a>', 1)[1]
    assert "Em `main` desde [#80]" in section.split("\n\n", 2)[1]


# --- B22 to B25 · Part A: one binding key, one place for the default transitions --------------------------------------

def _calls(function) -> set[str]:
    tree = ast.parse(textwrap.dedent(inspect.getsource(function)))
    return {n.func.attr if isinstance(n.func, ast.Attribute) else getattr(n.func, "id", "")
            for n in ast.walk(tree) if isinstance(n, ast.Call)}


def test_b22_the_guard_and_the_digest_are_of_the_binding_key():
    assert "binding_key" in _calls(planning._bound) and "binding_key" in _calls(planning_binding._definition)
    built = planning.catalog(lamp_catalog(), LAMP, capabilities=CAPABILITIES)
    action, transition = built.actions[0], built.transitions[0]
    assert planning.binding_key(action, transition) == (
        action.name, action.capability, action.human_only, action.contract, tuple(sorted(transition["requires"].items())))


def test_b23_r79_10_a_transition_read_with_other_requirements_is_bindings_changed():
    checked = planning_binding.check(lamp_catalog(), LAMP, capabilities=CAPABILITIES, contracts=None,
                                     declared=DECLARED, installed=INSTALLED, implementations=VERSIONS, verifiers={},
                                     observers={})
    read = tuple({**t, "requires": {**t["requires"], "plugged": not t["requires"].get("plugged", False)}}
                 if t["name"] == "switch_on" else t for t in LAMP)
    assert [planning.binding_key(a, t)[:4] for a, t in zip(checked.catalog.actions, checked.catalog.transitions)] == [
        planning.binding_key(a, t)[:4] for a, t in zip(*(lambda b: (b.actions, b.transitions))(
            planning.catalog(lamp_catalog(), read, capabilities=CAPABILITIES)))]  # all but requires agree
    result = planning.shadow(lamp_catalog(), read, facts(), PROPOSAL, capabilities=CAPABILITIES, human=HUMAN,
                             snapshot="s1", coverage={"complete": True, "gaps": []}, checked=checked)
    assert result["status"] == "invalid_model" and result["reasons"][0]["code"] == "bindings_changed"


def test_b24_r79_09_the_definition_digest_does_not_change_with_the_declared_stage():
    staged = tuple({**t, "stage": f"renamed-{t['name']}"} for t in LAMP)
    first, second = shadow(bindings=bound()), shadow(transitions=staged, bindings=bound())
    assert [b["definition"]["sha256"] for b in first["action_bindings"]] == [
        b["definition"]["sha256"] for b in second["action_bindings"]]
    assert {b["stage"] for b in second["action_bindings"]} != {b["stage"] for b in first["action_bindings"]}
    assert first["action_bindings_sha256"] != second["action_bindings_sha256"]  # the stage is still said


def test_b25_r79_10_the_default_transitions_are_made_in_one_place():
    from sawe_dev import lifecycle
    from sawe_orca.runtime import OrcaRuntime
    source = inspect.getsource(OrcaRuntime)
    assert source.count("lifecycle.default_transitions(") == 1
    assert "lifecycle.default_transitions" in inspect.getsource(OrcaRuntime._default_transitions)
    for method in (OrcaRuntime._declared_transitions, OrcaRuntime._names, OrcaRuntime._state):
        assert "_default_transitions" in _calls(method), method.__name__
    from acp_fixtures import PROFILE
    from sawe.profile import ProjectProfile
    profile = ProjectProfile(name="p", file=Path("p.json"), domain="d", config=dict(PROFILE))
    made = lifecycle.default_transitions(PROFILE.get("report_stages") or {}, PROFILE.get("decision_map") or {})
    assert OrcaRuntime._declared_transitions(profile) == [dict(t) for t in made]
    assert OrcaRuntime._names(profile) == [t["name"] for t in made] + list(PROFILE.get("lifecycle") or ())


# --- B26 to B30 · the hosts -------------------------------------------------------------------------------------------

class Whole(Software):
    """The software host with everything: the dispatcher, a publisher and an observer, none of which may be called."""

    observer = True

    def runtime(self):
        from sawe_orca.github import GitHub
        from sawe_orca.orca import Orca
        from sawe_orca.runtime import OrcaRuntime

        def orca(args):
            raise AssertionError(f"Orca was asked: {args}")

        class Observer:  # it says its version, and must not be asked
            binding = "sawe_orca.reconciliation.observer@1"

            def __call__(self, row, attempt):
                raise AssertionError("the observer was asked")
        observer = Observer()

        class Publisher:
            def __getattr__(self, name):
                raise AssertionError(f"the publisher was asked: {name}")
        return OrcaRuntime(orca=Orca(runner=orca), github=GitHub(runner=self.pull.gh), validator=lambda r: True,
                           publisher=Publisher(), execution_observer=observer if self.observer else None)


@needs_opa
def test_b26_b39_software_with_everything_is_bound_and_observable_and_nothing_is_called(tmp_path, capsys):
    software = Whole(tmp_path, capsys, reassessment())
    result = software.plan("--bindings")
    assert {b["row"] for b in result["action_bindings"]} <= {"V01", "V09"}
    correction = entry(result, "request_correction")
    assert (correction["implementation"], correction["observable"], correction["observer"], correction["row"]) == (
        "sawe_orca.dispatch_developer@1", True, "sawe_orca.reconciliation.observer@1", "V09")
    assert (result["bindings_status"], result["observability_status"]) == ("complete", "complete")
    assert software.orca == []  # B39: no dispatcher, publisher or observer was called for the binding


@needs_opa
def test_b27_software_without_an_observer_is_partial_and_bound(tmp_path, capsys):
    class Unobserved(Whole):
        observer = False
    software = Unobserved(tmp_path, capsys, reassessment())
    plain, checked = software.plan(), software.plan("--bindings")
    correction = entry(checked, "request_correction")
    assert (correction["observable"], correction["observable_row"], correction["observer"]) == (False, "Q03", None)
    assert (checked["bindings_status"], checked["observability_status"]) == ("complete", "partial")
    assert bare(checked) == plain


def test_b28_a_pair_without_its_implementation_is_unversioned():
    versions = {k: v for k, v in VERSIONS.items() if k != ("eyes", "look")}
    plain, checked = shadow(), shadow(bindings=bound(implementations=versions))
    inspect_ = entry(checked, "inspect")
    assert (inspect_["status"], inspect_["row"], inspect_["expected"]) == ("implementation_unversioned", "V05",
                                                                            ["eyes", "look"])
    assert checked["bindings_status"] == "broken" and bare(checked) == plain


def test_b29_documents_export_is_bound_with_its_contract_supported(tmp_path, capsys):
    result = Documents(tmp_path, capsys).plan("--bindings")
    export = entry(result, "decide_export")
    assert (export["row"], export["status"], export["verification"]) == (
        "V08", "bound", {"contract": "documents.export@1", "status": "supported"})
    assert export["implementation"] == "documents.export_document@1"
    assert {b["row"] for b in result["action_bindings"] if b["action"] != "decide_export"} == {"V09"}


class Unjudged(demo.DocumentsHost):
    """A host whose export contract names an effect the catalog does not know, or that has no verifier at all."""

    verifier = "unknown_effect"

    def binding_registries(self):
        found = super().binding_registries()
        if self.verifier == "missing":
            return {**found, "verifiers": {}}
        definition = {"id": "documents.export", "version": 1,
                      "requires": {"all_of": [{"effect": "teleported", "version": 1, "with": {}}]}}
        return {**found, "verifiers": {"documents.export@1": definition_unsupported(definition, demo.EFFECTS)}}


@pytest.mark.parametrize("verifier, row, status, why", [
    ("unknown_effect", "V07", "contract_not_supported", "effect_not_supported"),
    ("missing", "V06", "contract_verifier_missing", None)])
def test_b30_a_contract_that_cannot_be_judged_or_has_no_verifier(tmp_path, capsys, verifier, row, status, why):
    docs = Documents(tmp_path, capsys)
    host = Unjudged(docs.tools())
    host.verifier = verifier
    plain, checked = docs.plan(host=host), docs.plan("--bindings", host=host)
    export = entry(checked, "decide_export")
    assert (export["row"], export["status"]) == (row, status)
    assert export["verification"].get("why") == why
    assert checked["bindings_status"] == "broken" and bare(checked) == plain


# --- B31 · the support of a definition, and of the contract bound from it -------------------------------------------

BINDING = {"domain": "d", "work_unit": "u", "target": "t", "snapshot": "s"}


def test_b31_what_definition_unsupported_accepts_unsupported_accepts_once_bound():
    for name, spec in demo.CONTRACTS.items():
        definition = {k: spec[k] for k in ("id", "version", "requires")}
        for rules in (None, {}, dict(demo.RULES.versions)):
            assert definition_unsupported(definition, demo.EFFECTS, rules=rules) is None
            assert unsupported(bind(definition, demo.EFFECTS, BINDING, rules=rules), demo.EFFECTS, rules=rules) is None


@pytest.mark.parametrize("change, rules, code", [
    (lambda d: {**d, "extra": 1}, None, "contract_form_not_supported"),
    (lambda d: {**d, "version": 0}, None, "contract_form_not_supported"),
    (lambda d: {**d, "id": ""}, None, "contract_form_not_supported"),
    (lambda d: {**d, "requires": {"all_of": [{"effect": "written", "version": 9, "with": {"artifact": "export"}}]}},
     None, "effect_not_supported"),
    (lambda d: {**d, "requires": "anything"}, None, "effect_not_supported"),
    (lambda d: d, {"sawe.contracts": 1}, "rules_not_supported"),
])
def test_b31_each_code_of_definition_unsupported(change, rules, code):
    spec = demo.CONTRACTS["export_document"]
    definition = change({k: spec[k] for k in ("id", "version", "requires")})
    assert definition_unsupported(definition, demo.EFFECTS, rules=rules) == code
    assert contracts.definition_unsupported is definition_unsupported


# --- B32 · parity of sawe.binding with tables V and Q -----------------------------------------------------------------

def _facts(cases):
    return [("action", {"name": f"a{i:03d}", **{k: c[k] for k in TABLES["dims"]}}) for i, c in enumerate(cases)]


def test_b32_the_tables_cover_the_216_combinations_each_once():
    cases = TABLES["cases"]
    assert len(cases) == 216 and len({tuple(c[k] for k in TABLES["dims"]) for c in cases}) == 216
    rows = {}
    for c in cases:
        rows[c["row"]] = rows.get(c["row"], 0) + 1
    assert rows == {"V01": 72, "V02": 72, "V03": 24, "V04": 24, "V05": 12, "V06": 2, "V07": 2, "V08": 2, "V09": 6}


@pytest.mark.parametrize("together", [False, True])
def test_b32_binding_clp_concludes_what_the_tables_say(together):
    cases = TABLES["cases"]
    for batch in ([cases] if together else [[c] for c in cases]):
        found = planning_binding.RULES.conclude(_facts(batch), ("binding", "observability"))
        for i, c in enumerate(batch):
            b = [x for x in found["binding"] if x["action"] == f"a{i:03d}"]
            o = [x for x in found["observability"] if x["action"] == f"a{i:03d}"]
            assert (len(b), len(o)) == (1, 1), c
            assert (b[0]["row"], b[0]["status"], o[0]["row"], o[0]["observable"]) == (
                c["row"], c["status"], c["observable_row"], OBSERVABLE[c["observable"]]), c


# --- B33 to B37 · registries ------------------------------------------------------------------------------------------

@pytest.mark.parametrize("registries, path", [
    ({"implementations": {("hands", "plug_in"): "lamp.plug_in@0"}}, "bindings.implementations[hands/plug_in]"),
    ({"implementations": {("hands", "plug_in"): "lamp.plug_in@01"}}, "bindings.implementations[hands/plug_in]"),
    ({"implementations": {("hands", "plug_in"): "Lamp@1"}}, "bindings.implementations[hands/plug_in]"),
    ({"implementations": {"hands/plug_in": "lamp@1"}}, "bindings.implementations['hands/plug_in']"),
    ({"implementations": []}, "bindings.implementations"),
    ({"observers": {("hands", "plug_in"): "x"}}, "bindings.observers[hands/plug_in]"),
    ({"verifiers": {"lamp.plug@1": "maybe"}}, "bindings.verifiers[lamp.plug@1]"),
    ({"verifiers": {"lamp.plug": None}}, "bindings.verifiers['lamp.plug']"),
])
def test_b33_malformed_registries_are_invalid_saying_where(registries, path):
    result = shadow(bindings=bound(**registries))
    assert result["status"] == "invalid_model" and "action_bindings" not in result
    assert (result["reasons"][0]["code"], result["reasons"][0]["path"]) == ("type", path)


def test_b33_a_malformed_registry_of_a_host_is_refused_before_any_reading(tmp_path, capsys, monkeypatch):
    docs = Documents(tmp_path, capsys)

    class Broken(demo.DocumentsHost):
        def binding_registries(self):
            return {**super().binding_registries(), "implementations": {("local", "extract_structure"): "x@0"}}

    def read(*args, **kwargs):
        raise AssertionError("a file was read")
    for name in ("_revisions", "_seen"):
        monkeypatch.setattr(demo, name, read)
    monkeypatch.setattr(demo.DocumentsHost, "_state", read)
    result = docs.plan("--bindings", host=Broken(docs.tools()))
    assert result["status"] == "invalid_model"
    assert result["reasons"][0]["path"] == "bindings.implementations[local/extract_structure]" and docs.calls == []


def test_b34_an_entry_of_a_pair_not_installed_is_ignored():
    extra = {**VERSIONS, ("ghost", "plug_in"): "ghost.plug@1"}
    first, second = shadow(bindings=bound()), shadow(bindings=bound(implementations=extra,
                                                                    observers={("ghost", "look"): "ghost.eye@1"}))
    assert first["action_bindings"] == second["action_bindings"] and second["bindings_status"] == "complete"


def test_b35_the_order_of_the_registries_changes_nothing():
    observers = {pair: f"obs.{pair[1]}@2" for pair in INSTALLED}
    answers = {shadow(bindings=bound(implementations=dict(order), observers=dict(reversed(list(observers.items())))))[
        "action_bindings_sha256"] for order in (sorted(VERSIONS.items()), sorted(VERSIONS.items(), reverse=True))}
    assert len(answers) == 1


def test_b36_the_digest_covers_the_versions_of_implementations_and_observers():
    base = shadow(bindings=bound(observers={("eyes", "look"): "obs.look@1"}))["action_bindings_sha256"]
    other_impl = shadow(bindings=bound(implementations={**VERSIONS, ("eyes", "look"): "lamp.look@2"},
                                       observers={("eyes", "look"): "obs.look@1"}))["action_bindings_sha256"]
    other_obs = shadow(bindings=bound(observers={("eyes", "look"): "obs.look@2"}))["action_bindings_sha256"]
    assert len({base, other_impl, other_obs}) == 3


def test_b37_the_rules_that_judged_are_said_and_their_digest_follows_the_file(tmp_path):
    result = shadow(bindings=bound())
    assert result["binding_rules"]["rules"] == {"sawe.binding": 1}
    assert result["binding_rules"]["digest"] == planning_binding.RULES.conclude([], ()).trace["digest"]
    altered = tmp_path / "rules" / "binding.clp"
    altered.parent.mkdir()
    altered.write_text(planning_binding.MODULE.file.read_text() + "\n; a comment more\n")
    built = planning.catalog(lamp_catalog(), LAMP, capabilities=CAPABILITIES)
    _, trace = planning_binding.bindings(built, declared=DECLARED, installed=INSTALLED, implementations=VERSIONS,
                                         verifiers={}, observers={}, rules=Rules(Module("sawe.binding", 1, altered)))
    assert trace["digest"] != result["binding_rules"]["digest"]


# --- B38 · the kernel knows no domain ---------------------------------------------------------------------------------

def test_b38_the_binding_package_knows_no_domain():
    package = Path(planning_binding.__file__).parent
    for file in package.rglob("*.py"):
        tree = ast.parse(file.read_text())
        imported = {n.module or "" for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)} | {
            a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
        assert not any(m.split(".")[0] in ("sawe_dev", "sawe_orca", "examples") for m in imported), file
    words = re.compile(r"\b(orca|github|document|export|toolbox)\b", re.I)
    code = re.sub(r";[^\n]*", "", (package / "rules/binding.clp").read_text())
    assert not words.search(code)
    planned = ast.parse((ROOT / "src/sawe/planning.py").read_text())
    names = {n.module or "" for n in ast.walk(planned) if isinstance(n, ast.ImportFrom)} | {
        a.name for n in ast.walk(planned) if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names}
    assert not any("planning_binding" in name for name in names)


# --- B41, B42 · R81-01: the observer says its own version -------------------------------------------------------------

class Versioned:
    """An observer of the documents' executions that says its version, and is never asked here (no operation)."""

    def __init__(self, binding):
        self.binding = binding

    def __call__(self, row, attempt):
        raise AssertionError("the observer was asked")


def _observed(docs, observer):
    return docs.plan("--bindings", host=demo.DocumentsHost(docs.tools(), execution_observer=observer))


def test_b41_an_observer_that_says_no_version_observes_nothing_that_can_be_told(tmp_path, capsys):
    docs = Documents(tmp_path, capsys)
    silent = lambda row, attempt: []  # noqa: E731
    plain = docs.plan(host=demo.DocumentsHost(docs.tools(), execution_observer=silent))
    unsaid, said = _observed(docs, silent), _observed(docs, Versioned("documents.observer@1"))
    assert {b["observable_row"] for b in unsaid["action_bindings"]} == {"Q03"}
    assert unsaid["observability_status"] == "partial" and said["observability_status"] == "complete"
    assert unsaid["bindings_status"] == said["bindings_status"] == "complete"
    assert bare(unsaid) == bare(said) == plain


def test_b42_two_versions_of_the_observer_are_two_digests(tmp_path, capsys):
    docs = Documents(tmp_path, capsys)
    one, two = (_observed(docs, Versioned(f"documents.observer@{v}")) for v in (1, 2))
    assert {b["observer"] for b in one["action_bindings"] if b["capability"]} == {"documents.observer@1"}
    assert one["action_bindings_sha256"] != two["action_bindings_sha256"]


def test_b42_a_malformed_version_of_the_observer_is_refused_before_any_reading(tmp_path, capsys, monkeypatch):
    docs = Documents(tmp_path, capsys)

    def read(*args, **kwargs):
        raise AssertionError("a file was read")
    for name in ("_revisions", "_seen"):
        monkeypatch.setattr(demo, name, read)
    monkeypatch.setattr(demo.DocumentsHost, "_state", read)
    result = _observed(docs, Versioned("Observer@01"))
    assert result["status"] == "invalid_model" and result["reasons"][0]["path"].startswith("bindings.observers[local/")
    assert docs.calls == []


def test_r81_01_the_orca_observer_says_its_version():
    from sawe_orca.reconciliation import Observer
    assert Observer.binding == "sawe_orca.reconciliation.observer@1"
