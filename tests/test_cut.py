"""SAWE observes, records and verifies, and executes nothing (1.4.0, E1-c of SEP-0006): CE-01 to CE-03 and CE-06 to CE-09.

What is asked of one module is in the tests of it: CE-04 in ``test_journal.py``, ``test_native_operations.py`` and
``test_compatibility.py``; CE-05 in ``test_superseded.py``; the domain descriptor in ``test_domain.py``; the commands that went and the
wheel (CE-12) in ``test_public_surface.py`` and ``wheel_surface.py``. Orca, GitHub and the sessions are simulated.
"""
from __future__ import annotations

import ast
import inspect
import json
import re
from pathlib import Path

import pytest

from acp_fixtures import PR, REPO
from orca_fixtures import worker, workers_answer
from test_consumers import EVERY
from test_context import Room
from test_managed import ISSUE, TARGET, Desk
from sawe_orca.github import GitHubError
from test_review_receipt import COMMITTED, Press, told, written
from test_superseded import Documents, Software

ROOT = Path(__file__).parents[1]
PACKAGES = [f for name in ("sawe", "sawe_dev", "sawe_orca") for f in sorted((ROOT / "src" / name).rglob("*.py"))]

# --- CE-01 · no way to start a worker or to write on GitHub -------------------------------------------------------------------------

# The words that say what each program is asked, for each command that there is. All of them only read.
ORCA = {("status",), ("orchestration", "worker-list"), ("orchestration", "worker-show"), ("worktree", "show")}
OPENCODE = {("session", "list"), ("session", "export")}
GH = {("issue", "view"), ("pr", "view"), ("auth", "status"), ("api",), ("api", "graphql")}
ASKS = {"orca.py": ORCA, "opencode.py": OPENCODE, "github.py": GH}
# Who starts a program: the three above, OPA, and the validator of ACP, that is asked of a file.
STARTS = {"sawe/opa.py", "sawe_orca/orca.py", "sawe_orca/opencode.py", "sawe_orca/github.py", "sawe_orca/runtime.py"}
WRITES = {"-X", "--method", "--input", "-F", "-f", "--field", "--raw-field"}  # with any of these, ``gh api`` does not only read


def asked(tree):
    """The list of arguments of each call to a program, as it is written."""
    for call in ast.walk(tree):
        if isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute) and call.func.attr in ("_json", "runner") and call.args \
                and isinstance(call.args[0], ast.List):
            words = call.args[0].elts
            if isinstance(words[0], ast.Attribute) and words[0].attr == "executable":
                words = words[1:]
                if isinstance(words[0], ast.Starred):  # ``_json`` itself, that passes on what it was given
                    continue
            yield [w.value if isinstance(w, ast.Constant) else None for w in words]


def verb(words, known):
    return next((w for n in (2, 1) if (w := tuple(words[:n])) in known), None)


@pytest.mark.parametrize("module", ASKS)
def test_ce_01_each_program_is_only_asked_what_there_is(module):
    found = list(asked(ast.parse((ROOT / "src/sawe_orca" / module).read_text(encoding="utf-8"))))
    assert {verb(words, ASKS[module]) for words in found} == ASKS[module], found
    for words in found:
        if words[0] == "api" and words[1] != "graphql":
            assert not WRITES & set(words), words


def test_ce_01_what_is_asked_of_graphql_is_a_query():
    from sawe_orca import github
    assert github._QUERIES and all(q.startswith("query(") and "mutation" not in q for q in github._QUERIES.values())


def test_ce_01_nobody_else_starts_a_program_or_opens_a_connection():
    starts, connects = set(), set()
    for file in PACKAGES:
        tree, name = ast.parse(file.read_text(encoding="utf-8")), file.relative_to(ROOT / "src").as_posix()
        modules = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names} | {
            n.module or "" for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and not n.level}
        modules = {m.partition(".")[0] for m in modules - {"urllib.parse"}}
        used = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == "os"}
        if "subprocess" in modules or any(re.match("system$|popen|exec|spawn|fork|posix_spawn", a) for a in used):
            starts.add(name)
        if modules & {"socket", "http", "urllib", "asyncio", "requests", "ssl", "multiprocessing", "pty"}:
            connects.add(name)
    assert starts == STARTS and not connects


def test_ce_01_a_whole_cycle_only_reads(tmp_path, capsys):
    """From an issue to its report, by every command there is: what reached Orca, GitHub and the sessions."""
    asked = set()

    class Recorded(Room):
        seen = []

        def gh(self, args):
            self.seen.append(args[1:])
            return super().gh(args)

        def orca(self, args):
            asked.add(tuple(args[1:3]))
            if args[1:3] == ["orchestration", "worker-list"]:
                return workers_answer(args, [worker(d) for d in self.host.workers])
            return super().orca(args)

    desk = Recorded(tmp_path, capsys, planning="dev.review-cycle@1")
    dispatch = desk.host.dispatch(1, "developer")
    desk.register(dispatch, target=f"{REPO}#{ISSUE}")
    desk.track(dispatch)
    desk.run("operation", "associate", dispatch, "--profile", "p", "--pr", str(PR))
    desk.deliver(dispatch)
    desk.host.finish(dispatch)
    assert desk.track(dispatch)["state"] == "committed"
    for command in ("next", "context"):
        desk.run(command, TARGET, "--profile", "p")
    for command in (("operation", "show", dispatch), ("plan", TARGET, "--profile", "p"), ("status",), ("reconcile",)):
        desk.run(*command)
    # Only the doctor asks for the state of Orca and for the list of its workers (R195-02).
    assert asked == ORCA - {("status",), ("orchestration", "worker-list")} and {tuple(c) for c in desk.host.calls} <= OPENCODE
    assert desk.seen and all(verb(words, GH) for words in desk.seen)
    for words in desk.seen:
        assert words[1] == "graphql" and words[-1].startswith("query=query(") or not WRITES & set(words), words


# --- CE-02 · no authorization is read -----------------------------------------------------------------------------------------------

def test_ce_02_a_file_of_authorization_that_is_there_changes_no_answer(tmp_path, capsys):
    """Where 1.3.0 looked for it: refusing everything, allowing everything, or not even JSON."""
    answers = []
    for name, text in (("none", None), ("denies", '{"approved": false}'), ("not json", "{"),
                       ("allows", json.dumps({"approved": True, "authority_id": "human", "expires_at": "2999-01-01T00:00:00Z", "profile": "p",
                                              "target": TARGET, "capabilities": ["dispatch_developer", "abandon_operation"]}))):
        path = tmp_path / name
        path.mkdir()
        desk = Room(path, capsys)
        if text is not None:
            (path / "pilot.json").write_text(text)
        dispatch = desk.host.dispatch(1, "developer")
        desk.register(dispatch)
        desk.pull.report("implementation-report")
        found = [desk.track(dispatch)["state"], desk.next(), desk.run("context", TARGET, "--profile", "p")]
        answers.append(re.sub(r"op_\w+|[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}|\d{4}-\d\d-\d\d[T ][\d:.]+(Z|\+00:00)?|\d{10}\.\d+", "?", json.dumps(found)).replace(str(path), ""))
        assert text is None or (path / "pilot.json").read_text() == text
    assert len(set(answers)) == 1


def test_ce_02_nothing_of_the_package_names_the_file():
    assert not [f for f in PACKAGES if "pilot.json" in f.read_text(encoding="utf-8")]


# --- CE-03 · what 1.3.0 recorded of a check that nobody makes any more --------------------------------------------------------------

@pytest.fixture(params=[Documents, Software], ids=["documents", "software"])
def place(request, tmp_path, capsys):
    return request.param(tmp_path, capsys)


@pytest.mark.parametrize("name", ["authorization", "permissions"])
@pytest.mark.parametrize("answer", ["violated", "unknown"])
def test_ce_03_an_old_check_holds_nothing_and_the_others_hold_as_before(place, name, answer):
    operation = place.fails()
    before = place.answer(operation)  # what did not prove its objective holds by that, and by no check
    assert before == ({}, True, True, [])
    place.change(operation, "observation", "compliance", "checks", name, answer)
    place.change(operation, "observation", "compliance", "status", "non_compliant")  # as 1.3.0 summed it up
    assert place.answer(operation) == before
    assert place.told(operation)["compliance"]["checks"][name] == answer  # it is there still
    place.change(operation, "observation", "compliance", "checks", place.check, "violated")
    assert place.answer(operation)[3]


# --- CE-06 and CE-07 · the report of an assessment, without a contract and with the one of 1.3.0 -------------------------------------

class Plain(Press):
    def __init__(self, path, capsys):
        super().__init__(path, capsys)
        self.contracts = []


@pytest.mark.parametrize("purpose, report", [("technical_review", "technical-review"), ("architectural_review", "architectural-review")])
def test_ce_06_a_report_that_the_worker_published_is_proven_without_a_contract(tmp_path, capsys, purpose, report):
    desk = Desk(tmp_path, capsys)
    dispatch = desk.host.dispatch(1, "reviewer" if purpose == "technical_review" else "architect")
    assert "contract" not in desk.register(dispatch, purpose)["expectation"]
    desk.pull.report(report)
    desk.host.publish(dispatch, desk.pull)
    desk.host.finish(dispatch)
    found = desk.track(dispatch)
    assert (found["state"], found["observation"]["objective"]["status"]) == ("committed", "proven")
    assert "contract" not in found["expectation"] and set(found["observation"]["compliance"]["checks"]) == {"profile", "runtime", "model"}


def test_ce_07_an_operation_with_a_contract_is_proven_by_the_call_that_was_recorded_and_never_by_the_publication_alone(tmp_path, capsys):
    path = tmp_path / "called"
    path.mkdir()
    called = Press(path, capsys)
    dispatch = called.starts()
    called.publishes(dispatch, written())
    assert told(called.ends(dispatch)) == COMMITTED

    path = tmp_path / "not called"
    path.mkdir()
    alone = Press(path, capsys)
    dispatch = alone.starts()
    alone.pull.report("technical-review")  # by the hand of the worker
    alone.host.publish(dispatch, alone.pull)
    found = alone.ends(dispatch)
    assert found["state"] != "committed" and found["observation"]["objective"]["status"] != "proven"
    assert alone.journal.calls(alone.operation(dispatch)["operation_id"]) == []

    path = tmp_path / "no contract"
    path.mkdir()
    plain = Plain(path, capsys)  # and it is the contract that makes the difference
    dispatch = plain.starts()
    plain.pull.report("technical-review")
    plain.host.publish(dispatch, plain.pull)
    assert plain.ends(dispatch)["state"] == "committed"


@pytest.mark.parametrize("key, other", [("runId", "run_2"), ("taskId", "task_other"), ("id", "ctx_other")])
@pytest.mark.parametrize("published", [True, False])
def test_an_end_told_of_another_execution_ends_nothing_without_a_contract_either(tmp_path, capsys, key, other, published):
    """R193-02: what proves an operation does not change whose end it is. The publication is a fact of its own."""
    desk = Desk(tmp_path, capsys)
    dispatch = desk.host.dispatch(1, "reviewer")
    assert "contract" not in desk.register(dispatch, "technical_review")["expectation"]
    if published:
        desk.pull.report("technical-review")
        desk.host.publish(dispatch, desk.pull)
    desk.host.finish(dispatch, "succeeded" if published else "failed")
    told = desk.host.workers[dispatch]["dispatch"]
    was, told[key] = told[key], other
    for _ in range(2):  # nor once more
        found = desk.track(dispatch)
        assert found["state"] == "submitted" and "ended_at" not in found["observation"]["worker"]
        assert (found["observation"]["worker"]["status"], found["observation"]["worker"]["claimed"]) == ("unknown", None)
        assert found["observation"]["worker"]["identity"] == "another_execution"
    told[key] = was
    found = desk.track(dispatch)
    assert found["state"] == ("committed" if published else "failed") and "identity" not in found["observation"]["worker"]


def test_an_end_that_was_seen_is_not_of_what_is_told_of_another_execution_now(tmp_path, capsys):
    """It ended without proof, and its report came later: another execution's end does not settle it (R193-02)."""
    desk = Desk(tmp_path, capsys)
    dispatch = desk.host.dispatch(1, "reviewer")
    desk.register(dispatch, "technical_review")
    desk.host.finish(dispatch)
    assert desk.track(dispatch)["state"] == "worker_completed"
    desk.pull.report("technical-review")
    desk.host.publish(dispatch, desk.pull)
    told = desk.host.workers[dispatch]["dispatch"]
    was, told["runId"] = told["runId"], "run_2"
    assert desk.track(dispatch)["state"] == "worker_completed"
    told["runId"] = was
    assert desk.track(dispatch)["state"] == "committed"


# --- CE-08 · every configuration of before is refused, and says what to change ------------------------------------------------------

OLD = {
    "contracts": (("contracts",), ["technical_review"], "operations.contracts: take it out"),
    "no contracts": (("contracts",), [], "operations.contracts: take it out"),
    "requires": (("roles", "developer", "requires"), {"shell": ["git push"]}, "operations.roles.developer: take requires out"),
    "permission_sets": (("permission_sets",), {"writer": {}}, "operations.permission_sets: take it out"),
    "permissions": (("purposes", "implementation", "permissions"), "writer", "operations.purposes.implementation: take permissions out"),
    "authorization": (("compliance",), {"*": {"authorization": ["satisfied", "unknown"]}}, "take authorization out"),
    "both": (("compliance",), {"*": {"permissions": ["unknown"], "authorization": ["unknown"]}}, "take authorization and permissions out"),
    "substitute": (("resolved_by_substitute",), ["authorization"], "operations.resolved_by_substitute must list, each once, some of: profile"),
}


@pytest.mark.parametrize("name", OLD)
def test_ce_08_an_old_declaration_of_software_is_refused_by_who_uses_it(tmp_path, capsys, monkeypatch, name):
    """Nothing is written, not even the Work Unit (R193-04)."""
    where, value, says = OLD[name]
    desk = Software(tmp_path, capsys)
    desk.declares({"coordinator": EVERY})
    dispatch, issue, kept = desk.host.dispatch(1, "developer"), f"{REPO}#{ISSUE}", tmp_path / "state/journal.db"
    desk.configured("operations", *where, value=value)

    def rows():  # a command that records opens the journal first: it is there, and empty
        return [line for line in desk.dumped() if line.startswith("INSERT")]

    def refused():
        for argv in (("next", TARGET), ("context", TARGET), ("context", issue), ("plan", TARGET),
                     ("operation", "register", TARGET, "--dispatch", dispatch, "--purpose", "implementation")):
            assert says in desk.run(*argv, "--profile", "p", code=1)["message"], argv
        for ask, target in (("workflow.next@1", TARGET), ("workflow.context@1", TARGET), ("workflow.context@1", issue), ("workflow.plan@1", TARGET)):
            code, answer = desk.call(ask, {"target": target}, allows=None)
            assert (code, answer["status"], answer["error"]) == (1, "error", {"code": "REQUEST_FAILED"}), ask  # and not ``AFTER_RECORD``
    refused()
    assert not rows()

    def down(*_, **__):
        raise GitHubError("down")
    monkeypatch.setattr("sawe_orca.github.GitHub._json", down)  # nor does it depend on what GitHub answers (R193-05)
    refused()
    assert not rows()


@pytest.mark.parametrize("target", [TARGET, f"{REPO}#{ISSUE}"], ids=["pull request", "issue without one"])
@pytest.mark.parametrize("name", OLD)
def test_ce_08_what_records_refuses_it_before_it_writes(tmp_path, capsys, name, target):
    """R193-01: by the command and by name, also of an issue that has no PR yet, for which nothing else reads the rules."""
    where, value, says = OLD[name]
    desk = Software(tmp_path, capsys)
    desk.declares({"coordinator": EVERY})
    kept = desk.host.dispatch(1, "developer")
    operation = desk.register(kept, target=target)["operation_id"]
    if target != TARGET:  # the PR that it created would be recorded of it
        desk.host.say(kept, command="gh pr create", answer=f"https://github.com/{REPO}/pull/{PR}\n")
    desk.host.finish(kept)
    new = desk.host.dispatch(2, "developer", directory="/w/pr-2")
    file = tmp_path / "profiles/p.json"
    current = file.read_text()
    desk.configured("operations", *where, value=value)
    before = desk.dump()
    asked = [("operation", "register", target, "--dispatch", new, "--purpose", "implementation"), ("operation", "track", operation)]
    asked += [("operation", "associate", operation, "--pr", str(PR))] if target != TARGET else []
    asked += [("next", TARGET)]  # that would tell the Work Unit again, or record it
    for argv in asked:
        assert says in desk.run(*argv, "--profile", "p", code=1)["message"], argv
    for ask, given in (("workflow.register@1", {"target": target, "dispatch": new, "purpose": "implementation"}),
                       ("workflow.track@1", {"operation": operation}), ("workflow.next@1", {"target": TARGET})):
        code, answer = desk.call(ask, given, allows=None)
        assert (code, answer["error"]) == (1, {"code": "REQUEST_FAILED"}), ask  # by name, the text of an error is never told
    assert desk.dump() == before
    file.write_text(current)  # it was that, and nothing else
    assert desk.call("workflow.register@1", {"target": target, "dispatch": new, "purpose": "implementation"}, allows=None)[0] == 0
    assert desk.call("workflow.track@1", {"operation": operation}, allows=None)[0] == 0


OLD_DOCUMENTS = {
    **{name: ("compliance", {"*": {name: ["unknown"]}}, f"compliance.*: take {name} out") for name in ("authorization", "permissions")},
    "substitute": ("resolved_by_substitute", ["authorization"], "resolved_by_substitute must list, each once, some of: executor")}


@pytest.mark.parametrize("name", OLD_DOCUMENTS)
def test_ce_08_what_records_of_documents_refuses_it_before_it_writes(tmp_path, capsys, name):
    where, value, says = OLD_DOCUMENTS[name]
    shelf = Documents(tmp_path, capsys)
    operation = shelf.fails()
    shelf.change(operation, "state", "submitted")
    shelf.configured(where, value=value)
    before = shelf.dumped()
    execution = shelf.runs(shelf.kind, "new")
    for argv in (("operation", "register", "report", "--dispatch", execution, "--purpose", shelf.kind), ("operation", "track", operation), ("next", "report")):
        assert says in shelf.run(*argv, "--profile", "documents", code=1)["message"], argv
    assert shelf.dumped() == before


@pytest.mark.parametrize("name", OLD_DOCUMENTS)
def test_ce_08_an_old_check_of_documents_is_refused(tmp_path, capsys, name):
    """And nothing is written, not even the Work Unit (R193-04)."""
    where, value, says = OLD_DOCUMENTS[name]
    shelf = Documents(tmp_path, capsys)
    shelf.configured(where, value=value)
    for command in ("next", "context", "plan"):
        assert says in shelf.run(command, "report", "--profile", "documents", code=1)["message"]
        code, answer = shelf.call(f"workflow.{command}@1", {"target": "report"}, allows=None)
        assert (code, answer["error"]) == (1, {"code": "REQUEST_FAILED"}), command
    assert not [line for line in shelf.dumped() if line.startswith("INSERT")]


@pytest.mark.parametrize("host", ["software", "documents"])
def test_ce_08_every_method_that_takes_a_profile_reads_its_rules_before_anything_else(host):
    """One that is added is asked here too: with everything else out of reach, the only thing it can say is that."""
    from test_documents import demo
    from sawe.composition import Runtime
    from sawe.profile import ProjectProfile
    from sawe_orca.runtime import OrcaRuntime

    class Nothing:
        def __getattribute__(self, name):
            raise AssertionError(f"{name} was looked at before the profile")
    config, runtime = (({"operations": {"compliance": {"*": {"authorization": ["unknown"]}}}}, OrcaRuntime()) if host == "software" else
                       ({"compliance": {"*": {"authorization": ["unknown"]}}}, demo.DocumentsHost()))
    if host == "software":
        runtime.github = runtime.orca = Nothing()
    profile, asked = ProjectProfile(name="p", file=Path("p.json"), domain=runtime.domain, config=config), []
    for name, method in vars(Runtime).items():
        own = getattr(runtime, name, None)
        if name.startswith("_") or not callable(method) or "profile" not in inspect.signature(method).parameters or own is None:
            continue
        known = {"profile": profile, "target": f"{REPO}#1", "pr": f"{REPO}#1", "record": {"operation_id": "op_1"}}
        given = {k: known.get(k) or Nothing() for k, p in inspect.signature(own).parameters.items()
                 if p.default is p.empty and p.kind is not p.VAR_KEYWORD}
        with pytest.raises(ValueError, match="take authorization out"):
            own(**given)
        asked.append(name)
    expected = {"next", "context", "plan", "register", "track"} | ({"doctor_profile"} if host == "software" else set())
    assert expected <= set(asked) and ("associate" in asked) is (host == "software")


@pytest.mark.parametrize("field", ["approved", "expires_at"])
def test_ce_08_a_profile_with_a_field_of_an_authorization_is_refused(place, field):
    place.configured(field, value=True)
    assert "SAWE takes no authorization" in place.run("next", place.target, "--profile", place.main, code=1)["message"]


def test_ce_08_the_profiles_of_the_repository_are_already_changed(tmp_path, capsys):
    from sawe.domain import load_domain
    from sawe_dev.operations import compliance_rules
    profiles = sorted((ROOT / "integration/profiles").glob("*.json"))
    assert profiles
    for file in profiles:
        config = json.loads(file.read_text(encoding="utf-8"))["config"]
        compliance_rules(config, list(config["operations"].get("compliance", ())))
    for descriptor in ROOT.glob("**/domains/*/domain.json"):
        if ".git" not in descriptor.parts:
            assert load_domain(descriptor.parent)


# --- CE-09 · a domain is served by its name ------------------------------------------------------------------------------------------

def test_ce_09_a_domain_that_nobody_serves_is_refused_whatever_it_declares(tmp_path, capsys):
    desk = Software(tmp_path, capsys)
    known = json.loads((tmp_path / "domains/software-development/domain.json").read_text())
    (tmp_path / "domains/other").mkdir()
    (tmp_path / "domains/other/domain.json").write_text(json.dumps({**known, "name": "other"}))
    file = tmp_path / "profiles/p.json"
    file.write_text(json.dumps({**json.loads(file.read_text()), "domain": "other"}))
    for command in ("next", "context", "plan"):
        message = desk.run(command, TARGET, "--profile", "p", code=1)["message"]
        assert "other" in message and "software-development" in message
    assert not (tmp_path / "state/journal.db").exists()
