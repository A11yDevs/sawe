"""``sawe NAME@VERSION`` (SEP-0005, C3a part 1, lot 2), over the example of documents: who is recognized, what a call may reach, what
is judged and counted, and what is said when a record fails. OpenCode is simulated. The domain of software is in
``test_capabilities_software.py``."""
from __future__ import annotations

import io
import json
import re
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest
from ctk import Provider, Service, compose, step
from ctk.registry import Binding, RegistryError
from ctk.schema import problem
from ctk.sdk import Client

from sawe import capabilities, cli, context, mediation
from sawe.capabilities import ADVICE, CARDS, NAMES, WHY, Host
from sawe.engine import Decision
from sawe.journal import Journal, StaleError
from sawe.mediation import ACTIONS, LOCAL, QUERY, SENSITIVE
from sawe_orca import caller
from sawe_orca.opencode import OpenCode
from sawe_orca.transcript import RuntimeEvidenceError
from test_documents import demo, needs_opa
from test_mediation import imported
from test_role import Room

ROOT = Path(__file__).resolve().parents[1]
SPEC, CONTRACTS = ((ROOT / "docs/specs/sep-0005" / f"{name}.md").read_text(encoding="utf-8") for name in ("especificacao-c3a-1", "contratos-c3a-1"))
EVERY = tuple(NAMES.values())
AGENT = "agent-of-the-role"


def rows(text, name):
    table = text.split(f"<!-- c3a:{name}:start -->")[1].split(f"<!-- c3a:{name}:end -->")[0]
    return [[cell.strip() for cell in line.strip("|").split(" | ")] for line in table.strip().splitlines()[2:]]


class Desk(Room):
    """The library, asked by an agent that the host recognized, unless something else is said."""

    def __init__(self, path, capsys):
        super().__init__(path, capsys)
        self.judged, self.ran, self.read, self.said = [], [], 0, (AGENT, None)
        self.roles({"coordinator": EVERY})

    def roles(self, given, profile="documents", agent=AGENT, **config):
        file = self.path / f"profiles/{profile}.json"
        told = json.loads((self.path / "profiles/documents.json").read_text(encoding="utf-8"))
        told["name"] = profile
        told["config"] |= {"planning": "documents.planning@1", **config}
        told["config"]["operations"] = {"roles": {n: {"actions": list(a), "profiles": [agent]} for n, a in given.items()}}
        file.write_text(json.dumps(told), encoding="utf-8")

    def who(self, argv, given):
        self.read += 1
        if isinstance(self.said, BaseException):
            raise self.said
        return self.said

    def serve(self, host=None, profile="documents", who=..., **more):
        return Host(runtimes=[host or self.host], profile=profile, who=self.who if who is ... else who, config_dir=self.path,
                    state_dir=self.path / "state", **more)

    def ask(self, name, value=None, *, execute=None, host=None, profile="documents", who=...):  # type: ignore[override]
        """By the command line and by the client. Of what records, only the first."""
        execute = name in NAMES and ACTIONS[NAMES[name]].kind == LOCAL if execute is None else execute
        words = [*(["--profile", profile] if profile else []), *(["--mode", "execute"] if execute else []), name, json.dumps(value or {})]
        self.code = capabilities.main(words, runtimes=[host or self.host], who=self.who if who is ... else who, config_dir=self.path,
                                      state_dir=self.path / "state")
        out, self.err = self.capsys.readouterr()
        answer = json.loads(out)
        if not execute:
            judged, ran, read = len(self.judged), len(self.ran), self.read
            assert Client(self.serve(host, profile, who).service).invoke(name, value or {}) == answer
            del self.judged[judged:], self.ran[ran:]
            self.read = read
        return answer


@pytest.fixture
def desk(tmp_path, capsys, monkeypatch):
    """With a policy that says yes, and what it was asked and what was run, each counted."""
    found = Desk(tmp_path, capsys)

    class Policy:
        reasons = ()

        def evaluate(self, action, facts):
            found.judged.append(action.name)
            return Decision(not self.reasons, tuple(self.reasons))
    found.policy = Policy()
    monkeypatch.setattr(mediation, "_policy", lambda domain: found.policy)
    monkeypatch.setattr(context, "moment", lambda at: "now")  # ``ask`` compares two answers, which may be of two seconds
    real = mediation.answer

    def answer(*args, doing=lambda act, seen: act(seen)):
        def counted(act, seen):
            def run(at):
                found.ran.append(args[1])
                return act(at)
            return doing(run, seen)
        return real(*args, doing=counted)
    monkeypatch.setattr(mediation, "answer", answer)
    return found


def codes(answer):
    return [one["code"] for one in (*answer.get("reasons", ()), *([answer["error"]] if "error" in answer else ()))]


# --- 5 · who asks (C3A-01 to 04) ------------------------------------------------------------------------------------------

LINE = """sawe --profile demo workflow.plan@1 '{"target": "a b"}'"""
ARGV = ["--profile", "demo", "workflow.plan@1", '{"target": "a b"}']


@pytest.mark.parametrize("line, good", [
    (LINE, True), (LINE.replace("'{", '"{').replace("}'", '}"').replace('"target": "a b"', r'\"target\": \"a b\"'), True),
    (LINE.replace(" --profile", "   --profile"), True), (LINE.replace("demo", "'demo'"), True), (LINE.replace("sawe", '"sawe"', 1), True),
    (f"cd x && {LINE}", False), (f"{LINE} | head", False), (f"{LINE} 2>&1", False), (f"{LINE} > x", False), (f"{LINE}; ls", False),
    (f"{LINE} &", False), (f"A=1 {LINE}", False), (f"env {LINE}", False), (f"/usr/bin/{LINE}", False), (f"{LINE} --help", False),
    (LINE.replace("a b", "a c"), False), (LINE.replace("demo", "dem*"), False), (LINE.replace("demo", "$P"), False),
    (LINE.replace("workflow", "x.workflow"), False), (f"echo {LINE}", False), (f"{LINE}\n{LINE}", False), ("", False), ("sawe '", False)])
def test_c3a_02_only_the_same_command_is_the_same(line, good):
    assert caller.same(line, ARGV) is good


def session(*commands, status="running", agent=AGENT, kind="tool", **more):
    return {"data": [{"type": "assistant", "agent": agent, "content": [
        {"type": "text", "text": LINE}, *({"type": kind, "state": {"status": status, "input": {"command": c}}} for c in commands)], **more}]}


@pytest.mark.parametrize("env, given, answer, said", [
    ({}, True, None, (None, "NO_SESSION")), ({}, False, None, (None, "NO_SESSION")),
    ({"OPENCODE_SESSION_ID": "s"}, False, None, (None, "NOT_THIS_COMMAND")),
    ({"OPENCODE_SESSION_ID": "s"}, True, RuntimeEvidenceError("x"), (None, "UNREADABLE")),
    *(({"OPENCODE_SESSION_ID": "s"}, True, *case) for case in [
        ("no json", (None, "UNREADABLE")), ({}, (None, "UNREADABLE")), ({"data": []}, (None, "UNREADABLE")),
        (session(LINE, agent=None), (None, "UNREADABLE")), ({"data": [{"type": "assistant", "agent": "a"}]}, (None, "UNREADABLE")),
        (session(), (None, "NOT_THIS_COMMAND")), (session("ls"), (None, "NOT_THIS_COMMAND")),
        (session(LINE, kind="other"), (None, "NOT_THIS_COMMAND")), (session(LINE, status="completed"), (None, "NOT_THIS_COMMAND")), (session(LINE, LINE), (None, "NOT_THIS_COMMAND")),
        (session("ls", LINE), (AGENT, None)), (session(LINE), (AGENT, None))])])
def test_c3a_01_the_host_says_an_agent_only_of_a_running_call(monkeypatch, env, given, answer, said):
    monkeypatch.delenv("OPENCODE_SESSION_ID", raising=False)
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    asked = []

    def runner(args, directory):
        asked.append(args)
        if isinstance(answer, Exception):
            raise answer
        return answer
    assert caller.who(ARGV, given, OpenCode(runner=runner)) == said
    assert len(asked) == (answer is not None)


@pytest.mark.parametrize("profile, said, roles, why, reads", [
    (None, (AGENT, None), None, "NO_PROFILE", 0), ("documents", (None, "NO_SESSION"), None, "NO_SESSION", 1),
    ("documents", (None, "NOT_THIS_COMMAND"), None, "NOT_THIS_COMMAND", 1), ("documents", (None, "UNREADABLE"), None, "UNREADABLE", 1),
    ("documents", ("other", None), None, "NO_ROLE", 1), ("absent", (AGENT, None), None, "NO_ROLE", 1),
    ("documents", (AGENT, None), {"a": ["no such"]}, "NO_ROLE", 1), ("documents", (AGENT, None), {"a": ["dispatch"]}, "NO_ROLE", 1),
    ("documents", (AGENT, None), {"a": ["plan"], "b": ["next"]}, "SEVERAL_ROLES", 1),
    ("documents", (AGENT, None), {"a": ["workflow.plan@1"]}, "NO_ROLE", 1),
    *(("documents", bad, None, "UNREADABLE", 1) for bad in (None, (None, None), (AGENT, "NO_ROLE"), ("", None), (None, "x"), RuntimeError("x"), SystemExit(0))),
    ("documents", (AGENT, None), {"a": ["status"]}, None, 1)])
def test_c3a_01_the_first_line_of_the_table_that_applies_decides(desk, profile, said, roles, why, reads):
    desk.said = said
    if roles is not None:
        desk.roles(roles)
    told = desk.ask("host.whoami@1", profile=profile)["result"]
    assert desk.read == reads and told == {"recognized": why is None, "why": why, "role": None if why else "a", "profile": None if why else "documents",
                                            "assurance": "unknown" if why else "corroborated"}
    assert why is None or desk.err.startswith(f"{why}") and desk.err.count("\n") == 1
    if why:
        assert codes(desk.ask("workflow.status@1", profile=profile)) == ["UNKNOWN_CAPABILITY"]
        seen = {c["id"] for c in desk.ask("reflect.list@1", profile=profile)["result"]["capabilities"]}
        assert {n for n in seen if not n.startswith(("reflect.", "compose."))} == {"host.whoami@1", "planning.verify@1"}
    assert not desk.judged and not desk.ran and not (desk.path / "state").exists()


def test_a_host_that_says_nobody_recognizes_nobody(desk):
    assert desk.ask("host.whoami@1", who=None)["result"]["why"] == "NO_SESSION"
    assert codes(desk.ask("workflow.next@1", {"target": "report"}, who=None)) == ["UNKNOWN_CAPABILITY"]


def test_c3a_03_the_session_is_read_once_and_only_if_the_answer_depends_on_it(desk):
    plan = CARDS["planning.verify@1"].example
    for name, value, reads in (("planning.verify@1", plan, 0), ("reflect.describe@1", {"capability": "reflect.list@1"}, 0), ("no.such@1", {}, 0),
                               ("reflect.list@1", {}, 1), ("workflow.status@1", {}, 1)):
        desk.read = 0
        desk.ask(name, value)
        assert desk.read == reads, name


def test_c3a_04_nobody_says_who_the_agent_is(desk, monkeypatch):
    submitted = desk.submitted()
    for name, value in (("host.whoami@1", {}), ("reflect.list@1", {}), ("workflow.status@1", {}), ("workflow.track@1", {"operation": submitted}),
                        ("workflow.next@1", {"target": "report"})):
        assert AGENT not in json.dumps(desk.ask(name, value)) + desk.err, name
    with sqlite3.connect(desk.path / "state/journal.db") as db:
        assert AGENT not in "\n".join(db.iterdump())
    assert not [w for w in (*WHY, *ADVICE.values()) if "HUMAN" in w or "you are a person" in w.lower()]


# --- 6 · the names, the types and the grammar ------------------------------------------------------------------------------------

def test_c3a_07_each_name_is_one_action_and_the_document_says_the_same():
    assert {name.strip("`"): action.strip("`") for name, action, _ in rows(SPEC, "names")} == dict(NAMES)
    assert {name.strip("`"): kind.strip("`") for name, _, kind in rows(SPEC, "names")} == {n: ACTIONS[a].kind for n, a in NAMES.items()}
    assert sorted(NAMES.values()) == sorted(a for a in ACTIONS if ACTIONS[a].kind != SENSITIVE) and set(CARDS) == set(NAMES)
    inventory = (ROOT / "docs/specs/sep-0005/inventario.md").read_text(encoding="utf-8")
    assert all(f"`{name}`" in inventory for name in NAMES)


def test_c3a_28_the_cards_are_the_ones_of_the_document(desk):
    shown = {b.descriptor["id"]: (b, p) for p in (capabilities._neutral(desk.serve()), capabilities._mediated(desk.serve())) for b in p.bindings}

    def fields(schema, at=""):
        found = {}
        for name, inner in schema["properties"].items():
            if "properties" in (each := inner.get("items", inner)):
                found |= fields(each, f"{at}{name}{'[]' if 'items' in inner else ''}.")
            else:
                found[at + name] = name in schema["required"]
        return found
    seen = 0
    for name, kind, takes, gives, _ in rows(CONTRACTS, "cards"):
        name, card = name.strip("`"), CARDS[name.strip("`")]
        assert kind.startswith(f"`{ACTIONS[NAMES[name]].kind}`") and ("neutra" in kind) == (name == "planning.verify@1")
        if name != "planning.verify@1":
            told = {n.rstrip("?"): not n.endswith("?") for n in re.findall(r"`([^`]+)`", takes)}
            assert fields(card.takes) == told and card.extended == ("domínio" in takes) and not problem(dict(card.example), card.takes)
            assert card.takes["additionalProperties"] is False
        assert set(fields(capabilities._open(card.gives))) == set(re.findall(r"`([^`]+)`", gives)) - {"ok"}, name
        if name in shown:
            binding, provider = shown[name]
            seen += 1
            assert binding.neutral is (name == "planning.verify@1") and binding.effect == ACTIONS[NAMES[name]].kind
            assert provider.types.get(binding.descriptor["inputType"]) or name == "planning.verify@1"
    assert seen == 14
    assert "documents-demo.workflow.check.input@1" in capabilities._mediated(desk.serve()).types


def test_the_catalog_is_small_and_a_sensitive_one_is_not_there(desk):
    listed = json.dumps(desk.ask("reflect.list@1"))
    assert len(listed.encode()) <= 4096
    for name in ("workflow.dispatch@1", "workflow.close@1", "workflow.recover@1", "workflow.step@1", "no.such@1"):
        answer = desk.ask(name)
        assert codes(answer) == ["UNKNOWN_CAPABILITY"] and desk.err.startswith("UNKNOWN_CAPABILITY: See host.whoami@1")


PLAN = json.dumps({"target": "report"})


@pytest.mark.parametrize("words, code, said", [  # said: a status or a code; None: it is not of the grammar
    (["reflect.list@1", "{}"], 0, "ok"), (["--mode", "observe", "reflect.list@1", "{}"], 0, "ok"),
    (["--mode", "execute", "--profile", "documents", "workflow.track@1", '{"operation":"no"}'], 1, "UNKNOWN_OPERATION"),
    (["--profile", "documents", "workflow.context@1", "--format", "human", PLAN], 0, "human"),
    (["--profile", "documents", "workflow.plan@1", "--help"], 0, "human"),
    (["--profile", "documents", "workflow.track@1", '{"operation":"no"}'], 2, "EXECUTE_REQUIRED"),
    (["--profile", "documents", "--mode", "execute", "workflow.context@1", PLAN], 0, "ok"),
    *((words, 1, None) for words in (
        ["--profile", "documents", "--profile", "documents", "reflect.list@1", "{}"], ["--mode", "observe", "--mode", "execute", "reflect.list@1", "{}"],
        ["reflect.list@1", "--value", "--value", "{}"], ["reflect.list@1", "--profile", "documents", "{}"], ["--profile=documents", "reflect.list@1", "{}"],
        ["--config-dir", "x", "reflect.list@1", "{}"], ["--state-dir", "x", "reflect.list@1", "{}"], ["--authorization", "x", "reflect.list@1", "{}"],
        ["--config", "x", "reflect.list@1", "{}"], ["reflect.list@1", "--config-dir", "x", "{}"], ["--mode", "live", "reflect.list@1", "{}"],
        ["--profile", "../documents", "reflect.list@1", "{}"], ["--profile", "*", "reflect.list@1", "{}"], ["--profile", "", "reflect.list@1", "{}"],
        ["--profile", "documents\n", "reflect.list@1", "{}"], ["--mode", "execute", "reflect.list@1", "--value", "{}"], ["reflect.list@1", "--mode", "execute", "{}"],
        ["reflect.list@1", "--value", "--format", "human", "{}"], ["reflect.list@1", "{}", "{}"], ["--live", "reflect.list@1", "{}"]))])
def test_c3a_27_the_grammar(desk, monkeypatch, words, code, said):
    if said is None:
        monkeypatch.setattr(Host, "service", property(lambda _: pytest.fail("something was read")))
    assert capabilities.main(words, runtimes=[desk.host], who=desk.who, config_dir=desk.path, state_dir=desk.path / "state") == code
    out, err = desk.capsys.readouterr()
    if said is None:
        assert not out and "usage: sawe" in err
    elif said != "human":
        assert said in (json.loads(out)["status"], *codes(json.loads(out)))
    assert out or said is None


def test_the_input_is_only_for_what_is_neutral(desk, monkeypatch):
    """The JSON in a pipe is data, and nobody is recognized by a line that does not say what was asked for."""
    monkeypatch.setenv("OPENCODE_SESSION_ID", "s")
    for words, text, said in ((["reflect.list@1"], "{}", "ok"), (["--profile", "documents", "workflow.status@1"], "{}", "error")):
        monkeypatch.setattr(sys, "stdin", io.StringIO(text))
        capabilities.main(words, runtimes=[desk.host], config_dir=desk.path, state_dir=desk.path / "state",
                          who=lambda argv, given: caller.who(argv, given, OpenCode(runner=lambda *_: pytest.fail("the session was read"))))
        assert json.loads(desk.capsys.readouterr().out)["status"] == said
    monkeypatch.setattr(sys, "stdin", io.StringIO("{}"))
    assert capabilities.main(["reflect.list@1", "{}"], runtimes=[desk.host]) == 1 and not desk.capsys.readouterr().out


def test_c3a_27_a_format_asks_nothing_again_and_a_value_is_only_a_result(desk):
    def run(*words):
        return capabilities.main(["--profile", "documents", *words], runtimes=[desk.host], who=desk.who, config_dir=desk.path, state_dir=desk.path / "state")
    assert run("workflow.context@1", "--format", "human", PLAN) == 0 and desk.ran == ["context"]
    desk.capsys.readouterr()
    assert run("domain.list@1", "--value", "{}") == 0 and json.loads(desk.capsys.readouterr().out) == {"domains": ["documents-demo"]}
    assert run("workflow.check@1", "--value", json.dumps({"target": "report", "capability": "extract_structure"})) == 1
    out, err = desk.capsys.readouterr()
    assert not out and '"observed"' in err


def test_c3a_06_without_a_name_with_a_version_nothing_changes_and_the_ctk_is_not_imported(desk):
    assert [cli.named(w) for w in (["status"], ["--config-dir", "a@1", "status"], [], ["--help"], ["next", "a@1"], ["--profile", "p", "plan", "R#1"])] == [False] * 6
    assert all(cli.named(w) for w in (["a.b@1"], ["--profile", "p", "a.b@1"], ["--config-dir", "x", "a.b@1"], ["--profile=p", "a.b@1"]))
    code = ("import sys; sys.modules['ctk'] = None; sys.argv = ['sawe', '--config-dir', 'x', 'domain', 'list']\n"
            "from sawe_orca.cli import main; print(main()); print('sawe.capabilities' in sys.modules)")
    done = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True)
    assert (done.returncode, done.stdout) == (0, '{"domains": []}\n0\nFalse\n'), done.stderr


def test_c3a_18_it_works_without_the_entry_of_the_role(desk):
    files = [ROOT / "src/sawe/capabilities.py", ROOT / "src/sawe_orca/caller.py", ROOT / "src/sawe_orca/cli.py", ROOT / "src/sawe/cli.py"]
    assert not any(imported(f.read_text(encoding="utf-8"), f.parent.name) & {"sawe.role", "sawe_orca.role_cli"} for f in files)
    code = ("import sys; sys.modules['sawe.role'] = sys.modules['sawe_orca.role_cli'] = None\n"
            "from sawe_orca.cli import main; main(['host.whoami@1', '{}'])")
    done = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, stdin=subprocess.DEVNULL)
    assert json.loads(done.stdout)["result"]["why"] == "NO_PROFILE", done.stderr


# --- 7.1 · one gate (C3A-10 to 12 and 25) ------------------------------------------------------------------------------------------

def asked_for(desk, operation):
    values = {"domain show": {"name": "documents-demo"}, "profile show": {"name": "documents"}, "check": {"target": "report", "capability": "extract_structure"},
              "model verify": CARDS["planning.verify@1"].example, "plan": {"target": "report", "ir": True}, "context": {"target": "report"},
              "next": {"target": "report"}, "step": {"target": "report"}, "operation show": {"operation": operation}, "operation track": {"operation": operation}}
    served = {b.descriptor["id"] for b in capabilities._mediated(desk.serve()).bindings}
    return {n: values.get(NAMES[n], {}) for n in sorted(served)}


def test_c3a_10_everything_that_is_not_neutral_goes_once_by_the_gate(desk):
    operation = desk.submitted()
    everything = asked_for(desk, operation)
    assert {"workflow.track@1", "workflow.next@1", "workflow.propose@1", "workflow.plan@1"} <= set(everything)
    assert "workflow.associate@1" not in everything and "workflow.reconcile@1" not in everything  # this domain has none
    for name, value in everything.items():
        action, before = NAMES[name], desk.recorded
        desk.judged.clear(), desk.ran.clear()
        desk.policy.reasons = ("NO_WAY",)
        answer = desk.ask(name, value)
        assert (answer["status"], codes(answer), desk.code) == ("denied", ["NO_WAY"], 2) and not desk.ran and len(desk.judged) == 1, name
        assert desk.recorded == before
        desk.judged.clear()
        desk.policy.reasons = ()
        answer = desk.ask(name, value)
        assert answer["status"] in ("ok", "observed", "blocked", "unknown") or action == "check" and "allowed" in answer["details"], (name, answer)
        assert "IMPLEMENTATION_FAILED" not in codes(answer) and (ACTIONS[action].kind == LOCAL or desk.recorded == before), name
        assert desk.judged == [f"role.{action.replace(' --', '.').replace(' ', '.')}"] and desk.ran == [action], name


def test_c3a_10_a_catalog_with_another_that_is_not_neutral_is_refused(desk, monkeypatch):
    real = capabilities._mediated

    def more(host):
        provider = real(host)
        one = provider.bindings[0]
        return Provider("x", provider.types, (Binding(one.descriptor, one.effect, lambda value, call: {}), *provider.bindings[1:]))
    monkeypatch.setattr(capabilities, "_mediated", more)
    with pytest.raises(ValueError, match="does not go by the gate"):
        desk.serve().service


@pytest.mark.parametrize("policy", ["absent", "broken", "inconsistent"])
@needs_opa
def test_c3a_11_without_a_policy_nothing_answers(tmp_path, capsys, policy):
    desk = Desk(tmp_path, capsys)
    file = desk.path / "domains/documents-demo/policies/role.rego"
    if policy == "absent":
        file.unlink()
    else:
        file.write_text("no rego" if policy == "broken" else 'package sawe.role\ndecision := {"allow": true, "reasons": ["X"]}')
    for name, value in asked_for(desk, "x").items():
        if "operation" not in value:
            answer = desk.ask(name, value)
            assert (answer["status"], codes(answer)) == ("denied", ["POLICY_UNAVAILABLE"]), name
    assert not (desk.path / "state").exists()


@needs_opa
def test_c3a_21_the_policy_of_the_example_lets_the_role_work(tmp_path, capsys):
    desk = Desk(tmp_path, capsys)
    assert desk.ask("workflow.next@1", {"target": "report"})["status"] == "ok"
    assert desk.ask("workflow.track@1", {"operation": desk.submitted()})["result"]["state"] == "committed"
    desk.roles({"another": EVERY})
    assert codes(desk.ask("workflow.status@1")) == ["ROLE_UNKNOWN"]


def test_c3a_25_a_yes_of_the_ctk_is_not_one_of_the_gate(desk, monkeypatch):
    host = desk.serve()
    shown = {b.descriptor["id"]: b.descriptor for b in capabilities._mediated(host).bindings}["workflow.next@1"]
    monkeypatch.setattr(mediation, "_read", lambda *_: pytest.fail("the journal was read"))
    port = capabilities._Mediation(host)
    assert port.visible(host.context, shown) and port.decide(host.context, shown, {}) == () and not desk.judged
    other = {**shown, "effects": {"class": QUERY}}
    assert [one["code"] for one in port.decide(host.context, other, {})] == ["CONTEXT_INSUFFICIENT"]
    assert port.decide(desk.serve().context, shown, {})  # it is of another call


def test_a_role_sees_only_what_is_of_it(desk):
    desk.roles({"coordinator": ["status"]})
    listed = {c["id"] for c in desk.ask("reflect.list@1")["result"]["capabilities"]}
    assert {n for n in listed if n in NAMES} == {"workflow.status@1", "planning.verify@1"}
    absent = desk.ask("workflow.nosuch@1")
    for name in ("workflow.next@1", "workflow.plan@1"):
        assert {**desk.ask(name, {"target": "report"}), "capability": absent["capability"]} == absent
        assert codes(desk.ask("reflect.describe@1", {"capability": name})) == ["UNKNOWN_CAPABILITY"]
    assert not desk.judged and not (desk.path / "state").exists()


# --- 5.3 · what a call may reach (C3A-24) ------------------------------------------------------------------------------------------

@pytest.fixture
def two(desk):
    """The operation of ``documents``, and one of ``secret-profile`` over the same document. The agent is only of the first."""
    mine = desk.submitted()
    desk.roles({"coordinator": EVERY}, "secret-profile", agent="somebody")
    with sqlite3.connect(desk.path / "state/journal.db") as db:
        columns = [r[1] for r in db.execute("pragma table_info(operations)")]
        row = dict(zip(columns, db.execute("select * from operations").fetchone()))
        row |= {"operation_id": "op_other", "operation_key": "k2", "profile": "secret-profile", "dispatch_id": "secret-dispatch", "resource": None,
                "observation": json.dumps({"note": "secret-note"})}
        db.execute(f"insert into operations ({','.join(columns)}) values ({','.join('?' * len(columns))})", [row[c] for c in columns])
        db.execute("insert into events (operation_id, at, kind, detail) values ('op_other', 1, 'x', 'secret-event')")
    desk.mine = mine
    return desk


def test_c3a_24_what_is_of_another_profile_is_as_what_is_not_there(two):
    other = two.path / "domains/other-domain"
    other.mkdir()
    (other / "domain.json").write_text((two.path / "domains/documents-demo/domain.json").read_text())
    before = two.recorded
    for name, field, of_another, absent, said in (
            ("profile.show@1", "name", ["secret-profile"], "nobody", "NOT_FOUND"), ("domain.show@1", "name", ["other-domain"], "nothing", "NOT_FOUND"),
            ("workflow.operation@1", "operation", ["op_other", "secret-dispatch"], "op_no", "UNKNOWN_OPERATION"),
            ("workflow.track@1", "operation", ["op_other", "secret-dispatch"], "op_no", "UNKNOWN_OPERATION"),
            *((name, "target", ["../secret", ".hidden"], "../nothing", "REQUEST_FAILED") for name in (
                "workflow.next@1", "workflow.context@1", "workflow.plan@1", "workflow.propose@1", "workflow.check@1"))):
        expected, told = two.ask(name, {field: absent}), two.err
        assert (expected["status"], codes(expected)) == ("error", [said]), name
        for value in of_another:
            assert (two.ask(name, {field: value}), two.err) == (expected, told), (name, value)
    assert not two.judged and not two.ran and two.recorded == before


def of(operation, value):
    """Everything that is told of an operation, wherever it is."""
    inner = value.values() if isinstance(value, dict) else value if isinstance(value, list) else ()
    return [*([value] if isinstance(value, dict) and operation in (value.get("id"), value.get("operation_id")) else ()),
            *(found for one in inner for found in of(operation, one))]


def test_c3a_24_of_another_only_two_things_are_told(two):
    status = two.ask("workflow.status@1")["result"]
    assert set(status) == {"journal", "pending", "pending_elsewhere"}
    assert (status["journal"], [o["operation_id"] for o in status["pending"]], status["pending_elsewhere"]) == ({"submitted": 1}, [two.mine], 1)
    for name in ("workflow.next@1", "workflow.context@1", "workflow.plan@1", "workflow.propose@1", "workflow.operation@1", "profile.list@1", "domain.list@1",
                 "host.doctor@1", "profile.show@1", "domain.show@1"):
        text = json.dumps(two.ask(name, asked_for(two, two.mine)[name])) + two.err
        assert "secret" not in text and str(two.path) not in text.replace("source.txt", ""), name
    for name, key, kept in (("workflow.next@1", "operations", {"operation_id", "capability", "state"}), ("workflow.context@1", "operations", {"id", "capability", "recorded_state"})):
        other, = of("op_other", two.ask(name, {"target": "report"})["result"][key])
        assert set(other) == kept
    assert two.ask("profile.list@1")["result"] == {"profiles": ["documents"]}
    assert all(set(c) == {"check", "ok"} for c in (two.ask("host.doctor@1").get("result") or two.ask("host.doctor@1")["details"])["checks"])


# --- 7.3 and 7.4 · what records (C3A-13 and 26) --------------------------------------------------------------------------------------

def failing(desk, method, before=None, after=None, answer=...):
    """The host of documents with something put before or after what it does. ``after`` may raise; ``answer`` takes the place of its own."""
    class Fails(demo.DocumentsHost):
        calls = 0

    def run(self, *args, **more):
        Fails.calls += 1
        if before is not None:
            before()
        found = getattr(demo.DocumentsHost, method)(self, *args, **more)
        if after is not None:
            after()
        return found if answer is ... else answer
    setattr(Fails, method, run)
    return Fails(desk.tools)


def boom(*_):
    raise RuntimeError("secret-text")


def another(desk, operation=None, dispatch="d2", profile="documents", target="report"):
    """Somebody else records at that very moment: an event of an operation, or an operation of its own."""
    def record():
        journal = Journal(desk.path / "state/journal.db")
        if operation is not None:
            with sqlite3.connect(desk.path / "state/journal.db") as db:
                db.execute("insert into events (operation_id, at, kind) values (?, 1, 'x')", (operation,))
        else:
            journal.adopt(operation_key=f"k:{dispatch}", capability="extract_structure", target=target, dispatch_id=dispatch, profile=profile,
                          executor="local-demo", unit=(demo.DOMAIN, "report"), expectation={})
    return record


def both(*what):
    def run():
        for one in what:
            one()
    return run


@pytest.mark.parametrize("case, recorded", [("before", None), ("after", "seen"), ("bad answer", "seen"), ("same operation", "seen"), ("other operation", "unknown"),
                                            ("other profile", "unknown"), ("unreadable", "unknown")])
def test_c3a_26_a_record_that_failed_says_what_is_known(desk, monkeypatch, case, recorded):
    operation = desk.submitted()
    journal = desk.path / "state/journal.db"
    host = {"before": lambda: failing(desk, "track", before=boom), "after": lambda: failing(desk, "track", after=boom),
            "bad answer": lambda: failing(desk, "track", answer={"state": 1}),
            "same operation": lambda: failing(desk, "track", before=both(another(desk, operation), boom)),
            "other operation": lambda: failing(desk, "track", before=both(another(desk), boom)),
            "other profile": lambda: failing(desk, "track", before=both(another(desk, profile="secret"), boom)),
            "unreadable": lambda: failing(desk, "track", before=both(lambda: journal.write_bytes(b"no journal"), boom))}[case]()
    answer = desk.ask("workflow.track@1", {"operation": operation}, host=host)
    assert type(host).calls == len(desk.ran) == len(desk.judged) == 1 and "secret" not in json.dumps(answer) + desk.err
    if recorded is None:
        assert (answer["status"], codes(answer)) == ("error", ["REQUEST_FAILED"]) and desk.err.startswith("REQUEST_FAILED (RuntimeError): ")
    else:
        assert (answer["status"], codes(answer), answer["details"]) == ("uncertain", ["AFTER_RECORD"], {"recorded": recorded})
        assert answer["operation"] == {"owner": "sawe", "id": operation, "observe": "workflow.operation@1"}
        assert "Do not repeat it" in desk.err


def cut(desk):
    """An operation whose receipt has to be recorded before anything else is."""
    operation = desk.submitted()
    desk.cut(operation)
    return operation


@pytest.mark.parametrize("case", ["it ends", "it is refused", "it fails", "it fails after", "it fails between", "another records"])
def test_c3a_13_what_was_recorded_before_is_never_lost(desk, monkeypatch, case):
    operation, real, times = cut(desk), demo.DocumentsHost.track, []

    class Host_(demo.DocumentsHost):
        def track(self, *args, **more):
            times.append(1)
            if len(times) == 2 and case in ("it fails", "another records"):
                if case == "another records":
                    another(desk)()
                boom()
            found = real(self, *args, **more)
            if case == "it fails after":
                boom()
            return found

        def role_facts(self, *args):
            if times and case == "it fails between":
                boom()
            return super().role_facts(*args)
    if case == "it is refused":
        evaluate = desk.policy.evaluate
        desk.policy.evaluate = lambda *a: evaluate(*a) if not times else Decision(False, ("NOT_NOW",))
    answer = desk.ask("workflow.track@1", {"operation": operation}, host=Host_(desk.tools))
    told = (answer["status"], codes(answer), answer.get("details"))
    assert told == {"it ends": ("ok", [], None), "it is refused": ("denied", ["NOT_NOW"], {"prepared": True}),
                    "it fails": ("uncertain", ["AFTER_RECORD"], {"prepared": True}), "it fails between": ("uncertain", ["AFTER_RECORD"], {"prepared": True}),
                    "it fails after": ("uncertain", ["AFTER_RECORD"], {"prepared": True, "recorded": "seen"}),
                    "another records": ("uncertain", ["AFTER_RECORD"], {"prepared": True, "recorded": "unknown"})}[case]
    assert answer.get("operation", {}).get("id") == (operation if told[0] == "uncertain" else None)


@pytest.mark.parametrize("times, said, ran", [(1, "ok", 2), (2, "CHANGED_MEANWHILE", 2)])
def test_a_change_of_another_is_judged_again_once(desk, times, said, ran):
    operation, left = desk.submitted(), [times]

    def change():
        if left[0]:
            left[0] -= 1
            another(desk, operation)()
    answer = desk.ask("workflow.track@1", {"operation": operation}, host=failing(desk, "track", before=change))
    assert said in (answer["status"], *codes(answer)) and len(desk.ran) == len(desk.judged) == ran
    assert answer["status"] in ("ok", "unknown")


def test_a_work_that_was_recorded_is_not_told_as_an_error(desk):
    answer = desk.ask("workflow.next@1", {"target": "report"}, host=failing(desk, "next", after=boom))
    assert (answer["status"], answer["details"], "operation" in answer) == ("uncertain", {"recorded": "unknown"}, False)
    assert codes(desk.ask("workflow.next@1", {"target": "report"}, host=failing(desk, "next", before=boom))) == ["REQUEST_FAILED"]


class Registers(demo.DocumentsHost):
    """A domain that also records a dispatch, as the one of software does."""
    fails = None

    def register(self, journal, profile, target, dispatch, purpose, *, authorization):
        if self.fails == "before":
            boom()
        if self.fails in ("another", "elsewhere"):
            journal.adopt(operation_key="k", capability="x", target=target, dispatch_id=dispatch if self.fails == "elsewhere" else "other", executor="local-demo",
                          profile="secret" if self.fails == "elsewhere" else profile.name, unit=(self.domain, target), expectation={})
            boom()
        record, created = journal.adopt(operation_key=f"d:{dispatch}", capability="x", target=target, dispatch_id=dispatch, profile=profile.name,
                                        executor="local-demo", unit=(self.domain, target), expectation={})
        if self.fails == "after":
            boom()
        return {"created": created, "operation_id": record["operation_id"], "state": record["state"], "target": target}


@pytest.mark.parametrize("fails, status, details, named", [
    (None, "ok", None, False), ("before", "error", None, False), ("after", "uncertain", {"recorded": "seen"}, True),
    ("another", "uncertain", {"recorded": "unknown"}, False), ("elsewhere", "uncertain", {"recorded": "unknown"}, False)])
def test_c3a_26_only_the_operation_of_the_same_dispatch_is_of_the_request(desk, fails, status, details, named):
    host = Registers(desk.tools)
    host.fails = fails
    value = {"target": "report", "dispatch": "d1", "purpose": "p"}
    answer = desk.ask("workflow.register@1", value, host=host)
    assert (answer["status"], answer.get("details"), "operation" in answer) == (status, details, named) and "secret" not in json.dumps(answer) + desk.err
    if named:
        assert answer["operation"]["id"] == desk.journal.by_dispatch("d1")["operation_id"]
    if fails == "elsewhere":  # and now that it is there, asking for it runs nothing, and says what an absent one does
        desk.ran.clear(), desk.judged.clear()
        refused = desk.ask("workflow.register@1", value, host=host), desk.err
        assert not desk.ran and not desk.judged
        host.fails = "before"
        assert (desk.ask("workflow.register@1", {**value, "dispatch": "d9"}, host=host), desk.err) == refused


def test_nothing_is_recorded_without_its_intention_nor_in_a_composition(desk):
    operation = desk.submitted()
    before = desk.recorded
    value = {"operation": operation}
    assert codes(desk.ask("workflow.track@1", value, execute=False)) == ["EXECUTE_REQUIRED"]
    made = compose(step("a", "workflow.track@1"), input_type="workflow.track.input@1", output_type="workflow.track.output@1", limits={"maxCalls": 1, "timeoutMs": 1000})
    for execute in (True, False):
        answer = desk.ask("compose.run@1", {"composition": made.to_definition(), "input": value}, execute=execute)
        assert (answer["status"], codes(answer)) == ("refused", ["HAS_EFFECT"])
    track = {b.descriptor["id"]: b for b in capabilities._mediated(desk.serve()).bindings}["workflow.track@1"]
    shown = {k: v for k, v in track.descriptor.items() if k not in ("examples", "detailsType")} | {"id": "x.y@1", "effects": {"class": QUERY}}
    with pytest.raises(RegistryError, match="only queries are composed"):
        Service([capabilities._neutral(desk.serve()), capabilities._mediated(desk.serve()), Provider("x", {}, (Binding(shown, QUERY, definition=made.to_definition()),))])
    assert desk.recorded == before and not desk.judged


def test_c3a_29_a_plan_goes_into_its_verification_and_the_session_is_read_once(desk):
    made = compose(step("plan", "workflow.plan@1"), step("verify", "planning.verify@1"), input_type="workflow.plan.input@1",
                   output_type="planning.verify.output@1", limits={"maxCalls": 2, "timeoutMs": 60_000})
    demo.extract(desk.document, "a")
    answer = desk.ask("compose.run@1", {"composition": made.to_definition(), "input": {"target": "report", "ir": True, "goal": "validated"}})
    assert (answer["status"], answer["result"]["status"], desk.read) == ("ok", "verified", 1)
    plan = desk.ask("workflow.plan@1", {"target": "report", "ir": True, "goal": "validated"})["result"]
    alone = dict(profile=None, who=None)
    assert desk.ask("planning.verify@1", plan, **alone)["status"] == "ok"
    plan["model"]["problem_sha256"] = "0" * 64
    assert desk.ask("planning.verify@1", plan, **alone)["status"] == "refused"
    del plan["model"]
    plan["$ref"] = "file:///etc/passwd"
    answer = desk.ask("planning.verify@1", plan, **alone)
    assert answer["status"] == "refused" and answer["details"]["code"] == "model_missing"


# --- 7.5 · what is said of a failure (C3A-14 and 16) ------------------------------------------------------------------------------------

def test_c3a_16_no_text_of_a_failure_goes_out(desk, monkeypatch):
    operation = desk.submitted()
    for method, name, value in (("context", "workflow.context@1", {"target": "report"}), ("plan", "workflow.plan@1", {"target": "report"}),
                                ("next", "workflow.next@1", {"target": "report"}), ("track", "workflow.track@1", {"operation": operation}),
                                ("role_facts", "workflow.track@1", {"operation": operation}), ("role_target", "workflow.next@1", {"target": "report"})):
        answer = desk.ask(name, value, host=failing(desk, method, before=boom))
        assert (answer["status"], codes(answer)) == ("error", ["REQUEST_FAILED"]) and "secret-text" not in json.dumps(answer) + desk.err, method
        assert "Traceback" not in desk.err and desk.err.count("\n") == 1
    desk.said = RuntimeError("secret-text")
    assert "secret-text" not in json.dumps(desk.ask("host.whoami@1")) + desk.err
    assert desk.err == "UNREADABLE (RuntimeError): The session could not be read.\n"
    with sqlite3.connect(desk.path / "state/journal.db") as db:
        assert "secret-text" not in "\n".join(db.iterdump())


def test_only_a_class_of_sawe_or_of_python_is_named(desk):
    host = desk.serve()
    host.failed(type("Secret", (Exception,), {"__module__": "elsewhere"})())
    assert host.raised is None
    host.failed(StaleError("x"))
    assert host.raised == "StaleError"


def test_what_a_source_said_and_what_hides_are_not_told():
    told = {"a": {"why": "x", "ok": 1}, "notes": ["x"], "profile": "p", "model": {"detail": "kept"}, "ids": ["h", "k"],
            "resources": [{"id": "h", "path": "x"}, {"id": "k"}], "operations": [{"operation_id": "o", "state": "s", "x": "h"}], "by": {"profile": "q", "n": "h"}, "checks": {"profile": "satisfied"}}
    assert capabilities._cleaned(told, {"o": {}}, {"h"}, {"q"}) == {
        "a": {"ok": 1}, "profile": "p", "model": {"detail": "kept"}, "ids": ["k"], "resources": [{"id": "k"}],
        "operations": [{"operation_id": "o", "state": "s"}], "by": {}, "checks": {"profile": "satisfied"}}


def test_what_is_said_about_the_operation_of_another_is_left_out_unless_it_is_a_reason():
    told = {"gaps": [{"gap": "g", "operation": "o", "runtime": "r"}, {"gap": "g", "operation": "mine"}], "reasons": [
        {"code": "operation_pending", "operation": "o", "state": "submitted", "attempt": 3}]}
    assert capabilities._cleaned(told, {"o": {}}, set(), set()) == {"gaps": [{"gap": "g", "operation": "mine"}], "reasons": [
        {"code": "operation_pending", "operation": "o", "state": "submitted"}]}


def test_the_executor_is_not_asked_about_the_operation_of_another(two, monkeypatch):
    asked = []
    monkeypatch.setattr(demo.DocumentsHost, "_logged", staticmethod(lambda folder, attempt: asked.append(attempt)))
    assert len(two.ask("workflow.context@1", {"target": "report"})["result"]["operations"]) == 2
    assert set(asked) == {two.journal.attempts(two.mine)[-1]["attempt_id"]}


def test_what_is_neutral_reads_no_profile(desk, monkeypatch):
    monkeypatch.setattr(capabilities.Composition, "resolve", lambda *_: pytest.fail("a profile was read"))
    capabilities.main(["--profile", "documents", "planning.verify@1", json.dumps(CARDS["planning.verify@1"].example)], runtimes=[desk.host])
    assert json.loads(desk.capsys.readouterr().out)["status"] == "refused"


def test_c3a_16_no_advice_tells_to_run_what_records():
    known = [*NAMES, *(f"sawe {a}" for a in ACTIONS)]
    for code, text in ADVICE.items():
        named = [n for n in known if n in text]
        assert all(ACTIONS[NAMES.get(n, n.removeprefix("sawe "))].kind == QUERY for n in named), code
    assert all(ADVICE[c].startswith("Do not repeat it") for c in ("AFTER_RECORD", "IMPLEMENTATION_FAILED"))
    assert set(WHY) <= set(ADVICE)


@pytest.mark.parametrize("reasons, kind, status, told", [
    (["UNKNOWN_OPERATION"], LOCAL, "error", ["UNKNOWN_OPERATION"]), (["NOT_ADMITTED"], LOCAL, "refused", ["NOT_ADMITTED"]),
    (["NOT_MEDIATED"], QUERY, "refused", ["NOT_MEDIATED"]), (["STATE_UNKNOWN"], LOCAL, "unknown", ["STATE_UNKNOWN"]),
    (["CHANGED_MEANWHILE"], LOCAL, "unknown", ["CHANGED_MEANWHILE"]), (["POLICY_UNAVAILABLE"], QUERY, "denied", ["POLICY_UNAVAILABLE"]),
    (["A", "B"], LOCAL, "denied", ["A", "B"]), (["NOT_OF_ROLE"], QUERY, "error", ["UNKNOWN_CAPABILITY"])])
def test_c3a_14_each_refusal_of_the_gate_has_its_outcome(reasons, kind, status, told):
    outcome = capabilities._refused({"reasons": reasons, "prepared": True, "state": "submitted", "unmet": ["x"], "machine": "m"}, kind)
    assert (outcome.status, [r["code"] for r in outcome.reasons]) == (status, told)
    assert outcome.details == ({"prepared": True, "state": "submitted", "unmet": ["x"]} if kind == LOCAL else ...)


@pytest.mark.parametrize("make, answer, status", [
    *((capabilities._planned, {"status": s, "reasons": [{"code": "c"}]}, o) for s, o in (
        ("unsolvable_in_model", "blocked"), ("search_limit", "unknown"), ("abstain", "unknown"), ("invalid_model", "error"), ("new", "unknown"))),
    (capabilities._proposed, {"status": "proposed"}, "observed"), (capabilities._proposed, {"status": "new", "reasons": []}, "unknown"),
    *((capabilities._proposed, {"status": "blocked", "reasons": r}, o) for r, o in (
        ([{"code": "human_only"}], "blocked"), ([{"code": "abstention"}], "unknown"), ([{"code": "not_planned", "status": "abstain"}], "unknown"),
        ([{"code": "not_planned", "status": "search_limit"}], "unknown"), ([{"code": "not_planned", "status": "unsolvable_in_model"}], "blocked"))),
    (capabilities._checked, {"status": "observed", "allowed": True}, "observed"), (capabilities._checked, {"status": "denied", "reasons": ["X"]}, "denied"),
    (capabilities._checked, {"status": "new"}, "unknown"), (capabilities._examined, {"checks": [{"check": "a", "ok": False}]}, "blocked")])
def test_c3a_14_an_answer_of_today_that_is_no_result_is_never_ok(make, answer, status):
    assert make(answer).status == status


def test_a_runtime_without_what_a_capability_needs_does_not_have_it(desk):
    def served(**changes):
        host = type("Less", (demo.DocumentsHost,), changes)(desk.tools)
        return {b.descriptor["id"] for b in capabilities._mediated(desk.serve(host)).bindings}
    every = served()
    assert every - served(role_target=None) == {n for n in every if "target" in CARDS[n].takes["properties"]}
    assert every - served(supports_guided=False) == {"workflow.propose@1"} and every - served(role_machine=None) == {"workflow.track@1"}
    assert served(register=lambda *_: None) - every == {"workflow.register@1"}


def test_an_answer_that_is_not_of_its_type_is_no_result(desk):
    assert codes(desk.ask("workflow.context@1", {"target": "report"}, host=failing(desk, "context", answer={"domain": 1}))) == ["IMPLEMENTATION_FAILED"]
    assert not desk.err
