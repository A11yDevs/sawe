"""Public surface 1.0.0 contract tests (SP-01 to SP-15, #91 / V1-01).

Fixes the enumerated commands, options, exit codes, JSON fields, closed value lists,
step reasons and minimal Python composition contract against
``tests/fixtures/public_surface/surface-1.json`` and ``docs/architecture/public-surface.md``.
Everything runs in temporary directories with simulated Orca/GitHub; nothing launches live
workers or touches XDG state.
"""
from __future__ import annotations

import argparse
import inspect
import json
import re
import shutil
from pathlib import Path
from typing import Any, Mapping

import pytest

import public_surface as S
from acp_fixtures import H1, H2, PR, REPO, considers, finding, proposal, responds_to, supersedes
from sawe import cli, guided, journal, managed, planning, planning_ir
from sawe.cli import Context, _parser, main
from sawe.composition import Composition, CompositionError, Extension, Runtime
from sawe.engine import Action, Capability
from sawe.guided import Blocked
from sawe.profile import ProjectProfile
from sawe_orca import dispatch_pilot, grants, reconciliation
from sawe_orca.dispatch_pilot import DispatchPilotExtension, GuidedRuntime, guided_main, pilot_runtime
from sawe_orca.opencode import OpenCode
from sawe_orca.orca import OrcaError
from sawe_orca.pi import Pi
from sawe_orca.runtime import OrcaRuntime, recovery_material
from test_dispatch_contracts_and_pilot import AGENT, SELECTOR, TARGET, TASK, architect, material
from test_documents import demo, needs_opa
from test_managed import ISSUE, MODEL
from test_software_guided_step import CORRECT, GuidedYard, blocking, corrected, verdict

ROOT = Path(__file__).resolve().parents[1]
SURFACE_PATH = ROOT / "tests/fixtures/public_surface/surface-1.json"
PAGE_PATH = ROOT / "docs/architecture/public-surface.md"
TABLE = json.loads(SURFACE_PATH.read_text(encoding="utf-8"))

REQUIRED_RUNTIME = ("domain", "capabilities", "capability")
OPTIONAL_RUNTIME = (
    "attestations",
    "options",
    "parameters",
    "record",
    "status",
    "reconcile",
    "next",
    "context",
    "compact",
    "register",
    "associate",
    "track",
    "close",
    "recover",
    "settling",
    "not_started",
    "undelivered",
    "unanswered",
    "plan",
    "guided_parameters",
    "guided_operations",
    "doctor",
    "supports_dry_run",
    "supports_bindings",
    "supports_guided",
)


def _between(text: str, start: str, end: str) -> str:
    assert start in text and end in text, (start, end)
    return text.split(start, 1)[1].split(end, 1)[0].strip()


def _copy_documents(tmp_path: Path, *, planning_catalog: str = "documents.planning@1") -> Path:
    dest = tmp_path / "docs_cfg"
    shutil.copytree(ROOT / "examples/documents", dest, ignore=shutil.ignore_patterns("__pycache__"))
    p = dest / "profiles/documents.json"
    data = json.loads(p.read_text(encoding="utf-8"))
    if planning_catalog:
        data["config"]["planning"] = planning_catalog
    p.write_text(json.dumps(data), encoding="utf-8")
    return dest


def _grant_file(path: Path, body: Mapping[str, Any]) -> Path:
    path.write_text(json.dumps(body, sort_keys=True), encoding="utf-8")
    return path


class _DocsRunner:
    def __init__(self, tmp_path: Path, capsys, *, planning_catalog: str = "documents.planning@1"):
        self.root = tmp_path
        self.cfg = _copy_documents(tmp_path, planning_catalog=planning_catalog)
        self.state = tmp_path / "state"
        self.capsys = capsys

    def run(
        self,
        command: str,
        *argv: str,
        runtimes=None,
        extensions=None,
        authorization: Path | None = None,
        expect_code: int | tuple[int, ...] | None = None,
    ) -> tuple[int, dict[str, Any], str]:
        prefix = ["--config-dir", str(self.cfg), "--state-dir", str(self.state)]
        if authorization is not None:
            prefix += ["--authorization", str(authorization)]
        full = [*prefix, *command.split(), *argv]
        rts = [demo.DocumentsHost()] if runtimes is None else runtimes
        exts = [demo.DocumentCommands()] if extensions is None else extensions
        try:
            code = main(full, runtimes=rts, extensions=exts)
        except SystemExit as exc:
            code = exc.code
        captured = self.capsys.readouterr()
        answer = json.loads(captured.out)
        if expect_code is not None:
            allowed = expect_code if isinstance(expect_code, tuple) else (expect_code,)
            assert code in allowed, (command, argv, code, answer)
        return code, answer, captured.err


def _sw_cli(yard: GuidedYard, *args: str, authorization: Path | None = None) -> tuple[int, dict[str, Any]]:
    yard.host.save_pi()
    rt = OrcaRuntime(
        **yard.transports(),
        validator=yard.validate,
        runtimes={"opencode": OpenCode(runner=yard.host.opencode), "pi": Pi(yard.host.pi)},
    )
    prefix = ["--config-dir", str(yard.path), "--state-dir", str(yard.path / "state")]
    if authorization is not None:
        prefix += ["--authorization", str(authorization)]
    try:
        code = main([*prefix, *args], runtimes=[rt])
    except SystemExit as exc:
        code = exc.code
    out = yard.capsys.readouterr().out
    return code, json.loads(out)


def _sw_yard(tmp_path: Path, capsys, *, planning_catalog: str = "dev.review-cycle@2") -> GuidedYard:
    d = architect(GuidedYard(tmp_path, capsys))
    d.with_config(planning=planning_catalog)
    d.grant.write_text("{}", encoding="utf-8")
    d.journal
    return d


# --- SP-01 · Page tables match surface-1.json in both directions -----------------------------------------------

def test_sp01_page_tables_match_json():
    page = PAGE_PATH.read_text(encoding="utf-8")
    assert "Válida a partir da 1.0.0" in page
    assert "ainda não foi lançada" not in page
    assert "decidida pelo mantenedor em 22/12/2026" in page
    assert "ratificadas pelo mantenedor no merge da #99 (22/12/2026)" in page
    assert "proposta |" not in page and "**propostas**" not in page
    for d in ("D-SP-1", "D-SP-2", "D-SP-3", "D-SP-4", "D-SP-5", "D-SP-6", "D-SP-7", "D-SP-8"):
        assert d in page
    assert _between(page, "<!-- public-surface:commands:start -->", "<!-- public-surface:commands:end -->") == S.render_commands(TABLE)
    assert _between(page, "<!-- public-surface:fields:start -->", "<!-- public-surface:fields:end -->") == S.render_fields(TABLE)


# --- SP-02 & SP-03 · Every table row and every item list exercised through main -------------------------------

@needs_opa
def test_sp02_sp03_every_table_row_and_item_list_exercised_through_main(tmp_path, capsys):
    covered_rows: set[tuple[str, str]] = set()
    covered_sw_rows: set[tuple[str, str]] = set()
    non_empty_lists: set[str] = set()
    optional_item_keys: set[str] = set()
    saw_error = False

    def record(command: str, answer: dict[str, Any], code: int, argv: tuple[str, ...] = (), *,
               software: bool = False, allow_error: bool = False):
        nonlocal saw_error
        assert S.problems(TABLE, command, answer, code, argv, software=software) == [], (command, argv, code, answer)
        if answer.get("status") == "error":
            assert allow_error, (command, argv, code, answer)
            saw_error = True
            return
        rows = S.matching_rows(TABLE, command, answer, code, argv)
        assert rows, (command, code, answer)
        for row in rows:
            key = (command, row["name"])
            covered_rows.add(key)
            if software and row.get("software"):
                covered_sw_rows.add(key)
        for list_name in ("pending", "steps", "operations", "events", "checks", "observations"):
            items = answer.get(list_name)
            if isinstance(items, list) and len(items) >= 1:
                non_empty_lists.add(list_name)
        for op in answer.get("operations") or ():
            if isinstance(op, dict):
                if "awaits" in op:
                    optional_item_keys.add("awaits")
                if "worker" in op:
                    optional_item_keys.add("worker")
                if "publication" in op:
                    optional_item_keys.add("publication")

    # 1. Documents domain through main(): domain/profile/next/context/check/dispatch/plan/model verify/step/track/show/status/doctor/reconcile
    docs = _DocsRunner(tmp_path / "docs", capsys)
    P = ("report", "--profile", "documents")

    for cmd, args in (
        ("domain list", ()),
        ("domain show", ("documents-demo",)),
        ("profile list", ()),
        ("profile show", ("documents",)),
        ("next", P),
        ("next", (*P, "--compact")),
        ("context", P),
        ("context", (*P, "--compact")),
        ("doctor", ()),
    ):
        c, ans, _ = docs.run(cmd, *args)
        record(cmd, ans, c, args)

    # Error row
    c, ans, _ = docs.run("domain show", "no-such-domain", expect_code=1)
    record("domain show", ans, c, ("no-such-domain",), allow_error=True)

    # check observed (0) and denied (2)
    c, ans, _ = docs.run("check", *P, "--capability", "extract_structure", expect_code=0)
    record("check", ans, c, (*P, "--capability", "extract_structure"))
    c, ans, _ = docs.run("check", *P, "--capability", "export_document", expect_code=2)
    record("check", ans, c, (*P, "--capability", "export_document"))

    # dispatch observed (0) and denied (2)
    c, ans, _ = docs.run("dispatch", *P, "--capability", "extract_structure", expect_code=0)
    record("dispatch", ans, c, (*P, "--capability", "extract_structure"))
    c, ans, _ = docs.run("dispatch", *P, "--capability", "export_document", expect_code=2)
    record("dispatch", ans, c, (*P, "--capability", "export_document"))

    # plan with --ir --bindings --pddl (non-empty steps[]), and model verify (0 and 1)
    plan_args = (*P, "--goal", "validated", "--ir", "--bindings", "--pddl")
    c, plan_ans, _ = docs.run("plan", *plan_args, expect_code=0)
    record("plan", plan_ans, c, plan_args)
    plan_file = tmp_path / "plan.json"
    plan_file.write_text(json.dumps(plan_ans), encoding="utf-8")
    c, ans, _ = docs.run("model verify", str(plan_file), expect_code=0)
    record("model verify", ans, c, (str(plan_file),))
    bad_file = tmp_path / "bad.json"
    bad_file.write_text("{}", encoding="utf-8")
    c, ans, _ = docs.run("model verify", str(bad_file), expect_code=1)
    record("model verify", ans, c, (str(bad_file),))

    # step proposed (0), refused (2), submitted (0), blocked with operations (0), status (non-empty pending[]), show (non-empty events[]), track
    c, step_prop, _ = docs.run("step", *P, "--goal", "validated", expect_code=0)
    record("step", step_prop, c, (*P, "--goal", "validated"))
    c, step_ref, _ = docs.run("step", *P, "--goal", "validated", "--confirm", "0" * 64, "--live", expect_code=2)
    record("step", step_ref, c, (*P, "--goal", "validated", "--confirm", "0" * 64, "--live"))
    c, step_sub, _ = docs.run("step", *P, "--goal", "validated", "--confirm", step_prop["proposal_sha256"], "--live", expect_code=0)
    record("step", step_sub, c, (*P, "--goal", "validated", "--confirm", step_prop["proposal_sha256"], "--live"))
    op_id = step_sub["operation_id"]

    c, step_blk, _ = docs.run("step", *P, "--goal", "validated", expect_code=0)
    record("step", step_blk, c, (*P, "--goal", "validated"))
    c, st_ans, _ = docs.run("status", expect_code=0)
    record("status", st_ans, c)
    c, show_ans, _ = docs.run("operation show", op_id, expect_code=0)
    record("operation show", show_ans, c, (op_id,))
    c, trk_ans, _ = docs.run("operation track", op_id, "--profile", "documents", expect_code=0)
    record("operation track", trk_ans, c, (op_id, "--profile", "documents"))

    # dispatch --live submitted (0) for validate_structure -> track -> step goal_satisfied (0)
    c, disp_sub, _ = docs.run("dispatch", *P, "--capability", "validate_structure", "--live", expect_code=0)
    record("dispatch", disp_sub, c, (*P, "--capability", "validate_structure", "--live"))
    _, st_after, _ = docs.run("status", expect_code=0)
    val_op = st_after["pending"][-1]["operation_id"]
    c, trk2, _ = docs.run("operation track", val_op, "--profile", "documents", expect_code=0)
    record("operation track", trk2, c, (val_op, "--profile", "documents"))
    c, step_sat, _ = docs.run("step", *P, "--goal", "validated", expect_code=0)
    record("step", step_sat, c, (*P, "--goal", "validated"))

    # 2. Software domain through main() and guided_main(): software fields, register, associate, close, recover (0 & 1), reconcile (observations[]), step denied & operations[].awaits/worker
    sw = _sw_yard(tmp_path / "sw1", capsys, planning_catalog="dev.review-cycle@2")
    blocking(sw)
    for cmd, args in (
        ("next", (TARGET, "--profile", "p")),
        ("next", (TARGET, "--profile", "p", "--compact")),
        ("context", (TARGET, "--profile", "p")),
        ("plan", (TARGET, "--profile", "p", "--bindings", "--ir")),
    ):
        c, ans = _sw_cli(sw, *cmd.split(), *args)
        record(cmd, ans, c, args, software=True)

    # operation register + associate + reconcile (non-empty observations[]) + close
    disp_ext = sw.host.dispatch(1, "developer")
    reg_args = (f"{REPO}#{ISSUE}", "--profile", "p", "--dispatch", disp_ext, "--purpose", "implementation")
    c, reg_ans = _sw_cli(sw, "operation", "register", *reg_args)
    record("operation register", reg_ans, c, reg_args, software=True)
    ext_op = reg_ans["operation_id"]

    assoc_args = (ext_op, "--profile", "p", "--pr", str(PR))
    c, assoc_ans = _sw_cli(sw, "operation", "associate", *assoc_args)
    record("operation associate", assoc_ans, c, assoc_args, software=True)

    c, rec_dry = _sw_cli(sw, "reconcile", "--dry-run")
    record("reconcile", rec_dry, c, ("--dry-run",), software=True)
    sw.host.finish(disp_ext)
    c, rec_live = _sw_cli(sw, "reconcile")
    record("reconcile", rec_live, c, (), software=True)

    # operation recover (code 1 on non-uncertain operation)
    c, rec_not = _sw_cli(sw, "operation", "recover", ext_op, "--profile", "p")
    record("operation recover", rec_not, c, (ext_op, "--profile", "p"), software=True)

    # operation close (code 0)
    from sawe.authorization import parameters_digest
    run_info = json.loads(sw.journal.get(ext_op)["expectation"])["execution"]
    close_grant = _grant_file(
        sw.path / "close_grant.json",
        {
            "approved": True,
            "authority_id": "human-sp",
            "expires_at": "2999-01-01T00:00:00Z",
            "profile": "p",
            "target": f"{REPO}#{ISSUE}",
            "capabilities": ["abandon_operation"],
            "parameters_digest": parameters_digest(
                {
                    "repository": REPO,
                    "issue": ISSUE,
                    "task_id": run_info["task"],
                    "worktree": f"id:{run_info['worktree']}",
                    "agent": run_info["runtime"]["launched"],
                    "model": run_info["model"]["launched"],
                }
            ),
        },
    )
    c, close_ans = _sw_cli(sw, "operation", "close", ext_op, "--profile", "p", "--reason", "done", authorization=close_grant)
    record("operation close", close_ans, c, (ext_op, "--profile", "p", "--reason", "done"), software=True)

    # operation recover (code 0: list, would_recover, recover) on an uncertain operation
    sw_unc = _sw_yard(tmp_path / "sw_unc", capsys, planning_catalog="dev.review-cycle@2")
    blocking(sw_unc)
    real_orca = sw_unc.orca

    def _lost(args):
        res = real_orca(args)
        if args[1:3] == ["orchestration", "worker-start"]:
            raise OrcaError("timeout")
        return res

    _, prop_unc = sw_unc.step(*CORRECT)
    sw_unc.serves = "developer"
    sw_unc.authorize("dispatch_developer", asked=material("correction", findings=prop_unc["proposal"]["parameters"]["findings"]))
    sw_unc.orca = _lost
    try:
        sw_unc.step("--confirm", prop_unc["proposal_sha256"], "--live", *CORRECT)
    finally:
        del sw_unc.orca
    unc_op = _sw_cli(sw_unc, "status")[1]["pending"][0]["operation_id"]
    unc_disp = list(sw_unc.host.workers)[-1]
    c, r_list = _sw_cli(sw_unc, "operation", "recover", unc_op, "--profile", "p")
    record("operation recover", r_list, c, (unc_op, "--profile", "p"), software=True)

    from sawe.authorization import parameters_digest
    from sawe_orca.orca import Orca

    rec_worker = Orca(runner=sw_unc.orca).worker(unc_disp)
    rec_grant = _grant_file(
        sw_unc.path / "rec_grant.json",
        {
            "approved": True,
            "authority_id": "human-sp",
            "expires_at": "2999-01-01T00:00:00Z",
            "profile": "p",
            "target": TARGET,
            "capabilities": ["recover_receipt"],
            "parameters_digest": parameters_digest(recovery_material(sw_unc.journal.get(unc_op), rec_worker)),
        },
    )
    c, r_would = _sw_cli(
        sw_unc, "operation", "recover", unc_op, "--profile", "p", "--dispatch", unc_disp, "--reason", "matched", "--dry-run",
        authorization=rec_grant,
    )
    record("operation recover", r_would, c, (unc_op, "--profile", "p", "--dispatch", unc_disp, "--reason", "matched", "--dry-run"), software=True)
    c, r_done = _sw_cli(
        sw_unc, "operation", "recover", unc_op, "--profile", "p", "--dispatch", unc_disp, "--reason", "matched",
        authorization=rec_grant,
    )
    record("operation recover", r_done, c, (unc_op, "--profile", "p", "--dispatch", unc_disp, "--reason", "matched"), software=True)

    # operation recover --not-started (code 1: too early; code 0: would_settle, not_started), of a start that Orca refused
    sw_not = _sw_yard(tmp_path / "sw_not", capsys, planning_catalog="dev.review-cycle@2")
    blocking(sw_not)
    answers_orca = sw_not.orca

    def _refused(args):
        if args[1:3] == ["orchestration", "worker-start"]:
            raise OrcaError("consumer_fenced")
        if args[1:3] == ["orchestration", "dispatch-show"]:
            return {"ok": True, "result": {"dispatch": None}}
        return answers_orca(args)

    _, prop_not = sw_not.step(*CORRECT)
    sw_not.serves = "developer"
    sw_not.authorize("dispatch_developer", asked=material("correction", findings=prop_not["proposal"]["parameters"]["findings"]))
    sw_not.orca = _refused
    try:
        c, lost = sw_not.step("--confirm", prop_not["proposal_sha256"], "--live", *CORRECT)
        record("step", lost, c, allow_error=True)
        not_op = _sw_cli(sw_not, "status")[1]["pending"][0]["operation_id"]
        asked = (not_op, "--profile", "p", "--not-started", "--reason", "Orca refused it")
        settle_grant = _grant_file(sw_not.path / "settle_grant.json", {
            "approved": True, "authority_id": "human-sp", "expires_at": "2999-01-01T00:00:00Z", "profile": "p", "target": TARGET,
            "capabilities": ["settle_not_started"], "parameters_digest": parameters_digest(
                {"operation": not_op, "attempt": sw_not.journal.attempts(not_op)[-1]["attempt_id"]})})
        for kind, extra in (("abstain", ()), ("would_settle", ("--dry-run",)), ("not_started", ())):
            c, r_not = _sw_cli(sw_not, "operation", "recover", *asked, *extra, authorization=settle_grant)
            assert r_not["kind"] == kind
            record("operation recover", r_not, c, (*asked, *extra), software=True)
            with sw_not.journal.transaction() as connection:  # as if the attempt had been made long ago
                connection.execute("update events set at = at - 1000")
        # operation close --undelivered (code 1: nothing of it is left to give up)
        given = (not_op, "--profile", "p", "--undelivered", "d1", "--reason", "Orca refused it")
        c, r_kept = _sw_cli(sw_not, "operation", "close", *given)
        assert (c, r_kept["code"]) == (1, "terminal")
        record("operation close", r_kept, c, given, software=True)
        # operation close --unanswered (code 1: it already ended, which is told as an error)
        given = (not_op, "--profile", "p", "--unanswered", "call_x", "--reason", "nobody answered it")
        c, r_kept = _sw_cli(sw_not, "operation", "close", *given)
        assert (c, r_kept["status"]) == (1, "error")
        record("operation close", r_kept, c, given, allow_error=True, software=True)
    finally:
        del sw_not.orca

    # Software guided step: denied (code 2), submitted (0), blocked with awaits + worker (0), goal_satisfied (0)
    sw_step = _sw_yard(tmp_path / "sw_step", capsys, planning_catalog="dev.review-cycle@2")
    corrected(sw_step)
    _, p_sw = sw_step.step()
    record("step", p_sw, 0, (), software=True)
    # denied with empty grant
    sw_step.grant.write_text("{}", encoding="utf-8")
    c_den, o_den = sw_step.step("--confirm", p_sw["proposal_sha256"], "--live")
    record("step", o_den, c_den, ("--confirm", p_sw["proposal_sha256"], "--live"), software=True)
    # authorized submit -> blocked with worker="succeeded" and awaits="publication"
    sw_step.grant_reassessment()
    c_sub, o_sub = sw_step.step("--confirm", p_sw["proposal_sha256"], "--live")
    record("step", o_sub, c_sub, ("--confirm", p_sw["proposal_sha256"], "--live"), software=True)
    sw_step.host.finish(o_sub["receipt"]["dispatchId"], "succeeded", "exited")
    c_blk, o_blk = sw_step.step()
    record("step", o_blk, c_blk, (), software=True)
    # publish + track -> goal_satisfied
    assert sw_step.publish(o_sub["receipt"]["dispatchId"], verdict(sw_step))[0] == 0
    assert sw_step.track(o_sub["receipt"]["dispatchId"])["state"] == "committed"
    c_sat, o_sat = sw_step.step()
    record("step", o_sat, c_sat, (), software=True)

    # SP-02 self-enforcing coverage check: EVERY row in surface-1.json MUST be covered!
    expected_rows = {(cmd, row["name"]) for cmd, spec in TABLE["commands"].items() for row in spec["answers"]}
    expected_sw_rows = {
        (cmd, row["name"]) for cmd, spec in TABLE["commands"].items() for row in spec["answers"] if row.get("software")
    }
    assert covered_rows == expected_rows, f"uncovered rows: {expected_rows - covered_rows}"
    assert covered_sw_rows == expected_sw_rows, f"uncovered software rows: {expected_sw_rows - covered_sw_rows}"
    assert saw_error

    # SP-03: every enumerated list field had >= 1 real item (empty list never proves fields)
    assert {"pending", "steps", "operations", "events", "checks", "observations"} <= non_empty_lists
    assert {"awaits", "worker", "publication"} <= optional_item_keys


# --- SP-04 · Closed value lists match authoritative code constants --------------------------------------------

def test_sp04_closed_value_lists_match_code_constants():
    def _values(command: str, row_name: str, field: str, *, software: bool = False) -> list[str]:
        row = next(r for r in TABLE["commands"][command]["answers"] if r["name"] == row_name)
        group = row["software"] if software else row["fields"]
        return list(group[field]["values"])

    # Operation states == journal.STATES everywhere they appear
    for cmd, row_name, field, sw in (
        ("operation register", "answer", "state", False),
        ("operation track", "answer", "state", False),
        ("operation show", "answer", "state", False),
        ("operation close", "answer", "state", False),
        ("reconcile", "answer", "observations[].state", True),
        ("step", "with operations", "operations[].state", False),
    ):
        assert _values(cmd, row_name, field, software=sw) == list(journal.STATES), (cmd, field)

    # status pending[].state == journal.ACTIVE
    assert _values("status", "answer", "pending[].state") == list(journal.ACTIVE)

    # plan status and step plan_status == planning.STATUSES
    assert _values("plan", "answer", "status") == list(planning.STATUSES)
    assert _values("step", "blocked", "plan_status") == list(planning.STATUSES)

    # model verify statuses match planning_ir.M_ROWS exactly
    m_statuses = {row[2] for row in planning_ir.M_ROWS}
    verified_vals = set(_values("model verify", "verified", "status"))
    other_vals = set(_values("model verify", "not verified", "status"))
    assert verified_vals == {"verified"} and (verified_vals | other_vals) == m_statuses

    # step proposal.schema == guided.PROPOSAL_SCHEMA
    for row_name in ("proposed", "submitted", "denied"):
        assert _values("step", row_name, "proposal.schema") == [guided.PROPOSAL_SCHEMA]

    # operation track observation objective statuses match managed constants
    assert set(_values("operation track", "answer", "observation.objective.status")) == {
        managed.PROVEN,
        managed.UNMET,
        managed.UNPROVEN,
        managed.PENDING,
    }

    # operations[].worker matches {"running", *reconciliation.ENDED, "unknown"}
    assert set(_values("step", "with operations", "operations[].worker?", software=True)) == {
        "running",
        *reconciliation.ENDED,
        "unknown",
    }

    # operation recover exit-0 kinds match cli._recover exit-0 tuple
    cli_src = (ROOT / "src/sawe/cli.py").read_text(encoding="utf-8")
    assert '("list", "would_recover", "recover")' in cli_src
    assert set(_values("operation recover", "answered", "kind")) == {"list", "would_recover", "recover"}
    # and, only with --not-started (1.2.0, #114), a closed list of its own: the one of 1.0.0 did not grow
    assert '("would_settle", "not_started") if args.not_started else' in cli_src
    assert _values("operation recover", "with --not-started", "kind") == ["would_settle", "not_started"]

    # comparison.result, bindings_status, next_kind, worker/delivery status, awaits
    assert _values("plan", "answer", "comparison.result") == ["agree", "diverge", "abstain"]
    assert _values("step", "goal_satisfied", "comparison.result") == ["agree", "diverge", "abstain"]
    assert _values("plan", "with --bindings", "bindings_status") == ["complete", "broken"]
    assert _values("next", "answer", "next_kind", software=True) == ["action", "pending_stage", "waiting", "reconciliation", "terminal"]
    assert _values("operation track", "answer", "observation.worker.status") == ["ended", "running", "unknown"]
    assert _values("operation track", "answer", "observation.delivery.status") == ["confirmed", "associated", "consistent", "none"]
    assert _values("step", "with operations", "operations[].awaits?", software=True) == ["publication", "another_attempt"]


# --- SP-05 · Every enumerated option is accepted by the right composition parser ------------------------------

def _subparser(root: argparse.ArgumentParser, command: str) -> argparse.ArgumentParser:
    cur = root
    for part in command.split():
        sub = next(a for a in cur._actions if isinstance(a, argparse._SubParsersAction))
        assert part in sub.choices, (command, part)
        cur = sub.choices[part]
    return cur


def _option_strings(parser: argparse.ArgumentParser) -> set[str]:
    return {opt for a in parser._actions for opt in a.option_strings}


def test_sp05_every_enumerated_option_accepted_by_parser():
    orca = OrcaRuntime()
    orca_parser = _parser(Composition([orca]), orca)
    docs = demo.DocumentsHost()
    docs_parser = _parser(Composition([docs]), docs)

    # Global options accepted at root and subcommands
    assert set(TABLE["global_options"]) <= _option_strings(orca_parser)
    assert set(TABLE["global_options"]) <= _option_strings(docs_parser)

    for command, spec in TABLE["commands"].items():
        sp_orca = _subparser(orca_parser, command)
        opts_orca = _option_strings(sp_orca)
        for opt in spec["options"]:
            assert opt in opts_orca, (command, opt)
        for opt in spec.get("software_options", ()):
            assert opt in opts_orca, (command, opt)
        # Positionals exist on subparser
        pos_names = [a.dest for a in sp_orca._actions if not a.option_strings and not isinstance(a, argparse._SubParsersAction)]
        assert len(pos_names) == len(spec["positionals"]), (command, pos_names, spec["positionals"])


def test_the_experimental_commands_are_told_and_exist():
    """#106: ``surface-1.json`` enumerates them apart from the stable ones, and the page promises nothing of them."""
    page = PAGE_PATH.read_text(encoding="utf-8").split("## Fora da superfície", 1)[1]
    told = next(line for line in page.splitlines() if line.startswith("- **Experimental:**"))
    parsers = {f"python -m sawe_orca.grants {name}": parser for name, parser in next(
        a for a in grants.parser()._actions if isinstance(a, argparse._SubParsersAction)).choices.items()}
    host = _parser(Composition([pilot_runtime(REPO)], [DispatchPilotExtension()], cli.COMMANDS), None)
    for name in dispatch_pilot.PERMISSIONS:  # #107: with the options of every command, which are told apart from these
        parsers[f"worker permissions {name}"] = _subparser(_subparser(_subparser(host, "worker"), "permissions"), name)
    entry = TABLE["experimental"]["sawe-role"]  # it has no parser of its own: these two and then the command (SEP-0004, E3b)
    assert entry == {"positionals": ["command"], "options": ["--role", "--profile"]}
    assert all(f"`{x}`" in told for x in ("sawe-role", *entry["options"], *entry["positionals"]))
    common = {"-h", "--help", "--config-dir", "--state-dir", "--authorization", "--config"}
    assert set(TABLE["experimental"]) == {"sawe-role", *parsers} and not set(parsers) & set(TABLE["commands"])
    for name, spec in TABLE["experimental"].items():
        if name == "sawe-role":
            continue
        apart = common if name.startswith("worker ") else {"-h", "--help"}
        assert _option_strings(parsers[name]) - apart == set(spec["options"])
        assert [a.dest for a in parsers[name]._actions if not a.option_strings] == spec["positionals"]
        assert all(f"`{x}`" in told for x in (name, *spec["options"], *spec["positionals"]))


# --- SP-06 · check through the CLI: observed (0) and denied (2) -----------------------------------------------

@needs_opa
def test_sp06_check_through_cli_observed_and_denied(tmp_path, capsys):
    docs = _DocsRunner(tmp_path / "docs", capsys)
    c_obs, obs, _ = docs.run("check", "report", "--profile", "documents", "--capability", "extract_structure", expect_code=0)
    assert obs["status"] == "observed" and obs["allowed"] is True
    assert S.problems(TABLE, "check", obs, c_obs, ("report", "--profile", "documents", "--capability", "extract_structure")) == []

    c_den, den, _ = docs.run("check", "report", "--profile", "documents", "--capability", "export_document", expect_code=2)
    assert den["status"] == "denied" and isinstance(den["reasons"], list) and den["reasons"]
    assert S.problems(TABLE, "check", den, c_den, ("report", "--profile", "documents", "--capability", "export_document")) == []


# --- SP-07 · Exit code 2 only for denied or refused, tied to real scenarios -----------------------------------

@needs_opa
def test_sp07_exit_code_2_only_for_denied_or_refused(tmp_path, capsys):
    docs = _DocsRunner(tmp_path / "docs", capsys)
    P = ("report", "--profile", "documents")

    # Missing authorization -> denied (2)
    for cmd in ("check", "dispatch"):
        c, ans, _ = docs.run(cmd, *P, "--capability", "export_document", expect_code=2)
        assert c == 2 and ans["status"] == "denied"

    # Changed proposal digest with --live -> refused (2)
    c, ans, _ = docs.run("step", *P, "--goal", "validated", "--confirm", "0" * 64, "--live", expect_code=2)
    assert c == 2 and ans["status"] == "refused" and any(r["code"] == "proposal_changed" for r in ans["reasons"])

    # Guard failure with --live (human_only on export_document) -> refused (2)
    # Use a clean document (no accessibility finding) so extract -> validate reaches decide_export (human_only)
    (docs.cfg / "library/report/source.txt").write_text("Clean accessible report\n", encoding="utf-8")
    _, p1, _ = docs.run("step", *P, "--goal", "validated", expect_code=0)
    _, s1, _ = docs.run("step", *P, "--goal", "validated", "--confirm", p1["proposal_sha256"], "--live", expect_code=0)
    docs.run("operation track", s1["operation_id"], "--profile", "documents", expect_code=0)
    _, p2, _ = docs.run("step", *P, "--goal", "validated", expect_code=0)
    _, s2, _ = docs.run("step", *P, "--goal", "validated", "--confirm", p2["proposal_sha256"], "--live", expect_code=0)
    docs.run("operation track", s2["operation_id"], "--profile", "documents", expect_code=0)
    c, ans, _ = docs.run("step", *P, "--goal", "accessible_export", "--confirm", "0" * 64, "--live", expect_code=2)
    assert c == 2 and ans["status"] == "refused" and any(r["code"] == "human_only" for r in ans["reasons"])


# --- SP-08 · Usage errors exit 1, one JSON on stdout, message on stderr, no state created ---------------------

@pytest.mark.parametrize("several", [False, True])
@pytest.mark.parametrize(
    "argv",
    [
        ["status", "--bogus"],                        # unknown option
        ["next", "report", "--prof", "documents"],    # abbreviated option
        ["operation", "track"],                       # missing positional argument
        ["check", "report", "--profile"],             # --profile without value (hits _chosen when several=True!)
        ["unknown-command"],                          # unknown command
        ["document", "inspect"],                      # extension command missing positional arg
    ],
)
def test_sp08_usage_errors_exit_1_with_json_and_no_state_created(tmp_path, capsys, several, argv):
    cfg = _copy_documents(tmp_path)
    state = tmp_path / "state"
    runtimes = [demo.DocumentsHost(), *([OrcaRuntime()] if several else [])]
    with pytest.raises(SystemExit) as exited:
        main(["--config-dir", str(cfg), "--state-dir", str(state), *argv],
             runtimes=runtimes, extensions=[demo.DocumentCommands()])
    assert exited.value.code == 1
    captured = capsys.readouterr()
    assert captured.err.strip()
    lines = [l for l in captured.out.splitlines() if l.strip()]
    assert len(lines) == 1, captured.out
    answer = json.loads(lines[0])
    assert answer["status"] == "error" and answer["type"] == "UsageError"
    assert S.problems(TABLE, "status", answer, 1) == []
    assert not state.exists()


# --- SP-09 · doctor exits 0 iff all checks[].ok are True; 1 otherwise -----------------------------------------

def test_sp09_doctor_exit_code_matches_all_checks_ok(tmp_path, capsys):
    class _DoctorRuntime:
        domain = "mini"
        capabilities = ()

        def __init__(self, ok: bool):
            self._ok = ok

        def capability(self, *a, **kw):  # pragma: no cover
            raise NotImplementedError

        def doctor(self, layout):
            return [{"check": "runtime_probe", "ok": self._ok}]

    docs_ok = _DocsRunner(tmp_path / "ok", capsys)
    c_ok, ans_ok, _ = docs_ok.run("doctor", runtimes=[_DoctorRuntime(True)], extensions=[], expect_code=0)
    assert all(item["ok"] is True for item in ans_ok["checks"])
    assert S.problems(TABLE, "doctor", ans_ok, c_ok) == []

    docs_bad = _DocsRunner(tmp_path / "bad", capsys)
    c_bad, ans_bad, _ = docs_bad.run("doctor", runtimes=[_DoctorRuntime(False)], extensions=[], expect_code=1)
    assert any(item["ok"] is False for item in ans_bad["checks"])
    assert S.problems(TABLE, "doctor", ans_bad, c_bad) == []


# --- SP-10 · model verify and operation recover exit codes 0 and 1 --------------------------------------------

@needs_opa
def test_sp10_model_verify_and_operation_recover_exit_codes(tmp_path, capsys):
    docs = _DocsRunner(tmp_path / "docs", capsys)
    P = ("report", "--profile", "documents")
    _, plan_ans, _ = docs.run("plan", *P, "--goal", "validated", "--ir", expect_code=0)

    # verified -> 0
    f_ok = tmp_path / "ok.json"
    f_ok.write_text(json.dumps(plan_ans), encoding="utf-8")
    c, ans, _ = docs.run("model verify", str(f_ok), expect_code=0)
    assert ans["status"] == "verified" and S.problems(TABLE, "model verify", ans, c) == []

    # invalid -> 1
    f_inv = tmp_path / "inv.json"
    f_inv.write_text("{}", encoding="utf-8")
    c, ans, _ = docs.run("model verify", str(f_inv), expect_code=1)
    assert ans["status"] == "invalid" and S.problems(TABLE, "model verify", ans, c) == []

    # incomplete -> 1
    inc = json.loads(json.dumps(plan_ans))
    inc["model"].pop("domain_sha256", None)
    inc["model"].pop("problem_sha256", None)
    inc["model"].pop("ir_sha256", None)
    f_inc = tmp_path / "inc.json"
    f_inc.write_text(json.dumps(inc), encoding="utf-8")
    c, ans, _ = docs.run("model verify", str(f_inc), expect_code=1)
    assert ans["status"] == "incomplete" and S.problems(TABLE, "model verify", ans, c) == []

    # mismatch -> 1
    mis = json.loads(json.dumps(plan_ans))
    mis["model"]["domain_sha256"] = "0" * 64
    f_mis = tmp_path / "mis.json"
    f_mis.write_text(json.dumps(mis), encoding="utf-8")
    c, ans, _ = docs.run("model verify", str(f_mis), expect_code=1)
    assert ans["status"] == "mismatch" and S.problems(TABLE, "model verify", ans, c) == []


# --- SP-11 · step: all 6 answers in documents and GuidedRuntime; error (1) in OrcaRuntime ---------------------

@needs_opa
def test_sp11_step_all_six_statuses_and_default_orca_runtime_error(tmp_path, capsys):
    # OrcaRuntime refuses step with error (code 1)
    sw_default = _sw_yard(tmp_path / "orca_default", capsys)
    c_err, ans_err = _sw_cli(sw_default, "step", TARGET, "--profile", "p")
    assert c_err == 1 and ans_err["status"] == "error" and "does not support step" in ans_err["message"]
    assert S.problems(TABLE, "step", ans_err, c_err) == []

    # DocumentsHost: denied requires a policy-denied step (use a temporary capability that requires authorization)
    # All 5 natural statuses + denied on GuidedRuntime:
    sw = _sw_yard(tmp_path / "sw", capsys)
    corrected(sw)
    c_p, o_p = sw.step()
    assert c_p == 0 and o_p["status"] == "proposed"
    c_r, o_r = sw.step("--confirm", "0" * 64, "--live")
    assert c_r == 2 and o_r["status"] == "refused"
    sw.grant.write_text("{}", encoding="utf-8")
    c_d, o_d = sw.step("--confirm", o_p["proposal_sha256"], "--live")
    assert c_d == 2 and o_d["status"] == "denied"
    sw.grant_reassessment()
    c_s, o_s = sw.step("--confirm", o_p["proposal_sha256"], "--live")
    assert c_s == 0 and o_s["status"] == "submitted"
    c_b, o_b = sw.step()
    assert c_b == 0 and o_b["status"] == "blocked"
    sw.host.finish(o_s["receipt"]["dispatchId"], "succeeded", "exited")
    assert sw.publish(o_s["receipt"]["dispatchId"], verdict(sw))[0] == 0
    assert sw.track(o_s["receipt"]["dispatchId"])["state"] == "committed"
    c_g, o_g = sw.step()
    assert c_g == 0 and o_g["status"] == "goal_satisfied"
    for c, o in ((c_p, o_p), (c_r, o_r), (c_d, o_d), (c_s, o_s), (c_b, o_b), (c_g, o_g)):
        assert S.problems(TABLE, "step", o, c, software=True) == []


# --- SP-12 · Every enumerated step reason code produced by a real scenario ------------------------------------

@needs_opa
def test_sp12_every_enumerated_step_reason_produced_by_real_scenario(tmp_path, capsys):
    seen: set[str] = set()

    def collect(answer: dict[str, Any], code: int, *, software: bool = False):
        assert S.problems(TABLE, "step", answer, code, software=software) == []
        for r in answer.get("reasons") or ():
            if isinstance(r, dict) and "code" in r:
                seen.add(r["code"])

    # 1. not_planned + abstention + disagrees_with_propose (pending operation) and human_only
    docs = _DocsRunner(tmp_path / "docs_a", capsys)
    (docs.cfg / "library/report/source.txt").write_text("Clean accessible report\n", encoding="utf-8")
    P = ("report", "--profile", "documents")
    _, p1, _ = docs.run("step", *P, "--goal", "validated", expect_code=0)
    # proposal_changed
    c, o, _ = docs.run("step", *P, "--goal", "validated", "--confirm", "0" * 64, "--live", expect_code=2)
    collect(o, c)
    # submit -> pending -> not_planned + abstention + disagrees_with_propose
    _, s1, _ = docs.run("step", *P, "--goal", "validated", "--confirm", p1["proposal_sha256"], "--live", expect_code=0)
    c, o, _ = docs.run("step", *P, "--goal", "validated", expect_code=0)
    collect(o, c)
    # finish extract + validate -> human_only (accessible_export)
    docs.run("operation track", s1["operation_id"], "--profile", "documents", expect_code=0)
    _, p2, _ = docs.run("step", *P, "--goal", "validated", expect_code=0)
    _, s2, _ = docs.run("step", *P, "--goal", "validated", "--confirm", p2["proposal_sha256"], "--live", expect_code=0)
    docs.run("operation track", s2["operation_id"], "--profile", "documents", expect_code=0)
    c, o, _ = docs.run("step", *P, "--goal", "accessible_export", expect_code=0)
    collect(o, c)

    # 2. predicted (first step has predicted_only=True via a tiny guided wrapper)
    class _PredictedHost(demo.DocumentsHost):
        def plan(self, journal_reading, profile, target, *, goal, limits, **parameters):
            ans = super().plan(journal_reading, profile, target, goal=goal, limits=limits, **parameters)
            if ans.get("steps"):
                ans["steps"][0]["predicted_only"] = True
            return ans

    docs_pred = _DocsRunner(tmp_path / "docs_pred", capsys)
    c, o, _ = docs_pred.run("step", *P, "--goal", "validated", runtimes=[_PredictedHost()], expect_code=0)
    collect(o, c)

    # 3. operation_exists (same operation_key already reserved in journal)
    docs_dup = _DocsRunner(tmp_path / "docs_dup", capsys)
    _, p_dup, _ = docs_dup.run("step", *P, "--goal", "validated", expect_code=0)
    _, s_dup, _ = docs_dup.run("step", *P, "--goal", "validated", "--confirm", p_dup["proposal_sha256"], "--live", expect_code=0)
    docs_dup.run("operation track", s_dup["operation_id"], "--profile", "documents", expect_code=0)
    # Re-create exact same document state so proposal matches and reserve sees existing operation_key -> operation_exists
    (docs_dup.cfg / "library/report/structure.json").unlink()
    _, p_again, _ = docs_dup.run("step", *P, "--goal", "validated", expect_code=0)
    c, o, _ = docs_dup.run("step", *P, "--goal", "validated", "--confirm", p_again["proposal_sha256"], "--live", expect_code=2)
    collect(o, c)

    # 4. bindings_incomplete + no_direct_capability (software @1 and single-capability host)
    sw1 = _sw_yard(tmp_path / "sw_bind", capsys, planning_catalog="dev.review-cycle@2")
    corrected(sw1)
    rt_one = pilot_runtime(REPO, capabilities=("dispatch_architect",), **sw1.transports(), validator=sw1.validate, runtimes={})
    c, o = sw1.step(runtime=rt_one)
    collect(o, c, software=True)

    sw_v1 = _sw_yard(tmp_path / "sw_v1", capsys, planning_catalog="dev.review-cycle@1")
    corrected(sw_v1)
    c, o = sw_v1.step()
    collect(o, c, software=True)

    # 5. purpose_undeclared, purpose_mismatch, purpose_not_of_stage (software)
    sw_purp = _sw_yard(tmp_path / "sw_purp", capsys, planning_catalog="dev.review-cycle@2")
    corrected(sw_purp)
    rt_base = pilot_runtime(REPO, **sw_purp.transports(), validator=sw_purp.validate, runtimes={})
    base_plan = rt_base.plan

    for kind in ("undeclared", "mismatch"):
        def _tamper(jr, prof, tgt, *, goal, limits, _kind=kind, **kw):
            ans = base_plan(jr, prof, tgt, goal=goal, limits=limits, **kw)
            if ans.get("steps"):
                if _kind == "undeclared":
                    ans["steps"][0].pop("purpose", None)
                else:
                    ans["steps"][0]["purpose"] = "correction"
            return ans

        rt_base.plan = _tamper
        c, o = sw_purp.step(runtime=rt_base)
        collect(o, c, software=True)

    # purpose_not_of_stage: correction before first consolidation (stage is architectural_review, not reassessment)
    sw_stage = _sw_yard(tmp_path / "sw_stage", capsys, planning_catalog="dev.review-cycle@2")
    sw_stage.pull.report("implementation-report")
    tech = sw_stage.pull.report("technical-review", [finding()])
    sw_stage.pull.head = H2
    sw_stage.pull.report("correction-report", [proposal()], [responds_to(tech)])
    c, o = sw_stage.step()
    collect(o, c, software=True)

    expected = set(TABLE["step_reasons"]["kernel"]) | set(TABLE["step_reasons"]["software"])
    assert expected <= seen, f"missing step reason codes: {expected - seen}"


# --- SP-13 · Protocol declares everything the kernel asks, and hosts match signatures -------------------------

def test_sp13_protocol_declares_everything_kernel_asks_and_hosts_match():
    source = "".join((ROOT / "src/sawe" / f).read_text(encoding="utf-8") for f in ("cli.py", "composition.py"))
    asked = set(re.findall(r'(?:has|get)attr\((?:ctx\.|self\.)?(?:runtime|r|selected), "(\w+)"', source))
    asked |= set(re.findall(r'offers\("(\w+)"\)', source))
    asked |= set(re.findall(r'(?:ctx\.ask|_followed)\("(\w+)"', source))
    declared = set(Runtime.__annotations__) | {n for n in vars(Runtime) if not n.startswith("_")}
    assert asked <= declared, asked - declared
    assert set(REQUIRED_RUNTIME) | set(OPTIONAL_RUNTIME) <= declared

    # Extension, Context, main, Composition, Capability, Action, ProjectProfile, Blocked
    assert {"namespace", "help", "domain"} <= set(Extension.__annotations__) and callable(Extension.register_commands)
    assert list(inspect.signature(main).parameters) == ["argv", "runtimes", "extensions"]
    assert list(inspect.signature(Composition.__init__).parameters)[1:] == ["runtimes", "extensions", "reserved"]
    assert list(inspect.signature(Context.perform).parameters)[1:] == ["capability", "target", "parameters", "live", "basis"]
    for attr in ("name", "target", "parameters", "basis"):
        assert attr in Action.__dataclass_fields__
    for attr in ("observe", "execute"):
        assert attr in Capability.__dataclass_fields__
    for attr in ("name", "config"):
        assert attr in ProjectProfile.__dataclass_fields__
    assert Blocked("x", k=1).reason == {"code": "x", "k": 1}

    # Hosts accept every keyword-only parameter declared by Runtime
    for runtime in (OrcaRuntime, GuidedRuntime, demo.DocumentsHost):
        for name, told in inspect.getmembers(Runtime, inspect.isfunction):
            if name.startswith("_") or not hasattr(runtime, name):
                continue
            real = inspect.signature(getattr(runtime, name)).parameters.values()
            kinds = {p.name: p.kind for p in real}
            for p in list(inspect.signature(told).parameters.values())[1:]:
                if p.kind is p.KEYWORD_ONLY:
                    assert p.name in kinds or p.kind.VAR_KEYWORD in kinds.values(), (runtime.__name__, name, p.name)


# --- SP-14 · Minimal host written with ONLY §4 contract names -------------------------------------------------

@needs_opa
def test_sp14_minimal_host_using_only_section_4_contract(tmp_path, capsys):
    cfg = tmp_path / "cfg"
    (cfg / "domains/mini/policies").mkdir(parents=True)
    (cfg / "profiles").mkdir(parents=True)
    (cfg / "domains/mini/policies/guard.rego").write_text(
        'package sawe.mini\n'
        'import rego.v1\n'
        'default allow := false\n'
        'allow if { input.action.name == "ping"; input.facts.ready == true }\n'
        'reasons contains "NOT_READY" if { not allow }\n'
        'decision := {"allow": allow, "reasons": sort([r | some r in reasons])}\n',
        encoding="utf-8",
    )
    (cfg / "domains/mini/domain.json").write_text(
        json.dumps(
            {
                "schema_version": 1,
                "name": "mini",
                "version": "1.0.0",
                "description": "Minimal contract test domain",
                "policy": {"file": "policies/guard.rego", "query": "data.sawe.mini.decision"},
                "capabilities": {"ping": {"adapter": "local"}},
            }
        ),
        encoding="utf-8",
    )
    (cfg / "profiles/p.json").write_text(
        json.dumps({"schema_version": 1, "name": "p", "domain": "mini", "config": {"ready": True}}),
        encoding="utf-8",
    )

    class _MiniRuntime:
        domain = "mini"
        capabilities = (("local", "ping"),)

        def next(self, journal_, profile: ProjectProfile, target: str) -> Mapping[str, Any]:
            return {"work_unit": f"mini:{target}", "next": "ping", "next_kind": "action"}

        def capability(self, adapter, name, spec, *, profile: ProjectProfile, authorization, parameters, journal):
            return Capability(
                observe=lambda action: {"ready": bool(profile.config.get("ready"))},
                execute=lambda action: {"ok": True, "target": action.target},
            )

    class _MiniExtension:
        namespace = "mini-ext"
        help = "minimal extension"
        domain = "mini"

        def register_commands(self, commands, parents):
            p = commands.add_parser("ping", parents=parents)
            p.add_argument("target")
            p.add_argument("--profile", required=True)
            p.add_argument("--live", action="store_true")
            p.set_defaults(handler=lambda ctx: ctx.perform("ping", ctx.args.target, live=ctx.args.live))

    def invoke(*args: str) -> tuple[int, dict[str, Any]]:
        code = main(
            ["--config-dir", str(cfg), "--state-dir", str(tmp_path / "state"), *args],
            runtimes=[_MiniRuntime()],
            extensions=[_MiniExtension()],
        )
        return code, json.loads(capsys.readouterr().out)

    c, ans = invoke("next", "item-1", "--profile", "p")
    assert c == 0 and S.problems(TABLE, "next", ans, c) == []

    c, ans = invoke("check", "item-1", "--profile", "p", "--capability", "ping")
    assert c == 0 and ans["status"] == "observed" and S.problems(TABLE, "check", ans, c) == []

    c, ans = invoke("dispatch", "item-1", "--profile", "p", "--capability", "ping", "--live")
    assert c == 0 and ans["status"] == "submitted" and S.problems(TABLE, "dispatch", ans, c) == []

    # Extension command reaches Context.perform
    c, ans = invoke("mini-ext", "ping", "item-1", "--profile", "p", "--live")
    assert c == 0 and ans["status"] == "submitted" and ans["receipt"] == {"ok": True, "target": "item-1"}

    # Denied when policy fact is false
    (cfg / "profiles/p.json").write_text(
        json.dumps({"schema_version": 1, "name": "p", "domain": "mini", "config": {"ready": False}}),
        encoding="utf-8",
    )
    c, ans = invoke("check", "item-1", "--profile", "p", "--capability", "ping")
    assert c == 2 and ans["status"] == "denied" and "NOT_READY" in ans["reasons"]
    assert S.problems(TABLE, "check", ans, c) == []


# --- SP-15 · CI package job runs wheel_surface.py against the installed wheel ---------------------------------

def test_sp15_ci_package_job_runs_wheel_surface():
    ci = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    package_job = ci.split("\n  package:\n", 1)[1]
    assert "open-policy-agent/setup-opa@v2" in package_job
    assert "python -I tests/wheel_surface.py tests/fixtures/public_surface/surface-1.json examples/documents" in package_job
    assert (ROOT / "tests/wheel_surface.py").is_file()
