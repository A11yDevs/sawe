"""G-1 (#89, SEP-0001 §3 & §3.4): generic guided step in the kernel, proved in the documents domain.

Acceptance matrix G1-01 to G1-19, Table G parity (1296 combinations) and all 8 focal mutations.
Everything runs in temporary directories with fixtures; nothing launches live workers or touches XDG state.
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import pytest

from sawe import guided, planning_ir
from sawe.authorization import parameters_digest
from sawe.cli import COMMANDS, main
from sawe.coordination import operation_key
from sawe.engine import Action
from sawe.journal import VERSION, Journal, JournalError, OperationExistsError
from sawe.profile import load_profile
from sawe_orca.runtime import OrcaRuntime
from test_planning import Documents, demo, needs_opa

ROOT = Path(__file__).resolve().parents[1]
TABLE_G = json.loads((Path(__file__).parent / "fixtures/guided/table_g.json").read_text(encoding="utf-8"))


def _table_answer(row: dict[str, Any]) -> tuple[dict[str, Any], str | None, str | None]:
    """Build a synthetic planning answer matching one row of Table G."""
    status = row["status"]
    steps = (
        [{"action": "act", "capability": "cap", "stage": "s",
          "human_only": row["human_only"], "predicted_only": row["predicted_only"]}]
        if status == "plan_found" else []
    )
    answer = {
        "status": status,
        "reasons": [{"code": "some_reason"}] if row["reasons"] else [],
        "bindings_status": row["bindings_status"],
        "comparison": {"result": row["comparison"]},
        "steps": steps,
    }
    digest = "a" * 64
    confirm = None if row["confirm"] is None else digest if row["confirm"] == "equal" else "b" * 64
    return answer, confirm, digest


def _counts(db_path: Path) -> tuple[int, int]:
    if not db_path.is_file():
        return 0, 0
    with sqlite3.connect(db_path) as con:
        ops = con.execute("select count(*) from operations").fetchone()[0]
        atts = con.execute("select count(*) from attempts").fetchone()[0]
    return ops, atts


class GuidedDocs:
    """Wrapper over ``examples/documents`` for ``sawe step`` and related CLI commands."""

    def __init__(self, path: Path, capsys, *, planning_ref: str | None = "documents.planning@1",
                 tools=None, host=None):
        self.docs = Documents(path, capsys, planning_ref=planning_ref)
        self.path = self.docs.path
        self.capsys = capsys
        self.host = host or demo.DocumentsHost(demo.TOOLS if tools is None else tools)

    @property
    def db_path(self) -> Path:
        return self.path / "state/journal.db"

    @property
    def folder(self) -> Path:
        return self.path / "library/report"

    def run(self, *args: str, code: int | None = 0, host=None, authorization: Path | None = None) -> tuple[int, dict[str, Any]]:
        argv = ["--config-dir", str(self.path), "--state-dir", str(self.path / "state")]
        if authorization is not None:
            argv += ["--authorization", str(authorization)]
        argv += list(args)
        got = main(argv, runtimes=[host or self.host], extensions=[demo.DocumentCommands()])
        out = json.loads(self.capsys.readouterr().out)
        if code is not None:
            assert got == code, (got, out)
        return got, out

    def step(self, *extra: str, target: str = "report", goal: str | None = "validated",
             code: int | None = 0, host=None, authorization: Path | None = None) -> tuple[int, dict[str, Any]]:
        args = ["step", target, "--profile", "documents"]
        if goal is not None:
            args += ["--goal", goal]
        args += list(extra)
        return self.run(*args, code=code, host=host, authorization=authorization)


# --- G1-01 · Table G: all 1296 combinations -----------------------------------------------------------------------

def test_g1_01_table_g_parity_all_1296_combinations():
    rows = TABLE_G["rows"]
    assert TABLE_G["table"] == "G" and TABLE_G["version"] == 1
    assert len(rows) == 1296
    counts = Counter()
    for row in rows:
        answer, confirm, digest = _table_answer(row)
        got = guided.decide(answer, confirm=confirm, proposal_digest=digest)
        assert got == row["decided"], (row, got)
        counts[got] += 1
        # Verify guards() precedence directly as well
        failed = guided.guards(answer, confirm=confirm, proposal_digest=digest)
        if row["decided"] in ("goal_satisfied", "proposed", "dispatch"):
            assert failed == [], (row, failed)
        else:
            assert failed and failed[0]["code"] == row["decided"], (row, failed)
    assert dict(counts) == {
        "not_planned": 864,
        "goal_satisfied": 216,
        "abstention": 108,
        "bindings_incomplete": 72,
        "disagrees_with_propose": 24,
        "human_only": 6,
        "predicted": 3,
        "proposed": 1,
        "dispatch": 1,
        "proposal_changed": 1,
    }


# --- G1-02 · Each guard denied with --live writes zero operations and zero attempts -------------------------------

def _guard_case(case: str, gd: GuidedDocs, monkeypatch):
    """Prepare a real documents scenario where the named guard fails, returning (goal, expected_code, host)."""
    if case == "not_planned":
        # Unknown/corrupted source produces status=abstain (not plan_found)
        (gd.folder / "source.txt").unlink()
        return "validated", "not_planned", gd.host
    if case == "abstention":
        # Patch runtime.plan to return plan_found with non-empty reasons (pure guard 2 isolation)
        original = gd.host.plan

        def with_reason(*a, **k):
            res = original(*a, **k)
            return {**res, "reasons": [{"code": "synthetic_abstention"}]}
        monkeypatch.setattr(gd.host, "plan", with_reason)
        return "validated", "abstention", gd.host
    if case == "bindings_incomplete":
        # Host missing validate_structure makes bindings_status == "broken"
        broken_tools = {k: v for k, v in demo.TOOLS.items() if k != "validate_structure"}
        return "validated", "bindings_incomplete", demo.DocumentsHost(broken_tools)
    if case == "disagrees_with_propose":
        original = gd.host.plan

        def diverging(*a, **k):
            res = original(*a, **k)
            return {**res, "comparison": {"result": "diverge", "reasons": [{"code": "different_first_action"}]}}
        monkeypatch.setattr(gd.host, "plan", diverging)
        return "validated", "disagrees_with_propose", gd.host
    if case == "human_only":
        # Advance document to validated with no findings so first planned action is decide_export (human_only)
        (gd.folder / "source.txt").write_text("# Clean document\nNo missing alt text.\n")
        demo.extract(gd.folder, "att_1")
        demo.validate(gd.folder, "att_2")
        return "accessible_export", "human_only", gd.host
    if case == "predicted":
        original = gd.host.plan

        def predicted(*a, **k):
            res = original(*a, **k)
            steps = [dict(s) for s in res["steps"]]
            steps[0]["predicted_only"] = True
            return {**res, "steps": steps}
        monkeypatch.setattr(gd.host, "plan", predicted)
        return "validated", "predicted", gd.host
    if case == "proposal_changed":
        return "validated", "proposal_changed", gd.host
    raise AssertionError(case)


@pytest.mark.parametrize(
    "case",
    ["not_planned", "abstention", "bindings_incomplete", "disagrees_with_propose",
     "human_only", "predicted", "proposal_changed"],
)
def test_g1_02_each_guard_denied_with_live_writes_nothing(tmp_path, capsys, monkeypatch, case):
    gd = GuidedDocs(tmp_path, capsys)
    goal, expected_code, host = _guard_case(case, gd, monkeypatch)
    before = _counts(gd.db_path)

    # Without --live: blocked with exit code 0 (except proposal_changed which is live-only)
    if case != "proposal_changed":
        code_obs, out_obs = gd.step(goal=goal, code=0, host=host)
        assert out_obs["guided"] is True and out_obs["status"] == "blocked"
        assert out_obs["reasons"][0]["code"] == expected_code
        assert _counts(gd.db_path) == before

    # With --live: refused with exit code 2 and zero new operations or attempts
    code_live, out_live = gd.step("--confirm", "0" * 64, "--live", goal=goal, code=2, host=host)
    assert code_live == 2 and out_live["guided"] is True and out_live["status"] == "refused"
    assert out_live["reasons"][0]["code"] == expected_code
    assert _counts(gd.db_path) == before
    if case == "proposal_changed":
        assert out_live["proposal"] is not None and len(out_live["proposal_sha256"]) == 64
    else:
        assert out_live["proposal"] is None and out_live["proposal_sha256"] is None


# --- G1-03 · Full two-step documents cycle with recorded guided_basis and complete IR ----------------------------

def test_g1_03_two_step_documents_cycle_records_guided_basis_and_complete_ir(tmp_path, capsys):
    needs_opa()
    gd = GuidedDocs(tmp_path, capsys)

    # Step 1: propose extract
    _, prop1 = gd.step()
    assert prop1["guided"] is True and prop1["status"] == "proposed"
    assert prop1["proposal"]["schema"] == guided.PROPOSAL_SCHEMA
    assert prop1["proposal"]["action"] == "extract"
    assert prop1["proposal"]["capability"] == "extract_structure"
    assert prop1["proposal"]["purpose"] is None
    assert prop1["proposal"]["parameters"] == {"snapshot": prop1["proposal"]["basis"]["snapshot"]}
    assert not gd.db_path.exists()

    # Step 1: confirm + live
    _, exec1 = gd.step("--confirm", prop1["proposal_sha256"], "--live")
    assert exec1["guided"] is True and exec1["status"] == "submitted"
    op1 = exec1["operation_id"]
    assert op1 and op1.startswith("op_")

    # Track op1 -> committed
    _, tr1 = gd.run("operation", "track", op1, "--profile", "documents")
    assert tr1["state"] == "committed"

    # Step 2: propose validate
    _, prop2 = gd.step()
    assert prop2["status"] == "proposed" and prop2["proposal"]["action"] == "validate"
    assert prop2["proposal"]["capability"] == "validate_structure"
    assert prop2["proposal_sha256"] != prop1["proposal_sha256"]

    # Step 2: confirm + live
    _, exec2 = gd.step("--confirm", prop2["proposal_sha256"], "--live")
    assert exec2["status"] == "submitted"
    op2 = exec2["operation_id"]
    assert op2 and op2 != op1

    # Track op2 -> committed
    _, tr2 = gd.run("operation", "track", op2, "--profile", "documents")
    assert tr2["state"] == "committed"

    # Step 3: goal_satisfied
    _, done = gd.step()
    assert done["guided"] is True and done["status"] == "goal_satisfied" and done["reasons"] == []

    # Verify each operation has exactly one guided_basis event with complete IR and matching proposal_sha256
    journal = Journal(gd.db_path)
    for op_id, prop in ((op1, prop1), (op2, prop2)):
        events = journal.events(op_id)
        basis_events = [e for e in events if e["kind"] == "guided_basis"]
        assert len(basis_events) == 1
        detail = json.loads(basis_events[0]["detail"])
        assert detail["schema"] == guided.BASIS_SCHEMA
        assert detail["proposal_sha256"] == prop["proposal_sha256"]
        assert detail["proposal"] == prop["proposal"]
        assert guided.proposal_sha256(detail["proposal"]) == prop["proposal_sha256"]
        assert set(detail["model"]) == {"ir", "domain_sha256", "problem_sha256", "domain", "problem"}
        verified = planning_ir.verify({"model": detail["model"]})
        assert verified["status"] == "verified"
        assert detail["action_bindings"] and detail["binding_rules"]["rules"] == {"sawe.binding": 1}
        assert detail["authorization"] is None
        assert detail["package_version"]


# --- G1-04 · Reading changes between proposal and --live ----------------------------------------------------------

def test_g1_04_source_change_between_proposal_and_live_refuses_proposal_changed(tmp_path, capsys):
    needs_opa()
    gd = GuidedDocs(tmp_path, capsys)
    _, prop = gd.step()
    assert prop["status"] == "proposed"

    # Mutate source.txt before confirming
    (gd.folder / "source.txt").write_text("# Updated title\nChanged content.\n")
    _, refused = gd.step("--confirm", prop["proposal_sha256"], "--live", code=2)
    assert refused["status"] == "refused"
    assert refused["reasons"][0]["code"] == "proposal_changed"
    assert refused["proposal_sha256"] != prop["proposal_sha256"]
    assert refused["proposal"]["action"] == "extract"
    assert _counts(gd.db_path) == (0, 0)


# --- G1-05 · Reading changes between guided_parameters and execute ------------------------------------------------

def test_g1_05_snapshot_change_between_plan_and_reserve_refuses_another_revision(tmp_path, capsys):
    needs_opa()
    gd = GuidedDocs(tmp_path, capsys)
    _, prop = gd.step()

    host = demo.DocumentsHost(demo.TOOLS)
    original_gp = host.guided_parameters

    def race_after_plan(step, answer, profile, target):
        res = original_gp(step, answer, profile, target)
        # Mutate source.txt right between guided_parameters and execute
        (gd.folder / "source.txt").write_text("# Raced update\nAnother revision!\n")
        return res

    host.guided_parameters = race_after_plan
    _, err = gd.step("--confirm", prop["proposal_sha256"], "--live", code=1, host=host)
    assert err["status"] == "error" and err["type"] == "JournalError" and "another revision" in err["message"]
    assert _counts(gd.db_path) == (0, 0)


# --- G1-06 · Pending operation of previous step abstains ----------------------------------------------------------

def test_g1_06_pending_operation_abstains_and_reserves_nothing(tmp_path, capsys):
    needs_opa()
    gd = GuidedDocs(tmp_path, capsys)
    _, prop1 = gd.step()
    _, exec1 = gd.step("--confirm", prop1["proposal_sha256"], "--live")
    assert exec1["status"] == "submitted"
    before = _counts(gd.db_path)

    _, blocked = gd.step(code=0)
    assert blocked["status"] == "blocked"
    assert blocked["reasons"][0]["code"] == "not_planned" and blocked["plan_status"] == "abstain"

    _, refused = gd.step("--confirm", prop1["proposal_sha256"], "--live", code=2)
    assert refused["status"] == "refused" and refused["reasons"][0]["code"] == "not_planned"
    assert any(r["code"] == "abstention" for r in refused["reasons"])
    assert _counts(gd.db_path) == before


# --- G1-07 · Retomada 1: interruption between reservation and call ------------------------------------------------

def test_g1_07_recovery_1_interrupted_between_reserve_and_call(tmp_path, capsys):
    gd = GuidedDocs(tmp_path, capsys)
    journal = Journal(gd.db_path)
    start = demo._revisions(gd.folder)
    key = operation_key("extract_structure", "report", {"domain": demo.DOMAIN, **start})
    row, created = journal.reserve(
        operation_key=key, capability="extract_structure", target="report",
        parameters={"snapshot": start}, profile="documents", executor=demo.EXECUTOR,
        unit=(demo.DOMAIN, "report"),
        expectation={"effects": ["structure_available"], "snapshot": start},
    )
    assert created and row["state"] == "intended"
    before = _counts(gd.db_path)
    assert before == (1, 0)

    # Fresh host (simulated restart): step abstains, no new attempt
    fresh = demo.DocumentsHost(demo.TOOLS)
    _, blocked = gd.step(code=0, host=fresh)
    assert blocked["status"] == "blocked" and blocked["plan_status"] == "abstain"
    _, refused = gd.step("--confirm", "0" * 64, "--live", code=2, host=fresh)
    assert refused["status"] == "refused"
    assert _counts(gd.db_path) == before


# --- G1-08 · Retomada 2: interruption between call and receipt (no retry even with --live) ------------------------

def test_g1_08_recovery_2_interrupted_between_call_and_receipt_never_retries(tmp_path, capsys, monkeypatch):
    needs_opa()
    # Part A: record_receipt raises after start ran (operation stays intended with started attempt)
    gd1 = GuidedDocs(tmp_path / "a", capsys)
    _, prop = gd1.step()
    calls = []
    real_extract = demo.TOOLS["extract_structure"]

    def counting_extract(folder, producer):
        calls.append(producer)
        return real_extract(folder, producer)

    host = demo.DocumentsHost({**demo.TOOLS, "extract_structure": counting_extract})
    real_rr = Journal.record_receipt

    def fail_receipt(self, *a, **k):
        raise RuntimeError("crash before receipt persisted")

    monkeypatch.setattr(Journal, "record_receipt", fail_receipt)
    _, err = gd1.step("--confirm", prop["proposal_sha256"], "--live", code=1, host=host)
    assert err["status"] == "error" and len(calls) == 1
    monkeypatch.setattr(Journal, "record_receipt", real_rr)

    before = _counts(gd1.db_path)
    _, blocked = gd1.step(code=0, host=host)
    assert blocked["status"] == "blocked" and blocked["plan_status"] == "abstain"
    _, refused = gd1.step("--confirm", prop["proposal_sha256"], "--live", code=2, host=host)
    assert refused["status"] == "refused"
    assert len(calls) == 1 and _counts(gd1.db_path) == before

    # Part B: tool raises after starting -> operation becomes uncertain; step abstains and never retries
    gd2 = GuidedDocs(tmp_path / "b", capsys)
    _, prop2 = gd2.step()
    calls2 = []

    def crashing_extract(folder, producer):
        calls2.append(producer)
        raise RuntimeError("boom mid-execution")

    host2 = demo.DocumentsHost({**demo.TOOLS, "extract_structure": crashing_extract})
    _, err2 = gd2.step("--confirm", prop2["proposal_sha256"], "--live", code=1, host=host2)
    assert err2["status"] == "error" and len(calls2) == 1
    journal2 = Journal(gd2.db_path)
    assert journal2.pending()[0]["state"] == "uncertain"
    before2 = _counts(gd2.db_path)

    _, blocked2 = gd2.step(code=0, host=host2)
    assert blocked2["status"] == "blocked" and blocked2["plan_status"] == "abstain"
    _, refused2 = gd2.step("--confirm", prop2["proposal_sha256"], "--live", code=2, host=host2)
    assert refused2["status"] == "refused"
    assert len(calls2) == 1 and _counts(gd2.db_path) == before2


# --- G1-09 · Retomada 3: after worker end and before track --------------------------------------------------------

def test_g1_09_recovery_3_after_worker_end_and_before_track(tmp_path, capsys):
    needs_opa()
    gd = GuidedDocs(tmp_path, capsys)
    _, prop1 = gd.step()
    _, exec1 = gd.step("--confirm", prop1["proposal_sha256"], "--live")
    op1 = exec1["operation_id"]

    # Mark worker_completed (before track)
    Journal(gd.db_path).mark(op1, "worker_completed", detail="worker ended")
    _, blocked = gd.step(code=0)
    assert blocked["status"] == "blocked" and blocked["plan_status"] == "abstain"

    # Track judges by re-reading -> committed
    _, tracked = gd.run("operation", "track", op1, "--profile", "documents")
    assert tracked["state"] == "committed"

    # Next step proposes validate
    _, prop2 = gd.step()
    assert prop2["status"] == "proposed" and prop2["proposal"]["action"] == "validate"


# --- G1-10 · Retomada 4: fresh process proposes validate with identical proposal_sha256 ---------------------------

def test_g1_10_recovery_4_fresh_process_same_proposal_sha256(tmp_path, capsys):
    needs_opa()
    gd = GuidedDocs(tmp_path, capsys)
    _, prop1 = gd.step()
    _, exec1 = gd.step("--confirm", prop1["proposal_sha256"], "--live")
    gd.run("operation", "track", exec1["operation_id"], "--profile", "documents")

    _, in_process = gd.step()
    assert in_process["status"] == "proposed" and in_process["proposal"]["action"] == "validate"

    # Fresh Python subprocess reading the exact same journal
    out = subprocess.run(
        [sys.executable, str(gd.path / "documents_demo.py"),
         "--config-dir", str(gd.path), "--state-dir", str(gd.path / "state"),
         "step", "report", "--profile", "documents", "--goal", "validated"],
        capture_output=True, text=True, check=True,
        env={**os.environ, "PYTHONPATH": str(ROOT / "src")},
    )
    fresh_proc = json.loads(out.stdout)
    assert fresh_proc["status"] == "proposed"
    assert fresh_proc["proposal"]["action"] == "validate"
    assert fresh_proc["proposal_sha256"] == in_process["proposal_sha256"]
    assert fresh_proc["proposal"] == in_process["proposal"]


# --- G1-11 · reserve returns existing operation (created == False) -> operation_exists ----------------------------

def test_g1_11_reserve_existing_operation_refuses_operation_exists_with_no_new_event(tmp_path, capsys):
    needs_opa()
    gd = GuidedDocs(tmp_path, capsys)
    # Create a settled failed operation with the exact same operation_key so plan still sees plan_found
    # (no active operation), then reserve finds existing operation (created == False).
    start = demo._revisions(gd.folder)
    key = operation_key("extract_structure", "report", {"domain": demo.DOMAIN, **start})
    journal = Journal(gd.db_path)
    existing, created = journal.reserve(
        operation_key=key, capability="extract_structure", target="report",
        parameters={"snapshot": start}, profile="documents", executor=demo.EXECUTOR,
        unit=(demo.DOMAIN, "report"),
        expectation={"effects": ["structure_available"], "snapshot": start},
    )
    assert created
    journal.mark(existing["operation_id"], "not_committed", detail="earlier failure")
    events_before = journal.events(existing["operation_id"])
    assert not any(e["kind"] == "guided_basis" for e in events_before)

    _, prop = gd.step()
    assert prop["status"] == "proposed" and prop["proposal"]["action"] == "extract"

    _, refused = gd.step("--confirm", prop["proposal_sha256"], "--live", code=2)
    assert refused["status"] == "refused"
    assert refused["reasons"] == [{"code": "operation_exists", "operation_id": existing["operation_id"], "state": "not_committed"}]
    assert refused["operations"] == [{"operation_id": existing["operation_id"], "state": "not_committed", "commands": ["operation show"]}]
    # No event was attached to the existing operation
    events_after = journal.events(existing["operation_id"])
    assert events_after == events_before


# --- G1-12 · Runtime without supports_guided refused before reading anything --------------------------------------

def test_g1_12_runtime_without_supports_guided_refused_before_reading(tmp_path, capsys):
    gd = GuidedDocs(tmp_path, capsys)

    class UnguidedHost(demo.DocumentsHost):
        supports_guided = False

        def plan(self, *args, **kwargs):
            raise AssertionError("plan must not be called when supports_guided is not True")

    _, out = gd.step(code=1, host=UnguidedHost(demo.TOOLS))
    assert out["status"] == "error" and "does not support step" in out["message"]

    # Also verify OrcaRuntime (software domain) is refused before reading anything
    from acp_fixtures import define_domain
    sw_dir = tmp_path / "sw"
    define_domain(sw_dir, name="orca-pilot")
    (sw_dir / "profiles").mkdir()
    (sw_dir / "profiles/p.json").write_text(json.dumps({
        "schema_version": 1, "name": "p", "domain": "orca-pilot",
        "config": {"repository": "o/r", "planning": "dev.review-cycle@1"},
    }))

    class NoReadOrca(OrcaRuntime):
        def plan(self, *args, **kwargs):
            raise AssertionError("software plan must not be called in G-1")

    got = main(["--config-dir", str(sw_dir), "--state-dir", str(sw_dir / "state"),
                "step", "o/r#1", "--profile", "p"], runtimes=[NoReadOrca()])
    out_sw = json.loads(capsys.readouterr().out)
    assert got == 1 and out_sw["status"] == "error" and "does not support step" in out_sw["message"]
    assert not (sw_dir / "state").exists()


# --- G1-13 · Without --live writes nothing (journal bytes, user_version, doc files) -------------------------------

def test_g1_13_without_live_writes_nothing(tmp_path, capsys):
    # Case A: no state dir at all -> step without --live creates neither state dir nor journal
    gd_new = GuidedDocs(tmp_path / "fresh", capsys)
    doc_before_new = {p.name: p.read_bytes() for p in sorted(gd_new.folder.iterdir()) if p.is_file()}
    _, prop_new = gd_new.step()
    assert prop_new["status"] == "proposed", prop_new
    assert not (gd_new.path / "state").exists()
    assert {p.name: p.read_bytes() for p in sorted(gd_new.folder.iterdir()) if p.is_file()} == doc_before_new

    # Case B: pre-existing read-only journal -> bytes and user_version unchanged, doc files unchanged
    gd = GuidedDocs(tmp_path / "existing", capsys)
    Journal(gd.db_path)  # pre-existing journal
    state_dir = gd.path / "state"
    db_before = gd.db_path.read_bytes()
    doc_before = {p.name: p.read_bytes() for p in sorted(gd.folder.iterdir()) if p.is_file()}
    with sqlite3.connect(gd.db_path) as db:
        version_before = db.execute("pragma user_version").fetchone()[0]
    os.chmod(gd.db_path, 0o444)
    os.chmod(state_dir, 0o555)
    try:
        _, prop = gd.step()
    finally:
        os.chmod(state_dir, 0o755)
        os.chmod(gd.db_path, 0o644)

    assert prop["status"] == "proposed", prop
    assert gd.db_path.read_bytes() == db_before
    assert {p.name: p.read_bytes() for p in sorted(gd.folder.iterdir()) if p.is_file()} == doc_before
    with sqlite3.connect(gd.db_path) as db:
        assert db.execute("pragma user_version").fetchone()[0] == version_before == VERSION == 1


# --- G1-14 · Kernel independence ----------------------------------------------------------------------------------

def test_g1_14_kernel_independence_and_synthetic_domain():
    # src/sawe/guided.py contains no domain words (also covered by test_packaging.py)
    src = (ROOT / "src/sawe/guided.py").read_text(encoding="utf-8").lower()
    for word in ("sawe_dev", "sawe_orca", "github", "orca", "acp", "reviewer", "developer", "architect"):
        assert word not in src, word
    assert "step" in COMMANDS

    # Synthetic domain completely unrelated to documents or software
    synthetic_answer = {
        "domain": "synthetic-lamp",
        "work_unit": "lamp-1",
        "catalog": {"id": "lamp.planning", "version": 1},
        "goal": {"name": "lit"},
        "status": "plan_found",
        "reasons": [],
        "bindings_status": "complete",
        "action_bindings_sha256": "f" * 64,
        "action_bindings": [{"action": "plug", "status": "bound"}],
        "binding_rules": {"rules": {"sawe.binding": 1}, "digest": "d" * 64},
        "comparison": {"result": "agree"},
        "snapshot": {"rev": "r1"},
        "steps": [{"action": "plug", "capability": "plug_in", "stage": "s", "human_only": False, "predicted_only": False}],
        "observation_basis": {
            "domain": "synthetic-lamp",
            "work_unit": "lamp-1",
            "sources": [{"id": "sensor", "kind": "acquisition", "revision": "r1", "current": True}],
            "operations": [],
            "facts": {"plugged": {"value": False, "sources": ["sensor"]}},
        },
        "qualified_reading": {
            "sources": [{"id": "sensor", "kind": "acquisition", "revision": "r1", "scope": "lamp-1"}],
            "facts": {"plugged": [{"value": False, "origin": "observed", "evidence": [{"source": "sensor", "revision": "r1"}]}]},
        },
        "model": {"ir": "sawe.planning-ir@1", "domain_sha256": "1" * 64, "problem_sha256": "2" * 64,
                  "domain": {"x": 1}, "problem": {"y": 2}},
    }
    assert guided.decide(synthetic_answer) == "proposed"
    prop = guided.proposal(synthetic_answer, "plug_in", {"snapshot": {"rev": "r1"}})
    digest = guided.proposal_sha256(prop)
    assert guided.decide(synthetic_answer, confirm=digest, proposal_digest=digest) == "dispatch"
    b = guided.basis(prop=prop, answer=synthetic_answer, proposal_digest=digest,
                     authorization={"authority_id": "human-1", "parameters_digest": "p" * 64, "secret": "never-stored"})
    assert b["authorization"] == {"authority_id": "human-1", "parameters_digest": "p" * 64}
    assert "secret" not in json.dumps(b)


# --- G1-15 · plan responses unchanged -----------------------------------------------------------------------------

def test_g1_15_plan_response_unchanged(tmp_path, capsys):
    gd = GuidedDocs(tmp_path, capsys)
    for extra in ((), ("--bindings",), ("--ir",), ("--pddl",)):
        _, planned = gd.run("plan", "report", "--profile", "documents", "--goal", "validated", *extra)
        assert planned["shadow"] is True
        assert planned["status"] == "plan_found"
        assert "guided" not in planned and "proposal" not in planned and "proposal_sha256" not in planned
        assert "qualified_reading" not in planned


# --- G1-16 · Compatibility prepared for #92 (C-2) & 256 KiB basis limit ------------------------------------------

def test_g1_16_operation_with_guided_basis_compatible_and_size_limit(tmp_path, capsys):
    needs_opa()
    gd = GuidedDocs(tmp_path, capsys)
    _, prop = gd.step()
    _, submitted = gd.step("--confirm", prop["proposal_sha256"], "--live")
    op_id = submitted["operation_id"]

    # operation show exposes guided_basis with exact expected schema for #92 C-2
    _, shown = gd.run("operation", "show", op_id)
    basis_events = [e for e in shown["events"] if e["kind"] == "guided_basis"]
    assert len(basis_events) == 1
    payload = json.loads(basis_events[0]["detail"])
    assert set(payload) == {
        "schema", "package_version", "proposal", "proposal_sha256",
        "model", "action_bindings", "binding_rules", "authorization",
    }
    assert payload["schema"] == "sawe.guided-basis@1"
    assert set(payload["proposal"]) == {
        "schema", "work_unit", "goal", "catalog", "action_bindings_sha256",
        "action", "capability", "purpose", "target", "parameters", "basis",
    }
    assert set(payload["proposal"]["basis"]) == {"facts", "sources", "snapshot"}
    assert all(set(s) == {"id", "kind", "revision", "scope"} for s in payload["proposal"]["basis"]["sources"])

    # status and track treat the operation like any other
    _, status = gd.run("status")
    assert any(op["operation_id"] == op_id for op in status["pending"])
    _, tracked = gd.run("operation", "track", op_id, "--profile", "documents")
    assert tracked["state"] == "committed"

    # Journal.reserve refuses guided basis > 256 KiB BEFORE reserving
    big_basis = {"schema": "sawe.guided-basis@1", "blob": "x" * (guided.MAX_BASIS_BYTES + 1024)}
    before = _counts(gd.db_path)
    with pytest.raises(JournalError, match="exceeds"):
        Journal(gd.db_path).reserve(
            operation_key="oversized-basis-key", capability="extract_structure", target="report", basis=big_basis,
        )
    assert _counts(gd.db_path) == before


# --- G1-17 · Oracle 1: same action & parameters, different goal or different Work Unit ---------------------------

def test_g1_17_oracle_1_different_goal_or_work_unit_refuses_proposal_changed(tmp_path, capsys, monkeypatch):
    needs_opa()
    gd = GuidedDocs(tmp_path, capsys)
    # Add a second goal ("extracted": {"structure_available": True}) to the catalog so both goals plan
    # the exact same first action ("extract") with the exact same parameters ({"snapshot": ...}).
    two_goals = copy.deepcopy(demo.PLANNING)
    two_goals["goals"]["extracted"] = {"structure_available": True}
    monkeypatch.setattr(demo, "PLANNING", two_goals)

    _, prop_val = gd.step(goal="validated")
    assert prop_val["status"] == "proposed" and prop_val["proposal"]["action"] == "extract"

    # Different goal ("extracted") with identical action & identical parameters -> proposal_changed
    _, refused_goal = gd.step("--confirm", prop_val["proposal_sha256"], "--live", goal="extracted", code=2)
    assert refused_goal["status"] == "refused" and refused_goal["reasons"][0]["code"] == "proposal_changed"
    assert refused_goal["proposal"]["action"] == "extract"
    assert refused_goal["proposal"]["parameters"] == prop_val["proposal"]["parameters"]
    assert refused_goal["proposal"]["goal"] == "extracted"
    assert _counts(gd.db_path) == (0, 0)

    # Different Work Unit with identical source.txt content (so identical snapshot & parameters) -> proposal_changed
    shutil.copytree(gd.folder, gd.path / "library/other")
    _, refused_wu = gd.step("--confirm", prop_val["proposal_sha256"], "--live", target="other", goal="validated", code=2)
    assert refused_wu["status"] == "refused" and refused_wu["reasons"][0]["code"] == "proposal_changed"
    assert refused_wu["proposal"]["parameters"] == prop_val["proposal"]["parameters"]
    assert refused_wu["proposal"]["work_unit"]["id"] == "other"
    assert _counts(gd.db_path) == (0, 0)


# --- G1-18 · Oracle 2: same action & parameters, source revision in basis changed (even with valid grant) --------

def test_g1_18_oracle_2_basis_source_revision_changed_refuses_proposal_changed(tmp_path, capsys):
    needs_opa()
    gd = GuidedDocs(tmp_path, capsys)
    _, prop = gd.step(goal="validated")
    assert prop["proposal"]["action"] == "extract"
    snapshot_before = prop["proposal"]["parameters"]["snapshot"]

    # Valid human grant covering the exact material parameters (remains valid when validation.json changes)
    grant_file = tmp_path / "valid_grant.json"
    grant_file.write_text(json.dumps({
        "approved": True, "authority_id": "human-1", "expires_at": "2999-01-01T00:00:00Z",
        "profile": "documents", "target": "report", "capabilities": ["extract_structure"],
        "parameters_digest": parameters_digest(demo.DocumentsHost._material(gd.folder, "report")),
    }))

    # Add a stale/extra validation.json file: snapshot (source, structure) is UNCHANGED, action & parameters UNCHANGED,
    # grant is STILL VALID, but the "validation" source revision in qualified_reading changes!
    (gd.folder / "validation.json").write_text(json.dumps({
        "producer": "other", "of": {"source": "old", "structure": "old"}, "findings": [],
    }))
    assert demo._revisions(gd.folder) == snapshot_before
    host_check = demo.DocumentsHost(demo.TOOLS)
    assert host_check._authorized(load_profile(gd.path / "profiles/documents.json"), "report",
                                  "extract_structure", json.loads(grant_file.read_text())) is True

    _, refused = gd.step("--confirm", prop["proposal_sha256"], "--live", goal="validated", code=2,
                         authorization=grant_file)
    assert refused["status"] == "refused" and refused["reasons"][0]["code"] == "proposal_changed"
    assert refused["proposal"]["action"] == "extract"
    assert refused["proposal"]["parameters"]["snapshot"] == snapshot_before
    assert refused["proposal_sha256"] != prop["proposal_sha256"]
    assert _counts(gd.db_path) == (0, 0)

    # Also test journal source revision change (unit registered) with same snapshot and valid grant
    _, prop2 = gd.step(goal="validated")
    j = Journal(gd.db_path)
    j.register_unit(demo.WorkUnit(demo.DOMAIN, "report", demo.ResourceRef(demo.NAMESPACE, "document", "report"),
                                  demo.GOAL, "documents"))
    _, refused_j = gd.step("--confirm", prop2["proposal_sha256"], "--live", goal="validated", code=2,
                           authorization=grant_file)
    assert refused_j["status"] == "refused" and refused_j["reasons"][0]["code"] == "proposal_changed"
    assert refused_j["proposal"]["parameters"]["snapshot"] == snapshot_before
    assert _counts(gd.db_path) == (0, 0)


# --- G1-19 · Oracle 3: all covered fields equal -> proceeds to policy and authorization ---------------------------

def test_g1_19_oracle_3_matching_confirmation_proceeds_to_policy_and_dispatch(tmp_path, capsys):
    needs_opa()
    gd = GuidedDocs(tmp_path, capsys)
    _, prop = gd.step(goal="validated")

    # Confirmation matches -> proceeds to policy & executes
    _, submitted = gd.step("--confirm", prop["proposal_sha256"], "--live", goal="validated", code=0)
    assert submitted["status"] == "submitted" and submitted["operation_id"]

    # Also verify confirmation never bypasses policy denial (OPA denial -> status=denied, exit code 2, no reservation)
    gd2 = GuidedDocs(tmp_path / "denied", capsys)
    _, prop2 = gd2.step(goal="validated")
    host = demo.DocumentsHost(demo.TOOLS)
    orig_obs = host._observed
    host._observed = lambda *a, **k: {**orig_obs(*a, **k), "eligible": False}
    _, denied = gd2.step("--confirm", prop2["proposal_sha256"], "--live", goal="validated", code=2, host=host)
    assert denied["guided"] is True and denied["status"] == "denied" and denied["reasons"]
    assert _counts(gd2.db_path) == (0, 0)


# --- Focal mutations 1 to 8 ---------------------------------------------------------------------------------------

def test_mutations_1_to_8_caught(tmp_path, capsys):
    # Mutation 1: each of the 6 guards has a failing case in guided.guards
    base = {
        "status": "plan_found", "reasons": [], "bindings_status": "complete",
        "comparison": {"result": "agree"},
        "steps": [{"action": "a", "capability": "c", "human_only": False, "predicted_only": False}],
    }
    assert guided.guards(base) == []
    for mutated, expected in (
        ({**base, "status": "abstain", "steps": []}, "not_planned"),
        ({**base, "reasons": [{"code": "x"}]}, "abstention"),
        ({**base, "bindings_status": "broken"}, "bindings_incomplete"),
        ({**base, "comparison": {"result": "diverge"}}, "disagrees_with_propose"),
        ({**base, "steps": [{**base["steps"][0], "human_only": True}]}, "human_only"),
        ({**base, "steps": [{**base["steps"][0], "predicted_only": True}]}, "predicted"),
    ):
        assert guided.guards(mutated)[0]["code"] == expected

    # Mutation 2: work_unit, goal and basis each change proposal_sha256, and mismatched confirm fails
    gd = GuidedDocs(tmp_path / "m2", capsys)
    _, prop = gd.step()
    p0 = prop["proposal"]
    d0 = prop["proposal_sha256"]
    assert guided.guards(base, confirm="x" * 64, proposal_digest=d0)[0]["code"] == "proposal_changed"
    p_wu = copy.deepcopy(p0); p_wu["work_unit"]["id"] = "other"
    p_goal = copy.deepcopy(p0); p_goal["goal"] = "accessible_export"
    p_basis = copy.deepcopy(p0); p_basis["basis"]["sources"][0]["revision"] = "changed"
    assert len({d0, guided.proposal_sha256(p_wu), guided.proposal_sha256(p_goal), guided.proposal_sha256(p_basis)}) == 4

    # Mutation 3 (R95-02): guided_basis insert fails via trigger -> entire reservation rolls back (0 operations, 0 events)
    m3_db = tmp_path / "m3/journal.db"
    j = Journal(m3_db)
    with sqlite3.connect(m3_db) as con:
        con.execute(
            "create trigger t before insert on events when new.kind='guided_basis' "
            "begin select raise(abort,'boom'); end"
        )
    with pytest.raises(sqlite3.IntegrityError, match="boom"):
        j.reserve(operation_key="atomic-key", capability="extract_structure", target="report",
                  basis={"schema": "sawe.guided-basis@1", "proposal_sha256": "1" * 64, "authorization": None})
    with sqlite3.connect(m3_db) as con:
        assert con.execute("select count(*) from operations").fetchone()[0] == 0
        assert con.execute("select count(*) from events").fetchone()[0] == 0

    # Mutation 4: host execute refuses mismatched snapshot
    host = demo.DocumentsHost(demo.TOOLS)
    cap = host.capability("local", "extract_structure", {"adapter": "local"},
                          profile=load_profile(gd.path / "profiles/documents.json"),
                          authorization={}, parameters={}, journal=Journal(tmp_path / "m4/journal.db"))
    with pytest.raises(JournalError, match="another revision"):
        cap.execute(Action("extract_structure", "report", {"snapshot": {"source": "stale", "structure": None}}))
    assert _counts(tmp_path / "m4/journal.db") == (0, 0)

    # Mutation 5: human_only (decide_export) is refused even with a valid human grant
    gd5 = GuidedDocs(tmp_path / "m5", capsys)
    (gd5.folder / "source.txt").write_text("# Clean\nAll good.\n")
    demo.extract(gd5.folder, "a1")
    demo.validate(gd5.folder, "a2")
    auth_file = tmp_path / "m5_auth.json"
    auth_file.write_text(json.dumps({
        "approved": True, "authority_id": "human-1", "expires_at": "2999-01-01T00:00:00Z",
        "profile": "documents", "target": "report", "capabilities": ["export_document"],
        "parameters_digest": parameters_digest(demo.DocumentsHost._material(gd5.folder, "report")),
    }))
    _, refused5 = gd5.step("--confirm", "0" * 64, "--live", goal="accessible_export", code=2, authorization=auth_file)
    assert refused5["status"] == "refused" and refused5["reasons"][0]["code"] == "human_only"
    assert _counts(gd5.db_path) == (0, 0)

    # Mutation 6: omitting IR domain/problem from guided.basis raises ValueError
    stripped_answer = {
        "model": {"ir": "sawe.planning-ir@1", "domain_sha256": "1" * 64, "problem_sha256": "2" * 64},
        "action_bindings": [], "binding_rules": {"rules": {}, "digest": "d" * 64},
    }
    with pytest.raises(ValueError, match="IR"):
        guided.basis(prop=p0, answer=stripped_answer, proposal_digest=d0)

    # Mutation 7: reserve(..., basis=...) on existing operation does not attach guided_basis
    j7 = Journal(tmp_path / "m7/journal.db")
    op7, created7 = j7.reserve(operation_key="dup", capability="extract_structure", target="report")
    assert created7
    op7_again, created7_again = j7.reserve(operation_key="dup", capability="extract_structure", target="report",
                                           basis={"schema": "sawe.guided-basis@1", "proposal_sha256": d0})
    assert not created7_again and op7_again["operation_id"] == op7["operation_id"]
    assert [e["kind"] for e in j7.events(op7["operation_id"])] == ["intended"]

    # Mutation 8: step without --live does not create journal.db
    gd8 = GuidedDocs(tmp_path / "m8", capsys)
    assert not gd8.db_path.exists()
    _, prop8 = gd8.step()
    assert prop8["status"] == "proposed" and not gd8.db_path.exists()

    # CLI flag validation: --live without --confirm and --confirm without --live both error
    _, err_a = gd8.step("--live", code=1)
    assert err_a["status"] == "error" and "--confirm" in err_a["message"]
    _, err_b = gd8.step("--confirm", prop8["proposal_sha256"], code=1)
    assert err_b["status"] == "error" and "--live" in err_b["message"]


# --- R95-01 · Recorded authorization agrees with applied authority_id ---------------------------------------------

def test_r95_01_unapplied_authorization_is_null_even_with_pilot_json_or_flag(tmp_path, capsys):
    needs_opa()
    # Case A: stale/unapproved <config-dir>/pilot.json loaded by default -> extract applies no grant -> null
    gd1 = GuidedDocs(tmp_path / "pilot", capsys)
    (gd1.path / "pilot.json").write_text(json.dumps({
        "approved": False, "authority_id": "antigo", "expires_at": "2000-01-01T00:00:00Z",
        "parameters_digest": "f" * 64,
    }))
    _, prop1 = gd1.step()
    _, sub1 = gd1.step("--confirm", prop1["proposal_sha256"], "--live")
    assert sub1["status"] == "submitted"
    j1 = Journal(gd1.db_path)
    op1 = j1.get(sub1["operation_id"])
    assert op1["authority_id"] is None
    basis1 = json.loads(next(e["detail"] for e in j1.events(sub1["operation_id"]) if e["kind"] == "guided_basis"))
    assert basis1["authorization"] is None

    # Case B: explicit --authorization passed for extract (which applies no grant) -> still null
    gd2 = GuidedDocs(tmp_path / "explicit", capsys)
    explicit = tmp_path / "explicit_auth.json"
    explicit.write_text(json.dumps({
        "approved": True, "authority_id": "human-unused", "expires_at": "2999-01-01T00:00:00Z",
        "parameters_digest": "a" * 64,
    }))
    _, prop2 = gd2.step()
    _, sub2 = gd2.step("--confirm", prop2["proposal_sha256"], "--live", authorization=explicit)
    assert sub2["status"] == "submitted"
    j2 = Journal(gd2.db_path)
    assert j2.get(sub2["operation_id"])["authority_id"] is None
    basis2 = json.loads(next(e["detail"] for e in j2.events(sub2["operation_id"]) if e["kind"] == "guided_basis"))
    assert basis2["authorization"] is None


def test_r95_01_journal_and_coordination_authorization_reconciliation(tmp_path):
    db = tmp_path / "auth.db"
    j = Journal(db)

    # 1. No authority_id on reserve -> basis.authorization forced to null
    row_no_auth, created = j.reserve(
        operation_key="k1", capability="extract_structure", target="report", authority_id=None,
        basis={"schema": "sawe.guided-basis@1", "proposal_sha256": "1" * 64,
               "authorization": {"authority_id": "stale", "parameters_digest": "f" * 64}},
    )
    assert created and row_no_auth["authority_id"] is None
    ev1 = json.loads(next(e["detail"] for e in j.events(row_no_auth["operation_id"]) if e["kind"] == "guided_basis"))
    assert ev1["authorization"] is None

    # 2a. Matching authority_id with exact grant (parameters_digest) -> preserved
    exact_ref = {"authority_id": "human-exact", "parameters_digest": "e" * 64}
    row_exact, created = j.reserve(
        operation_key="k2", capability="export_document", target="report", authority_id="human-exact",
        basis={"schema": "sawe.guided-basis@1", "proposal_sha256": "2" * 64, "authorization": exact_ref},
    )
    assert created and row_exact["authority_id"] == "human-exact"
    ev2 = json.loads(next(e["detail"] for e in j.events(row_exact["operation_id"]) if e["kind"] == "guided_basis"))
    assert ev2["authorization"] == exact_ref

    # 2b. Matching authority_id with scoped grant (scope_digest) -> preserved
    scoped_ref = {"authority_id": "human-scoped", "scope_digest": "s" * 64}
    row_scoped, created = j.reserve(
        operation_key="k3", capability="export_document", target="report", authority_id="human-scoped",
        basis={"schema": "sawe.guided-basis@1", "proposal_sha256": "3" * 64, "authorization": scoped_ref},
    )
    assert created and row_scoped["authority_id"] == "human-scoped"
    ev3 = json.loads(next(e["detail"] for e in j.events(row_scoped["operation_id"]) if e["kind"] == "guided_basis"))
    assert ev3["authorization"] == scoped_ref

    # 3a. Mismatched authority_id -> refused BEFORE reserving (0 new operations/events)
    before = _counts(db)
    with pytest.raises(JournalError, match="authorization does not match"):
        j.reserve(
            operation_key="k4", capability="export_document", target="report", authority_id="human-other",
            basis={"schema": "sawe.guided-basis@1", "proposal_sha256": "4" * 64, "authorization": exact_ref},
        )
    assert _counts(db) == before

    # 3b. authority_id applied but basis.authorization is None -> refused BEFORE reserving
    with pytest.raises(JournalError, match="authorization does not match"):
        j.reserve(
            operation_key="k5", capability="export_document", target="report", authority_id="human-exact",
            basis={"schema": "sawe.guided-basis@1", "proposal_sha256": "5" * 64, "authorization": None},
        )
    assert _counts(db) == before


def test_r95_01_cli_passes_authorization_to_guided_basis(tmp_path, capsys):
    needs_opa()

    class AuthorizedDocumentsHost(demo.DocumentsHost):
        """Guided host that applies authorization.authority_id on extract_structure (proves CLI passes ctx.authorization)."""

        def capability(self, adapter, name, spec, *, profile, authorization, parameters, journal):
            base_cap = super().capability(adapter, name, spec, profile=profile, authorization=authorization,
                                          parameters=parameters, journal=journal)

            def execute(action):
                target, folder = action.target, self._folder(profile, action.target)
                start = demo._revisions(folder)
                if "snapshot" in action.parameters and start != action.parameters["snapshot"]:
                    raise JournalError("another revision")
                journal.register_unit(self._unit(target, profile))
                key = operation_key(name, target, {"domain": demo.DOMAIN, **start})
                return demo.submit(
                    journal, key=key, capability=name, target=target, parameters={"snapshot": start},
                    recheck=lambda: self._recheck(journal, profile, journal.by_key(key), authorization),
                    start=lambda attempt_id: self._run(name, folder, attempt_id),
                    identify=lambda receipt: receipt.get("execution"), profile=profile.name, executor=demo.EXECUTOR,
                    resource=demo.ResourceRef(demo.NAMESPACE, "document", target), unit=(demo.DOMAIN, target),
                    authority_id=authorization.get("authority_id"),
                    expectation=self._expected(name, target, profile, start), basis=action.basis,
                )

            return demo.Capability(base_cap.observe, execute)

    for digest_key, digest_val in (("parameters_digest", "a" * 64), ("scope_digest", "b" * 64)):
        gd = GuidedDocs(tmp_path / digest_key, capsys)
        auth_file = tmp_path / f"{digest_key}.json"
        auth_file.write_text(json.dumps({
            "approved": True, "authority_id": "human-cli", "expires_at": "2999-01-01T00:00:00Z",
            digest_key: digest_val,
        }))
        host = AuthorizedDocumentsHost(demo.TOOLS)
        _, prop = gd.step(host=host)
        _, sub = gd.step("--confirm", prop["proposal_sha256"], "--live", authorization=auth_file, host=host)
        assert sub["status"] == "submitted", sub
        j = Journal(gd.db_path)
        assert j.get(sub["operation_id"])["authority_id"] == "human-cli"
        ev = json.loads(next(e["detail"] for e in j.events(sub["operation_id"]) if e["kind"] == "guided_basis"))
        assert ev["authorization"] == {"authority_id": "human-cli", digest_key: digest_val}


# --- R95-03 · Qualified reading carries exact origin, scope, multi-claims, and null for unproven effects ----------

def test_r95_03_qualified_reading_preserves_effect_scope_multi_claims_and_unproven():
    from sawe import planning_basis
    from test_planning import HUMAN, LAMP, lamp_catalog

    proposal_next = {"label": "switch_on", "kind": "action", "transition": "switch_on", "stage": "switch_on",
                     "capability": "switch", "snapshot": {"rev": "r1"}}
    told = {
        "domain": "synthetic-lamp",
        "work_unit": "lamp-1",
        "snapshot": {"rev": "r1"},
        "coverage": {"complete": True, "gaps": []},
        "sources": [
            {"id": "s1", "kind": "acquisition", "revision": "r1", "scope": "lamp-1", "current": True},
            {"id": "s2", "kind": "journal", "revision": "j1", "scope": "lamp-1", "current": True},
            {"id": "other_src", "kind": "artifact", "revision": "o1", "scope": "OUTRA", "current": True},
        ],
        "operations": [
            {"id": "op_done", "attempt": 1, "state": "committed"},
            {"id": "op_unproven", "attempt": 1, "state": "committed"},
        ],
        "facts": {
            # Two claims from different sources (one observed, one proven effect)
            "plugged": [
                {"value": True, "origin": "observed", "evidence": [{"source": "s1", "revision": "r1"}]},
                {"value": True, "origin": "effect", "evidence": [{"source": "s2", "revision": "j1"}],
                 "effect": {"operation": "op_done", "attempt": 1, "verdict": "proven"}},
            ],
            # Single proven effect claim
            "inspected": [
                {"value": True, "origin": "effect", "evidence": [{"source": "s2", "revision": "j1"}],
                 "effect": {"operation": "op_done", "attempt": 1, "verdict": "proven"}},
            ],
            "broken": [
                {"value": False, "origin": "observed", "evidence": [{"source": "s1", "revision": "r1"}]},
            ],
            # Unproven effect claim: value must enter qualified_reading as None, never True
            "lit": [
                {"value": True, "origin": "effect", "evidence": [{"source": "s2", "revision": "j1"}],
                 "effect": {"operation": "op_unproven", "attempt": 1, "verdict": "unproven"}},
                {"value": False, "origin": "observed", "evidence": [{"source": "s1", "revision": "r1"}]},
            ],
            "conflicting_operation_pending": [
                {"value": False, "origin": "observed", "evidence": [{"source": "s2", "revision": "j1"}]},
            ],
            "operation_outcome_unproven": [
                {"value": False, "origin": "observed", "evidence": [{"source": "s2", "revision": "j1"}]},
            ],
        },
    }

    caps = {"plug_in", "switch", "look", "replace"}
    # Default observed() omits qualified_reading (G1-15)
    plain = planning_basis.observed(lamp_catalog(), LAMP, told, proposal_next, capabilities=caps, human=HUMAN, goal="lit")
    assert plain["status"] == "plan_found" and "qualified_reading" not in plain

    # Opt-in include_qualified=True carries exact qualified reading
    with_q = planning_basis.observed(lamp_catalog(), LAMP, told, proposal_next, capabilities=caps, human=HUMAN,
                                     goal="lit", include_qualified=True)
    assert with_q["status"] == "plan_found"
    with_q["domain"], with_q["work_unit"] = "synthetic-lamp", "lamp-1"
    with_q["action_bindings_sha256"] = "c" * 64
    prop = guided.proposal(with_q, "switch", {"snapshot": {"rev": "r1"}})
    basis = prop["basis"]

    # Source with scope "OUTRA" preserved verbatim (not overwritten with work_unit)
    by_src = {s["id"]: s for s in basis["sources"]}
    assert by_src["other_src"] == {"id": "other_src", "kind": "artifact", "revision": "o1", "scope": "OUTRA"}
    assert by_src["s1"]["scope"] == "lamp-1"

    # Fact with origin="effect" preserved as "effect"
    assert basis["facts"]["inspected"] == [
        {"value": True, "origin": "effect", "evidence": [{"source": "s2", "revision": "j1"}]}
    ]

    # Fact with two claims from different sources keeps both claims unmerged
    assert basis["facts"]["plugged"] == [
        {"value": True, "origin": "observed", "evidence": [{"source": "s1", "revision": "r1"}]},
        {"value": True, "origin": "effect", "evidence": [{"source": "s2", "revision": "j1"}]},
    ]

    # Unproven effect enters with value: None (never True), while the observed claim keeps False
    assert basis["facts"]["lit"] == [
        {"value": None, "origin": "effect", "evidence": [{"source": "s2", "revision": "j1"}]},
        {"value": False, "origin": "observed", "evidence": [{"source": "s1", "revision": "r1"}]},
    ]


def test_r95_03_guided_refuses_missing_origin_scope_or_unknown_source():
    base_answer = {
        "domain": "d", "work_unit": "u", "catalog": {"id": "c", "version": 1}, "goal": {"name": "g"},
        "action_bindings_sha256": "a" * 64, "snapshot": {"rev": "r1"},
        "steps": [{"action": "a", "capability": "cap"}],
        "qualified_reading": {
            "sources": [{"id": "s1", "kind": "artifact", "revision": "r1", "scope": "u"}],
            "facts": {"f": [{"value": True, "origin": "observed", "evidence": [{"source": "s1", "revision": "r1"}]}]},
        },
    }
    assert guided.proposal(base_answer, "cap", {})["basis"]["sources"][0]["scope"] == "u"

    # Missing qualified_reading altogether (even if observation_basis exists) -> ValueError
    no_q = {k: v for k, v in base_answer.items() if k != "qualified_reading"}
    no_q["observation_basis"] = {"sources": [], "facts": {}}
    with pytest.raises(ValueError, match="qualified_reading"):
        guided.proposal(no_q, "cap", {})

    # Missing scope on source -> ValueError
    no_scope = copy.deepcopy(base_answer)
    del no_scope["qualified_reading"]["sources"][0]["scope"]
    with pytest.raises(ValueError, match="scope"):
        guided.proposal(no_scope, "cap", {})

    # Missing origin on claim -> ValueError
    no_origin = copy.deepcopy(base_answer)
    del no_origin["qualified_reading"]["facts"]["f"][0]["origin"]
    with pytest.raises(ValueError, match="origin"):
        guided.proposal(no_origin, "cap", {})

    # Evidence citing an unknown source -> ValueError (never silently dropped)
    bad_src = copy.deepcopy(base_answer)
    bad_src["qualified_reading"]["facts"]["f"][0]["evidence"] = [{"source": "ghost", "revision": "r1"}]
    with pytest.raises(ValueError, match="unknown source"):
        guided.proposal(bad_src, "cap", {})

    # Evidence citing a mismatched revision -> ValueError
    bad_rev = copy.deepcopy(base_answer)
    bad_rev["qualified_reading"]["facts"]["f"][0]["evidence"] = [{"source": "s1", "revision": "wrong"}]
    with pytest.raises(ValueError, match="revision mismatch"):
        guided.proposal(bad_rev, "cap", {})


# --- R95-04 · Blocked/refused responses include operations and offered commands -----------------------------------

def test_r95_04_blocked_and_refused_report_operations_and_offered_commands(tmp_path, capsys):
    needs_opa()
    # 1. Documents domain (offers operation track; does NOT offer reconcile or operation recover)
    gd = GuidedDocs(tmp_path / "docs_sub", capsys)
    _, prop = gd.step()
    _, sub = gd.step("--confirm", prop["proposal_sha256"], "--live")
    op_sub = sub["operation_id"]

    _, blk_sub = gd.step(code=0)
    assert blk_sub["status"] == "blocked"
    assert blk_sub["operations"] == [{"operation_id": op_sub, "state": "submitted", "commands": ["operation track"]}]
    _, ref_sub = gd.step("--confirm", prop["proposal_sha256"], "--live", code=2)
    assert ref_sub["status"] == "refused"
    assert ref_sub["operations"] == [{"operation_id": op_sub, "state": "submitted", "commands": ["operation track"]}]

    # Mark operation uncertain in documents -> still NO operation recover (not offered by DocumentsHost)
    Journal(gd.db_path).mark(op_sub, "uncertain", detail="lost receipt")
    _, blk_unc = gd.step(code=0)
    assert blk_unc["status"] == "blocked"
    assert blk_unc["operations"] == [{"operation_id": op_sub, "state": "uncertain", "commands": ["operation track"]}]
    assert "operation recover" not in blk_unc["operations"][0]["commands"]

    # 2. Composition offering track, reconcile and recover -> recover appears ONLY for uncertain
    class RecoverableDocsHost(demo.DocumentsHost):
        def reconcile(self, journal):
            return []

        def recover(self, journal, profile, record, dispatch, reason, authorization, **kw):
            return {}

    gd_rec = GuidedDocs(tmp_path / "docs_rec", capsys)
    rec_host = RecoverableDocsHost(demo.TOOLS)
    _, prop_r = gd_rec.step(host=rec_host)
    _, sub_r = gd_rec.step("--confirm", prop_r["proposal_sha256"], "--live", host=rec_host)
    op_r = sub_r["operation_id"]

    _, blk_r_sub = gd_rec.step(code=0, host=rec_host)
    assert blk_r_sub["operations"] == [
        {"operation_id": op_r, "state": "submitted", "commands": ["operation track", "reconcile"]}
    ]

    Journal(gd_rec.db_path).mark(op_r, "uncertain", detail="lost receipt")
    _, blk_r_unc = gd_rec.step(code=0, host=rec_host)
    assert blk_r_unc["operations"] == [
        {"operation_id": op_r, "state": "uncertain", "commands": ["operation track", "reconcile", "operation recover"]}
    ]


# --- R95-05 · Every proposal field affects proposal_sha256 & 256 KiB enforced in both guided.basis and reserve ----

def test_r95_05_every_proposal_field_changes_digest_and_both_256k_checks(tmp_path, capsys):
    gd = GuidedDocs(tmp_path, capsys)
    _, res = gd.step()
    p0 = res["proposal"]
    d0 = res["proposal_sha256"]

    # Mutate every single top-level and nested field of proposal, one at a time
    variants = []
    for label, mutate in (
        ("schema", lambda p: p.__setitem__("schema", "sawe.guided-proposal@999")),
        ("work_unit.domain", lambda p: p["work_unit"].__setitem__("domain", "other-domain")),
        ("work_unit.id", lambda p: p["work_unit"].__setitem__("id", "other-unit")),
        ("goal", lambda p: p.__setitem__("goal", "other-goal")),
        ("catalog", lambda p: p.__setitem__("catalog", "documents.planning@99")),
        ("action_bindings_sha256", lambda p: p.__setitem__("action_bindings_sha256", "0" * 64)),
        ("action", lambda p: p.__setitem__("action", "other_action")),
        ("capability", lambda p: p.__setitem__("capability", "other_capability")),
        ("purpose", lambda p: p.__setitem__("purpose", "some_purpose")),
        ("target", lambda p: p.__setitem__("target", "other-target")),
        ("parameters", lambda p: p["parameters"]["snapshot"].__setitem__("source", "other-rev")),
        ("basis.facts", lambda p: p["basis"]["facts"]["source_available"][0].__setitem__("value", False)),
        ("basis.sources", lambda p: p["basis"]["sources"][0].__setitem__("revision", "other-rev")),
        ("basis.snapshot", lambda p: p["basis"]["snapshot"].__setitem__("source", "other-rev")),
    ):
        copy_p = copy.deepcopy(p0)
        mutate(copy_p)
        d = guided.proposal_sha256(copy_p)
        assert d != d0, f"mutating {label} did not change proposal_sha256"
        variants.append(d)
    assert len(set(variants)) == len(variants)

    # Also verify guided.proposal itself forwards catalog and action_bindings_sha256 from answer into the digest
    ans = {
        "domain": "d", "work_unit": "u", "catalog": {"id": "cat", "version": 1}, "goal": {"name": "g"},
        "action_bindings_sha256": "a" * 64, "snapshot": {"r": "1"},
        "steps": [{"action": "a", "capability": "c"}],
        "qualified_reading": {
            "sources": [{"id": "s", "kind": "artifact", "revision": "1", "scope": "u"}],
            "facts": {"f": [{"value": True, "origin": "observed", "evidence": [{"source": "s", "revision": "1"}]}]},
        },
        "model": {"ir": "sawe.planning-ir@1", "domain_sha256": "1" * 64, "problem_sha256": "2" * 64,
                  "domain": {}, "problem": {}},
        "action_bindings": [], "binding_rules": {"rules": {"sawe.binding": 1}, "digest": "d" * 64},
    }
    base_prop = guided.proposal(ans, "c", {"snapshot": {"r": "1"}})
    base_dig = guided.proposal_sha256(base_prop)
    ans_cat = copy.deepcopy(ans); ans_cat["catalog"]["version"] = 2
    ans_bind = copy.deepcopy(ans); ans_bind["action_bindings_sha256"] = "b" * 64
    assert guided.proposal_sha256(guided.proposal(ans_cat, "c", {"snapshot": {"r": "1"}})) != base_dig
    assert guided.proposal_sha256(guided.proposal(ans_bind, "c", {"snapshot": {"r": "1"}})) != base_dig

    # 256 KiB limit enforced in guided.basis() directly (not only in Journal.reserve)
    big_ans = copy.deepcopy(ans)
    big_ans["model"]["domain"] = {"pad": "x" * (guided.MAX_BASIS_BYTES + 1024)}
    with pytest.raises(ValueError, match="exceeds"):
        guided.basis(prop=base_prop, answer=big_ans, proposal_digest=base_dig)

    # And also enforced in Journal.reserve() directly before reserving
    db = tmp_path / "limit.db"
    with pytest.raises(JournalError, match="exceeds"):
        Journal(db).reserve(
            operation_key="too-big", capability="c", target="u",
            basis={"schema": "sawe.guided-basis@1", "blob": "x" * (guided.MAX_BASIS_BYTES + 1024), "authorization": None},
        )
    assert _counts(db) == (0, 0)
