"""``sawe NAME@VERSION`` over the domain of software (SEP-0005, C3a part 1, lot 2): what this domain adds to the types, its targets,
and the three that record. GitHub, Orca and OpenCode are simulated; no worker is started."""
from __future__ import annotations

import json
import shutil
import sqlite3

import pytest

from acp_fixtures import PR, REPO
from sawe import capabilities
from sawe.capabilities import CARDS, NAMES
from sawe.mediation import ACTIONS, LOCAL, SENSITIVE
from sawe.profile import load_profile
from sawe_orca.dispatch_pilot import DispatchPilotExtension
from sawe_orca.runtime import OrcaRuntime
from test_documents import needs_opa
from test_managed import ISSUE, TARGET
from test_role_software import ROLE, Table_


class Asked(Table_):
    """The same desk, asked by the names. The host says the agent of the role, unless ``said`` is something else."""
    said: tuple = ("coordinator", None)

    def named(self, name, value, *, runtime=None, execute=None):
        self.allowed([a for a in ACTIONS if ACTIONS[a].kind != SENSITIVE])
        folder = self.path / "domains/d/policies"
        folder.mkdir(exist_ok=True)
        shutil.copy(ROLE, folder)
        execute = ACTIONS[NAMES[name]].kind == LOCAL if execute is None and name in NAMES else execute
        code = capabilities.main(["--profile", "p", *(["--mode", "execute"] if execute else []), name, json.dumps(value)],
                                 runtimes=[runtime or self.composed()], extensions=[DispatchPilotExtension()], who=lambda *_: self.said,
                                 config_dir=self.path, state_dir=self.path / "state")
        out, self.err = self.capsys.readouterr()
        return code, json.loads(out)


@pytest.fixture
def desk(tmp_path, capsys):
    return Asked(tmp_path, capsys)


def codes(answer):
    return [one["code"] for one in (*answer.get("reasons", ()), *([answer["error"]] if "error" in answer else ()))]


def test_the_target_of_another_repository_is_refused_before_anything_is_read(desk):
    profile = load_profile(desk.path / "profiles/p.json")
    assert OrcaRuntime.role_target(profile, TARGET) == (REPO, PR)
    for target in ("other/repo#1", "no target"):
        with pytest.raises(ValueError):
            OrcaRuntime.role_target(profile, target)
    runtime = OrcaRuntime(orca=object(), github=object())  # any reading would fail with another class
    for name in ("workflow.next@1", "workflow.context@1", "workflow.plan@1", "workflow.check@1", "workflow.register@1"):
        more = {"dispatch": "d", "purpose": "implementation"} if name == "workflow.register@1" else {}
        code, answer = desk.named(name, {"target": "other/repo#1", **more}, runtime=runtime)
        assert (code, codes(answer), desk.err.split(":")[0]) == (1, ["REQUEST_FAILED"], "REQUEST_FAILED"), name


@needs_opa
def test_this_domain_serves_all_of_them_with_its_own_fields_and_a_small_catalog(desk):
    code, answer = desk.named("reflect.list@1", {})
    assert code == 0 and len(json.dumps(answer).encode()) <= 4096
    ids = {c["id"] for c in answer["result"]["capabilities"]}
    assert set(NAMES) - ids == {"workflow.propose@1"}  # which is of the runtime that guides, and not of this one
    of = {n: desk.named("reflect.describe@1", {"capability": n})[1]["result"]["capability"] for n in ids if n in NAMES}
    for name, shown in of.items():
        assert shown["inputType"].startswith("software-development.") == CARDS[name].extended, name
        assert shown["examples"], name
    assert of["workflow.associate@1"]["examples"][0]["pr"] == 2
    for name, value, code in (("workflow.register@1", {"target": TARGET, "dispatch": "x", "purpose": "implementation", "capability": "x"}, 1),
                              ("workflow.associate@1", {"operation": "x"}, 1), ("workflow.context@1", {"target": TARGET, "dispatch": "x"}, 1)):
        got, answer = desk.named(name, value)
        assert (got, codes(answer)) == (code, ["INVALID_INPUT"]), name
    assert not (desk.path / "state").exists()


@needs_opa
def test_what_is_recorded_is_what_the_commands_record(desk):
    dispatch = desk.host.dispatch(1, "developer")
    target = f"{REPO}#{ISSUE}"
    code, answer = desk.named("workflow.register@1", {"target": target, "dispatch": dispatch, "purpose": "implementation"})
    assert (code, answer["status"], answer["result"]["created"]) == (0, "ok", True), answer
    operation = answer["result"]["operation_id"]
    assert desk.register(dispatch, target=target)["created"] is False  # the command finds the same one
    code, answer = desk.named("workflow.associate@1", {"operation": operation, "pr": PR})
    assert (code, answer["status"], answer["result"]["pr"]) == (0, "ok", PR), answer
    desk.host.finish(dispatch)
    code, answer = desk.named("workflow.reconcile.preview@1", {"operation": dispatch})
    assert (code, len(answer["result"]["observations"])) == (0, 1)
    before = desk.dump()
    assert codes(desk.named("workflow.reconcile@1", {"operation": dispatch}, execute=False)[1]) == ["EXECUTE_REQUIRED"] and desk.dump() == before
    code, answer = desk.named("workflow.reconcile@1", {"operation": dispatch})
    assert (code, answer["result"]["observations"][0]["operation_id"]) == (0, operation)
    assert desk.run("operation", "show", operation)["state"] == "worker_completed"
    code, answer = desk.named("workflow.track@1", {"operation": operation})
    assert (code, answer["result"]["operation_id"], answer["result"]["observation"]["worker"]["status"]) == (0, operation, "ended"), answer


@needs_opa
def test_what_is_read_is_what_the_commands_say_without_what_is_of_another(desk):
    mine, other = desk.host.dispatch(1, "reviewer"), desk.host.dispatch(2, "reviewer")
    operation = desk.register(mine, "technical_review")["operation_id"]
    profiles = desk.path / "profiles"
    (profiles / "secret.json").write_text(json.dumps({**json.loads((profiles / "p.json").read_text()), "name": "secret"}))
    theirs = desk.run("operation", "register", TARGET, "--profile", "secret", "--dispatch", other, "--purpose", "technical_review")["operation_id"]
    with sqlite3.connect(desk.path / "state/journal.db") as db:
        execution, = db.execute("select expectation from operations where operation_id=?", (theirs,)).fetchone()
    execution = json.loads(execution)["execution"]
    before = desk.dump()
    for name, value in (("workflow.context@1", {"target": TARGET}), ("workflow.status@1", {}), ("workflow.operation@1", {"operation": mine}),
                        ("workflow.reconcile.preview@1", {"operation": mine}), ("profile.list@1", {}), ("host.doctor@1", {})):
        _, answer = desk.named(name, value)
        text = json.dumps(answer) + desk.err
        assert "secret" not in text and other not in text and execution["task"] not in text, (name, answer)
    status = desk.named("workflow.status@1", {})[1]["result"]
    assert ([o["operation_id"] for o in status["pending"]], status["pending_elsewhere"]) == ([operation], 1)
    for name in ("workflow.track@1", "workflow.reconcile@1", "workflow.operation@1", "workflow.reconcile.preview@1", "workflow.associate@1"):
        more = {"pr": PR} if name == "workflow.associate@1" else {}
        absent = desk.named(name, {"operation": "nobody", **more}), desk.err
        for named in (theirs, other):
            assert (desk.named(name, {"operation": named, **more}), desk.err) == absent
    # To register the dispatch of another profile ends as to register one that is not there.
    asked = {"target": TARGET, "purpose": "technical_review"}
    absent = desk.named("workflow.register@1", {**asked, "dispatch": "ctx_absent"}), desk.err
    assert (desk.named("workflow.register@1", {**asked, "dispatch": other}), desk.err) == absent
    assert desk.dump() == before


def test_a_sensitive_one_or_a_worker_is_no_capability(desk):
    for said in (("coordinator", None), ("reviewer", None), (None, "NO_SESSION")):
        desk.said = said
        for name in ("workflow.dispatch@1", "worker.preflight@1", "worker.permissions.show@1", "workflow.close@1"):
            assert codes(desk.named(name, {})[1]) == ["UNKNOWN_CAPABILITY"]
    desk.said = ("reviewer", None)
    assert desk.named("host.whoami@1", {})[1]["result"]["why"] == "NO_ROLE"
