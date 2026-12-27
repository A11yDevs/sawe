"""The script of the pilot of E3b (docs/specs/sep-0004/piloto-e3b.py): it asks before each effect, and says what it saw.

OpenCode, Orca and the person are simulated. The rules, and the host that applies them, are the real ones.
"""
from __future__ import annotations

import importlib.util
import json
import re
import shutil
from pathlib import Path

import pytest

from sawe_orca.dispatch_pilot import permissions_main
from sawe_orca.opencode import OpenCode
from sawe_orca.permissions import rules
from test_dispatch_contracts_and_pilot import REPO
from test_permissions_opencode import waited  # noqa: F401 - the wait of every test here
from test_role_profile import GIVEN, SET, Place

FILE = Path(__file__).parents[1] / "docs/specs/sep-0004/piloto-e3b.py"
TARGET = f"{REPO}#7"


class Stage(Place):
    """The worktree, with a person who pastes the text and an OpenCode that obeys the rules of the file."""

    def __init__(self, path, capsys, monkeypatch):
        super().__init__(path, capsys)
        self.coordinates()
        spec = importlib.util.spec_from_file_location("piloto_e3b", FILE)
        self.script = importlib.util.module_from_spec(spec)
        monkeypatch.setitem(__import__("sys").modules, "piloto_e3b", self.script)
        spec.loader.exec_module(self.script)
        self.no, self.ran, self.sessions, self.effects, self.text = (), [], {}, [], ""
        self.sawe = {"status": "done"}
        self.unread, self.consumes, self.broken_rules, self.knows = [{"id": "m"}], (), False, True
        monkeypatch.setattr(self.script, "rodar", self.run_)
        monkeypatch.setattr(self.script, "hospedeiro", self.host_)
        monkeypatch.setattr(self.script, "perguntar", self.person)
        monkeypatch.setattr(shutil, "which", lambda name: f"/opt/bin/{name}")
        monkeypatch.chdir(self.tree)

    def host_(self, args, profile, repository):
        if args[0] in ("apply", "remove"):
            self.effects.append(args[0])
        return permissions_main(args, config_dir=self.path, state_dir=self.state, profile=profile, repository=repository,
                                runtime=self.host_of({"opencode": OpenCode(runner=self.opencode)}))

    def person(self, text):
        said = self.capsys.readouterr().out
        self.text += said
        if text.startswith("Digite"):
            effect = said[said.rindex("EFEITO"):]
            return "não" if any(word in effect for word in self.no) else "sim"
        if text.startswith("Quantas"):
            return "0"
        [(mark, agent)] = re.findall(r"^\[(piloto-\w+-(\w+))\]", said, re.M)
        commands = said.rsplit('"terminei".\n\n', 1)[1].split("\n---")[0].splitlines()
        self.sessions[f"ses_{agent}"] = {"messages": [{"type": "user", "text": f"[{mark}] ..."}, {
            "type": "assistant", "agent": agent, "content": [self.shell(agent, c) for c in commands]}]}
        return ""

    def shell(self, agent, command):
        told = json.loads(self.file.read_text())["agents"].get(agent) if not self.broken_rules else None
        if told and rules.effect(told["permissions"], "shell", command) != "allow":
            return {"name": "shell", "state": {"status": "error", "input": {"command": command}, "error": {"type": "permission.rejected"}}}
        out, code = "text", 0
        if command.startswith("sawe-role"):
            answer = {"status": "done"}
            if command.endswith("operation close"):
                answer, code = {"status": "refused", "reasons": ["HUMAN_ONLY"]}, 2
            elif " next " in command:
                mine = agent == "lead"
                who = "unknown" if not self.knows else "expected" if mine else "another"
                answer = {"status": "done", "agent": who} if who != "another" else {"status": "refused", "agent": who, "reasons": ["ANOTHER_AGENT"]}
                code = 0 if answer["status"] == "done" else 2
            out = json.dumps(answer, indent=2)
        return {"name": "shell", "state": {"status": "completed", "input": {"command": command}, "metadata": {"exit": code},
                                           "content": [{"type": "text", "text": out}]}}

    def run_(self, args, folder):
        assert folder == self.tree.resolve()
        self.ran.append(" ".join(args))
        if args[1:] == ["--version"]:
            return 0, f"{args[0]} 2.6.7\n"
        if args[0] == "sawe-role":
            return 0, json.dumps(self.sawe)
        if args[:3] == ["opencode", "session", "list"]:
            return 0, json.dumps([{"id": i, "directory": str(self.tree)} for i in self.sessions])
        if args[:3] == ["opencode", "session", "export"]:
            return 0, json.dumps(self.sessions[args[3]])
        if args[1] == "worktree":
            return 0, json.dumps({"result": {"worktree": {"path": str(self.tree)}}})
        assert args[:2] == ["orca", "orchestration"] and args[-1] == "--json", args
        if args[2] in self.consumes:
            self.unread = []
        return 0, json.dumps({"result": {"check": {"messages": self.unread}, "run-current": {"runId": "run_1"}}.get(args[2], {})})

    def play(self, action="rodar", *more):
        code = self.script.main([action, "--repo", REPO, "--profile", "p", "--worktree", self.selector, "--alvo", TARGET, *more])
        self.text += self.capsys.readouterr().out
        return code

    @property
    def report(self):
        return self.text.split("para colar na #120")[1]


@pytest.fixture
def stage(tmp_path, capsys, monkeypatch):
    return Stage(tmp_path, capsys, monkeypatch)


def test_the_whole_pilot_answers_and_leaves_nothing(stage):
    assert stage.play() == 0, stage.text
    assert stage.effects == ["apply", "remove"] and not stage.file.exists()
    assert "DIFERENTE" not in stage.report and "SEM PROVA" not in stage.report, stage.report
    assert stage.report.count("negado pelas regras") == 6 and "quem pede: expected" in stage.report and "quem pede: another" in stage.report
    for private in (str(stage.path), REPO, "--profile", "ses_", "/opt/bin"):
        assert private not in stage.report


def test_what_is_denied_would_only_show_its_help(stage):
    assert stage.play() == 0
    refused = [p for m in stage.sessions["ses_lead"]["messages"] for p in m.get("content", ()) if "error" in p["state"]]
    assert len(refused) == 6 and all(p["state"]["input"]["command"].endswith(" --help") for p in refused)


def test_the_preparation_only_reads(stage):
    before = stage.files()
    assert stage.play("preparo") == 0 and stage.files() == before and stage.effects == []
    assert not [c for c in stage.ran if " next" in c or "inbox" in c or "run-" in c] and "Digite" not in stage.text


def test_every_effect_has_a_no(stage):
    stage.no = ("",)
    assert stage.play() == 1 and stage.effects == [] and stage.sessions == {} and not stage.file.exists()
    stage.no = ("registr", "consulta do Orca", "apagar")
    assert stage.play() == 0 and stage.effects == ["apply"] and stage.file.exists()
    assert list(stage.sessions) == ["ses_lead"] and "next" not in json.dumps(stage.sessions)
    assert not [c for c in stage.ran if re.search(" next|inbox|run-list|run-show", c)] and 'com "limpar"' in stage.text
    stage.no = ()
    assert stage.play("limpar") == 0 and not stage.file.exists()


def test_what_differs_is_told_as_it_was(stage):
    stage.broken_rules, stage.knows, stage.consumes = True, False, ("inbox",)
    assert stage.play() == 0
    assert stage.report.count("esperado: negado pelas regras") == 6 and stage.report.count("DIFERENTE quem pede: unknown") == 2
    assert "DIFERENTE inbox: mudou check --peek" in stage.report and "OK        run-list" in stage.report


def test_without_a_message_nothing_is_proved_of_inbox(stage):
    stage.unread = []
    assert stage.play() == 0 and "SEM PROVA inbox: nenhuma mudança vista; sem mensagem" in stage.report


def test_a_command_that_the_agent_changed_proves_nothing(stage, monkeypatch):
    real = stage.shell
    monkeypatch.setattr(stage, "shell", lambda agent, command: real(agent, command + " 2>&1"))
    assert stage.play() == 0 and stage.report.count("SEM PROVA") >= 11 and "OK        orca worker-start" not in stage.report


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


@pytest.mark.parametrize("answer, says", [({"status": "refused", "reasons": ["NOT_OF_ROLE"]}, '"permission_sets"'),
                                          ({"status": "refused", "reasons": ["POLICY_UNAVAILABLE"]}, "role.rego"),
                                          ({"status": "error", "message": "missing profile"}, "missing profile")])
def test_what_is_missing_is_told_and_nothing_is_changed(stage, answer, says):
    stage.sawe = answer
    before = stage.files()
    assert stage.play() == 1 and says in stage.text and stage.files() == before


def test_another_worktree_or_a_profile_without_a_set_stops_it(stage, monkeypatch, tmp_path):
    stage.coordinates(given=SET, permissions=None)
    assert stage.play() == 1 and stage.effects == []
    stage.coordinates()
    assert GIVEN["permissions"] and stage.play("preparo") == 0
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(stage.script, "rodar", lambda args, folder: stage.run_(args, stage.tree.resolve()))
    assert stage.play() == 1 and "não é o desta pasta" in stage.text and stage.play("limpar") == 1
