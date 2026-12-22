"""S-1a: the facts a shadow plan starts from, with where each was read (O01–O12).

The kernel is exercised with a domain of its own (the lamp of ``test_planning``), and the
two hosts through ``sawe plan``, over their real readings: files of the documents example,
and a PR served by fixtures with a journal for the software domain.
"""
from __future__ import annotations

import copy
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from acp_fixtures import H2, PASSED, REPO, PR, finding, proposal, responds_to
from sawe import planning
from sawe.journal import Journal
from sawe.planning_basis import observed, qualify, reading
from sawe.work_unit import ResourceRef
from test_planning import (HUMAN, LAMP, Documents, Software, canonical, demo, facts, files, lamp_catalog, needs_opa,
                           reviewed)

CAPABILITIES = {"plug_in", "switch", "look", "replace"}
SOURCE = {"id": "s", "kind": "acquisition", "revision": "r1", "scope": "u", "current": True}
PROPOSAL = {"label": "plug", "kind": "action", "transition": "plug", "stage": "plug", "capability": "plug_in",
            "snapshot": "s1"}


def told(observed_facts=None, *, sources=None, operations=(), coverage=None, snapshot="s1"):
    """A reading in which every known fact is read from source ``s`` at ``r1``."""
    claims = {fact: [{"value": value, "origin": "observed",
                      **({"evidence": [{"source": "s", "revision": "r1"}]} if value is not None else {"gap": "not read"})}]
              for fact, value in (facts() if observed_facts is None else observed_facts).items()}
    return {"domain": "lamp", "work_unit": "u", "snapshot": snapshot, "sources": sources or [dict(SOURCE)],
            "facts": claims, "coverage": coverage or {"complete": True, "gaps": []}, "operations": list(operations)}


def lamp(reading_data, proposal_data=PROPOSAL, **how):
    return observed(lamp_catalog(), LAMP, reading_data, proposal_data, capabilities=CAPABILITIES, human=HUMAN, **how)


def raw(observed_facts=None, **how):
    """The same plan through ``planning.shadow``, as F06 answered it before S-1a."""
    return planning.shadow(lamp_catalog(), LAMP, facts() if observed_facts is None else observed_facts, PROPOSAL,
                           capabilities=CAPABILITIES, human=HUMAN, snapshot="s1",
                           coverage={"complete": True, "gaps": []}, **how)


def codes(result):
    return [r["code"] for r in result["reasons"]]


# --- O01: a reading whose sources agree gives the plan F06 gave, byte for byte ---

@pytest.mark.parametrize("goal", ["lit", "inspected", "fixed"])
def test_o01_qualified_facts_give_the_same_pddl_and_search(goal):
    result, before = lamp(told(), goal=goal), raw(goal=goal)
    assert result["pddl"] == before["pddl"] and result["steps"] == before["steps"]
    assert result["status"] == before["status"] and result["comparison"] == before["comparison"]
    assert {k: v for k, v in result.items() if k != "observation_basis"} == before
    assert result["observation_basis"]["facts"]["plugged"] == {"value": False, "sources": ["s"]}
    assert result["observation_basis"]["sources"] == [{"id": "s", "kind": "acquisition", "revision": "r1", "current": True}]


# --- O02: omitted, unknown and proven false are three different things ---

def test_o02_omitted_unknown_and_false_are_distinct():
    omitted = told()
    del omitted["facts"]["plugged"]
    assert lamp(omitted)["status"] == "invalid_model"
    assert lamp(omitted)["reasons"][0]["code"] == "unknown_fact"
    unknown, false = lamp(told(facts(plugged=None))), lamp(told(facts(plugged=False)))
    assert "known-false-plugged" not in unknown["pddl"]["problem"] and "known-true-plugged" not in unknown["pddl"]["problem"]
    assert "(known-false-plugged)" in false["pddl"]["problem"]
    assert unknown["observation_basis"]["facts"]["plugged"] == {
        "value": None, "sources": [], "reasons": [{"code": "unknown", "gap": "not read"}]}
    assert unknown["pddl"]["problem_sha256"] == raw(facts(plugged=None))["pddl"]["problem_sha256"]
    assert unknown["status"] == "abstain" and false["status"] == "plan_found"


# --- O03: a known value without a source of this reading, of this work and of its revision is refused ---

@pytest.mark.parametrize("change, code, path", [
    (lambda r: r["facts"]["plugged"][0].pop("evidence"), "fact_unsourced", "reading.facts.plugged[0].evidence"),
    (lambda r: r["facts"]["plugged"][0]["evidence"][0].update(source="other"), "unknown_source",
     "reading.facts.plugged[0].evidence[0].source"),
    (lambda r: r["sources"][0].update(scope="another-unit"), "source_out_of_scope",
     "reading.facts.plugged[0].evidence[0].source"),
    (lambda r: r["facts"]["plugged"][0]["evidence"][0].update(revision="r0"), "revision_mismatch",
     "reading.facts.plugged[0].evidence[0].revision"),
    (lambda r: r["sources"][0].update(revision=None), "source_unrevised",
     "reading.facts.plugged[0].evidence[0].source"),
])
def test_o03_known_value_needs_a_source_of_this_reading(change, code, path):
    data = told()
    change(data)
    result = lamp(data)
    assert result["status"] == "invalid_model" and result["steps"] == [] and "pddl" not in result
    assert result["reasons"][0]["code"] == code and result["reasons"][0]["path"] == path
    assert result["comparison"]["result"] == "abstain"


# --- O04: a reading that contradicts itself is refused; sources that disagree are not chosen between ---

def test_o04_the_same_sources_saying_both_is_invalid():
    data = told()
    data["facts"]["plugged"].append({"value": True, "origin": "observed", "evidence": [{"source": "s", "revision": "r1"}]})
    result = lamp(data)
    assert result["status"] == "invalid_model"
    assert result["reasons"][0] | {"message": None} == {"code": "contradiction", "path": "reading.facts.plugged", "message": None}


def test_r77_05_a_source_shared_by_opposite_values_contradicts_itself():
    data = told(sources=[dict(SOURCE), {**SOURCE, "id": "t", "revision": "r9"}])
    data["facts"]["plugged"] = [
        {"value": True, "origin": "observed", "evidence": [{"source": "s", "revision": "r1"}]},
        {"value": False, "origin": "observed", "evidence": [{"source": "s", "revision": "r1"}, {"source": "t", "revision": "r9"}]}]
    result = lamp(data)
    assert result["status"] == "invalid_model" and "pddl" not in result
    assert (result["reasons"][0]["code"], result["reasons"][0]["path"]) == ("contradiction", "reading.facts.plugged")


def test_o04_sources_that_disagree_abstain_for_reconciliation():
    data = told(sources=[dict(SOURCE), {**SOURCE, "id": "t", "revision": "r9"}])
    data["facts"]["plugged"].append({"value": True, "origin": "observed", "evidence": [{"source": "t", "revision": "r9"}]})
    result = lamp(data)
    assert result["status"] == "abstain" and {"code": "sources_disagree", "fact": "plugged"} in result["reasons"]
    assert result["observation"]["facts"]["plugged"] is None  # neither one is taken
    assert result["observation_basis"]["facts"]["plugged"]["reasons"] == [{"code": "sources_disagree"}]
    agreeing = told(sources=[dict(SOURCE), {**SOURCE, "id": "t", "revision": "r9"}])
    agreeing["facts"]["plugged"].append({"value": False, "origin": "observed", "evidence": [{"source": "t", "revision": "r9"}]})
    assert lamp(agreeing)["status"] == "plan_found"
    assert lamp(agreeing)["observation_basis"]["facts"]["plugged"]["sources"] == ["s", "t"]


# --- O05: an incomplete reading, unknown currency or a source changed since it was read ---

@pytest.mark.parametrize("change, reason", [
    (dict(coverage={"complete": False, "gaps": ["page 2 not read"]}), {"code": "observation_incomplete", "gaps": ["page 2 not read"]}),
    (dict(sources=[{**SOURCE, "current": None}]), {"code": "freshness_unknown", "source": "s"}),
    (dict(sources=[{**SOURCE, "current": False}]), {"code": "source_stale", "source": "s", "revision": "r1"}),
    (dict(snapshot="s2"), {"code": "snapshot_mismatch"}),
])
def test_o05_incomplete_stale_or_other_snapshot_abstains(change, reason):
    result = lamp(told(**change))
    assert result["status"] == "abstain" and reason in result["reasons"] and result["steps"] == []
    assert result["comparison"]["result"] == "abstain"


def test_r77_04_complete_with_gaps_is_incoherent():
    result = lamp(told(coverage={"complete": True, "gaps": ["page 2 not read"]}))
    assert result["status"] == "invalid_model" and result["steps"] == [] and "pddl" not in result
    assert (result["reasons"][0]["code"], result["reasons"][0]["path"]) == ("coverage_incoherent", "reading.coverage.gaps")
    partial = lamp(told(coverage={"complete": False, "gaps": ["page 2 not read"]}))
    assert partial["status"] == "abstain" and {"code": "observation_incomplete", "gaps": ["page 2 not read"]} in partial["reasons"]
    assert lamp(told(coverage={"complete": True, "gaps": []}))["status"] == "plan_found"


# --- O06: an operation that may be running, whose outcome is uncertain, or that has not ended for good ---

@pytest.mark.parametrize("state, reason", [
    ("intended", {"code": "operation_pending", "operation": "op1", "state": "intended"}),  # restart, no receipt
    ("submitted", {"code": "operation_pending", "operation": "op1", "state": "submitted"}),
    ("uncertain", {"code": "operation_uncertain", "operation": "op1", "attempt": 1}),  # timeout after the start
    # R77-03: the worker ended, and its effect is still not settled.
    ("worker_completed", {"code": "operation_pending", "operation": "op1", "state": "worker_completed"}),
])
def test_o06_pending_or_uncertain_operation_abstains(state, reason):
    result = lamp(told(operations=[{"id": "op1", "attempt": 1, "state": state}]))
    assert result["status"] == "abstain" and reason in result["reasons"] and result["steps"] == []
    assert result["observation"]["facts"]["plugged"] is False  # nothing is inferred of what it did


@pytest.mark.parametrize("state", ["committed", "failed", "not_committed", "abandoned"])
def test_o06_an_ended_operation_does_not_hold_the_plan(state):
    result = lamp(told(operations=[{"id": "op1", "attempt": 1, "state": state}]))
    assert result["status"] == "plan_found"
    assert result["observation_basis"]["operations"] == [{"id": "op1", "attempt": 1, "state": state}]


# --- O07: an effect of the first step is a prediction for the second, never an observation ---

def test_o07_expected_effect_stays_predicted():
    result = lamp(told(), goal="inspected")
    assert [(s["action"], s["predicted_only"]) for s in result["steps"]] == [
        ("plug", False), ("switch_on", True), ("inspect", True)]
    assert result["observation"]["facts"]["plugged"] is False and result["observation"]["facts"]["lit"] is False
    assert result["observation_basis"]["facts"]["lit"] == {"value": False, "sources": ["s"]}


# --- O08: the result of an execution is known only with its attempt and the verdict given of it ---

def effect_reading(effect, state="committed", attempt=1):
    data = told(facts(plugged=True), sources=[dict(SOURCE), {**SOURCE, "id": "journal", "kind": "journal", "revision": "j1"}],
                operations=[{"id": "op1", "attempt": attempt, "state": state}])
    data["facts"]["plugged"] = [{"value": True, "origin": "effect", "evidence": [{"source": "journal", "revision": "j1"}],
                                 **({"effect": effect} if effect is not None else {})}]
    return data


def test_o08_proven_effect_of_a_committed_attempt_is_observed():
    result = lamp(effect_reading({"operation": "op1", "attempt": 1, "verdict": "proven"}))
    assert result["observation"]["facts"]["plugged"] is True and result["status"] == "plan_found"
    assert result["steps"][0]["action"] == "switch_on"


@pytest.mark.parametrize("effect, state, reason", [
    (None, "committed", {"code": "effect_unlinked"}),
    ({"operation": "op2", "attempt": 1, "verdict": "proven"}, "committed", {"code": "effect_unlinked", "operation": "op2", "attempt": 1}),
    ({"operation": "op1", "attempt": 2, "verdict": "proven"}, "committed", {"code": "effect_unlinked", "operation": "op1", "attempt": 2}),
    ({"operation": "op1", "attempt": 1, "verdict": "unproven"}, "committed",
     {"code": "effect_unproven", "operation": "op1", "state": "committed", "verdict": "unproven"}),
    ({"operation": "op1", "attempt": 1, "verdict": "proven"}, "failed",
     {"code": "effect_unproven", "operation": "op1", "state": "failed", "verdict": "proven"}),
])
def test_o08_without_link_or_verdict_the_effect_is_unknown(effect, state, reason):
    result = lamp(effect_reading(effect, state))
    assert result["observation"]["facts"]["plugged"] is None
    assert result["observation_basis"]["facts"]["plugged"] == {"value": None, "sources": [], "reasons": [reason]}
    assert "known-true-plugged" not in result["pddl"]["problem"] and "known-false-plugged" not in result["pddl"]["problem"]


def test_r77_03_worker_completed_with_a_proven_objective_still_abstains():
    proven = {"operation": "op1", "attempt": 1, "verdict": "proven"}
    ended = lamp(effect_reading(proven, "worker_completed"))
    assert ended["status"] == "abstain" and ended["steps"] == []
    assert {"code": "operation_pending", "operation": "op1", "state": "worker_completed"} in ended["reasons"]
    # Not committed: the preliminary verdict does not make the effect an observation.
    assert ended["observation"]["facts"]["plugged"] is None
    assert ended["observation_basis"]["facts"]["plugged"]["reasons"] == [
        {"code": "effect_unproven", "operation": "op1", "state": "worker_completed", "verdict": "proven"}]
    committed = lamp(effect_reading(proven, "committed"))
    assert committed["status"] == "plan_found" and committed["observation"]["facts"]["plugged"] is True
    unproven = lamp(effect_reading({**proven, "verdict": "unproven"}, "committed"))
    assert unproven["observation"]["facts"]["plugged"] is None


@pytest.mark.parametrize("change, code", [
    (lambda c: (c.update(origin="predicted"), c.pop("effect")), "origin"),  # an expected effect is not an observation
    (lambda c: c.update(origin="observed"), "origin"),  # only the result of an execution names an effect
])
def test_o08_an_expected_effect_cannot_fill_the_reading(change, code):
    data = effect_reading({"operation": "op1", "attempt": 1, "verdict": "proven"})
    change(data["facts"]["plugged"][0])
    result = lamp(data)
    assert result["status"] == "invalid_model" and result["reasons"][0]["code"] == code


# --- O09: what holds the snapshot still holds it; nothing is authorized ---

def test_o09_held_prevented_and_unknown_guard_are_kept():
    held = lamp(told(), held={"plug": ["op1"]}, prevented={"switch_on": ["overlap"]}, goal="inspected")
    assert held["blocked_at_snapshot"] == {"plug": ["operation_not_accepted"], "switch_on": ["overlap"]}
    assert held["status"] != "plan_found"
    guard = lamp(told(facts(conflicting_operation_pending=None)))
    assert guard["status"] == "abstain" and {"code": "guard_unproven", "fact": "conflicting_operation_pending",
                                             "expected": False, "observed": None} in guard["reasons"]
    assert "authorized" not in canonical(held) and "authorization" not in canonical(held)


# --- O11: whatever a host hands in, the answer is a diagnosis, never an exception ---

@pytest.mark.parametrize("change, code", [
    (lambda r: "not a reading", "type"),
    (lambda r: {**r, "extra": 1}, "unknown_key"),
    (lambda r: {**r, "sources": {"s": SOURCE}}, "type"),
    (lambda r: {**r, "sources": [{**SOURCE, "kind": "rumour"}]}, "source_kind"),
    (lambda r: {**r, "sources": [SOURCE, SOURCE]}, "duplicate_source"),
    (lambda r: {**r, "facts": {"plugged": {"value": True}}}, "type"),
    (lambda r: {**r, "facts": {"plugged": []}}, "missing"),
    (lambda r: {**r, "facts": {"Plugged In": [{"value": None, "origin": "observed", "gap": "x"}]}}, "fact_name"),
    (lambda r: {**r, "facts": {"plugged": [{"value": "yes", "origin": "observed"}]}}, "type"),
    (lambda r: {**r, "facts": {"plugged": [{"value": None, "origin": "observed"}]}}, "gap_missing"),
    (lambda r: {**r, "operations": [{"id": "op1", "attempt": -1, "state": "submitted"}]}, "type"),
    (lambda r: {**r, "operations": [{"id": "op1", "attempt": 1, "state": "running"}]}, "operation_state"),
    (lambda r: {**r, "operations": [{"id": "op1", "attempt": 1, "state": "submitted", "unresolved": False}]}, "unknown_key"),
    (lambda r: {**r, "snapshot": None}, "missing"),
    (lambda r: {**r, "coverage": {"complete": "yes"}}, "type"),
    (lambda r: {**r, "work_unit": ""}, "type"),
])
def test_o11_malformed_reading_is_a_structured_diagnosis(change, code):
    result = lamp(change(told()))
    assert result["status"] == "invalid_model" and result["reasons"][0]["code"] == code and result["reasons"][0]["path"]


@pytest.mark.parametrize("change, code", [
    (lambda c: c["actions"][0].update(transition=["plug"]), "type"),
    (lambda c: c["actions"][0].update(capability="unplug"), "capability_mismatch"),
    (lambda c: c["actions"][0].update(contract="lamp.contract@1"), "unknown_contract"),
])
def test_o11_invalid_catalog_stays_invalid_model(change, code):
    data = lamp_catalog()
    change(data)
    result = observed(data, LAMP, told(), PROPOSAL, capabilities=CAPABILITIES, human=HUMAN)
    assert result["status"] == "invalid_model" and result["reasons"][0]["code"] == code


def test_o11_the_reading_is_frozen_and_qualify_is_pure():
    built = reading(told())
    with pytest.raises(TypeError):
        built.facts["plugged"] = ()
    assert qualify(built) == qualify(built)
    with pytest.raises(TypeError):  # the snapshot and the coverage come from the reading alone
        lamp(told(), snapshot="s1")


# --- the documents host, through ``sawe plan`` ---

def old_documents(docs, goal):
    """What the documents host gave F06 before S-1a, over the same files and journal."""
    from sawe.journal import JournalReading
    host = demo.DocumentsHost()
    profile = type("P", (), {"file": docs.path / "profiles/documents.json", "name": "documents",
                             "config": json.loads((docs.path / "profiles/documents.json").read_text())["config"]})
    now = host._state(JournalReading(docs.path / "state/journal.db"), profile, "report")
    known = dict(now["facts"], export_proven=True if now["goal"]["proven"] else False if now["facts"]["exported"] is False else None)
    return planning.shadow(demo.PLANNING, demo.TRANSITIONS, known, planning.proposal_of(
        now["transitions"], now["next"], now["next_kind"], now["snapshot"]), capabilities=demo.PRODUCES,
        contracts={"documents.export@1": "export_document"}, goal=goal, human=demo.HUMAN, held={}, snapshot=now["snapshot"])


@pytest.mark.parametrize("goal", ["validated", None])
def test_o01_o10_documents_same_pddl_deterministic_and_nothing_written(tmp_path, capsys, goal):
    docs = Documents(tmp_path, capsys)
    before = files(docs.path)
    extra = ("--goal", goal) if goal else ()
    first, second = docs.plan(*extra, "--pddl"), docs.plan(*extra, "--pddl")
    assert canonical(first) == canonical(second)
    old = old_documents(docs, goal)
    assert first["pddl"] == old["pddl"] and first["steps"] == old["steps"] and first["status"] == old["status"]
    assert files(docs.path) == before and not (docs.path / "state").exists() and docs.calls == []
    basis = first["observation_basis"]
    assert basis["work_unit"] == "report" and {s["id"] for s in basis["sources"]} == {
        "source", "structure", "validation", "export", "journal"}
    assert basis["facts"]["structure_available"] == {"value": False, "sources": ["source", "structure"]}
    assert basis["facts"]["findings_open"]["value"] is None


def test_o07_documents_validation_is_predicted_and_findings_stay_unknown(tmp_path, capsys):
    docs = Documents(tmp_path, capsys)
    result = docs.plan("--goal", "validated")
    assert [(s["action"], s["predicted_only"]) for s in result["steps"]] == [("extract", False), ("validate", True)]
    assert result["observation"]["facts"]["validated"] is False
    docs.dispatch("extract_structure")
    docs.dispatch("validate_structure")
    validated = docs.plan()
    # The validation ran and its report is read: now its findings are known, from that report.
    assert validated["observation_basis"]["facts"]["findings_open"]["sources"] == ["source", "structure", "validation"]
    assert validated["observation"]["facts"]["findings_open"] is True


def test_o05_documents_artifact_changed_during_the_reading_abstains(tmp_path, capsys):
    docs = Documents(tmp_path, capsys)
    docs.dispatch("extract_structure")
    host = demo.DocumentsHost(docs.tools())
    original = host._state

    def moved(journal, profile, target):
        found = original(journal, profile, target)
        (docs.path / "library/report/validation.json").write_text("{}")
        return found
    host._state = moved
    result = docs.plan("--goal", "validated", host=host)
    # The validation report appeared after it was read: what was read of it is no longer current.
    assert result["status"] == "abstain"
    assert any(r["code"] == "source_stale" and r["source"] == "validation" for r in result["reasons"])
    assert result["steps"] == []


def moving(docs, change):
    """A documents host that runs ``change`` in the middle of the query, after the copy of the journal was read."""
    host = demo.DocumentsHost(docs.tools())
    original = host._state

    def state(journal, profile, target):
        found = original(journal, profile, target)
        change()
        return found
    host._state = state
    return host


@needs_opa
def test_r77_01_documents_operation_recorded_during_the_query_abstains(tmp_path, capsys):
    docs = Documents(tmp_path, capsys)
    path = docs.path / "state/journal.db"
    Journal(path).register_unit(demo.DocumentsHost._unit("report", type("P", (), {"name": "documents"})))
    before = docs.plan("--goal", "validated", "--pddl")
    assert before["status"] == "plan_found"
    host = moving(docs, lambda: Journal(path).reserve(
        operation_key="late", capability="extract_structure", target="report",
        resource=ResourceRef(demo.NAMESPACE, "document", "report"), unit=(demo.DOMAIN, "report")))
    result = docs.plan("--goal", "validated", "--pddl", host=host)
    assert result["status"] == "abstain" and result["steps"] == []
    assert any(r["code"] == "source_stale" and r["source"] == "journal" for r in result["reasons"])
    assert result["observation_basis"]["operations"] == []  # the copy did not have it
    assert result["pddl"] == before["pddl"]  # the files did not change: the same hypothesis, not concluded
    assert docs.calls == []


def test_r77_01_documents_journal_unreadable_when_read_again_abstains(tmp_path, capsys):
    docs = Documents(tmp_path, capsys)
    path = docs.path / "state/journal.db"
    Journal(path).register_unit(demo.DocumentsHost._unit("report", type("P", (), {"name": "documents"})))
    result = docs.plan("--goal", "validated", host=moving(docs, lambda: path.write_bytes(b"not a journal")))
    assert result["status"] == "abstain" and {"code": "freshness_unknown", "source": "journal"} in result["reasons"]
    assert result["steps"] == []


@needs_opa
def test_o06_documents_reserved_or_uncertain_operation_abstains(tmp_path, capsys):
    docs = Documents(tmp_path, capsys)
    journal = Journal(docs.path / "state/journal.db")
    reserved = journal.reserve(operation_key="k1", capability="extract_structure", target="report",
                               resource=ResourceRef(demo.NAMESPACE, "document", "report"), unit=(demo.DOMAIN, "report"))[0]
    result = docs.plan()
    assert {"code": "operation_pending", "operation": reserved["operation_id"], "state": "intended"} in result["reasons"]
    journal.mark(reserved["operation_id"], "uncertain")
    uncertain = docs.plan()
    assert uncertain["status"] == "abstain" and "operation_uncertain" in codes(uncertain)
    assert Journal(docs.path / "state/journal.db").get(reserved["operation_id"])["state"] == "uncertain"


@needs_opa
def test_o08_documents_export_proven_by_its_committed_operation(tmp_path, capsys):
    docs = Documents(tmp_path, capsys)
    for capability in ("extract_structure", "validate_structure", "correct_structure", "validate_structure"):
        docs.dispatch(capability)
    out = docs.run("next", "report", "--profile", "documents")
    from datetime import datetime, timedelta, timezone
    (docs.path / "decision.json").write_text(json.dumps({
        "approved": True, "authority_id": "human-1", "profile": "documents", "target": "report",
        "capabilities": ["export_document"], "parameters_digest": out["decision"]["parameters_digest"],
        "expires_at": (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()}))
    done = docs.run("--authorization", str(docs.path / "decision.json"), "dispatch", "report", "--profile", "documents",
                    "--capability", "export_document", "--live")
    docs.run("operation", "track", done["receipt"]["execution"], "--profile", "documents")
    result = docs.plan()
    assert result["status"] == "goal_satisfied"
    assert result["observation_basis"]["facts"]["export_proven"] == {
        "value": True, "sources": ["export", "journal", "source", "structure"]}
    # The same files without the operation that made them: being there proves no export of this document.
    other = Documents(tmp_path / "other", capsys)
    for name in ("structure.json", "validation.json", "export.json"):
        (other.path / "library/report" / name).write_bytes((docs.path / "library/report" / name).read_bytes())
    copied = other.plan()
    assert copied["status"] != "goal_satisfied" and copied["observation"]["facts"]["export_proven"] is not True


# --- the software host, through ``sawe plan`` ---

def old_software(software):
    """What the software host gave F06 before S-1a: the same reading, straight to ``planning.shadow``."""
    from sawe.journal import JournalReading
    from sawe_dev import planning as planned
    from sawe_dev.findings import GUARDS, MERGE_READINESS
    runtime = software.runtime()
    journal = JournalReading(software.path / "state/journal.db")
    read = runtime.read(software.profile, PR, REPO)
    link = runtime._link(journal, software.profile, REPO, PR, read.pull)
    result, _, untold = runtime._state(journal, software.profile, PR, read, link, evaluated_with=True)
    basis, snapshot = result["basis"], {k: result["snapshot"][k] for k in ("head", "base")}
    return planning.shadow(
        planned.CATALOG, basis["transitions"], basis["facts"],
        planning.proposal_of(result["transitions"], result["next"], result["next_kind"], snapshot),
        capabilities={name for _, name in runtime.capabilities}, guards={k: v for k, v in GUARDS.items() if k in basis["facts"]},
        human=MERGE_READINESS, waived=basis["waived"], held=basis["held"], prevented=basis["prevented"],
        holds=planned.HOLDS, snapshot=snapshot, coverage={"complete": not untold, "gaps": sorted(untold.values())})


def reassessment():
    pull, architect = reviewed()
    pull.head = H2
    pull.report("correction-report", [proposal()], [responds_to(architect)])
    return pull


def during_second_reading(pull, change):
    """Run ``change`` once, when the query starts reading the PR again (its second ``pr view``)."""
    serve, views = pull.gh, []

    def gh(args):
        if args[1:3] == ["pr", "view"]:
            views.append(1)
            if len(views) == 2:
                change()
        return serve(args)
    pull.gh = gh
    return views


@needs_opa
def test_o01_o10_software_same_pddl_deterministic_and_nothing_written(tmp_path, capsys):
    pull = reassessment()
    software = Software(tmp_path, capsys, pull)
    calls = len(pull.calls)
    first = software.plan("--pddl")
    per_query = len(pull.calls) - calls
    second = software.plan("--pddl")
    assert canonical(first) == canonical(second)
    old = old_software(software)
    acquisition = len(pull.calls) - calls - 2 * per_query
    # The reading is made twice: every source is compared with itself once everything was read.
    assert per_query == 2 * acquisition and all(c[:2] == ["pr", "view"] or c[0] == "api" for c in pull.calls[calls:])
    assert first["pddl"] == old["pddl"] and first["steps"] == old["steps"] and first["status"] == old["status"] == "plan_found"
    assert first["comparison"] == old["comparison"]
    assert not (tmp_path / "state").exists() and software.orca == []
    basis = first["observation_basis"]
    assert [(s["id"], s["kind"], s["current"]) for s in basis["sources"]] == [
        ("github.revision", "acquisition", True), ("github.pull", "acquisition", True),
        ("github.publications", "acquisition", True), ("github.checks", "acquisition", True),
        ("journal", "journal", True)]  # no journal file, and still none when read again
    assert basis["sources"][0]["revision"] == f"{H2}:{first['snapshot']['base']}"
    assert basis["facts"]["reassessment_required"] == {
        "value": True, "sources": ["github.publications", "github.pull", "github.revision"]}
    assert basis["facts"]["required_checks_passed"]["sources"] == ["github.checks", "github.revision"]


@needs_opa
def test_r77_stable_software_reading_with_a_journal_plans(tmp_path, capsys):
    pull = reassessment()
    software = Software(tmp_path, capsys, pull)
    Journal(tmp_path / "state/journal.db").register_unit(units_unit(software))
    before = (tmp_path / "state/journal.db").read_bytes()
    result = software.plan("--pddl")
    assert result["status"] == "plan_found" and result["steps"][0]["action"] == "request_reassessment"
    assert all(s["current"] is True for s in result["observation_basis"]["sources"])
    assert result["pddl"]["problem_sha256"] == old_software(software)["pddl"]["problem_sha256"]
    assert (tmp_path / "state/journal.db").read_bytes() == before and software.orca == []


def units_unit(software):
    from sawe_dev import units
    return units.unit(REPO, pr=PR, profile=software.profile.name)


@needs_opa
@pytest.mark.parametrize("change, source", [
    # R77-02: at the same HEAD and base, what is published, the checks and what they require can change.
    (lambda pull: pull.report("technical-review", [finding()]), "github.publications"),
    (lambda pull: setattr(pull, "checks", [{**PASSED[0], "conclusion": "FAILURE"}]), "github.checks"),
    (lambda pull: setattr(pull, "ruleset", ["ci", "lint"]), "github.checks"),
    (lambda pull: setattr(pull, "draft", True), "github.pull"),
    (lambda pull: setattr(pull, "head", "f" * 40), "github.revision"),
])
def test_r77_02_software_source_changed_during_the_query_abstains(tmp_path, capsys, change, source):
    pull = reassessment()
    software = Software(tmp_path, capsys, pull)
    during_second_reading(pull, lambda: change(pull))
    result = software.plan()
    assert result["status"] == "abstain" and result["steps"] == []
    stale = {r["source"] for r in result["reasons"] if r["code"] == "source_stale"}
    assert source in stale, result["reasons"]
    assert result["comparison"]["result"] == "abstain"


@needs_opa
def test_r77_01_software_operation_recorded_during_the_query_abstains(tmp_path, capsys):
    pull = reassessment()
    software = Software(tmp_path, capsys, pull)
    path = tmp_path / "state/journal.db"
    Journal(path).register_unit(units_unit(software))

    def record():
        Journal(path).reserve(operation_key="late", capability="dispatch_reviewer", target=f"{REPO}#{PR}",
                              resource=ResourceRef("n", "k", "late"))
    during_second_reading(pull, record)
    result = software.plan()
    assert result["status"] == "abstain" and result["steps"] == []
    assert any(r["code"] == "source_stale" and r["source"] == "journal" for r in result["reasons"])
    # The copy did not have it: nothing of it is in the reading, and the plan only abstains.
    assert result["observation_basis"]["operations"] == []
    assert [r["state"] for r in Journal(path).pending()] == ["intended"]  # as it was recorded, by someone else


@needs_opa
def test_o06_software_running_correction_abstains_on_the_operation(tmp_path, capsys):
    pull, _ = reviewed()
    software = Software(tmp_path, capsys, pull)
    pull.closing = [595]
    reserved = Journal(tmp_path / "state/journal.db").reserve(
        operation_key="w07", capability="dispatch_developer", target=f"{REPO}#595", resource=ResourceRef("n", "k", "a"))[0]
    before = (tmp_path / "state/journal.db").read_bytes()
    result = software.plan()
    assert {"code": "operation_pending", "operation": reserved["operation_id"], "state": "intended"} in result["reasons"]
    assert result["observation_basis"]["operations"] == [{"id": reserved["operation_id"], "attempt": 0, "state": "intended"}]
    assert (tmp_path / "state/journal.db").read_bytes() == before


# --- R77-06: an operation of the Work Unit counts whatever its target, pending or ended ---

def recorded(path, key, *, target, unit, states=("submitted", "committed")):
    """An operation taken through the journal's own transitions, as a host would record it."""
    journal = Journal(path)
    row = journal.reserve(operation_key=key, capability="c", target=target, resource=ResourceRef("n", "k", key), unit=unit)[0]
    for state in states:
        row = journal.mark(row["operation_id"], state)
    return row


def test_r77_06_u1_journal_rows_include_the_units_ended_operations_elsewhere(tmp_path):
    from sawe.journal import JournalReading
    from sawe.planning_basis import journal_revision, journal_rows
    path, scope = tmp_path / "journal.db", {"targets": ["repo#42"], "unit": ("dev", "repo#41")}
    recorded(path, "here", target="repo#42", unit=("dev", "repo#41"))  # on a target, and of the unit: once
    recorded(path, "alien", target="repo#7", unit=("dev", "repo#7"))  # neither: not of this work
    before = JournalReading(path)
    elsewhere = recorded(path, "elsewhere", target="repo#99", unit=("dev", "repo#41"))
    after = JournalReading(path)
    rows = journal_rows(after, **scope)
    assert {r["operation_key"] for r in rows} == {"here", "elsewhere"}
    assert [r["operation_id"] for r in rows] == sorted(r["operation_id"] for r in rows)
    assert elsewhere["state"] == "committed" and elsewhere["operation_id"] in {r["operation_id"] for r in rows}
    assert len(rows) == len({r["operation_id"] for r in rows}) == 2
    assert journal_revision(before, **scope) != journal_revision(after, **scope)
    assert journal_rows(after, **scope) == rows  # the same order every time


def test_r77_06_u4_an_operation_of_another_unit_elsewhere_changes_nothing(tmp_path, capsys):
    docs = Documents(tmp_path, capsys)
    path = docs.path / "state/journal.db"
    Journal(path).register_unit(demo.DocumentsHost._unit("report", type("P", (), {"name": "documents"})))
    before = docs.plan("--goal", "validated", "--pddl")
    host = moving(docs, lambda: recorded(path, "alien", target="other", unit=(demo.DOMAIN, "other")))
    result = docs.plan("--goal", "validated", "--pddl", host=host)
    assert result["status"] == before["status"] == "plan_found" and result["steps"] == before["steps"]
    assert result["pddl"] == before["pddl"] and result["comparison"] == before["comparison"]
    assert all(s["current"] is True for s in result["observation_basis"]["sources"])


def test_r77_06_u2_documents_ended_operation_of_the_unit_elsewhere_abstains(tmp_path, capsys):
    docs = Documents(tmp_path, capsys)
    path = docs.path / "state/journal.db"
    Journal(path).register_unit(demo.DocumentsHost._unit("report", type("P", (), {"name": "documents"})))
    before = files(docs.path)
    host = moving(docs, lambda: recorded(path, "late", target="another-document", unit=(demo.DOMAIN, "report")))
    result = docs.plan("--goal", "validated", host=host)
    journal = next(s for s in result["observation_basis"]["sources"] if s["id"] == "journal")
    assert journal["current"] is False and result["status"] == "abstain" and result["steps"] == []
    assert any(r["code"] == "source_stale" and r["source"] == "journal" for r in result["reasons"])
    changed = {k for k in set(files(docs.path)) | set(before) if files(docs.path).get(k) != before.get(k)}
    assert changed <= {"state/journal.db", "state/journal.db-wal", "state/journal.db-shm"} and docs.calls == []


def test_r77_06_u5_worker_completed_of_the_unit_elsewhere_abstains(tmp_path, capsys):
    docs = Documents(tmp_path, capsys)
    path = docs.path / "state/journal.db"
    ended = recorded(path, "ended", target="another-document", unit=(demo.DOMAIN, "report"),
                     states=("submitted", "worker_completed"))
    result = docs.plan("--goal", "validated")
    assert result["status"] == "abstain" and result["steps"] == []
    assert {"code": "operation_pending", "operation": ended["operation_id"], "state": "worker_completed"} in result["reasons"]
    assert result["observation"]["facts"]["validated"] is False  # nothing is inferred of what it did


@needs_opa
def test_r77_06_u3_software_ended_operation_of_the_unit_elsewhere_abstains(tmp_path, capsys):
    from sawe_dev import DOMAIN, units
    pull = reassessment()
    software = Software(tmp_path, capsys, pull)
    path = tmp_path / "state/journal.db"
    Journal(path).register_unit(units_unit(software))
    stable = software.plan("--pddl")
    assert stable["status"] == "plan_found"
    during_second_reading(pull, lambda: recorded(path, "late", target=f"{REPO}#999",
                                                 unit=(DOMAIN, units.unit_id(REPO, pr=PR))))
    result = software.plan("--pddl")
    by_id = {s["id"]: s["current"] for s in result["observation_basis"]["sources"]}
    assert by_id == {"github.revision": True, "github.pull": True, "github.publications": True,
                     "github.checks": True, "journal": False}
    assert result["status"] == "abstain" and result["steps"] == []
    assert result["pddl"] == stable["pddl"] and software.orca == []


def test_the_kernel_module_knows_no_domain():
    text = (Path(__file__).parents[1] / "src/sawe/planning_basis.py").read_text().lower()
    for word in ("sawe_dev", "sawe_orca", "github", "orca", "acp", "review", "pull request", "document", "core", "toolbox"):
        assert word not in text, word
    assert copy.deepcopy(told()) == told()


# --- O12: what the qualified path exports, under a real external planner, when one is given ---

FAST_DOWNWARD = os.environ.get("SAWE_FAST_DOWNWARD")


def qualified_case(case, tmp_path, capsys):
    if case.startswith("documents"):
        docs = Documents(tmp_path, capsys)
        return docs.plan(*(("--goal", "validated") if case == "documents-validated" else ()), "--pddl")
    v2_caps = (("orca", "dispatch_developer"), ("orca", "dispatch_architect"))
    if case == "software-v2-correction":
        pull, _ = reviewed()
        return Software(tmp_path, capsys, pull, planning_ref="dev.review-cycle@2", capabilities=v2_caps).plan(
            "--goal", "correction_awaiting_reassessment", "--pddl")
    pull, architect = reviewed()
    pull.head = H2
    pull.report("correction-report", [proposal()], [responds_to(architect)])
    if case == "software-v2-reassessment":
        return Software(tmp_path, capsys, pull, planning_ref="dev.review-cycle@2", capabilities=v2_caps).plan("--pddl")
    return Software(tmp_path, capsys, pull).plan("--pddl")


@pytest.mark.skipif(not FAST_DOWNWARD, reason="SAWE_FAST_DOWNWARD (path to fast-downward.py) is not set; "
                                              "the export is validated outside the required CI")
@pytest.mark.parametrize("case", ["documents-validated", "documents-export", "software-reassessment",
                                  "software-v2-reassessment", "software-v2-correction"])
def test_o12_fast_downward_on_the_qualified_path(tmp_path, capsys, case):
    if case.startswith("software") and shutil.which("opa") is None:
        pytest.skip("opa is not installed")
    result = qualified_case(case, tmp_path, capsys)
    work = tmp_path / "fd"
    work.mkdir()
    (work / "domain.pddl").write_text(result["pddl"]["domain"])
    (work / "problem.pddl").write_text(result["pddl"]["problem"])
    python = os.environ.get("SAWE_FAST_DOWNWARD_PYTHON", sys.executable)
    run = subprocess.run([python, FAST_DOWNWARD, "--plan-file", str(work / "plan"), str(work / "domain.pddl"),
                          str(work / "problem.pddl"), "--search", "astar(blind())"], capture_output=True, text=True, cwd=work)
    if result["status"] == "plan_found":
        assert run.returncode == 0, run.stdout[-2000:]
        found = [line.strip("() \n").split()[0] for line in (work / "plan").read_text().splitlines() if line.startswith("(")]
        assert found == [planning.symbol(s["action"]) for s in result["steps"]]
    else:
        assert result["status"] == "abstain" and run.returncode in (10, 11, 12), run.stdout[-2000:]
