"""G-2 (#90, SEP-0001 §3, §4, V1-D7): dev.review-cycle@2, guided step on the software pilot host and separate publication.

Acceptance matrix G2-01 to G2-23 (except G2-21, which is verified manually against the v0.9.0 tag and automated with
two wheels in #92) plus direct checks covering every focal mutation 1..11. Everything runs in temporary directories
with simulated GitHub and Orca; nothing launches live workers or touches XDG state.
"""
from __future__ import annotations

import copy
import json
import os
import sqlite3
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from acp_fixtures import BASE, H1, H2, H3, PR, REPO, considers, finding, proposal, responds_to, supersedes
from sawe import guided, planning, planning_ir
from sawe.authorization import parameters_digest
from sawe.profile import load_profile
from sawe.transitions import validate_transitions
from sawe_dev import DOMAIN, planning as dev_planning, units
from sawe_orca import cli as orca_cli
from sawe_orca.adapter import EXECUTOR
from sawe_orca.dispatch_pilot import CAPABILITIES, GuidedRuntime, guided_main, pilot_runtime
from sawe_orca.runtime import OrcaRuntime
from test_dispatch_contracts_and_pilot import AGENT, DROP, SELECTOR, TARGET, TASK, Yard, architect, material
from test_documents import needs_opa
from test_managed import MODEL
from test_planning import Software, reviewed
from test_review_receipt import written

ROOT = Path(__file__).resolve().parents[1]
CORRECT = ("--goal", "correction_awaiting_reassessment")
V1_BASELINE = json.loads((Path(__file__).parent / "fixtures/guided/v1_baseline_7858095.json").read_text(encoding="utf-8"))


class GuidedYard(Yard):
    def step(self, *extra, task=TASK, worktree=SELECTOR, agent=AGENT, model=MODEL, runtime=None):
        rt = runtime if runtime is not None else pilot_runtime(
            REPO, **self.transports(), validator=self.validate, runtimes={}
        )
        code = guided_main(
            [TARGET, "--task", task, "--worktree", worktree, "--agent", agent, "--model", model, *extra],
            config_dir=self.path, state_dir=self.path / "state", authorization=self.grant,
            profile="p", repository=REPO, runtime=rt,
        )
        return code, json.loads(self.capsys.readouterr().out)

    def live(self, *extra, **kw):
        _, prop = self.step(*extra, **kw)
        assert prop["status"] == "proposed", prop
        return self.step("--confirm", prop["proposal_sha256"], "--live", *extra, **kw)

    def counts(self):
        if not (self.path / "state/journal.db").exists():
            return (0, 0, 0)
        with sqlite3.connect(self.path / "state/journal.db") as db:
            return tuple(db.execute(f"select count(*) from {t}").fetchone()[0] for t in ("operations", "attempts", "events"))

    def kinds(self, operation):
        return [e["kind"] for e in self.journal.events(operation)]

    def basis(self, operation):
        found, = [e["detail"] for e in self.journal.events(operation) if e["kind"] == "guided_basis"]
        return json.loads(found) if isinstance(found, str) else found

    def older(self):
        for item in (*self.pull.comments, *self.pull.reviews):
            key = "createdAt" if "createdAt" in item else "submittedAt"
            at = datetime.fromisoformat(item[key].replace("Z", "+00:00")) - timedelta(seconds=60)
            item[key] = at.strftime("%Y-%m-%dT%H:%M:%SZ")

    def grant_reassessment(self, head=H2, **change):
        self.authorize("dispatch_architect", asked=material("reassessment", head=head, **change))


@pytest.fixture
def desk(tmp_path, capsys):
    d = architect(GuidedYard(tmp_path, capsys))
    d.with_config(planning="dev.review-cycle@2")
    d.grant.write_text("{}")
    d.journal
    return d


def blocking(desk, findings=None):
    items = [finding()] if findings is None else findings
    desk.pull.report("implementation-report")
    review = desk.pull.report("technical-review", items)
    desk.conclusion = desk.pull.report("architectural-review", items, [considers(review)])


def corrected(desk):
    blocking(desk)
    desk.pull.head = H2
    desk.correction = desk.pull.report("correction-report", [proposal()], [responds_to(desk.conclusion)])
    desk.older()
    desk.grant_reassessment()


def verdict(desk):
    return written(
        "architectural-reassessment", finding("RV-01", "RESOLVED"), head=H2,
        references=[supersedes(desk.conclusion), considers(desk.correction)],
    )


def codes(out):
    return [r["code"] for r in out["reasons"]]


# --- G2-01 · Full 3-operation cycle (correction -> reassessment -> publish -> track -> goal_satisfied) -----------

@needs_opa
def test_g2_01_full_cycle_correction_reassessment_publish_track_goal_satisfied(desk):
    blocking(desk)
    _, prop1 = desk.step(*CORRECT)
    assert (prop1["status"], prop1["proposal"]["action"], prop1["proposal"]["purpose"]) == (
        "proposed", "request_correction", "correction"
    )
    desk.serves = "developer"
    desk.authorize("dispatch_developer", asked=material("correction", findings=prop1["proposal"]["parameters"]["findings"]))
    code1, out1 = desk.step("--confirm", prop1["proposal_sha256"], "--live", *CORRECT)
    assert code1 == 0 and out1["status"] == "submitted" and out1["operation_id"]
    dispatch1 = out1["receipt"]["dispatchId"]

    # Operation 1 ends and is tracked -> committed
    desk.correction = (
        desk.deliver(dispatch1, H2, "correction-report", [proposal()], [responds_to(desk.conclusion)])
        or ("issue_comment", desk.pull._number)
    )
    desk.host.finish(dispatch1)
    assert desk.track(dispatch1)["state"] == "committed"
    desk.older()

    # Operation 2: reassessment on the new revision H2 with a new grant
    desk.serves = "architect"
    desk.grant_reassessment(head=H2)
    _, prop2 = desk.step()
    assert (prop2["status"], prop2["proposal"]["action"], prop2["proposal"]["purpose"]) == (
        "proposed", "request_reassessment", "reassessment"
    )
    code2, out2 = desk.step("--confirm", prop2["proposal_sha256"], "--live")
    assert code2 == 0 and out2["status"] == "submitted" and out2["operation_id"]
    dispatch2 = out2["receipt"]["dispatchId"]
    desk.host.finish(dispatch2)

    # Operation 3: separate publication via review_pilot, then track -> committed/proven -> goal_satisfied
    assert desk.publish(dispatch2, verdict(desk))[0] == 0
    tracked2 = desk.track(dispatch2)
    assert (tracked2["state"], tracked2["observation"]["objective"]["status"]) == ("committed", "proven")

    code3, done = desk.step()
    assert code3 == 0 and done["status"] == "goal_satisfied" and done["reasons"] == []
    assert done["comparison"]["result"] == "abstain"


# --- G2-02 · Reassessment before publication is never committed/proven -------------------------------------------

@needs_opa
def test_g2_02_reassessment_before_publication_never_committed_or_proven(desk):
    corrected(desk)
    code, out = desk.live()
    assert code == 0 and out["status"] == "submitted"
    op_id, dispatch = out["operation_id"], out["receipt"]["dispatchId"]
    desk.host.finish(dispatch)

    # Next step abstains/blocks and never presents worker_completed as delivery
    bcode, blocked = desk.step()
    assert bcode == 0 and blocked["status"] == "blocked" and blocked["plan_status"] == "abstain"
    assert desk.journal.get(op_id)["state"] == "submitted"

    # Even if tracked early, state is worker_completed (not committed/proven) and next step still blocks
    tracked = desk.track(dispatch)
    assert tracked["state"] == "worker_completed"
    assert (tracked["observation"]["objective"] or {}).get("status") != "proven"
    assert desk.step()[1]["status"] == "blocked"


# --- G2-03 · Default goal with open blocking findings -> goal_satisfied + comparison -----------------------------

@needs_opa
def test_g2_03_default_goal_with_blocking_findings_returns_goal_satisfied_with_comparison(desk):
    blocking(desk)
    code, out = desk.step()
    assert code == 0 and out["guided"] is True and out["status"] == "goal_satisfied"
    assert out["comparison"]["result"] == "diverge"
    assert out["comparison"]["reasons"][0]["code"] == "goal_satisfied_but_propose_acts"


# --- G2-04 · Invalid authorizations denied (code 2, nothing recorded) --------------------------------------------

@needs_opa
@pytest.mark.parametrize("kind", ["wrong_revision", "expired", "wrong_capability", "wrong_agent"])
def test_g2_04_invalid_authorizations_denied_with_nothing_recorded(desk, kind):
    corrected(desk)
    if kind == "wrong_revision":
        desk.grant_reassessment(head=H1)
    elif kind == "expired":
        desk.authorize("dispatch_architect", asked=material("reassessment", head=H2),
                       expires_at="2000-01-01T00:00:00Z")
    elif kind == "wrong_capability":
        desk.authorize("dispatch_developer", asked=material("reassessment", head=H2))
    elif kind == "wrong_agent":
        desk.grant_reassessment(head=H2, agent="other-agent")
    before = desk.counts()
    code, out = desk.live()
    assert code == 2 and out["status"] == "denied"
    assert desk.counts() == before and desk.started == []


# --- G2-05 · Mismatched --confirm on every single varied dimension refuses proposal_changed ----------------------

@needs_opa
@pytest.mark.parametrize("dimension", ["head", "base", "findings", "task", "worktree", "agent", "model", "supersedes", "goal"])
def test_g2_05_confirm_mismatch_on_each_varied_dimension_refuses_proposal_changed(desk, dimension):
    if dimension in ("findings", "goal"):
        blocking(desk)
        _, prop = desk.step(*CORRECT)
        assert prop["status"] == "proposed"
        desk.serves = "developer"
        if dimension == "findings":
            # Add a new blocking finding; even with a grant covering the new findings, old confirm is refused
            f2 = finding("RV-02")
            desk.pull.report("architectural-review", [finding(), f2], [supersedes(desk.conclusion)])
            desk.authorize("dispatch_developer", asked=material("correction", findings=sorted([
                f"{REPO}:pr{PR}:PRR_{desk.pull._number}:RV-01",
                f"{REPO}:pr{PR}:PRR_{desk.pull._number}:RV-02",
            ])))
            before = desk.counts()
            code, out = desk.step("--confirm", prop["proposal_sha256"], "--live", *CORRECT)
            assert code == 2 and out["status"] == "refused" and codes(out) == ["proposal_changed"]
            assert desk.counts() == before and desk.started == []
        else:
            # Change goal from correction_awaiting_reassessment to default (or another goal)
            before = desk.counts()
            # With default goal on blocking findings, status becomes goal_satisfied (no write)
            # To test goal change on the SAME action, verify digest changes when goal differs
            p_other = copy.deepcopy(prop["proposal"])
            p_other["goal"] = "owed_reviews_reported"
            assert guided.proposal_sha256(p_other) != prop["proposal_sha256"]
            code, out = desk.step("--confirm", guided.proposal_sha256(p_other), "--live", *CORRECT)
            assert code == 2 and out["status"] == "refused" and codes(out) == ["proposal_changed"]
            assert desk.counts() == before and desk.started == []
        return

    corrected(desk)
    _, prop = desk.step()
    assert prop["status"] == "proposed"
    old_digest = prop["proposal_sha256"]
    kw = {}
    extra = ()
    if dimension == "head":
        desk.pull.head = H3
        desk.pull.report("correction-report", [proposal()], [responds_to(desk.conclusion)])
        desk.grant_reassessment(head=H3)
    elif dimension == "base":
        desk.pull.base = "f" * 40
        desk.pull.report("correction-report", [proposal()], [responds_to(desk.conclusion)])
        desk.grant_reassessment(head=H2, base="f" * 40)
    elif dimension == "task":
        kw["task"] = "task_other"
        desk.grant_reassessment(head=H2, task_id="task_other")
    elif dimension == "worktree":
        kw["worktree"] = "identity:other-wt"
        desk.grant_reassessment(head=H2, worktree="identity:other-wt")
    elif dimension == "agent":
        kw["agent"] = "claude"
        desk.grant_reassessment(head=H2, agent="claude")
    elif dimension == "model":
        kw["model"] = "other-model"
        desk.grant_reassessment(head=H2, model="other-model")
    elif dimension == "supersedes":
        extra = ("--supersedes", "op_deadbeef")
        desk.grant_reassessment(head=H2, supersedes="op_deadbeef")

    before = desk.counts()
    code, out = desk.step("--confirm", old_digest, "--live", *extra, **kw)
    assert code == 2 and out["status"] == "refused" and codes(out) == ["proposal_changed"]
    assert out["proposal_sha256"] != old_digest
    assert desk.counts() == before and desk.started == []


# --- G2-06 · Divergence with next refuses disagrees_with_propose with nothing recorded ---------------------------

@needs_opa
def test_g2_06_disagrees_with_propose_refused_with_nothing_recorded(desk):
    corrected(desk)
    rt = pilot_runtime(REPO, **desk.transports(), validator=desk.validate, runtimes={})
    orig_plan = rt.plan

    def diverging_plan(*args, **kwargs):
        ans = dict(orig_plan(*args, **kwargs))
        ans["comparison"] = {"result": "diverge", "reasons": [{"code": "different_action"}]}
        return ans

    rt.plan = diverging_plan
    before = desk.counts()
    bcode, blocked = desk.step(runtime=rt)
    assert bcode == 0 and blocked["status"] == "blocked" and codes(blocked) == ["disagrees_with_propose"]
    rcode, refused = desk.step("--confirm", "0" * 64, "--live", runtime=rt)
    assert rcode == 2 and refused["status"] == "refused" and codes(refused) == ["disagrees_with_propose"]
    assert desk.counts() == before and desk.started == []


# --- G2-07 · Host passes basis to reserve for BOTH developer and architect ---------------------------------------

@needs_opa
def test_g2_07_basis_reaches_reservation_for_developer_and_architect(desk):
    # 1. Developer (dispatch_developer, purpose correction)
    blocking(desk)
    _, prop_dev = desk.step(*CORRECT)
    desk.serves = "developer"
    desk.authorize("dispatch_developer", asked=material("correction", findings=prop_dev["proposal"]["parameters"]["findings"]))
    code_dev, out_dev = desk.step("--confirm", prop_dev["proposal_sha256"], "--live", *CORRECT)
    assert code_dev == 0 and out_dev["status"] == "submitted"
    op_dev = out_dev["operation_id"]
    assert op_dev is not None
    assert desk.kinds(op_dev) == ["intended", "guided_basis", "attempt", "submitted"]
    basis_dev = desk.basis(op_dev)
    assert basis_dev["proposal_sha256"] == prop_dev["proposal_sha256"]
    assert basis_dev["proposal"] == prop_dev["proposal"]
    assert planning_ir.verify({"model": basis_dev["model"]})["status"] == "verified"
    assert basis_dev["authorization"]["authority_id"] == desk.journal.get(op_dev)["authority_id"] == "human-1"
    dev_bound = {b["action"]: b.get("implementation") for b in basis_dev["action_bindings"] if b["status"] == "bound"}
    assert dev_bound == {"request_correction": "sawe_orca.purposed_dispatch@1",
                         "request_reassessment": "sawe_orca.purposed_dispatch@1"}
    dev_purposes = {b["action"]: b.get("purpose") for b in basis_dev["action_bindings"] if "purpose" in b}
    assert dev_purposes == {"request_correction": "correction", "request_reassessment": "reassessment"}

    # Finish developer correction so architect reassessment can run
    d_dev = out_dev["receipt"]["dispatchId"]
    desk.correction = (
        desk.deliver(d_dev, H2, "correction-report", [proposal()], [responds_to(desk.conclusion)])
        or ("issue_comment", desk.pull._number)
    )
    desk.host.finish(d_dev)
    assert desk.track(d_dev)["state"] == "committed"
    desk.older()

    # 2. Architect (dispatch_architect, purpose reassessment)
    desk.serves = "architect"
    desk.grant_reassessment(head=H2)
    _, prop_arch = desk.step()
    code_arch, out_arch = desk.step("--confirm", prop_arch["proposal_sha256"], "--live")
    assert code_arch == 0 and out_arch["status"] == "submitted"
    op_arch = out_arch["operation_id"]
    assert op_arch is not None
    assert desk.kinds(op_arch) == ["intended", "guided_basis", "attempt", "submitted"]
    basis_arch = desk.basis(op_arch)
    assert basis_arch["proposal_sha256"] == prop_arch["proposal_sha256"]
    assert basis_arch["proposal"] == prop_arch["proposal"]
    assert planning_ir.verify({"model": basis_arch["model"]})["status"] == "verified"
    assert basis_arch["authorization"]["authority_id"] == desk.journal.get(op_arch)["authority_id"] == "human-1"


# --- G2-08 · Exact and scoped authorization references in recorded basis -----------------------------------------

@needs_opa
def test_g2_08_authorization_reference_exact_and_scoped_in_basis(tmp_path, capsys):
    # Exact grant
    d_exact = architect(GuidedYard(tmp_path / "exact", capsys))
    d_exact.with_config(planning="dev.review-cycle@2")
    d_exact.grant.write_text("{}")
    d_exact.journal
    corrected(d_exact)
    out_e = d_exact.live()[1]
    basis_e = d_exact.basis(out_e["operation_id"])
    assert set(basis_e["authorization"]) == {"authority_id", "parameters_digest"}
    assert basis_e["authorization"]["authority_id"] == d_exact.journal.get(out_e["operation_id"])["authority_id"]

    # Scoped grant
    d_scoped = architect(GuidedYard(tmp_path / "scoped", capsys))
    d_scoped.with_config(planning="dev.review-cycle@2")
    d_scoped.grant.write_text("{}")
    d_scoped.journal
    corrected(d_scoped)
    d_scoped.authorize(
        "dispatch_architect", grant_mode="scoped", parameters_digest=DROP,
        allowed_agents=[AGENT], allowed_models=[MODEL],
        scope_digest=parameters_digest({"repository": REPO, "pr": PR, "head": H2, "base": BASE}),
    )
    out_s = d_scoped.live()[1]
    basis_s = d_scoped.basis(out_s["operation_id"])
    assert set(basis_s["authorization"]) == {"authority_id", "scope_digest"}
    assert basis_s["authorization"]["authority_id"] == d_scoped.journal.get(out_s["operation_id"])["authority_id"]


# --- G2-09 · D-G2-5 table: all four codes, precedence, live vs non-live, ValueError on unknown purpose -----------

@needs_opa
def test_g2_09_d_g2_5_all_four_blocks_precedence_and_validation(desk):
    # 1. no_direct_capability (request_consolidation has no capability)
    desk.pull.report("implementation-report")
    desk.pull.report("technical-review")
    desk.pull.report("architectural-review")
    before = desk.counts()
    c0, o0 = desk.step()
    assert (c0, o0["status"], codes(o0)) == (0, "blocked", ["no_direct_capability"])
    c2, o2 = desk.step("--confirm", "0" * 64, "--live")
    assert (c2, o2["status"], codes(o2)) == (2, "refused", ["no_direct_capability"])
    assert desk.counts() == before and desk.started == []

    # 2. purpose_undeclared (@1 has request_correction with capability but no purpose)
    rt = pilot_runtime(REPO, **desk.transports(), validator=desk.validate, runtimes={})
    profile = load_profile(desk.path / "profiles/p.json")
    ans = {"snapshot": {"head": H2, "base": BASE}, "blocking_open_findings": []}
    with pytest.raises(guided.Blocked) as exc:
        rt.guided_parameters({"action": "request_correction", "stage": "corrections", "capability": "dispatch_developer"},
                             ans, profile, TARGET, task_id=TASK, worktree=SELECTOR, agent=AGENT, model=MODEL)
    assert exc.value.reason["code"] == "purpose_undeclared"

    # 3. purpose_mismatch (purpose 'correction' has capability dispatch_developer, step has dispatch_architect)
    with pytest.raises(guided.Blocked) as exc:
        rt.guided_parameters({"action": "request_reassessment", "stage": "reassessment",
                              "capability": "dispatch_architect", "purpose": "correction"},
                             ans, profile, TARGET, task_id=TASK, worktree=SELECTOR, agent=AGENT, model=MODEL)
    assert exc.value.reason["code"] == "purpose_mismatch"

    # 4. purpose_not_of_stage (stage expects architectural-review, purpose reassessment publishes architectural-reassessment)
    with pytest.raises(guided.Blocked) as exc:
        rt.guided_parameters({"action": "request_reassessment", "stage": "architectural_review",
                              "capability": "dispatch_architect", "purpose": "reassessment"},
                             ans, profile, TARGET, task_id=TASK, worktree=SELECTOR, agent=AGENT, model=MODEL)
    assert exc.value.reason["code"] == "purpose_not_of_stage"

    # Precedence checks when two conditions fail simultaneously:
    # capability=None AND purpose=None -> no_direct_capability (1 before 2)
    with pytest.raises(guided.Blocked) as exc:
        rt.guided_parameters({"action": "x", "stage": "architectural_review", "capability": None},
                             ans, profile, TARGET, task_id=TASK, worktree=SELECTOR, agent=AGENT, model=MODEL)
    assert exc.value.reason["code"] == "no_direct_capability"
    # capability set AND purpose=None AND mismatched stage -> purpose_undeclared (2 before 3/4)
    with pytest.raises(guided.Blocked) as exc:
        rt.guided_parameters({"action": "x", "stage": "architectural_review", "capability": "dispatch_architect"},
                             ans, profile, TARGET, task_id=TASK, worktree=SELECTOR, agent=AGENT, model=MODEL)
    assert exc.value.reason["code"] == "purpose_undeclared"
    # purpose_mismatch AND stage mismatch -> purpose_mismatch (3 before 4)
    with pytest.raises(guided.Blocked) as exc:
        rt.guided_parameters({"action": "x", "stage": "architectural_review",
                              "capability": "dispatch_architect", "purpose": "correction"},
                             ans, profile, TARGET, task_id=TASK, worktree=SELECTOR, agent=AGENT, model=MODEL)
    assert exc.value.reason["code"] == "purpose_mismatch"

    # Unconfigured purpose in profile -> ValueError (configuration error, not Blocked)
    with pytest.raises(ValueError):
        rt.guided_parameters({"action": "x", "stage": "reassessment",
                              "capability": "dispatch_architect", "purpose": "unknown_purpose"},
                             ans, profile, TARGET, task_id=TASK, worktree=SELECTOR, agent=AGENT, model=MODEL)

    # validate_transitions refuses malformed purpose or purpose without capability (D-G2-1)
    for bad in (
        [{"name": "t", "requires": {"a": True}, "purpose": "correction"}],
        [{"name": "t", "requires": {"a": True}, "capability": "dispatch_developer", "purpose": ""}],
        [{"name": "t", "requires": {"a": True}, "capability": "dispatch_developer", "purpose": None}],
        [{"name": "t", "requires": {"a": True}, "capability": "dispatch_developer", "purpose": 123}],
    ):
        with pytest.raises(ValueError, match="purpose"):
            validate_transitions(bad)


# --- G2-10 · Correction before consolidation -> purpose_not_of_stage ---------------------------------------------

@needs_opa
def test_g2_10_correction_before_consolidation_blocked_purpose_not_of_stage(desk):
    desk.pull.report("implementation-report")
    review = desk.pull.report("technical-review", [finding()])
    desk.pull.head = H2
    desk.pull.report("correction-report", [proposal()], [responds_to(review)])
    before = desk.counts()
    c0, o0 = desk.step()
    assert c0 == 0 and o0["status"] == "blocked" and o0["reasons"] == [{
        "code": "purpose_not_of_stage", "action": "request_reassessment", "purpose": "reassessment",
        "stage": "architectural_review", "stage_expects": ["architectural-review"],
        "purpose_expects": ["architectural-reassessment"],
    }]
    c2, o2 = desk.step("--confirm", "0" * 64, "--live")
    assert c2 == 2 and o2["status"] == "refused" and codes(o2) == ["purpose_not_of_stage"]
    assert desk.counts() == before and desk.started == []


# --- G2-11 · Correction findings: all blocking open findings sorted, none of other states ------------------------

@needs_opa
def test_g2_11_correction_findings_only_blocking_open_sorted_and_new_finding_changes_proposal(desk):
    items = [
        finding("RV-02", status="OPEN", blocking=True),
        finding("RV-01", status="OPEN", blocking=True),
        finding("RV-03", status="OPEN", blocking=False),
        finding("RV-04", status="RESOLVED", blocking=False),
    ]
    blocking(desk, findings=items)
    _, prop = desk.step(*CORRECT)
    assert prop["status"] == "proposed"
    sent = prop["proposal"]["parameters"]["findings"]
    assert len(sent) == 2 and sent == sorted(sent)
    assert [k.rsplit(":", 1)[1] for k in sent] == ["RV-01", "RV-02"]

    # Adding another blocking finding between proposal and --live -> proposal_changed
    desk.pull.report("architectural-review", [*items, finding("RV-05", status="OPEN", blocking=True)],
                     [supersedes(desk.conclusion)])
    before = desk.counts()
    code, refused = desk.step("--confirm", prop["proposal_sha256"], "--live", *CORRECT)
    assert code == 2 and refused["status"] == "refused" and codes(refused) == ["proposal_changed"]
    assert len(refused["proposal"]["parameters"]["findings"]) == 3
    assert desk.counts() == before and desk.started == []


# --- G2-12 · Recovery 1: interrupted between reserve and call ----------------------------------------------------

@needs_opa
def test_g2_12_recovery_1_interrupted_between_reserve_and_call(desk, monkeypatch):
    from sawe import coordination

    corrected(desk)
    # Simulate a crash right after reserve and before attempt/worker-start
    monkeypatch.setattr(coordination, "attempt", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("crash after reserve")))
    code_crash, err = desk.live()
    assert code_crash == 1 and err["status"] == "error" and desk.started == []
    pending = desk.journal.pending()
    assert len(pending) == 1 and pending[0]["state"] == "intended"

    before = desk.counts()
    c0, blocked = desk.step()
    assert c0 == 0 and blocked["status"] == "blocked" and blocked["plan_status"] == "abstain"
    assert blocked["operations"][0]["operation_id"] == pending[0]["operation_id"]
    assert blocked["operations"][0]["state"] == "intended"
    c2, refused = desk.step("--confirm", "0" * 64, "--live")
    assert c2 == 2 and refused["status"] == "refused"
    assert desk.counts() == before and desk.started == []


# --- G2-13 · Recovery 2: interrupted between call and receipt -> uncertain, never retried ------------------------

@needs_opa
def test_g2_13_recovery_2_interrupted_between_call_and_receipt_uncertain(desk):
    corrected(desk)

    def lost(told):
        raise OSError("lost")

    desk.reshape = lost
    assert desk.live()[0] == 1
    before = desk.counts()
    c0, blocked = desk.step()
    assert c0 == 0 and blocked["status"] == "blocked"
    held, = blocked["operations"]
    assert held["state"] == "uncertain" and "operation recover" in held["commands"]
    c2, refused = desk.step("--confirm", "0" * 64, "--live")
    assert c2 == 2 and refused["status"] == "refused"
    assert desk.counts() == before and len(desk.started) == 1


# --- G2-14 · Recovery 3: after worker end and before judgment (correction vs reassessment) -----------------------

@needs_opa
def test_g2_14_recovery_3_after_worker_end_before_judgment(tmp_path, capsys):
    # Part A: correction (writes=True) -> suggests operation track, track settles it
    d_dev = architect(GuidedYard(tmp_path / "dev", capsys))
    d_dev.with_config(planning="dev.review-cycle@2")
    d_dev.grant.write_text("{}")
    d_dev.journal
    blocking(d_dev)
    asked = d_dev.step(*CORRECT)[1]["proposal"]["parameters"]
    d_dev.serves = "developer"
    d_dev.authorize("dispatch_developer", asked=material("correction", findings=asked["findings"]))
    out_dev = d_dev.live(*CORRECT)[1]
    disp_dev = out_dev["receipt"]["dispatchId"]
    d_dev.deliver(disp_dev, H2, "correction-report", [proposal()], [responds_to(d_dev.conclusion)])
    d_dev.host.finish(disp_dev)
    op_dev_blk, = d_dev.step()[1]["operations"]
    assert "operation track" in op_dev_blk["commands"] and "awaits" not in op_dev_blk
    assert d_dev.track(disp_dev)["state"] == "committed"

    # Part B: reassessment (writes=False with contract) -> awaits publication before publish, track returns after publish
    d_arch = architect(GuidedYard(tmp_path / "arch", capsys))
    d_arch.with_config(planning="dev.review-cycle@2")
    d_arch.grant.write_text("{}")
    d_arch.journal
    corrected(d_arch)
    out_arch = d_arch.live()[1]
    disp_arch = out_arch["receipt"]["dispatchId"]
    d_arch.host.finish(disp_arch)

    waiting, = d_arch.step()[1]["operations"]
    assert (waiting["state"], waiting["commands"], waiting["awaits"]) == ("submitted", [], "publication")

    assert d_arch.publish(disp_arch, verdict(d_arch))[0] == 0
    after_pub, = d_arch.step()[1]["operations"]
    assert "operation track" in after_pub["commands"] and "awaits" not in after_pub


# --- G2-15 · Track before publication no longer closes the window (#117); close + --supersedes still recovers -----

@needs_opa
def test_g2_15_a_review_tracked_before_publication_is_published_and_committed(desk):
    corrected(desk)
    dispatch = desk.live()[1]["receipt"]["dispatchId"]
    assert desk.ends(dispatch)["state"] == "worker_completed"
    code, out = desk.publish(dispatch, verdict(desk))
    assert code == 0 and out["receipt"]["outcome"] == "answered" and len(desk.posted) == 1
    assert desk.track(dispatch)["state"] == "committed" and desk.step()[1]["status"] == "goal_satisfied"


@needs_opa
def test_g2_15_a_tracked_review_that_did_not_end_well_is_closed_and_superseded(desk):
    corrected(desk)
    out = desk.live()[1]
    dispatch, operation = out["receipt"]["dispatchId"], out["operation_id"]
    assert desk.ends(dispatch)["state"] == "worker_completed"
    desk.host.finish(dispatch, "cancelled", "exited")

    code, refused = desk.publish(dispatch, verdict(desk))
    assert code == 2 and refused["reasons"] == ["EXECUTION_NOT_PUBLISHABLE", "OPERATION_NOT_OPEN"] and desk.posted == []

    held, = desk.step()[1]["operations"]
    assert (held["state"], held["commands"], held["awaits"]) == ("worker_completed", ["operation close"], "another_attempt")

    run = json.loads(desk.record(dispatch)["expectation"])["execution"]
    grant = desk.path / "host/close.json"
    grant.write_text(json.dumps({
        "approved": True, "authority_id": "human-2", "expires_at": "2999-01-01T00:00:00Z", "profile": "p",
        "target": TARGET, "capabilities": ["abandon_operation"],
        "parameters_digest": parameters_digest({
            "repository": REPO, "pr": PR, "task_id": run["task"], "worktree": f"id:{run['worktree']}",
            "agent": run["runtime"]["launched"], "model": run["model"]["launched"],
        }),
    }))
    desk.run("--authorization", str(grant), "operation", "close", operation, "--profile", "p", "--reason", "tracked too early")

    # Without --supersedes -> denied (DUPLICATE_OR_UNCERTAIN)
    before = desk.counts()
    c_dup, out_dup = desk.live()
    assert c_dup == 2 and out_dup["status"] == "denied" and out_dup["reasons"] == ["DUPLICATE_OR_UNCERTAIN"]
    assert desk.counts() == before

    # With --supersedes -> succeeds, publishes, tracks committed/proven, goal_satisfied
    desk.grant_reassessment(supersedes=operation)
    c_ok, out_ok = desk.live("--supersedes", operation)
    assert c_ok == 0 and out_ok["proposal"]["parameters"]["supersedes"] == operation
    assert desk.publish(out_ok["receipt"]["dispatchId"], verdict(desk))[0] == 0
    assert desk.ends(out_ok["receipt"]["dispatchId"])["state"] == "committed"
    assert desk.step()[1]["status"] == "goal_satisfied"


# --- G2-16 · Recovery 4: fresh process proposes same step with identical proposal_sha256 -------------------------

@needs_opa
def test_g2_16_recovery_4_fresh_process_same_proposal_sha256(desk):
    blocking(desk)
    asked = desk.step(*CORRECT)[1]["proposal"]["parameters"]
    desk.serves = "developer"
    desk.authorize("dispatch_developer", asked=material("correction", findings=asked["findings"]))
    out1 = desk.live(*CORRECT)[1]
    d1 = out1["receipt"]["dispatchId"]
    desk.correction = (
        desk.deliver(d1, H2, "correction-report", [proposal()], [responds_to(desk.conclusion)])
        or ("issue_comment", desk.pull._number)
    )
    desk.host.finish(d1)
    assert desk.track(d1)["state"] == "committed"
    desk.older()

    # Capture exact GitHub answers so a fresh Python subprocess sees the exact same readings and journal.db
    gh_cache: dict[str, str] = {}
    orig_gh = desk.transports()["github"].runner

    def recording_gh(args):
        ans = orig_gh(args)
        gh_cache[json.dumps(list(args)[1:])] = ans
        return ans

    from sawe_orca.github import GitHub
    rt_rec = pilot_runtime(REPO, orca=desk.transports()["orca"], github=GitHub(runner=recording_gh),
                           validator=desk.validate, runtimes={})
    _, in_proc = desk.step(runtime=rt_rec)
    assert in_proc["status"] == "proposed" and in_proc["proposal"]["action"] == "request_reassessment"

    cache_file = desk.path / "gh_cache.json"
    cache_file.write_text(json.dumps(gh_cache))

    script = (
        "import json\n"
        "from pathlib import Path\n"
        "from acp_fixtures import REPO\n"
        "from sawe_orca.github import GitHub\n"
        "from sawe_orca.orca import Orca\n"
        "from sawe_orca.dispatch_pilot import guided_main, pilot_runtime\n"
        f"cache = json.loads(Path({str(cache_file)!r}).read_text())\n"
        "rt = pilot_runtime(REPO, orca=Orca(runner=lambda a: json.dumps({'ok': True, 'data': {'workers': [], 'hasMore': False}})),"
        " github=GitHub(runner=lambda a: cache[json.dumps(list(a)[1:])]), validator=lambda r: True, runtimes={})\n"
        f"code = guided_main([{TARGET!r}, '--task', {TASK!r}, '--worktree', {SELECTOR!r}, '--agent', {AGENT!r}, '--model', {MODEL!r}],"
        f" config_dir=Path({str(desk.path)!r}), state_dir=Path({str(desk.path / 'state')!r}),"
        f" authorization=Path({str(desk.grant)!r}), profile='p', repository=REPO, runtime=rt)\n"
        "assert code == 0\n"
    )
    proc = subprocess.run(
        [sys.executable, "-c", script], capture_output=True, text=True, check=True,
        env={**os.environ, "PYTHONPATH": f"{Path(guided.__file__).parents[1]}:{ROOT / 'tests'}:{ROOT / 'examples/documents'}"},
    )
    fresh = json.loads(proc.stdout)
    assert fresh["status"] == "proposed"
    assert fresh["proposal_sha256"] == in_proc["proposal_sha256"]
    assert fresh["proposal"] == in_proc["proposal"]


# --- G2-17 · Revision changes between plan and reserve -> refused, 0 workers started -----------------------------

@needs_opa
def test_g2_17_revision_changes_between_plan_and_reserve_refuses_without_starting_worker(desk):
    corrected(desk)
    _, prop = desk.step()
    rt = pilot_runtime(REPO, **desk.transports(), validator=desk.validate, runtimes={})
    orig_gp = rt.guided_parameters

    def race_head(*args, **kwargs):
        res = orig_gp(*args, **kwargs)
        desk.pull.head = "e" * 40  # PR head advances after plan and before reserve/policy
        return res

    rt.guided_parameters = race_head
    code, out = desk.step("--confirm", prop["proposal_sha256"], "--live", runtime=rt)
    assert code in (1, 2) and out["status"] in ("denied", "error")
    assert desk.started == []


# --- G2-18 · Default CLI and @1 profile on pilot host ------------------------------------------------------------

@needs_opa
def test_g2_18_default_cli_and_v1_profile_on_pilot_host(desk):
    corrected(desk)
    # 1. Default CLI (OrcaRuntime) does not support step
    assert getattr(OrcaRuntime, "supports_guided", False) is not True
    err = desk.run("step", TARGET, "--profile", "p", code=1)
    assert err["status"] == "error" and "does not support step" in err["message"]
    got = orca_cli.main(["--config-dir", str(desk.path), "--state-dir", str(desk.path / "state"),
                         "step", TARGET, "--profile", "p"])
    out_cli = json.loads(desk.capsys.readouterr().out)
    assert got == 1 and "does not support step" in out_cli["message"]

    # 2. Profile with @1 on pilot host -> no_direct_capability (reassessment) / purpose_undeclared (correction)
    desk.with_config(planning="dev.review-cycle@1")
    before = desk.counts()
    c_reass, o_reass = desk.step()
    assert (c_reass, o_reass["status"], codes(o_reass)) == (0, "blocked", ["no_direct_capability"])

    # With a custom @1-like profile where correction has capability without purpose (plan with correction goal via monkeypatch
    # or directly via guided_parameters): already verified for @1 correction below
    rt = pilot_runtime(REPO, **desk.transports(), validator=desk.validate, runtimes={})
    profile = load_profile(desk.path / "profiles/p.json")
    with pytest.raises(guided.Blocked) as exc:
        rt.guided_parameters({"action": "request_correction", "stage": "corrections", "capability": "dispatch_developer"},
                             {"snapshot": {"head": H2, "base": BASE}, "blocking_open_findings": []},
                             profile, TARGET, task_id=TASK, worktree=SELECTOR, agent=AGENT, model=MODEL)
    assert exc.value.reason["code"] == "purpose_undeclared"
    assert desk.counts() == before and desk.started == []


# --- G2-19 · guided_main input hardening (refused before reading anything) ---------------------------------------

@pytest.mark.parametrize("bad_argv", [
    [TARGET, "--task", TASK, "--worktree", SELECTOR, "--agent", AGENT, "--model", MODEL, "--unknown", "x"],
    [TARGET, "--ta", TASK, "--worktree", SELECTOR, "--agent", AGENT, "--model", MODEL],
    [TARGET, "--task", TASK, "--worktree", SELECTOR, "--agent", AGENT, "--model", MODEL, "--", "--live"],
    ["other/repo#1", "--task", TASK, "--worktree", SELECTOR, "--agent", AGENT, "--model", MODEL],
    [TARGET, "--task", TASK, "--worktree", SELECTOR, "--agent", AGENT, "--model", MODEL, "--confirm", "a" * 64],
    [TARGET, "--task", TASK, "--worktree", SELECTOR, "--agent", AGENT, "--model", MODEL, "--live"],
    [TARGET, "--task", TASK, "--worktree", SELECTOR, "--agent", AGENT, "--model", MODEL, "--confirm", "short", "--live"],
    [TARGET, "--task", TASK, "--worktree", SELECTOR, "--agent", AGENT, "--model", MODEL, "--confirm", "A" * 64, "--live"],
    [TARGET, "--task", TASK, "--worktree", SELECTOR, "--agent", AGENT, "--model", MODEL, "--confirm", "z" * 64, "--live"],
    [TARGET, "--task", TASK, "--worktree", SELECTOR, "--agent", AGENT, "--model", MODEL, "--supersedes", "bad_id"],
    [TARGET, "--task", "", "--worktree", SELECTOR, "--agent", AGENT, "--model", MODEL],
    [TARGET, "--task", "-flag", "--worktree", SELECTOR, "--agent", AGENT, "--model", MODEL],
    [TARGET, "--task", TASK, "--worktree", SELECTOR, "--agent", AGENT, "--model", MODEL, "--config-dir", "/tmp"],
    [TARGET, "--task", TASK, "--worktree", SELECTOR, "--agent", AGENT, "--model", MODEL, "--state-dir", "/tmp"],
    [TARGET, "--task", TASK, "--worktree", SELECTOR, "--agent", AGENT, "--model", MODEL, "--authorization", "/tmp/a.json"],
    [TARGET, "--task", TASK, "--worktree", SELECTOR, "--agent", AGENT, "--model", MODEL, "--config", "/tmp/a.json"],
    [TARGET, "--task", TASK, "--worktree", SELECTOR, "--agent", AGENT, "--model", MODEL, "--profile", "other"],
])
def test_g2_19_guided_main_input_hardening(tmp_path, capsys, bad_argv):
    class NeverCalledRuntime:
        def __getattr__(self, name):
            raise AssertionError(f"runtime.{name} must not be touched when guided_main refuses input")

    code = guided_main(
        bad_argv, config_dir=tmp_path, state_dir=tmp_path / "state",
        authorization=tmp_path / "auth.json", profile="p", repository=REPO,
        runtime=NeverCalledRuntime(),
    )
    out = json.loads(capsys.readouterr().out)
    assert code == 1 and out["status"] == "error" and out["type"] == "Refused"
    assert not (tmp_path / "state").exists()


# --- G2-20 · C-4: @1 profiles identical to main@7858095 recorded baseline ----------------------------------------

@needs_opa
def test_g2_20_c4_v1_profiles_identical_to_main_7858095_baseline(tmp_path, capsys, monkeypatch):
    import itertools
    import uuid
    import acp_fixtures

    monkeypatch.setattr(acp_fixtures, "now", lambda: "2026-12-21T12:00:00Z")
    seq = itertools.count(1)
    monkeypatch.setattr(acp_fixtures, "uuid", type("U", (), {"uuid4": staticmethod(lambda: uuid.UUID(int=next(seq)))})())
    pull, arch = reviewed()
    pull.head = H2
    pull.report("correction-report", [proposal()], [responds_to(arch)])
    sw = Software(tmp_path, capsys, pull, planning_ref="dev.review-cycle@1")
    p_plain = sw.plan()
    p_bind = sw.plan("--bindings")
    p_ir = sw.plan("--ir")
    p_pddl = sw.plan("--pddl")
    p_all = sw.plan("--bindings", "--ir", "--pddl")
    nxt = sw.run("next", f"{REPO}#{PR}", "--profile", "p")
    chk = sw.run("check", f"{REPO}#{PR}", "--profile", "p", "--task", "t1", "--worktree", "identity:wt",
                 "--agent", "codex", "--model", "m1", code=1)

    assert p_plain == V1_BASELINE["plan"]
    assert p_bind == V1_BASELINE["plan_bindings"]
    assert p_ir == V1_BASELINE["plan_ir"]
    assert p_pddl == V1_BASELINE["plan_pddl"]
    assert p_all == V1_BASELINE["plan_all"]
    nxt_cmp = {**nxt, "work_unit_record": {k: v for k, v in nxt["work_unit_record"].items() if k != "updated_at"}}
    base_nxt = {**V1_BASELINE["next"],
                "work_unit_record": {k: v for k, v in V1_BASELINE["next"]["work_unit_record"].items() if k != "updated_at"}}
    assert nxt_cmp == base_nxt
    assert chk == V1_BASELINE["check"]
    assert all("purpose" not in step for step in p_plain["steps"])
    assert all("purpose" not in b for b in p_bind["action_bindings"])


# --- G2-22 · Limits of D-G2-9: consecutive proposals match; next in between changes digest -----------------------

@needs_opa
def test_g2_22_d_g2_9_two_proposals_equal_but_next_in_between_changes_digest(desk):
    corrected(desk)
    first = desk.step()[1]["proposal_sha256"]
    assert desk.step()[1]["proposal_sha256"] == first
    desk.next()
    second = desk.step()[1]["proposal_sha256"]
    desk.next()
    assert len({first, second, desk.step()[1]["proposal_sha256"]}) == 3


# --- G2-23 · Layer independence, catalog @2 structure, binding_key & implementation registry ---------------------

def test_g2_23_layer_independence_catalog_v2_and_binding_key():
    # Catalog @2 has owed_reviews_reported as default goal plus correction_awaiting_reassessment
    assert "dev.review-cycle@1" in dev_planning.OFFERED and "dev.review-cycle@2" in dev_planning.OFFERED
    cat2 = dev_planning.OFFERED["dev.review-cycle@2"]
    assert cat2["default_goal"] == "owed_reviews_reported"
    assert cat2["goals"]["correction_awaiting_reassessment"] == {"reassessment_required": True}
    assert dev_planning.BOUND == frozenset({"dev.review-cycle@2"})

    # binding_key includes purpose ONLY when set (and changes key when purpose differs)
    t_plain = {"name": "act", "capability": "c", "requires": {"a": True}}
    t_purp = {**t_plain, "purpose": "p1"}
    a_plain = planning.Action("act", "s", "c", False, None, (("b", True),))
    a_purp1 = planning.Action("act", "s", "c", False, None, (("b", True),), "p1")
    a_purp2 = planning.Action("act", "s", "c", False, None, (("b", True),), "p2")
    assert len(planning.binding_key(a_plain, t_plain)) == 5
    assert len(planning.binding_key(a_purp1, t_purp)) == 6
    assert planning.binding_key(a_purp1, t_purp) != planning.binding_key(a_purp2, t_purp)

    # GuidedRuntime reports sawe_orca.purposed_dispatch@1 for all 3 CAPABILITIES (never legacy dispatch_developer@1)
    rt = pilot_runtime(REPO)
    assert isinstance(rt, GuidedRuntime)
    impls = rt.binding_registries()["implementations"]
    assert impls == {(EXECUTOR, name): "sawe_orca.purposed_dispatch@1" for name in CAPABILITIES}
    assert "sawe_orca.dispatch_developer@1" not in impls.values()
