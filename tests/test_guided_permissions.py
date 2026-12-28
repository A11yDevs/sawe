"""The guided cycle when the profile gives each purpose a permission set (RC-Q01 to RC-Q03 of 1.2.0).

docs/specs/1.2.0/qualificacao-operacional.md, §11. The set, the hosts, the policy and the journal are the real ones; OpenCode, Orca and GitHub
are simulated, and no worker is launched.
"""
from __future__ import annotations

import json
import subprocess

import pytest

from acp_fixtures import H2, REPO, proposal, responds_to
from orca_fixtures import worktree
from sawe import cli
from sawe.authorization import parameters_digest
from sawe_orca import permissions
from sawe_orca.dispatch_pilot import permissions_main, pilot_runtime
from sawe_orca.opencode import OpenCode
from test_dispatch_contracts_and_pilot import REVIEWS, architect, material
from test_documents import needs_opa
from test_managed import OPERATIONS
from test_permissions_opencode import BUILT_IN, waited  # noqa: F401 - the wait of every test here
from test_software_guided_step import CORRECT, GuidedYard, blocking, codes, verdict

pytestmark = needs_opa
CODE = {"schema": permissions.SCHEMA, "other": "deny", "hours": 2, "groups": ["inspect", "test", "deliver", "commit", "publish"], "read": [],
        "write": ["."], "run": [], "must": ["git push origin HEAD"]}
READS = {"schema": permissions.SCHEMA, "other": "deny", "hours": 2, "groups": ["inspect", "deliver"], "read": [], "write": ["review.md"], "run": [], "must": ["git status"]}
REFS = {"correction": {"name": "code", "sha256": parameters_digest({**CODE, "base": ["develop"]})},
        "reassessment": {"name": "reads", "sha256": parameters_digest(READS)}}


class Workshop(GuidedYard):
    """The developer and the architect on OpenCode, each with a worktree and a set of its own."""

    def __init__(self, path, capsys):
        super().__init__(path, capsys)
        self.state, self.folders = path / "state", {p: path / p for p in REFS}
        for name, folder in self.folders.items():
            subprocess.run(["git", "init", "-q", "-b", f"feat/{name}", str(folder)], check=True)
        self.trees = [worktree(path=str(folder)) for folder in self.folders.values()]
        operations = json.loads(json.dumps(OPERATIONS))
        operations.update(permission_sets={"code": CODE, "reads": READS}, contracts=list(REVIEWS))
        operations["purposes"]["correction"]["permissions"], operations["purposes"]["reassessment"]["permissions"] = "code", "reads"
        self.with_config(operations=operations, integration_branches=["develop"], planning="dev.review-cycle@2")
        self.grant.write_text("{}")
        self.journal

    def selector(self, purpose):
        return f"id:repo::{self.folders[purpose]}"

    def orca(self, args):
        answer = super().orca(args)
        if args[1:3] == ["orchestration", "worker-start"]:  # the worker is in the worktree that was asked for
            folder = args[args.index("--worktree") + 1].rpartition("::")[2]
            dispatch = f"ctx_{100 + len(self.started):012x}"
            self.host.sessions[dispatch]["directory"] = folder
            self.host.workers[dispatch]["worker"]["worktreeId"] = f"repo::{folder}"
        return answer

    def opencode(self, args, directory):
        if args[1:] != ["debug", "agents"]:
            return self.host.opencode(args, directory)
        file = self.path / directory / ".opencode/opencode.json"
        found = json.loads(file.read_text())["agents"] if file.exists() else {}
        return json.dumps([{"id": "build", "permissions": BUILT_IN}, *({"id": k, "permissions": [*BUILT_IN, *v["permissions"]]} for k, v in found.items())])

    def hosted(self):
        return pilot_runtime(REPO, **self.transports(), validator=self.validate, runtimes={"opencode": OpenCode(runner=self.opencode)})

    def permissions(self, action, purpose):
        asked = ["--purpose", purpose] if action != "remove" else []
        code = permissions_main([action, *asked, "--worktree", self.selector(purpose), "--agent", "opencode"], config_dir=self.path,
                                state_dir=self.state, profile="p", repository=REPO, runtime=self.hosted())
        return code, json.loads(self.capsys.readouterr().out)

    def applied(self, purpose):
        assert self.permissions("apply", purpose)[1]["status"] == "applied"

    def asks(self, purpose, *extra):
        return self.step(*(CORRECT if purpose == "correction" else ()), *extra, worktree=self.selector(purpose))

    def allows(self, purpose, proposed, **change):
        given = {k: v for k, v in proposed["proposal"]["parameters"].items() if k in ("head", "base", "findings")}
        self.authorize("dispatch_developer" if purpose == "correction" else "dispatch_architect",
                       asked=material(purpose, worktree=self.selector(purpose), **{"permissions": REFS[purpose], **given, **change}))

    def tracks(self, dispatch):
        code = cli.main(["--config-dir", str(self.path), "--state-dir", str(self.state), "operation", "track", dispatch, "--profile", "p"],
                        runtimes=[self.hosted()])
        out = json.loads(self.capsys.readouterr().out)
        assert code == 0, out
        return out

    def corrects(self, dispatch):
        self.deliver(dispatch, H2, "correction-report", [proposal()], [responds_to(self.conclusion)])
        self.correction = ("issue_comment", self.pull._number)
        self.host.finish(dispatch)


@pytest.fixture
def shop(tmp_path, capsys):
    made = Workshop(tmp_path, capsys)
    blocking(made)
    made.serves = "developer"
    return made


def started(shop, purpose):
    """One step, proposed, authorized with its set, confirmed and dispatched."""
    proposed = shop.asks(purpose)[1]
    assert proposed["status"] == "proposed" and proposed["proposal"]["purpose"] == purpose, proposed
    shop.applied(purpose)
    shop.allows(purpose, proposed)
    code, out = shop.asks(purpose, "--confirm", proposed["proposal_sha256"], "--live")
    assert code == 0 and out["status"] == "submitted", out
    dispatch = out["receipt"]["dispatchId"]
    basis = shop.basis(out["operation_id"])
    assert shop.kinds(out["operation_id"]) == ["intended", "guided_basis", "attempt", "submitted"]
    assert (basis["proposal"], basis["proposal_sha256"]) == (proposed["proposal"], proposed["proposal_sha256"])
    assert shop.expected(dispatch)["permissions"]["ref"] == REFS[purpose]
    return dispatch


def test_rc_q01_the_whole_cycle_with_a_set_for_each_purpose(shop):
    first = started(shop, "correction")
    shop.corrects(first)
    seen = shop.tracks(first)
    assert (seen["state"], seen["observation"]["objective"]["status"]) == ("committed", "proven"), seen
    assert seen["observation"]["permissions_in_force"] is True
    shop.older()
    shop.serves = "architect"
    second = started(shop, "reassessment")
    shop.host.finish(second)
    waiting = shop.asks("reassessment")[1]
    assert waiting["status"] == "blocked" and waiting["operations"][0]["awaits"] == "publication"
    code, out = shop.publish(second, verdict(shop))
    assert code == 0 and out["receipt"]["outcome"] == "answered"
    seen = shop.tracks(second)
    assert (seen["state"], seen["observation"]["objective"]["status"]) == ("committed", "proven"), seen
    done = shop.asks("reassessment")[1]
    assert done["status"] == "goal_satisfied" and done["comparison"]["result"] == "abstain"
    assert len(shop.started) == 2 and len(shop.posted) == 1
    for purpose in REFS:
        assert shop.permissions("remove", purpose)[0] == 0 and not (shop.folders[purpose] / ".opencode/opencode.json").exists()


@pytest.mark.parametrize("purpose", REFS)
@pytest.mark.parametrize("wrong, reason", [
    ("no set in the authorization", "UNAUTHORIZED_TARGET"), ("another set in the authorization", "UNAUTHORIZED_TARGET"),
    ("no set in the worktree", "PERMISSIONS_NOT_APPLIED"), ("another set in the worktree", "PERMISSIONS_NOT_APPLIED"),
    ("another revision in the authorization", "UNAUTHORIZED_TARGET"), ("another confirmation", "proposal_changed")])
def test_rc_q02_what_does_not_match_starts_and_records_nothing(shop, purpose, wrong, reason):
    if purpose == "reassessment":
        shop.pull.head = H2
        shop.pull.report("correction-report", [proposal()], [responds_to(shop.conclusion)])
        shop.older()
        shop.serves = "architect"
    proposed = shop.asks(purpose)[1]
    confirmed = proposed["proposal_sha256"]
    if wrong != "no set in the worktree":
        shop.applied(purpose)
    if wrong == "another set in the worktree":
        file = shop.folders[purpose] / ".opencode/opencode.json"
        told = json.loads(file.read_text())
        for agent in told["agents"].values():
            agent["permissions"].append({"action": "*", "resource": "*", "effect": "allow"})
        file.write_text(json.dumps(told))
    shop.allows(purpose, proposed, **{"no set in the authorization": {"permissions": None}, "another set in the authorization": {
        "permissions": {**REFS[purpose], "sha256": "0" * 64}}, "another revision in the authorization": {"base": "f" * 40}}.get(wrong, {}))
    if wrong == "no set in the authorization":  # none at all, and not an empty one
        given = {k: v for k, v in proposed["proposal"]["parameters"].items() if k in ("head", "base", "findings")}
        shop.authorize("dispatch_developer" if purpose == "correction" else "dispatch_architect",
                       asked=material(purpose, worktree=shop.selector(purpose), **given))
    if wrong == "another confirmation":
        confirmed = "0" * 64
    before = shop.counts()
    code, out = shop.asks(purpose, "--confirm", confirmed, "--live")
    said = codes(out) if out["status"] == "refused" else out["reasons"]
    assert code == 2 and reason in said, out
    assert shop.counts() == before and shop.started == []


@pytest.mark.parametrize("purpose", ["correction"])
def test_rc_q03_a_next_in_between_refuses_the_confirmation_and_another_proposal_is_accepted(shop, purpose):
    proposed = shop.asks(purpose)[1]
    shop.applied(purpose)
    shop.allows(purpose, proposed)
    shop.next()
    before = shop.counts()
    code, out = shop.asks(purpose, "--confirm", proposed["proposal_sha256"], "--live")
    assert code == 2 and codes(out) == ["proposal_changed"] and shop.counts() == before and shop.started == []
    assert shop.asks(purpose, "--confirm", shop.asks(purpose)[1]["proposal_sha256"], "--live")[0] == 0  # the same authorization still covers it
