"""G-3 Parte A (#93, R96-01..R96-03, D-G3-1): worker-aware blocked guidance for unpublished reviews,
two-capability host requirement, non-'p' profile name, and documentation ratification of G-2.

Everything runs in temporary directories with simulated GitHub and Orca; nothing launches live workers
or touches XDG state.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from acp_fixtures import H2, H3, REPO, proposal, responds_to
from sawe_orca.dispatch_pilot import GuidedRuntime, guided_main, pilot_runtime
from sawe_orca.github import GitHubError, GitHubMismatch
from sawe_orca.orca import OrcaError
from test_dispatch_contracts_and_pilot import AGENT, SELECTOR, TARGET, TASK, architect, material
from test_documents import needs_opa
from test_managed import MODEL
from test_software_guided_step import CORRECT, GuidedYard, blocking, codes, corrected, verdict

ROOT = Path(__file__).resolve().parents[1]
# What the guided step says of publishing a review whose worker ended well (A-05 of 1.2.0).
POSSIBLE = {"possible": True, "reasons": [], "authorization": "in_time"}
MOVED = {"possible": False, "reasons": ["SNAPSHOT_CHANGED"], "authorization": "in_time"}


@pytest.fixture
def desk(tmp_path, capsys):
    d = architect(GuidedYard(tmp_path, capsys))
    d.with_config(planning="dev.review-cycle@2")
    d.grant.write_text("{}")
    d.journal
    return d


# --- G3-01 · Reassessment submitted, worker running --------------------------------------------------------------

@needs_opa
@pytest.mark.parametrize("liveness", ["live", "running"])
def test_g3_01_reassessment_submitted_worker_running(desk, liveness):
    corrected(desk)
    out = desk.live()[1]
    dispatch = out["receipt"]["dispatchId"]
    desk.host.workers[dispatch]["projection"]["liveness"]["verdict"] = liveness
    before = desk.counts()
    code, blocked = desk.step()
    assert code == 0 and blocked["status"] == "blocked"
    op, = blocked["operations"]
    assert op == {"operation_id": out["operation_id"], "state": "submitted", "commands": [],
                  "awaits": "publication", "worker": "running"}
    assert desk.counts() == before


# --- G3-02 · Worker succeeded before publication, then after publication -----------------------------------------

@needs_opa
def test_g3_02_reassessment_submitted_worker_succeeded_and_after_publish(desk):
    corrected(desk)
    out = desk.live()[1]
    dispatch = out["receipt"]["dispatchId"]
    desk.host.finish(dispatch, "succeeded", "exited")

    before = desk.counts()
    code, blocked = desk.step()
    assert code == 0 and blocked["status"] == "blocked"
    op, = blocked["operations"]
    assert op == {"operation_id": out["operation_id"], "state": "submitted", "commands": [],
                  "awaits": "publication", "worker": "succeeded", "publication": POSSIBLE}
    assert desk.counts() == before

    # A call that is known not to have been sent changes nothing of it (R124-13); one in doubt does.
    record = desk.journal.get(out["operation_id"])
    binding = json.loads(record["expectation"])["contract"]["binding"]
    call = desk.journal.begin_call(out["operation_id"], execution=binding["execution"], effect="review", intent={})[0]["call_id"]
    assert "awaits" not in desk.step()[1]["operations"][0]
    desk.journal.record_call(out["operation_id"], call, unsent="authorization_expired")
    assert desk.step()[1]["operations"] == [op]

    # After publication via review_pilot: operation track returns and worker/awaits disappear
    assert desk.publish(dispatch, verdict(desk))[0] == 0
    _, after_pub = desk.step()
    op_after, = after_pub["operations"]
    assert "operation track" in op_after["commands"]
    assert "worker" not in op_after and "awaits" not in op_after


# --- G3-03 · Worker failed -> track -> failed -> supersedes required ---------------------------------------------

@needs_opa
def test_g3_03_reassessment_submitted_worker_failed_and_supersedes_recovery(desk):
    corrected(desk)
    out = desk.live()[1]
    dispatch, op_id = out["receipt"]["dispatchId"], out["operation_id"]
    desk.host.finish(dispatch, "failed", "exited")

    before = desk.counts()
    code, blocked = desk.step()
    assert code == 0 and blocked["status"] == "blocked"
    op, = blocked["operations"]
    assert op["worker"] == "failed" and "operation track" in op["commands"] and "awaits" not in op
    assert desk.counts() == before

    assert desk.track(dispatch)["state"] == "failed"

    # Next step proposes again; without --supersedes policy denies DUPLICATE_OR_UNCERTAIN, with it succeeds
    _, prop = desk.step()
    assert prop["status"] == "proposed" and prop["proposal"]["action"] == "request_reassessment"
    c_dup, out_dup = desk.live()
    assert c_dup == 2 and out_dup["status"] == "denied" and out_dup["reasons"] == ["DUPLICATE_OR_UNCERTAIN"]

    desk.grant_reassessment(supersedes=op_id)
    c_ok, out_ok = desk.live("--supersedes", op_id)
    assert c_ok == 0 and out_ok["status"] == "submitted" and out_ok["proposal"]["parameters"]["supersedes"] == op_id


# --- G3-04 · Worker cancelled -> track -> worker_completed -> operation close ------------------------------------

@needs_opa
def test_g3_04_reassessment_submitted_worker_cancelled_and_close_guidance(desk):
    corrected(desk)
    out = desk.live()[1]
    dispatch = out["receipt"]["dispatchId"]
    desk.host.finish(dispatch, "cancelled", "exited")

    before = desk.counts()
    code, blocked = desk.step()
    assert code == 0 and blocked["status"] == "blocked"
    op, = blocked["operations"]
    assert op["worker"] == "cancelled" and "operation track" in op["commands"] and "awaits" not in op
    assert desk.counts() == before

    assert desk.track(dispatch)["state"] == "worker_completed"
    _, after_track = desk.step()
    held, = after_track["operations"]
    assert held["state"] == "worker_completed" and held["commands"] == ["operation close"]
    assert held["awaits"] == "another_attempt" and held["worker"] == "cancelled"


# --- A-05 of 1.2.0 (#117) · A review already tracked: published if its worker ended well, another attempt if not --------

@needs_opa
@pytest.mark.parametrize("state, liveness, worker, awaits", [
    ("succeeded", "exited", "succeeded", "publication"), ("failed", "exited", "failed", "another_attempt"),
    ("cancelled", "exited", "cancelled", "another_attempt"), ("ready", "live", "running", "another_attempt"),
    ("succeeded", "unverifiable", "unknown", "another_attempt")])
def test_a05_a_tracked_review_awaits_what_its_worker_allows(desk, state, liveness, worker, awaits):
    corrected(desk)
    out = desk.live()[1]
    dispatch = out["receipt"]["dispatchId"]
    assert desk.ends(dispatch)["state"] == "worker_completed"
    desk.host.finish(dispatch, state, liveness)
    before = desk.counts()
    op, = desk.step()[1]["operations"]
    assert op == {"operation_id": out["operation_id"], "state": "worker_completed", "commands": ["operation close"],
                  "awaits": awaits, "worker": worker, **({"publication": POSSIBLE} if worker == "succeeded" else {})}
    assert desk.counts() == before


NOT_READ = {"possible": None, "reasons": ["GITHUB_UNAVAILABLE"], "authorization": "in_time"}


@needs_opa
@pytest.mark.parametrize("tracked", [False, True], ids=["submitted", "worker_completed"])
@pytest.mark.parametrize("change, publication", [
    ({"headRefOid": H3}, MOVED), ({"baseRefOid": H3}, MOVED), ({"state": "CLOSED"}, MOVED),
    (GitHubError("HTTP 502"), NOT_READ), (GitHubMismatch("of another PR"), NOT_READ), ({"headRefOid": None}, NOT_READ),
    ({"baseRefOid": ""}, NOT_READ), ({"state": None}, NOT_READ)])
def test_a05_what_is_still_possible_is_told_of_the_pr_as_it_is_now(desk, monkeypatch, tracked, change, publication):
    """Mutations 17 and 18: a report of other revisions is not waited for, and a PR that was not read rules out nothing."""
    corrected(desk)
    out = desk.live()[1]
    dispatch = out["receipt"]["dispatchId"]
    desk.host.finish(dispatch, "succeeded", "exited")
    if tracked:
        assert desk.track(dispatch)["state"] == "worker_completed"
    guided, pull = GuidedRuntime.guided_operations, GuidedRuntime._pull

    def changed(self, *asked):
        if isinstance(change, Exception):
            raise change
        return {**pull(self, *asked), **change}

    def then(self, *given):  # the PR changes after the plan was made
        with monkeypatch.context() as patch:
            patch.setattr(GuidedRuntime, "_pull", changed)
            return guided(self, *given)
    monkeypatch.setattr(GuidedRuntime, "guided_operations", then)
    before = desk.counts()
    op, = desk.step()[1]["operations"]
    over = publication["possible"] is False
    assert op == {"operation_id": out["operation_id"], "state": "worker_completed" if tracked else "submitted",
                  "commands": ["operation close"] if tracked else ["operation track"] if over else [],
                  "awaits": "another_attempt" if over else "publication", "worker": "succeeded", "publication": publication}
    assert desk.counts() == before


@needs_opa
@pytest.mark.parametrize("tracked", [False, True], ids=["submitted", "worker_completed"])
@pytest.mark.parametrize("expires_at, given", [
    ("2000-01-01T00:00:00Z", "expired"), (None, "unknown"), ("2000-01-01T00:00:00", "unknown"), ("soon", "unknown")])
def test_a05_an_authorization_that_expired_makes_nothing_impossible(desk, tracked, expires_at, given):
    corrected(desk)
    out = desk.live()[1]
    desk.host.finish(out["receipt"]["dispatchId"], "succeeded", "exited")
    if tracked:
        assert desk.track(out["receipt"]["dispatchId"])["state"] == "worker_completed"
    recorded = json.loads(desk.journal.get(out["operation_id"])["expectation"])
    recorded["authority"]["expires_at"] = expires_at
    with desk.journal.transaction() as connection:
        connection.execute("update operations set expectation=? where operation_id=?", (json.dumps(recorded), out["operation_id"]))
    op, = desk.step()[1]["operations"]
    assert op["awaits"] == "publication" and op["publication"] == {
        "possible": True, "reasons": ["AUTHORIZATION_EXPIRED"] if given == "expired" else [], "authorization": given}


@needs_opa
def test_a05_a_review_whose_pr_moved_is_told_without_simulating_when(desk):
    corrected(desk)
    out = desk.live()[1]
    desk.host.finish(out["receipt"]["dispatchId"], "succeeded", "exited")
    desk.pull.head = H3
    op, = desk.step()[1]["operations"]
    assert op["publication"] == MOVED and op["commands"] == ["operation track"]


# --- G3-05 · Orca unavailable, other execution, or unclear liveness -> unknown, never track ----------------------

@needs_opa
@pytest.mark.parametrize("fault", ["orca_error", "other_run", "other_task", "liveness_unverifiable", "state_stopped"])
def test_g3_05_worker_unknown_on_orca_error_other_execution_or_unclear_liveness(desk, fault):
    corrected(desk)
    out = desk.live()[1]
    dispatch = out["receipt"]["dispatchId"]
    # Default to exited/failed so if a check is skipped (e.g. same_execution or liveness), track WOULD wrongly appear!
    desk.host.finish(dispatch, "failed", "exited")

    if fault == "other_run":
        desk.host.workers[dispatch]["dispatch"]["runId"] = "run_other"
    elif fault == "other_task":
        desk.host.workers[dispatch]["dispatch"]["taskId"] = "task_other"
    elif fault == "liveness_unverifiable":
        desk.host.workers[dispatch]["projection"]["liveness"]["verdict"] = "unverifiable"
    elif fault == "state_stopped":
        desk.host.workers[dispatch]["worker"]["state"] = "stopped"

    rt = pilot_runtime(REPO, **desk.transports(), validator=desk.validate, runtimes={})
    if fault == "orca_error":
        def boom(_dispatch_id):
            raise OrcaError("orca down")
        rt.worker = boom

    before = desk.counts()
    code, blocked = desk.step(runtime=rt)
    assert code == 0 and blocked["status"] == "blocked"
    op, = blocked["operations"]
    assert op == {"operation_id": out["operation_id"], "state": "submitted", "commands": [],
                  "awaits": "publication", "worker": "unknown"}
    assert "operation track" not in op["commands"]
    assert desk.counts() == before


# --- G3-06 · Correction and published review: no worker field and no worker-show; worker_completed asks once (#117) -

@needs_opa
def test_g3_06_no_worker_field_and_no_worker_show_for_correction_or_published(tmp_path, capsys):
    # 1. Correction (writes=True) in submitted
    d_dev = architect(GuidedYard(tmp_path / "dev", capsys))
    d_dev.with_config(planning="dev.review-cycle@2")
    d_dev.grant.write_text("{}")
    d_dev.journal
    blocking(d_dev)
    asked = d_dev.step(*CORRECT)[1]["proposal"]["parameters"]
    d_dev.serves = "developer"
    d_dev.authorize("dispatch_developer", asked=material("correction", findings=asked["findings"]))
    d_dev.live(*CORRECT)
    d_dev.asked.clear()
    _, blk_dev = d_dev.step()
    op_dev, = blk_dev["operations"]
    assert "worker" not in op_dev and "awaits" not in op_dev and "operation track" in op_dev["commands"]
    assert not any(call[:2] == ("orchestration", "worker-show") for call in d_dev.asked)

    # 2. Review in worker_completed (no publish call): since 1.2.0 only its worker says whether it may still be published
    d_wc = architect(GuidedYard(tmp_path / "wc", capsys))
    d_wc.with_config(planning="dev.review-cycle@2")
    d_wc.grant.write_text("{}")
    d_wc.journal
    corrected(d_wc)
    out_wc = d_wc.live()[1]
    assert d_wc.ends(out_wc["receipt"]["dispatchId"])["state"] == "worker_completed"
    d_wc.asked.clear()
    _, blk_wc = d_wc.step()
    op_wc, = blk_wc["operations"]
    assert op_wc == {"operation_id": out_wc["operation_id"], "state": "worker_completed",
                     "commands": ["operation close"], "awaits": "publication", "worker": "succeeded",
                     "publication": POSSIBLE}
    assert [call[:2] for call in d_wc.asked if call[0] == "orchestration"] == [("orchestration", "worker-show")]

    # 3. Review with recorded publish call
    d_pub = architect(GuidedYard(tmp_path / "pub", capsys))
    d_pub.with_config(planning="dev.review-cycle@2")
    d_pub.grant.write_text("{}")
    d_pub.journal
    corrected(d_pub)
    out_pub = d_pub.live()[1]
    disp_pub = out_pub["receipt"]["dispatchId"]
    d_pub.host.finish(disp_pub)
    assert d_pub.publish(disp_pub, verdict(d_pub))[0] == 0
    d_pub.asked.clear()
    _, blk_pub = d_pub.step()
    op_pub, = blk_pub["operations"]
    assert "worker" not in op_pub and "awaits" not in op_pub and "operation track" in op_pub["commands"]
    assert not any(call[:2] == ("orchestration", "worker-show") for call in d_pub.asked)


# --- G3-07 · Read-only: journal unchanged and Orca receives only worker-show -------------------------------------

@needs_opa
def test_g3_07_read_only_and_only_worker_show_sent_to_orca(desk):
    corrected(desk)
    out = desk.live()[1]
    dispatch = out["receipt"]["dispatchId"]
    desk.host.finish(dispatch, "succeeded", "exited")

    db_path = desk.path / "state/journal.db"
    counts_before = desk.counts()
    sha_before = hashlib.sha256(db_path.read_bytes()).hexdigest()
    desk.asked.clear()

    code, blocked = desk.step()
    assert code == 0 and blocked["status"] == "blocked"
    assert blocked["operations"][0]["worker"] == "succeeded"
    assert desk.counts() == counts_before
    assert hashlib.sha256(db_path.read_bytes()).hexdigest() == sha_before
    assert desk.asked and all(call[:2] == ("orchestration", "worker-show") for call in desk.asked)


# --- G3-08 · Host with one capability blocks bindings_incomplete; with both proposes -----------------------------

@needs_opa
def test_g3_08_host_requires_both_developer_and_architect_capabilities(tmp_path, capsys):
    # Correction step with ONLY dispatch_developer -> bindings_incomplete
    d1 = architect(GuidedYard(tmp_path / "dev_only", capsys))
    d1.with_config(planning="dev.review-cycle@2")
    d1.grant.write_text("{}")
    d1.journal
    blocking(d1)
    rt_dev_only = pilot_runtime(REPO, capabilities=("dispatch_developer",),
                                **d1.transports(), validator=d1.validate, runtimes={})
    c1, o1 = d1.step(*CORRECT, runtime=rt_dev_only)
    assert c1 == 0 and o1["status"] == "blocked" and codes(o1) == ["bindings_incomplete"]

    # Reassessment step with ONLY dispatch_architect -> bindings_incomplete
    d2 = architect(GuidedYard(tmp_path / "arch_only", capsys))
    d2.with_config(planning="dev.review-cycle@2")
    d2.grant.write_text("{}")
    d2.journal
    corrected(d2)
    rt_arch_only = pilot_runtime(REPO, capabilities=("dispatch_architect",),
                                 **d2.transports(), validator=d2.validate, runtimes={})
    c2, o2 = d2.step(runtime=rt_arch_only)
    assert c2 == 0 and o2["status"] == "blocked" and codes(o2) == ["bindings_incomplete"]

    # With BOTH capabilities -> proposed on both goals
    rt_both_1 = pilot_runtime(REPO, capabilities=("dispatch_developer", "dispatch_architect"),
                              **d1.transports(), validator=d1.validate, runtimes={})
    assert d1.step(*CORRECT, runtime=rt_both_1)[1]["status"] == "proposed"
    rt_both_2 = pilot_runtime(REPO, capabilities=("dispatch_developer", "dispatch_architect"),
                              **d2.transports(), validator=d2.validate, runtimes={})
    assert d2.step(runtime=rt_both_2)[1]["status"] == "proposed"


# --- G3-09 · Profile with name different from 'p' works for propose and --live -----------------------------------

@needs_opa
def test_g3_09_non_p_profile_name_propose_and_live_succeed(desk):
    corrected(desk)
    # Rename profile from 'p' to 'toolbox-pilot'
    p_data = json.loads((desk.path / "profiles/p.json").read_text())
    p_data["name"] = "toolbox-pilot"
    (desk.path / "profiles/toolbox-pilot.json").write_text(json.dumps(p_data))
    (desk.path / "profiles/p.json").unlink()

    # Re-issue grant bound to profile 'toolbox-pilot'
    grant = json.loads(desk.grant.read_text())
    grant["profile"] = "toolbox-pilot"
    desk.grant.write_text(json.dumps(grant))

    rt = pilot_runtime(REPO, **desk.transports(), validator=desk.validate, runtimes={})
    argv_base = [TARGET, "--task", TASK, "--worktree", SELECTOR, "--agent", AGENT, "--model", MODEL]
    c_prop = guided_main(argv_base, config_dir=desk.path, state_dir=desk.path / "state",
                         authorization=desk.grant, profile="toolbox-pilot", repository=REPO, runtime=rt)
    prop = json.loads(desk.capsys.readouterr().out)
    assert c_prop == 0 and prop["status"] == "proposed" and prop["proposal"]["action"] == "request_reassessment"

    c_live = guided_main([*argv_base, "--confirm", prop["proposal_sha256"], "--live"],
                         config_dir=desk.path, state_dir=desk.path / "state",
                         authorization=desk.grant, profile="toolbox-pilot", repository=REPO, runtime=rt)
    sub = json.loads(desk.capsys.readouterr().out)
    assert c_live == 0 and sub["status"] == "submitted" and sub["operation_id"]
    op = desk.journal.get(sub["operation_id"])
    assert op["profile"] == "toolbox-pilot"
    assert desk.basis(sub["operation_id"])["proposal_sha256"] == prop["proposal_sha256"]


# --- G3-10 · Documentation ratifies G-2, records Fast Downward on @2, D-G3-1 and two capabilities ----------------

def test_g3_10_docs_ratify_g2_and_record_fast_downward_and_g3_a():
    f06 = (ROOT / "docs/architecture/f06-planning-shadow.md").read_text(encoding="utf-8")
    assert "ainda não foi executada sobre `@2`" not in f06
    assert "up_fast_downward" in f06 and "665e835" in f06 and "1.0.0" in f06 and "11 casos" in f06

    current = (ROOT / "docs/architecture/current.md").read_text(encoding="utf-8")
    assert "D-G2-1 a D-G2-9 estão **propostas**" not in current
    assert "D-G2-1 a D-G2-9 **propostas**" not in current
    assert current.count("D-G2-1 a D-G2-9 **ratificadas pelo mantenedor no merge da #96 (22/12/2026)**") == 2
    assert current.count("D-G3-1 **ratificada pelo mantenedor no merge da #97 (22/12/2026)**") == 2
    assert "D-G3-1 (proposta)" not in current
    assert "bindings_incomplete" in current and "`dispatch_developer` e `dispatch_architect`" in current

    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert "live pilot (G-3)" in agents and "future increments" in agents
