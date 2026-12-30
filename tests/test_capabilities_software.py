"""``sawe NAME@VERSION`` over the domain of software (SEP-0005, C3a part 1, lot 2): what this domain adds to the types, its targets,
and the three that record. GitHub, Orca and OpenCode are simulated; no worker is started."""
from __future__ import annotations

import json
import shutil
import sqlite3

import pytest

from acp_fixtures import PR, REPO
from orca_fixtures import shown
from sawe import capabilities
from sawe.capabilities import CARDS, NAMES
from sawe.mediation import ACTIONS, LOCAL, SENSITIVE
from sawe.profile import load_profile
from sawe_orca.dispatch_pilot import DispatchPilotExtension
from sawe_orca.orca import Orca
from sawe_orca.runtime import OrcaRuntime
from test_documents import needs_opa
from test_managed import ISSUE, TARGET
from test_role_software import ROLE, Table_


class Asked(Table_):
    """The same desk, asked by the names. The host says the agent of the role, unless ``said`` is something else."""
    said: tuple = ("coordinator", None)

    def transports(self):
        """Its Orca also says what a worktree has now, which ``context`` asks for. ``asked``: everything that it was asked."""
        found, self.asked = super().transports(), []
        real = found["orca"].runner

        def orca(args):
            self.asked.append(" ".join(args))
            return json.dumps(shown(args)) if args[1:3] == ["worktree", "show"] else real(args)
        return {**found, "orca": Orca(runner=orca)}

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
@pytest.mark.parametrize("ended", [False, True], ids=["running", "ended"])
def test_a_context_neither_tells_nor_asks_about_what_another_profile_does(desk, ended):
    """R180-01 and 02: the same as if the other had not that dispatch, but for its id, its state and its capability."""
    def asked():
        code, answer = desk.named("workflow.context@1", {"target": TARGET})
        assert code == 0, (answer, desk.err)
        return desk.asked, answer["result"]
    desk.register(desk.host.dispatch(1, "reviewer"), "technical_review")
    before, alone = asked()
    assert any(desk.run("operation", "show", o["id"])["dispatch_id"] in line for o in alone["operations"]["items"] for line in before)
    profiles = desk.path / "profiles"
    (profiles / "q.json").write_text(json.dumps({**json.loads((profiles / "p.json").read_text()), "name": "q"}))
    dispatch = desk.host.dispatch(2, "reviewer")
    theirs = desk.run("operation", "register", TARGET, "--profile", "q", "--dispatch", dispatch, "--purpose", "technical_review")
    if ended:
        desk.host.finish(dispatch)
        desk.run("operation", "track", dispatch, "--profile", "q")
    whole = desk.run("context", TARGET, "--profile", "p")
    named = [one for part in ("gaps", "decisions") for one in whole[part] if one.get("operation") == theirs["operation_id"]]
    assert named, "a person is told more, and there is something to leave out"
    lines, told = asked()
    assert lines == before
    assert [o for o in told["operations"]["items"] if o["id"] == theirs["operation_id"]] == [{
        "id": theirs["operation_id"], "capability": desk.run("operation", "show", dispatch)["capability"], "recorded_state": "worker_completed" if ended else "submitted"}]
    for part in ("gaps", "decisions", "resources"):
        assert told.get(part) == alone.get(part), part
    assert {n: s["status"] for n, s in told["sources"].items()} == {n: s["status"] for n, s in alone["sources"].items()}
    assert json.dumps(told).count(theirs["operation_id"]) == 1 and dispatch not in json.dumps(told)


@needs_opa
def test_who_recorded_the_work_first_is_not_told_if_it_is_another_profile(desk):
    profiles = desk.path / "profiles"
    (profiles / "first.json").write_text(json.dumps({**json.loads((profiles / "p.json").read_text()), "name": "first"}))
    desk.run("next", TARGET, "--profile", "first")
    (profiles / "first.json").unlink()  # the journal still names it
    assert '"first"' in json.dumps(desk.run("context", TARGET, "--profile", "p")) + desk.dump().replace("'", '"')
    for name in ("workflow.context@1", "workflow.next@1"):
        assert '"first"' not in json.dumps(desk.named(name, {"target": TARGET})[1]), name


def about(operation, value, at=()):
    """Everything that is told next to the id of an operation, wherever it is, and under it."""
    if isinstance(value, dict):
        if operation in value.values():
            yield at, set(value)
        for k, v in value.items():
            if k == operation:
                yield at, {"under its id"}
            yield from about(operation, v, (*at, k))
    elif isinstance(value, list):
        for v in value:
            yield from about(operation, v, at)


@needs_opa
@pytest.mark.parametrize("compact", [False, True])
def test_every_answer_on_a_shared_work_tells_of_another_only_what_is_allowed(desk, compact):
    desk.register(desk.host.dispatch(1, "reviewer"), "technical_review")
    profiles = desk.path / "profiles"
    (profiles / "q.json").write_text(json.dumps({**json.loads((profiles / "p.json").read_text()), "name": "q"}))
    dispatch = desk.host.dispatch(2, "reviewer")
    theirs = desk.run("operation", "register", TARGET, "--profile", "q", "--dispatch", dispatch, "--purpose", "technical_review")["operation_id"]
    whole = [keys for _, keys in about(theirs, desk.run("next", TARGET, "--profile", "p", *(["--compact"] if compact else [])))]
    assert any(keys - {"operation_id", "id", "state", "capability"} for keys in whole)  # a person is told more
    for name in ("workflow.next@1", "workflow.context@1"):
        answer = desk.named(name, {"target": TARGET, "compact": compact})[1]
        assert answer["status"] == "ok"
        for at, keys in about(theirs, answer):
            assert keys <= {"operation_id", "id", "state", "recorded_state", "capability", "code", "operation"}, (name, at, keys)
        assert dispatch not in json.dumps(answer)


def test_the_worktree_of_another_is_hidden_as_it_is_shown():
    row = {"expectation": json.dumps({"execution": {"worktree": "w::x", "task": "t", "run": "r"}}), "resource": "x", "origin": "external"}
    assert {"w::x", "t", "r", OrcaRuntime.record(row)["worktree"]} <= set(OrcaRuntime.role_hidden(row))
    assert not any(OrcaRuntime.role_hidden({"expectation": None}))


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
                        ("workflow.reconcile.preview@1", {"operation": mine}), ("profile.list@1", {})):
        _, answer = desk.named(name, value)
        assert answer["status"] == "ok", (name, answer)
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
