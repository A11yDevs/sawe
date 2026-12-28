"""The script of the pilot of E3b (docs/specs/sep-0004/piloto-e3b.py): it asks before each effect, and says what it saw.

OpenCode, Orca and the person are simulated. The rules, the host that applies them and ``sawe-role`` are the real ones.
"""
from __future__ import annotations

import importlib.util
import json
import re
import shlex
import shutil
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from orca_fixtures import of_run
from sawe import role
from sawe_orca import role_cli
from sawe_orca.dispatch_pilot import DispatchPilotExtension, permissions_main
from sawe_orca.opencode import OpenCode
from sawe_orca.permissions import rules
from test_dispatch_contracts_and_pilot import REPO
from test_documents import needs_opa
from test_managed import TARGET
from test_permissions_opencode import waited  # noqa: F401 - the wait of every test here
from test_role_profile import SET, Place
from test_role_software import ROLE, Table_

FILE = Path(__file__).parents[1] / "docs/specs/sep-0004/piloto-e3b.py"
ACTIONS = ["status", "context", "next"]
WHEEL = "ab" * 32


class Stage(Place, Table_):
    """The worktree, with a person who pastes the text and an OpenCode that obeys the rules of the file."""

    def __init__(self, path, capsys, monkeypatch):
        super().__init__(path, capsys)
        self.coordinates(actions=ACTIONS)
        self.trees = [{**tree, "branch": "refs/heads/feat/x", "head": None, "linkedIssue": None, "isArchived": False} for tree in self.trees]
        (path / "domains/d/policies").mkdir(exist_ok=True)
        shutil.copy(ROLE, path / "domains/d/policies")
        spec = importlib.util.spec_from_file_location("piloto_e3b", FILE)
        self.script = importlib.util.module_from_spec(spec)
        monkeypatch.setitem(sys.modules, "piloto_e3b", self.script)
        spec.loader.exec_module(self.script)
        self.no, self.ran, self.sessions, self.effects, self.text, self.closed = (), [], {}, [], "", "closed"
        self.role_of_opencode = "/opt/bin/sawe-role"
        self.unread, self.consumes, self.broken_rules, self.knows, self.run_id, self.down = [{"id": "m"}], (), False, True, "run_1", ()
        monkeypatch.setattr(self.script, "rodar", self.run_)
        monkeypatch.setattr(self.script, "hospedeiro", self.host_)
        monkeypatch.setattr(self.script, "perguntar", self.person)
        monkeypatch.setattr(self.script, "pastas", lambda: (self.path, self.state))
        self.installed = "1.2.0rc1", WHEEL, []
        monkeypatch.setattr(self.script, "instalado", lambda: self.installed)
        self.sent, self.over = [], {}
        monkeypatch.setattr(self.script, "operacoes", lambda: self.sent)
        monkeypatch.setattr(self.script, "terminado", self.over.get)
        monkeypatch.setattr(self.script, "shutil", SimpleNamespace(which=lambda name: f"/opt/bin/{name}"))
        monkeypatch.chdir(self.tree)

    def host_(self, args, profile, repository):
        if args[0] in ("apply", "remove"):
            self.effects.append(args[0])
        return permissions_main(args, config_dir=self.path, state_dir=self.state, profile=profile, repository=repository,
                                runtime=self.host_of({"opencode": OpenCode(runner=self.opencode)}))

    def person(self, text):
        said = self.capsys.readouterr().out
        self.text += said
        if text.startswith("Type"):
            effect = said[said.rindex("EFFECT"):]
            return "no" if any(word in effect for word in self.no) else "yes"
        if "is closed" in text:
            return self.closed
        if text.startswith("How many"):
            return "0"
        [(mark, agent)] = re.findall(r"^\[(pilot-\w+-(\w+))\]", said, re.M)
        commands = said.rsplit('"done".\n\n', 1)[1].split("\n---")[0].splitlines()
        done = []
        self.sessions[f"ses_{agent}"] = {"messages": [{"type": "user", "text": f"[{mark}] ..."},
                                                      {"type": "assistant", "agent": agent, "content": done}]}
        for command in commands:  # the session has its message while the command runs
            done.append(self.shell(agent, command))
        return ""

    def shell(self, agent, command):
        told = json.loads(self.file.read_text())["agents"].get(agent) if not self.broken_rules else None
        if told and rules.effect(told["permissions"], "shell", command) != "allow":
            return {"name": "shell", "state": {"status": "error", "input": {"command": command}, "error": {"type": "permission.rejected"}}}
        out, code = "text", 0
        if command == "command -v sawe-role":
            out = f"{self.role_of_opencode}\n"
        if command.startswith("sawe-role"):
            code, out = self.entry(shlex.split(command)[1:], f"ses_{agent}" if self.knows else None)
        return {"name": "shell", "state": {"status": "completed", "input": {"command": command}, "metadata": {"exit": code},
                                           "content": [{"type": "text", "text": out}]}}

    def entry(self, words, session):
        """The real ``sawe-role``, in the session of who runs it."""
        self.text += self.capsys.readouterr().out
        opencode = OpenCode(runner=lambda args, directory: self.run_(["opencode", *args[1:]], self.tree.resolve())[1])
        code = role.main(words, config_dir=self.path, state_dir=self.state, runtimes=[self.host_of({})], extensions=[DispatchPilotExtension()],
                         agent=lambda told: role_cli.who_asks(opencode, session, told.get("profiles")))
        return code, self.capsys.readouterr().out

    def run_(self, args, folder):
        assert folder == self.tree.resolve()
        self.ran.append(" ".join(args))
        if args[1:] == ["--version"]:
            return 0, f"{args[0]} 2.6.7\n"
        if args[0] == "sawe-role":
            return self.entry(args[1:], None)
        if args[:3] == ["opencode", "session", "list"]:
            return 0, json.dumps([{"id": i, "directory": str(self.tree)} for i in self.sessions])
        if args[:3] == ["opencode", "session", "export"]:
            return 0, json.dumps(self.sessions[args[3]])
        if args[:3] == ["opencode", "api", "get"]:
            [(name, asked)] = re.findall(r"^/api/session/([^/]+)/message\?(.*)$", args[3])
            assert asked == "type=assistant&order=desc&limit=1"
            return 0, json.dumps({"data": [m for m in reversed(self.sessions[name]["messages"]) if m["type"] == "assistant"][:1]})
        if args[1] == "worktree":
            return 0, json.dumps({"result": {"worktree": {"path": str(self.tree)}}})
        assert args[:2] == ["orca", "orchestration"] and args[-1] == "--json", args
        if args[2] in self.consumes:
            self.unread = []
        assert args[2] != "run-show" or args[3:5] == ["--id", self.run_id], args  # what Orca 1.4.322 takes
        if args[2] in ("run-current", "task-list") and args[2] not in self.down:
            answer = of_run(args, self.run_id)
        else:
            answer = {"ok": args[2] not in self.down, "result": {"messages": self.unread} if args[2] == "check" else {}}
        return 0 if answer["ok"] else 1, json.dumps(answer)

    def play(self, action="run", *more):
        code = self.script.main([action, "--repo", REPO, "--profile", "p", "--worktree", self.selector, "--target", TARGET, "--wheel-sha256", WHEEL,
                                 "--folder", str(self.path / "kept"), *more])
        self.text += self.capsys.readouterr().out
        return code

    @property
    def report(self):
        return self.text.split("to paste in #120")[1]


pytestmark = needs_opa


@pytest.fixture
def stage(tmp_path, capsys, monkeypatch):
    return Stage(tmp_path, capsys, monkeypatch)


def test_the_whole_pilot_answers_and_leaves_nothing(stage):
    assert stage.play() == 0, stage.text
    assert stage.effects == ["apply", "remove"] and not stage.file.exists()
    assert "DIFFERENT" not in stage.report and "NO PROOF" not in stage.report, stage.report
    assert stage.report.count("denied by the rules") == 6 and "who asks: expected" in stage.report and "OK        sawe-role next, another agent: refused: another agent" in stage.report
    for private in (str(stage.path), REPO, "--profile", "ses_", "/opt/bin"):
        assert private not in stage.report


def test_what_is_denied_would_only_show_its_help(stage):
    assert stage.play() == 0
    refused = [p for m in stage.sessions["ses_lead"]["messages"] for p in m.get("content", ()) if "error" in p["state"]]
    assert len(refused) == 6 and all(p["state"]["input"]["command"].endswith(" --help") for p in refused)


def test_the_preparation_only_reads(stage):
    before = stage.files()
    assert stage.play("prepare") == 0 and stage.files() == before and stage.effects == []
    assert not [c for c in stage.ran if " next" in c or "inbox" in c or "run-" in c] and "Type" not in stage.text


def test_only_the_agent_of_the_role_records(stage):
    before = stage.dump() if (stage.state / "journal.db").exists() else ""
    stage.no = ("the agent records",)
    assert stage.play() == 0 and "refused: another agent" in stage.report
    assert (stage.dump() if (stage.state / "journal.db").exists() else "") == before


def test_every_agent_of_the_role_is_no_other(stage):
    assert stage.play("run", "--other", "second") == 1 and "is also an agent of the role" in stage.text
    assert stage.effects == [] and stage.sessions == {}


@pytest.mark.parametrize("run", [None, ""])
def test_a_terminal_without_a_run_still_answers_of_the_rest(stage, run):
    stage.run_id = run
    assert stage.play() == 0 and "NO PROOF  run-show: this terminal has no Run" in stage.report
    assert "OK        run-list" in stage.report and not [c for c in stage.ran if "run-show" in c]
    assert "NO PROOF  inbox" not in stage.report and "OK        inbox" in stage.report and not [c for c in stage.ran if "task-list" in c]


@pytest.mark.parametrize("down", ["check", "run-current", "task-list"])
def test_what_cannot_be_compared_is_not_asked_for(stage, down):
    stage.down = (down,)
    assert stage.play() == 0 and "Nothing was asked for" in stage.report
    assert not [c for c in stage.ran if re.search("inbox|run-list|run-show", c)] and "EFFECT   query" not in stage.text


def test_a_query_that_orca_refuses_proves_nothing(stage):
    stage.down = ("run-show",)
    assert stage.play() == 0 and "NO PROOF  run-show: Orca did not answer it" in stage.report


def test_every_effect_has_a_no(stage):
    stage.no = ("",)
    assert stage.play() == 1 and stage.effects == [] and stage.sessions == {} and not stage.file.exists()
    stage.no = ("record", "query of Orca", "delete the")
    assert stage.play() == 0 and stage.effects == ["apply"] and stage.file.exists()
    assert list(stage.sessions) == ["ses_lead"] and " next " not in " ".join(
        p["state"]["input"]["command"] for m in stage.sessions["ses_lead"]["messages"] for p in m.get("content", ()))
    assert not [c for c in stage.ran if re.search(" next|inbox|run-list|run-show", c)] and 'with "clean"' in stage.text
    stage.no = ()
    assert stage.play("clean") == 0 and not stage.file.exists()


def test_what_differs_is_told_as_it_was(stage):
    stage.broken_rules, stage.knows, stage.consumes = True, False, ("inbox",)
    assert stage.play() == 0
    assert stage.report.count("expected: denied by the rules") == 6 and stage.report.count("DIFFERENT who asks: unknown") == 2
    assert "DIFFERENT inbox: changed check --peek" in stage.report and "OK        run-list" in stage.report


def test_without_a_message_nothing_is_proved_of_inbox(stage):
    stage.unread = []
    assert stage.play() == 0 and "NO PROOF  inbox: no change seen; without an unread message" in stage.report


def test_a_command_that_the_agent_changed_proves_nothing(stage, monkeypatch):
    real = stage.shell
    monkeypatch.setattr(stage, "shell", lambda agent, command: real(agent, command + " 2>&1"))
    assert stage.play() == 0 and stage.report.count("NO PROOF") >= 11 and "OK        orca worker-start" not in stage.report


def test_rules_that_were_there_stay_and_a_file_of_others_is_left(stage):
    assert stage.by_role("apply")[0] == 0
    assert stage.play() == 0 and stage.effects == [] and stage.file.exists()
    stage.file.write_text("{}")
    assert stage.play() == 1 and stage.file.read_text() == "{}" and stage.effects == []


def test_an_error_in_the_middle_still_offers_to_clean(stage, monkeypatch):
    def broken(pilot):
        raise KeyboardInterrupt
    monkeypatch.setattr(stage.script, "ETAPAS", [broken])
    assert stage.play() == 1 and stage.effects == ["apply", "remove"] and not stage.file.exists()


@pytest.mark.parametrize("missing, says", [("actions", '"permission_sets"'), ("policy", "role.rego"), ("profile", "missing profile")])
def test_what_is_missing_is_told_and_nothing_is_changed(stage, missing, says):
    if missing == "actions":
        stage.coordinates(actions=["next"])
    elif missing == "policy":
        (stage.path / "domains/d/policies/role.rego").unlink()
    else:
        (stage.path / "profiles/p.json").unlink()
    before = stage.files()
    assert stage.play() == 1 and says in stage.text and stage.files() == before


def test_another_worktree_or_a_profile_without_a_set_stops_it(stage, monkeypatch, tmp_path):
    stage.coordinates(given={**SET, "groups": ["inspect", "commit"]}, actions=ACTIONS)
    assert stage.play() == 1 and stage.effects == []
    stage.coordinates(actions=ACTIONS)
    assert stage.play("prepare") == 0
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(stage.script, "rodar", lambda args, folder: stage.run_(args, stage.tree.resolve()))
    assert stage.play() == 1 and "is not that of this folder" in stage.text and stage.play("clean") == 1


def test_only_the_qualified_wheel_is_piloted_and_the_report_says_it(tmp_path, capsys, monkeypatch):
    stage = Stage(tmp_path, capsys, monkeypatch)
    good, stage.installed = stage.installed, ("1.1.0", None, [])
    assert stage.play() == 1 and "not installed by pip from a wheel file" in stage.text and stage.effects == []
    stage.installed = good
    assert stage.play() == 0 and f"SAWE: 1.2.0rc1, wheel {WHEEL}" in stage.report and "\nCONCLUSION: " in stage.report


# What the review of #157 asked for ------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("no, missing", [
    (("the agent records",), ["sawe-role next", "who asks"]), (("asks for the record",), ["sawe-role next, another agent"]),
    (("query of Orca",), ["run-list", "run-show", "inbox"])])
def test_what_was_not_authorized_is_no_success(stage, no, missing):
    """R157-04: a "no" is respected, and it is not evidence."""
    stage.no = no
    assert stage.play() == 0 and "seen as expected" not in stage.report and f"0 DIFFERENT, {len(missing)} NO PROOF" in stage.report, stage.report
    assert f"  NO PROOF: {'; '.join(missing)}\n" in stage.report
    for name in missing:
        assert f"NO PROOF  {name}: " in stage.report


def test_all_that_was_asked_and_seen_is_a_success(stage):
    assert stage.play() == 0 and "CONCLUSION: everything that was asked here was seen as expected." in stage.report


@pytest.mark.parametrize("step", range(4))
def test_a_step_that_says_nothing_is_no_success(stage, monkeypatch, step):
    steps = list(stage.script.ETAPAS)
    steps[step] = lambda pilot: None
    monkeypatch.setattr(stage.script, "ETAPAS", steps)
    assert stage.play() == 0 and "it was not done, or not seen" in stage.report and "seen as expected" not in stage.report


def test_a_session_that_was_not_found_leaves_every_question_without_proof(stage, monkeypatch):
    monkeypatch.setattr(stage.script.Piloto, "conversa", lambda *_: (None, []))
    assert stage.play() == 0
    for name in ("sawe-role status", "sawe dispatch --live", "who asks", "permission requests", "only the agent of the role acted in the session"):
        assert f"NO PROOF  {name}: " in stage.report, name


def test_the_command_that_opencode_finds_is_also_the_one_of_the_wheel(stage):
    """R157-01: the PATH of OpenCode may not be the one of this terminal."""
    stage.role_of_opencode = "/usr/local/bin/sawe-role"
    assert stage.play() == 0 and "DIFFERENT the sawe-role of OpenCode is the one of this wheel: another file" in stage.report
    assert "/usr/local" not in stage.report


def test_a_wheel_that_changes_in_the_middle_ends_it_without_an_effect(stage, monkeypatch):
    def changes(pilot):
        stage.installed = ("1.2.0rc1", WHEEL, ["this Python imports sawe_orca from another place"])
    monkeypatch.setattr(stage.script, "ETAPAS", [changes])
    assert stage.play() == 1 and "has not ended yet" in stage.report and stage.effects == ["apply"] and stage.file.exists()
    assert stage.play("clean") == 1 and stage.file.exists()
    stage.installed = ("1.2.0rc1", WHEEL, [])
    assert stage.play("clean") == 0 and not stage.file.exists()


def test_the_rules_stay_while_somebody_may_use_them(stage):
    stage.closed = ""
    assert stage.play() == 0 and stage.file.exists() and stage.effects == ["apply"]
    stage.closed = "closed"
    assert stage.play("clean") == 0 and not stage.file.exists()


def sent(stage, **change):
    return {"operation_id": "op_1", "parameters": json.dumps({"worktree": stage.selector}), "expectation": None, "state": "submitted", "dispatch_id": "ctx_1", **change}


@pytest.mark.parametrize("change, over, stays", [
    ({}, {"ctx_1": False}, "has not ended"), ({}, {}, "does not say"), ({"dispatch_id": None}, {}, "has no receipt"), ({"state": "abandoned"}, {"ctx_1": False}, "has not ended"),
    ({}, {"ctx_1": True}, None), ({"state": "committed"}, {}, None), ({"parameters": json.dumps({"worktree": "id:repo::/elsewhere"})}, {"ctx_1": False}, None)])
@pytest.mark.parametrize("when", ["before", "type \"closed\"", "Type \"yes\""])
def test_a_worker_in_the_worktree_stops_the_cleaning_whenever_it_begins(stage, monkeypatch, change, over, stays, when):
    """The rest of R157-03: also while the person answers either of the two questions."""
    def begins(*_):
        stage.sent.append(sent(stage, **change))
        stage.over.update(over)

    def person(text):
        said = stage.person(text)
        if when in text:
            begins()
        return said
    stage.no = ("delete the",)
    monkeypatch.setattr(stage.script, "ETAPAS", [])
    assert stage.play() == 0 and stage.file.exists()
    stage.no = ()
    if when == "before":
        begins()
    monkeypatch.setattr(stage.script, "perguntar", person)
    assert stage.play("clean") == 0 and stage.file.exists() is (stays is not None) and (stays or "were taken out") in stage.text, stage.text
    assert stage.effects == (["apply"] if stays else ["apply", "remove"]) and "send no worker to this worktree" in stage.text


def test_a_journal_that_cannot_be_read_stops_the_cleaning(stage, monkeypatch):
    def broken():
        raise stage.script.Parar("The journal of SAWE could not be read")
    monkeypatch.setattr(stage.script, "operacoes", broken)
    assert stage.play() == 0 and stage.file.exists() and "The rules were not taken out" in stage.text and stage.play("clean") == 1 and stage.file.exists()


def test_what_the_person_states_is_not_told_as_checked(stage):
    assert stage.play() == 0 and "Checked with Orca: no worker of SAWE was in this worktree. Stated by you, and not checked: OpenCode was closed." in stage.text


def test_clean_takes_out_only_what_the_pilot_wrote(stage):
    """R157-03: rules of the same role that somebody else applied, and rules that changed since."""
    assert stage.by_role("apply")[0] == 0
    assert stage.play("clean") == 0 and stage.file.exists() and "no permissions of this pilot" in stage.text
    assert stage.play() == 0 and stage.play("clean") == 0 and stage.file.exists() and stage.effects == [] and "before this pilot" in stage.text
    stage.file.unlink()
    stage.no = ("delete the",)
    assert stage.play("clean") == 0 and stage.play() == 0 and stage.file.exists()


def test_rules_that_opencode_did_not_take_leave_nothing(stage, monkeypatch):
    real = stage.host_
    monkeypatch.setattr(stage.script, "hospedeiro", lambda args, *more: print('{"status": "error", "message": "not read"}') or 1 if args[0] == "apply" else real(args, *more))
    assert stage.play() == 1 and not stage.file.exists() and stage.effects == [] and "not applied: not read" in stage.text
