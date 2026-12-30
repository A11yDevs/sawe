"""The role in the profile, ``sawe-role`` and the rules of its host (SEP-0004, E3b): E3B-01 to E3B-17 of
docs/specs/sep-0004/especificacao-e3b.md.

OpenCode, Orca and GitHub are simulated: no test calls ``opencode`` or ``orca``, and no worker is launched. Scenarios 10 and 13
of the specification of the SEP are contracts of before, and their tests are named in ``current.md``.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import subprocess
from contextlib import closing
from types import SimpleNamespace

import pytest

from sawe import cli, role
from sawe.composition import Composition
from sawe.journal import JournalReading
from sawe.profile import ProfileError, load_profile
from sawe.role import ACTIONS, FORBIDDEN, LOCAL, QUERY, SENSITIVE, Asked
from sawe_dev.operations import purpose
from sawe_orca import permissions, role_cli
from sawe_orca.dispatch_pilot import DispatchPilotExtension, permissions_main
from sawe_orca.opencode import OpenCode
from sawe_orca.permissions import rules
from sawe_orca.runtime import OrcaRuntime
from sawe_orca.transcript import RuntimeEvidenceError
from test_authority import MAY_NOT, RULES
from test_dispatch_contracts_and_pilot import REPO
from test_documents import needs_opa
from test_managed import OPERATIONS
from test_permissions_opencode import Shop, waited  # noqa: F401 - the wait of every test here
from test_role import demo, room, stable  # noqa: F401 - fixture
from test_role_software import Table_

SET = {"schema": permissions.SCHEMA, "other": "ask", "groups": ["inspect"]}
LOG = "worker permissions log"
ENTRY = "sawe-role --role coordinator --profile p"


def config(**given):
    return {"operations": {"roles": {"coordinator": given, "developer": {"capability": "x", "profiles": ["d"]}}}}


# --- E3B-01 and E3B-02 · the field ----------------------------------------------------------------------------------------------

def test_e3b_01_a_role_that_coordinates_is_one_with_actions():
    assert role.declared(config(actions=["status", "next"])) == {"coordinator": {"actions": ["status", "next"]}}
    for without in ({}, {"operations": {}}, {"operations": None}, {"operations": []}, {"operations": {"roles": []}}, config(),
                    config(profiles="x"), config(profiles=[]), {"operations": {"roles": {"coordinator": "x"}}}):
        assert role.declared(without) == {}  # as it was read before


@pytest.mark.parametrize("actions, named", [
    ([], ""), ("status", ""), (None, ""), ({"status": 1}, ""), ([1], ""), (["status", "status"], ""), (["dispatch"], "dispatch"),
    (["status", "operation close", "nothing"], "nothing, operation close"), (["step --live"], "step --live"), ([LOG], LOG)])
def test_e3b_01_actions_that_are_not_for_a_role_are_an_error_of_the_profile(actions, named):
    with pytest.raises(ProfileError, match="^role coordinator: .*" + named):
        role.declared(config(actions=actions))


@pytest.mark.parametrize("profiles", ["coordinator", [], [""], [" "], [1], ["a", ""], None, {"a": 1}])
def test_e3b_01_profiles_is_a_list_of_names(profiles):
    with pytest.raises(ProfileError, match="^role coordinator: profiles"):
        role.declared(config(actions=["status"], profiles=profiles))


@needs_opa
def test_e3b_01_the_entry_says_that_the_profile_is_wrong(room):  # noqa: F811
    for allows, more in ((["dispatch"], {}), (["status"], {"profiles": "coordinator"})):
        room.allowed(allows, **more)
        code = role.main(["--role", "coordinator", "--profile", "documents", "status"], config_dir=room.path, state_dir=room.path / "state",
                         runtimes=[room.host])
        out = json.loads(room.capsys.readouterr().out)
        assert (code, out["status"], out["type"]) == (1, "error", "ProfileError"), out


@needs_opa
def test_e3b_01_the_field_changes_nothing_that_the_command_line_says(room):  # noqa: F811
    file = room.path / "profiles/documents.json"
    told = json.loads(file.read_text())
    assert role.declared(told["config"])["coordinator"]["actions"]  # the example has it
    told["config"]["planning"] = "{id}@{version}".format(**demo.PLANNING)
    without = {**told, "config": {k: v for k, v in told["config"].items() if k != "operations"}}

    def say(profile, *asked):
        file.write_text(json.dumps(profile))
        return [stable(room.run(*words, "--profile", "documents")) for words in asked]
    reads = (("context", "report"), ("plan", "report", "--ir", "--bindings"), ("step", "report"))
    assert say(told, *reads) == say(without, *reads)
    assert say(told, ("next", "report")) == say(without, ("next", "report"))  # last, because it records


@needs_opa
def test_e3b_02_a_role_that_the_profile_does_not_declare_is_told_no_name(room):  # noqa: F811
    for name in ("developer", "MARK"):
        assert room.ask("status", name=name) == (2, {"action": "status", "role": None, "status": "refused", "reasons": ["NOT_OF_ROLE"]})
    code, out = room.ask("status", allows=["next"])
    assert (code, out["role"], out["reasons"]) == (2, "coordinator", ["NOT_OF_ROLE"])


# --- E3B-03 to E3B-05 · the command and the actions of an extension --------------------------------------------------------------------

@needs_opa
def test_e3b_03_the_command_uses_the_folders_of_sawe_and_takes_no_other(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.delenv(role_cli.SESSION, raising=False)
    given = []
    monkeypatch.setattr(role_cli.role, "main", lambda argv, **more: given.append((argv, more)) or 7)
    assert role_cli.main(["x"]) == 7
    [(argv, more)] = given
    assert argv == ["x"] and (more["config_dir"], more["state_dir"]) == (tmp_path / "config/sawe", tmp_path / "state/sawe")
    assert [type(r) for r in more["runtimes"]] == [OrcaRuntime] and [type(e) for e in more["extensions"]] == [DispatchPilotExtension]
    monkeypatch.undo()
    for option in FORBIDDEN:
        assert role_cli.main(["--role", "c", "--profile", "p", "status", option, "x"]) == 1
        assert json.loads(capsys.readouterr().out)["type"] == "UsageError"


class Shelf:
    namespace, help, domain = "shelf", "what a test adds", None

    def __init__(self, **classes):
        self.role_actions = {name.replace("_", " "): asked for name, asked in classes.items()}

    def register_commands(self, commands, parents):
        for name in ("look", "burn", "other"):
            commands.add_parser(name, parents=parents).set_defaults(handler=lambda ctx, name=name: {"did": name, "owner": ctx.owner})


@needs_opa
def test_e3b_04_an_extension_gives_a_class_to_its_commands(room):  # noqa: F811
    shelf = Shelf(shelf_look=Asked(QUERY), shelf_burn=Asked(SENSITIVE, person="by hand"))
    policy = room.path / "domains/documents-demo/policies/role.rego"
    ask = lambda *words, allows=("shelf look",): room.ask(*words, allows=allows, extensions=[shelf])  # noqa: E731
    assert ask("shelf", "look")[1]["reasons"] == ["UNSUPPORTED_ACTION"]  # its policy still has to say yes
    policy.write_text(policy.read_text().replace('"role.status"', '"role.status", "role.shelf.look"'))
    code, out = ask("shelf", "look")
    assert (code, out["action"], out["result"]) == (0, "shelf look", {"did": "look", "owner": ["documents-demo", "documents"]})
    assert ask("shelf", "burn")[1] == {"action": "shelf burn", "role": None, "status": "refused", "reasons": ["HUMAN_ONLY"], "command": "by hand"}
    assert ask("shelf", "other")[1]["reasons"] == ["UNKNOWN_ACTION"]
    assert ask("shelf", "look", allows=["shelf burn"])[1]["type"] == "ProfileError"
    assert room.recorded is None


@pytest.mark.parametrize("classes", [{"shelf_look": Asked(LOCAL)}, {"look": Asked(QUERY)}, {"shelves_look": Asked(QUERY)},
                                     {"dispatch": Asked(QUERY)}, {"operation_close": Asked(QUERY)}])
def test_e3b_04_nothing_else_is_for_an_extension_to_say(classes):
    with pytest.raises(ValueError, match="not an action that shelf"):
        role.offered([Shelf(**classes)])


def test_e3b_04_no_extension_changes_what_the_kernel_says():
    mine = Shelf(operation_close=Asked(QUERY))
    mine.namespace = "operation"
    with pytest.raises(ValueError):
        role.offered([mine])
    assert role.offered([]) == dict(ACTIONS) == role.offered([SimpleNamespace(namespace="old")])


def test_e3b_05_every_command_of_worker_has_a_class_and_every_option_was_decided_on():
    parser = cli._parser(Composition([OrcaRuntime()], [DispatchPilotExtension()], cli.COMMANDS), None)
    found = {}

    def walk(at, name):
        inner = [a for a in at._actions if isinstance(a, argparse._SubParsersAction)]
        for action in inner:
            for word, sub in action.choices.items():
                walk(sub, (*name, word))
        if not inner and name[0] == "worker":
            found[" ".join(name)] = {o for a in at._actions for o in a.option_strings}
    walk(parser, ())
    actions = DispatchPilotExtension.role_actions
    assert found.keys() == actions.keys()
    assert {n: a.kind for n, a in actions.items()} == {
        **dict.fromkeys(("worker permissions show", "worker permissions check", LOG), QUERY),
        **dict.fromkeys(("worker permissions apply", "worker permissions remove", "worker dispatch"), SENSITIVE)}
    for name, asked in actions.items():
        if asked.kind == QUERY:
            left = found[name] - {"-h", "--help", *FORBIDDEN, *(["--profile"] if asked.profile else [])} - {*asked.options}
            assert {*asked.options} <= found[name] and left == ({"--role"} if name != LOG else set()), name


# --- E3B-06 and E3B-07 · who asks -------------------------------------------------------------------------------------------------

def of_session(messages, args):
    """What OpenCode 2.6.7 answers of a session: the export leaves out a message that has not ended, and the list of messages does not."""
    if args[1:3] == ["session", "export"]:
        return json.dumps({"messages": [m for m in messages if not isinstance(m, dict) or m.get("type") != "assistant" or m.get("ended", True)]})
    assert args[1:3] == ["api", "get"] and args[3].endswith("/message?type=assistant&order=desc&limit=1"), args
    return json.dumps({"data": [m for m in reversed(messages) if not isinstance(m, dict) or m.get("type") == "assistant"][:1], "cursor": {}})


def session(*messages):
    return OpenCode(runner=lambda args, directory: of_session(messages, args))


def says(*agents):
    return [{"type": "assistant", **({} if a is None else {"agent": a})} for a in agents]


USER = {"type": "user", "agent": "coordinator", "text": "MARK"}


@pytest.mark.parametrize("messages, told", [
    (says("coordinator"), "expected"), (says("build", "coordinator"), "expected"), ([*says("coordinator"), USER], "expected"),
    (says("coordinator", "build"), "another"), (says("second"), "expected"), (says("coord"), "another"),
    (says("coordinator", None), None), (says(""), None), ([{"type": "assistant", "agent": 3}], None), ([], None), ([USER], None),
    ([*says("coordinator"), "x"], None)])
def test_e3b_06_the_last_message_says_who_asks(messages, told):
    assert role_cli.who_asks(session(*messages), "s", ["coordinator", "second"]) == told


@pytest.mark.parametrize("before, acts, told", [
    ((), "build", "another"), ((), "coordinator", "expected"),  # the first message of the session
    (("coordinator",), "build", "another"), (("build",), "coordinator", "expected")])  # the agent was changed in the same session
def test_e3b_06_the_message_that_has_not_ended_is_the_one_that_asks(before, acts, told):
    switched = {"type": "agent-switched", "agent": acts}
    now = {**says(acts)[0], "ended": False}  # its command is running: it is this one
    assert role_cli.who_asks(session(*says(*before), switched, USER, now), "s", ["coordinator"]) == told


def test_e3b_06_the_session_is_only_a_part_of_the_address():
    asked = []
    role_cli.who_asks(OpenCode(runner=lambda args, _: asked.append(args[3]) or "{}"), "../x?y", ["a"])
    assert asked == ["/api/session/..%2Fx%3Fy/message?type=assistant&order=desc&limit=1"]


def test_e3b_06_what_is_not_read_is_not_known():
    def never(*_):
        raise AssertionError("it was read")
    good = session(*says("a"))
    assert role_cli.who_asks(OpenCode(runner=never), None, ["a"]) is None is role_cli.who_asks(OpenCode(runner=never), "", ["a"])
    assert role_cli.who_asks(OpenCode(runner=never), "s", ()) is None and role_cli.who_asks(good, "s", ["a"]) == "expected"
    for wrong in (OSError("x"), RuntimeEvidenceError("x")):
        def fails(*_, wrong=wrong):
            raise wrong
        assert role_cli.who_asks(OpenCode(runner=fails), "s", ["a"]) is None
    for text in ("", "{", "[]", "{}", '{"data": {}}', '{"data": [{"type": "user", "agent": "a"}]}'):
        assert role_cli.who_asks(OpenCode(runner=lambda *_, text=text: text), "s", ["a"]) is None


def test_e3b_06_it_waits_for_ten_seconds_at_most(monkeypatch):
    waits = []

    def late(args, **given):
        waits.append((args, given["timeout"]))
        raise subprocess.TimeoutExpired(args, given["timeout"])
    monkeypatch.setattr("sawe_orca.opencode.subprocess.run", late)
    monkeypatch.setenv(role_cli.SESSION, "ses_1")
    told = []
    monkeypatch.setattr(role_cli.role, "main", lambda argv, agent, **_: told.extend(agent({"profiles": ["a"]}) for _ in range(3)) or 0)
    role_cli.main([])
    assert told == [None] * 3 and [(a[1:], t) for a, t in waits] == [(["api", "get", "/api/session/ses_1/message?type=assistant&order=desc&limit=1"], 10)]  # once, whatever is judged again


@needs_opa
def test_e3b_06_another_agent_records_nothing_and_a_query_reads_no_session(desk):
    operation = desk.register(desk.host.dispatch(1, "developer"))["operation_id"]
    before, reads = desk.dump(), []

    def ask(messages, *words):
        def runner(args, directory):
            reads.append(args)
            return of_session(messages, args)
        return desk.ask(*words, agent=lambda told: role_cli.who_asks(OpenCode(runner=runner), "ses_MARK", told.get("profiles")))
    code, out = ask(says("coordinator"), "status")
    assert (code, out["agent"], reads) == (0, "unknown", [])
    code, out = ask([*says("coordinator", "MARK"), USER], "operation", "track", operation)
    assert (code, out["reasons"]) == (2, ["ANOTHER_AGENT"]) and desk.dump() == before and reads and "MARK" not in json.dumps(out)
    for messages, agent in ((says("coordinator"), "expected"), (says(None), "unknown")):  # E3B-07: only this is told
        code, out = ask(messages, "operation", "track", operation)
        assert (code, out["agent"]) == (0, agent) and "ses_MARK" not in json.dumps(out)
    assert not [word for word in ("ses_MARK", "MARK") if desk.dump().count(word) != before.count(word)]


# --- E3B-08 and E3B-09 · the log ---------------------------------------------------------------------------------------------------

class Counter_(Table_):
    """A desk with an operation of its profile, one of each other profile or domain, and what agents asked in each."""

    def __init__(self, path, capsys):
        super().__init__(path, capsys)
        self.mine = self.register(self.host.dispatch(1, "developer"))["operation_id"]
        with closing(sqlite3.connect(self.path / "state/journal.db")) as db, db:
            names = [r[1] for r in db.execute("pragma table_info(operations)")]
            mine = dict(zip(names, db.execute("select * from operations").fetchone()))
            given = json.loads(mine["expectation"])
            given["permissions"] = {"ref": {"name": "code"}, "set": SET, "profile": "developer"}  # rules of OpenCode
            db.execute("update operations set expectation=?", (json.dumps(given),))
            for name, change in (("op_profile", {"profile": "q"}), ("op_domain", {"domain": "z"})):
                row = {**mine, "expectation": json.dumps(given), "operation_id": name, "operation_key": name, "dispatch_id": f"ctx_{name}", **change}
                db.execute(f"insert into operations ({','.join(names)}) values ({','.join('?' * len(names))})", [row[n] for n in names])
        (self.path / "state" / permissions.LOG).write_text("".join(json.dumps({"operation": o, "answer": a}) + "\n" for o, a in (
            (self.mine, "deny"), (self.mine, "auto_approve"), ("op_profile", "deny"), ("op_profile", "auto_approve"), ("op_domain", "deny"), ("gone", "deny"))))
        self.read = []

    def composed(self, *given):
        host = super().composed(*given)
        read = self.read

        class Reader:
            def session(self, directory, dispatch, started):
                read.append(dispatch)
        host.runtimes = {**host.runtimes, "opencode": Reader()}
        return host

    def log(self, *words):
        return self.ask(*LOG.split(), *words, allows=[LOG], extensions=[DispatchPilotExtension()])

    def expected(self, **change):
        """The record of mine as an old one: a value of None takes it out."""
        with closing(sqlite3.connect(self.path / "state/journal.db")) as db, db:
            told = json.loads(db.execute("select expectation from operations where operation_id=?", (self.mine,)).fetchone()[0])
            for name, value in change.items():
                at = told["execution"] if name == "worktree" else told
                at.pop(name) if value is None else at.update({name: value})
            db.execute("update operations set expectation=? where operation_id=?", (json.dumps(told), self.mine))


@pytest.fixture
def desk(tmp_path, capsys):
    return Table_(tmp_path, capsys)


@pytest.fixture
def counter(tmp_path, capsys):
    return Counter_(tmp_path, capsys)


@needs_opa
def test_e3b_08_only_what_is_of_the_profile_is_told_and_read(counter):
    before = counter.dump()
    code, out = counter.log()
    assert code == 0, out
    assert [(r["operation"], r["answer"]) for r in out["result"]["requests"]] == [(counter.mine, "deny"), (counter.mine, "auto_approve")]
    assert [u["operation"] for u in out["result"]["unread"]] == [counter.mine] and out["result"]["requests_elsewhere"] == 4
    assert len(counter.read) == 1 and "op_" not in counter.read[0]  # not even the sessions of the others were read
    assert not [x for x in ("op_profile", "op_domain", "gone") if x in json.dumps(out)]
    result = counter.log("--refused")[1]["result"]
    assert len(result["requests"]) == 1 and result["requests_elsewhere"] == 3
    assert counter.dump() == before


@needs_opa
def test_e3b_08_an_operation_that_is_named_is_of_the_profile_or_unknown(counter):
    code, out = counter.log("--operation", counter.mine)
    assert code == 0 and len(out["result"]["requests"]) == 2 and "requests_elsewhere" not in out["result"]
    counter.read.clear()
    for other in ("op_profile", "op_domain", "gone", "none"):
        assert counter.log("--operation", other) == (2, {"action": LOG, "role": "coordinator", "status": "refused", "reasons": ["UNKNOWN_OPERATION"]})
    assert counter.read == []


@needs_opa
def test_e3b_08_without_a_journal_nothing_is_of_anybody(counter):
    file = counter.path / "state/journal.db"
    for extra in file.parent.glob("journal.db-*"):
        extra.unlink()
    file.write_bytes(b"no journal" * 500)
    for words in ((), ("--operation", counter.mine)):
        code, out = counter.log(*words)
        assert (code, out["status"]) == (1, "error") and "could not be read" in out["message"]
    file.unlink()
    assert counter.log()[1]["result"] == {"requests": [], "unread": [], "requests_elsewhere": 6}
    assert not file.exists()


@needs_opa
def test_e3b_08_a_person_still_sees_them_all(counter):
    code = permissions_main(["log"], config_dir=counter.path, state_dir=counter.path / "state", profile="p", repository=REPO, runtime=counter.composed())
    out = json.loads(counter.capsys.readouterr().out)
    assert code == 0 and out.keys() == {"requests", "unread"} and len(out["requests"]) == 6 and len(out["unread"]) == 3 == len(counter.read)


@needs_opa
@pytest.mark.parametrize("change", [{"worktree": None}, {"worktree": 3}, {"started_at": None}, {"started_at": "1"}, {"started_at": True}])
def test_e3b_09_an_old_record_is_told_and_stops_nothing(counter, change):
    counter.expected(**change)
    by_role = counter.log()[1]["result"]
    [told] = by_role["unread"]
    assert told["operation"] == counter.mine and "record" in told["why"] and counter.read == [] and len(by_role["requests"]) == 2
    permissions_main(["log"], config_dir=counter.path, state_dir=counter.path / "state", profile="p", repository=REPO, runtime=counter.composed())
    out = json.loads(counter.capsys.readouterr().out)
    assert told in out["unread"] and {u["operation"] for u in out["unread"]} == {counter.mine, "op_profile", "op_domain"}  # and the rest is read


# --- E3B-10 to E3B-12 · the rules --------------------------------------------------------------------------------------------------

FOLDERS = ("/home/x/.config/sawe", "/home/x/.local/state/sawe")
READS = ("run-current", "task-list", "worker-list", "worker-show", "worker-read", "dispatch-show")
WRITES = ("check", "check --json", "check --ack d", "check --peek --ack d", "check --peek --json --ack d", "worker-start --task t", "worker-stop --dispatch d",
          "worker-release --dispatch d", "worker-abandon --dispatch d", "dispatch --task t", "send --to x", "reset --all", "gate-resolve --id g",
          "approve --dispatch d", "deny --dispatch d", "run-list", "run-show", "inbox")
CUTS = (" > x", " 2>&1", " < x", " $(sawe dispatch t --live)", " `sawe`", " $X", " {a,b}", "\tx", "\nsawe dispatch t --live")


@pytest.fixture(params=["ask", "deny"])
def shell(request, tmp_path):
    given = {**SET, "other": request.param, "run": [["python3", "tool.py"]]}
    found = rules.of_role(given, tmp_path, "coordinator", "p", FOLDERS)
    tell = lambda text, action="shell": rules.effect(found, action, text)  # noqa: E731
    tell.found, tell.other = found, request.param
    return tell


def test_e3b_10_what_a_role_may_run(shell):
    for command in ("status", "status --x", "operation track ctx_1", "next o/r#1 --compact", "worker permissions log --refused"):
        assert shell(f"{ENTRY} {command}") == "allow", command
    for command in (*(f"orca orchestration {c}{more}" for c in READS for more in ("", " --json", " --dispatch d")), "orca orchestration check --peek",
                    "orca orchestration check --peek --json", "gh pr view 3", "gh pr list", "git log -3", "git remote -v", "python3 tool.py", "cat a.md",
                    "ls src/sawe", "grep -rn x src/sawe", "cat src/sawe_orca/cli.py", "ls src/sawe_orca", "cat x/orca y", "ls bin/gh z",
                    "grep -rn python -e 'from sawe' src", "grep -n python -m 3 src/sawe/cli.py"):
        assert shell(command) == "allow", command


def test_e3b_10_what_a_role_does_not_run(shell):
    named = ["sawe status", "sawe-role --role other --profile p status", "sawe-role --role coordinator --profile q status", "sawe-role status",
             "sawe-role --profile p --role coordinator status", "gh pr merge 3", "gh pr comment 3 -b x", "gh pr create", "gh api -X POST x", "git push origin HEAD",
             *(f"{o} orchestration {c}" for o in ("orca", "orca-ide") for c in WRITES), "orca-ide orchestration task-list", "orca", "sawe", "sawe-role", "gh"]
    for command in named:
        assert shell(command) == "deny", command
        for at in ("/usr/local/bin/", "./", "../b/", "\\"):
            assert shell(at + command) == "deny", at + command
    for command in (f"{ENTRY} status", "orca orchestration task-list", "gh pr view 3", "git log"):  # by a path, nor what it may run
        assert shell(f"/usr/bin/{command}") == "deny", command
    for command in ("python -m sawe_orca.cli status", ".venv/bin/python3 -m sawe_orca.grants settle x", "/x/python -I -m sawe_orca.cli status", "uv run python -m sawe",
                    "python3 -msawe_orca.cli status", "/x/python3 -msawe_orca.grants settle op_1", "python3 -Im sawe_orca.cli status",
                    "python3 -Imsawe_orca.cli status", "python3 -m  sawe_orca.cli", "python3 -m 'sawe_orca.cli'", "python3 -msawe_orca.cli status 2>&1",
                    "python -m sawe_orca.grants publish op_1 --profile p --body-file t.md --output g.json"):  # E4-15
        assert shell(command) == "deny", command
    for command in ("orca orchestration worker-start --task t", "sawe dispatch t --live", "gh pr merge 3", "gh pr edit 3", "git push origin x"):
        for cut in (*CUTS, " > a > b", " 2>/dev/null", " 2>&1 >x"):
            for at in ("", "/usr/bin/", "./"):  # what the groups say of a > opens none of them
                assert shell(at + command + cut) == "deny", at + command + cut
        for between in ("\t", ">x ", "<x "):
            assert shell(command.replace(" ", between, 1)) != "allow" and shell("/b/" + command.replace(" ", between, 1)) == "deny", (command, between)
    for command in ("ls src/sawe 2>&1", "grep -rn x src/sawe 2>/dev/null", "gh pr view 3 2>&1"):
        assert shell(command) == "allow", command
    for cut in CUTS:
        assert shell(f"{ENTRY} next{cut}") == "deny" == shell(f"orca orchestration task-list{cut}"), cut
    for command in ("env orca x", "timeout 9 orca x", '"orca" x', "uv run sawe status"):  # what the page says of ``other``
        assert shell(command) == shell.other, command


def test_e3b_10_what_run_names_does_not_open_them_either(tmp_path):
    """``problem_of_role`` refuses such a set. The rules do not count on it."""
    named = (["sawe", "dispatch", "t"], ["sawe-role", "status"], ["orca", "orchestration", "worker-start"], ["python3", "-m", "sawe_orca.cli"], ["python3", "-msawe_orca.cli"], ["git", "push"])
    found = rules.of_role({**SET, "run": [*map(list, named), ["make", "x"]]}, tmp_path, "coordinator", "p")
    assert {rules.effect(found, "shell", " ".join(run)) for run in named} == {"deny"} and rules.effect(found, "shell", "make x") == "allow"


def test_e3b_10_no_other_agent_and_no_folder_of_sawe(shell):
    assert shell("general", "subagent") == "deny"
    for folder in FOLDERS:
        assert shell(folder, "edit") == shell(f"{folder}/profiles/p.json", "edit") == "deny"
    assert shell("a.md", "edit") == shell.other and shell(".git/config", "edit") == "deny"


def test_e3b_10_a_worktree_in_a_folder_of_sawe_is_not_edited(tmp_path):
    inside = tmp_path / "state/tree"
    inside.mkdir(parents=True)
    assert rules.effect(rules.of_role(SET, inside, "c", "p", [str(tmp_path / "state")]), "edit", "a.md") == "deny"
    assert rules.effect(rules.of_role(SET, tmp_path, "c", "p", [str(tmp_path / "state")]), "edit", "state/x.db") == "deny"


def test_e3b_10_the_entry_is_after_every_refusal_of_it(shell):
    said = [(r["resource"], r["effect"]) for r in shell.found]
    entry = said.index((f"{ENTRY} *", "allow"))
    assert max(i for i, r in enumerate(said) if r == ("sawe*", "deny")) < entry
    last = [r for r in said[entry + len(READS) + 3:] if not r[0].startswith("sawe --profile p ")]  # the names, which are of another entry
    assert last and all(effect == "deny" for _, effect in last)


def test_e3b_11_nothing_that_the_file_of_the_coordinator_refuses_is_open(shell):
    refusals = [r["resource"] for r in RULES if r["effect"] == "deny"]
    assert len(refusals) > 5
    for resource in refusals:
        for text in (resource.replace("*", ""), resource.replace("*", " x "), resource.replace("*", "x")):
            assert shell(text.strip()) == "deny", text
    for command in MAY_NOT:
        assert shell(f"sawe {command}") == "deny" == shell(f"/x/bin/sawe {command}"), command


GIVEN = {"profiles": ["lead", "second"], "actions": ["status"], "permissions": "coordination"}


def profiled(given=SET, asked=GIVEN, **more):
    return {"operations": {"roles": {"coordinator": asked}, "permission_sets": {"coordination": given}, **more}}


def built(given=SET, name="coordinator", of="p", agent=permissions.OPENCODE, asked=GIVEN, **more):
    return permissions.of_role(profiled(given, asked, **more), of, name, asked, agent, FOLDERS)


@pytest.mark.parametrize("change", [
    *({"groups": ["inspect", g]} for g in permissions.GROUPS if g != "inspect"), {"groups": ["deliver"]}, {"write": ["docs"]}, {"read": ["a*"]},
    *({"run": [run]} for run in (["sawe", "status"], ["sawe-role"], ["orca", "x"], ["orca-ide"], ["git", "log"], ["gh", "pr"], ["/usr/bin/orca", "x"],
                                 ["./sawe"], ["env", "sawe"], ["timeout", "9", "/x/git", "push"], ["python3", "-m", "sawe_orca.cli"], ["python3", "-m", "sawe.cli"],
                                 ["python3", "-m", "sawe"], ["python3", "-msawe_orca.cli"], ["python3", "-Imsawe"], ["a", "b*"]))])
def test_e3b_12_a_set_that_is_not_for_a_role_generates_nothing(change):
    with pytest.raises(ValueError, match="^invalid permission set coordination: "):
        built({**SET, **change})


def test_e3b_12_the_set_of_a_role_reads_and_runs_what_is_named():
    given = {**SET, "read": ["~/notes"], "run": [["python3", "tools/sawest.py"], ["make", "orcas"]], "must": ["git status", f"{ENTRY} status"]}
    found, missing = built(given)
    assert missing == [] and found["set"] == given and found["profile"] == "lead"
    assert found["role"] == {"name": "coordinator", "profile": "p", "closed": list(FOLDERS), "actions": GIVEN["actions"]}


@pytest.mark.parametrize("wrong", ["a*", "a?", "a\\b", "a b", "a'b", "$a", "a/b", "-a", ".a", "", "a\n", "é"])
def test_e3b_12_a_name_that_a_rule_cannot_say_generates_nothing(wrong):
    for names in ({"name": wrong}, {"of": wrong}):
        with pytest.raises(ValueError, match="cannot name it exactly"):
            built(**names)


def test_e3b_12_a_role_that_coordinates_is_of_no_purpose():
    with pytest.raises(ValueError, match="purpose correction"):
        built(purposes={"correction": {"role": "coordinator"}})
    operations = json.loads(json.dumps(OPERATIONS))
    name, spec = next(iter(operations["purposes"].items()))
    assert purpose({"operations": operations}, name)
    operations["roles"][spec["role"]]["actions"] = ["status"]
    with pytest.raises(ValueError, match="coordinates, and nothing is dispatched to it"):
        purpose({"operations": operations}, name)


# --- E3B-13 to E3B-15 · to give them to an agent -----------------------------------------------------------------------------------------

class Place(Shop):
    """The shop, with a role that coordinates from its worktree."""

    def coordinates(self, given=SET, **more):
        operations = json.loads(json.dumps(OPERATIONS))
        operations["permission_sets"] = {"coordination": given}
        operations["roles"]["coordinator"] = {**GIVEN, **more}
        self.with_config(operations=operations)

    def by_role(self, action, *more, agent="opencode", name="coordinator"):
        tree = () if action == "show" else ("--worktree", self.selector)
        code = permissions_main([action, "--role", name, "--agent", agent, *tree, *more], config_dir=self.path, state_dir=self.state, profile="p",
                                repository=REPO, runtime=self.host_of({"opencode": OpenCode(runner=self.opencode)}))
        return code, json.loads(self.capsys.readouterr().out)

    def host_of(self, runtimes):
        from sawe_orca.dispatch_pilot import pilot_runtime
        return pilot_runtime(REPO, **self.transports(), validator=self.validate, runtimes=runtimes)


@pytest.fixture
def place(tmp_path, capsys):
    return Place(tmp_path, capsys)


def test_e3b_13_the_rules_of_a_role_are_shown_applied_and_checked(place):
    place.coordinates()
    code, out = place.by_role("show")
    assert (code, out["status"], out["permissions"]["profile"]) == (0, "shown", "lead") and "task_text" not in out
    ref = out["permissions"]["ref"]
    code, out = place.by_role("check")
    assert code == 2 and "no rules of SAWE" in out["reasons"][0] and not place.file.exists()
    assert place.by_role("apply") == (0, {"status": "applied", "file": str(place.file), "permissions": ref})
    told = json.loads(place.file.read_text())
    assert told["default_agent"] == "lead" and rules.is_document(told)
    said = told["agents"]["lead"]["permissions"]
    assert rules.effect(said, "shell", f"{ENTRY} status") == "allow" and rules.effect(said, "subagent", "x") == "deny"
    assert rules.effect(said, "edit", str(place.path / "profiles/p.json")) == rules.effect(said, "edit", str(place.state / "journal.db")) == "deny"
    assert place.by_role("check") == (0, {"status": "applied", "permissions": ref})
    with closing(JournalReading(place.state / "journal.db")) as journal:
        assert journal.every() == []  # neither an operation nor an authorization
    place.coordinates({**SET, "other": "deny"})
    assert place.by_role("check")[0] == 2
    assert place.command("remove")[1]["status"] == "removed" and not place.file.exists()


def test_e3b_13_of_a_role_or_of_a_purpose_and_never_of_both(place):
    place.coordinates()
    for more in (["--purpose", "implementation"], []):
        given = ["--agent", "opencode", *more, *(["--role", "coordinator"] if more else [])]
        for action in ("show", "check", "apply"):
            tree = [] if action == "show" else ["--worktree", place.selector]
            assert permissions_main([action, *given, *tree], config_dir=place.path, state_dir=place.state, profile="p", repository=REPO,
                                    runtime=place.host_of({})) == 1
            assert json.loads(place.capsys.readouterr().out)["status"] == "error"
    for name in ("developer", "none"):  # it does not coordinate
        assert place.by_role("apply", name=name)[1]["type"] == "ValueError"
    place.coordinates(profiles=None)
    assert place.by_role("apply")[1]["type"] == "ProfileError"
    assert not place.file.exists()


def test_e3b_13_without_a_set_or_an_agent_there_is_nothing_to_give(place):
    operations = json.loads(json.dumps(OPERATIONS))
    operations["roles"]["coordinator"] = {"actions": ["status"], "profiles": ["lead"]}
    place.with_config(operations=operations)
    assert place.by_role("show") == (0, {"status": "no_set"})
    assert "no permission set" in place.by_role("apply")[1]["message"]
    asked = {k: v for k, v in GIVEN.items() if k != "profiles"}
    with pytest.raises(ValueError, match="needs profiles"):
        built(asked=asked)


def test_e3b_13_a_file_that_is_not_of_sawe_or_that_git_follows_is_left(place):
    place.coordinates()
    place.file.parent.mkdir()
    place.file.write_text("{}")
    assert "not of SAWE" in place.by_role("apply")[1]["message"] and place.file.read_text() == "{}"
    subprocess.run(["git", "-C", str(place.tree), "add", "-f", str(place.file)], check=True)
    place.file.unlink()
    assert "versioned" in place.by_role("apply")[1]["message"] and not place.file.exists()


def test_e3b_13_what_the_set_must_allow_is_asked_of_the_rules_of_the_role(place):
    place.coordinates({**SET, "must": [f"{ENTRY} status"]})
    assert place.by_role("apply")[0] == 0
    place.coordinates({**SET, "must": ["sawe status"]})
    assert "refuses what it must allow" in place.by_role("apply")[1]["message"]


@needs_opa
def test_e3b_14_the_rules_of_a_worker_that_did_not_end_are_not_changed(place):
    dispatch = place.working()
    operation, text = place.record(dispatch)["operation_id"], place.file.read_text()
    config_ = json.loads((place.path / "profiles/p.json").read_text())["config"]["operations"]
    config_["permission_sets"]["coordination"], config_["roles"]["coordinator"] = SET, GIVEN
    place.with_config(operations=config_)
    code, out = place.by_role("apply")
    assert code == 1 and operation in out["message"] and "nothing was written" in out["message"] and place.file.read_text() == text
    place.file.unlink()  # nor when somebody took them out
    assert place.by_role("apply")[0] == 1 and not place.file.exists()
    place.ends(dispatch)
    assert place.by_role("apply")[0] == 0
    code, out = place.by_role("check")
    assert code == 0 and "warnings" not in out  # they are of no operation


def test_e3b_14_nobody_knows_without_the_journal(place):
    place.coordinates()
    (place.state / "journal.db").write_text("no journal")
    assert "journal cannot be read" in place.by_role("apply")[1]["message"] and not place.file.exists()


@needs_opa
def test_e3b_08_a_warning_does_not_name_the_operation_of_another_profile(place):
    dispatch = place.working()
    record = place.record(dispatch)
    late = record["created_at"] + 9 * 3600
    mine, other = (record["domain"], record["profile"]), (record["domain"], "q")

    def told(owner):
        return permissions.left_behind(place.tree, place.state, late, owner)
    assert record["operation_id"] in told(None) and record["operation_id"] in told(mine)
    assert told(other) and record["operation_id"] not in told(other)
    place.ends(dispatch)
    late = 0
    assert record["operation_id"] in told(None) and record["operation_id"] in told(mine)
    assert "remove them" in told(other) and record["operation_id"] not in told(other)


@needs_opa
def test_e3b_08_the_warning_of_check_goes_through_the_entry(place, monkeypatch):
    seen = []
    monkeypatch.setattr(permissions, "left_behind", lambda *given: seen.append(given[-1]))
    place.applied()
    ctx = SimpleNamespace(args=SimpleNamespace(role=None, purpose="implementation", agent="opencode", worktree=place.selector), owner=("d", "p"),
                          profile=load_profile(place.path / "profiles/p.json"), journal_path=place.state / "journal.db", runtime=place.host_of({"opencode": OpenCode(runner=place.opencode)}))
    assert DispatchPilotExtension._check(ctx)["status"] == "applied" and seen == [("d", "p")]


def test_e3b_15_an_agent_that_cannot_be_held_to_it_gets_nothing(place, monkeypatch):
    place.coordinates()
    for action in ("show", "apply", "check"):
        code, out = place.by_role(action, agent="antigravity")
        assert (code, out["status"], out["reasons"]) == (2, "refused", ["not_supported"])
        assert [m["id"] for m in out["missing"]] == list(permissions.FOR_A_ROLE) and all(m["why"] for m in out["missing"])
    assert not (place.tree / ".agents").exists()
    adapter = {"file": ".other/rules.json", "groups": ("inspect",), "document": lambda found, directory: {"for": found["role"]["name"]}}
    for lacks in (*permissions.FOR_A_ROLE, None):
        monkeypatch.setitem(permissions.ADAPTERS, "other", {**adapter, "role": tuple(n for n in permissions.FOR_A_ROLE if n != lacks)})
        code, out = place.by_role("show", agent="other")
        assert [m["id"] for m in out.get("missing", ())] == ([] if lacks is None else [lacks]), out
        assert (code, out["status"]) == ((0, "shown") if lacks is None else (2, "refused"))
    found, _ = built(agent="other")
    assert permissions._written(found, place.tree, "other", place.state) == {"for": "coordinator"}
    assert found == built()[0]  # the same role serves both
    assert "no permission adapter" in place.by_role("show", agent="somebody")[1]["message"]


# --- E3B-16 and E3B-17 · what stays -----------------------------------------------------------------------------------------------------

@needs_opa
def test_e3b_17_scenario_15_an_effect_is_not_asked_through_the_entry(desk):
    extensions = [DispatchPilotExtension()]
    for words in (("dispatch", "o/r#1"), ("operation", "close", "op_1"), ("operation", "recover", "op_1"), ("worker", "dispatch", "o/r#1"),
                  ("worker", "permissions", "apply"), ("worker", "permissions", "remove")):
        code, out = desk.ask(*words, extensions=extensions)
        assert (code, out["reasons"]) == (2, ["HUMAN_ONLY"]) and out["command"], words
    for words in (("review", "publish", "op_1"), ("python",), ("worker",), ("worker", "permissions")):
        assert desk.ask(*words, extensions=extensions)[1]["reasons"] == ["UNKNOWN_ACTION"], words
    for words in (("step", "o/r#1", "--live"), ("next", "o/r#1", "--authorization", "x"), ("worker", "permissions", "show", "--role", "coordinator", "--agent", "a"),
                  ("worker", "permissions", "check", "--agent", "a", "--worktree", "w"), ("worker", "permissions", "show", "--agent", "a")):
        assert desk.ask(*words, extensions=extensions)[1]["type"] == "UsageError", words
    assert not (desk.path / "state/journal.db").exists() or not list(desk.journal.pending())
