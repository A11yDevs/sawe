"""``sawe NAME@VERSION`` (SEP-0005, C3a part 1, lot 2; SEP-0006, D-CG-1 to 6), over the example of documents: which consumer was declared,
what a call may reach, what is judged and counted, and what is said when a record fails. The domain of software is in
``test_capabilities_software.py``."""
from __future__ import annotations

import io
import json
import re
import sqlite3
import sys
from pathlib import Path

import pytest
from ctk import Provider, Service, compose, step
from ctk.registry import Binding, RegistryError
from ctk.schema import problem
from ctk.sdk import Client

from sawe import capabilities, context, mediation
from sawe.capabilities import ADVICE, CARDS, WHY, Host
from sawe.consumers import CAPABILITIES, LOCAL, QUERY, SENSITIVE
from sawe.engine import Decision
from sawe.journal import Journal, StaleError
from commands import NAMES
from test_consumers import EVERY, TRACK, Room, codes
from test_documents import demo, needs_opa

ROOT = Path(__file__).resolve().parents[1]
SPEC, CONTRACTS = ((ROOT / "docs/specs/sep-0005" / f"{name}.md").read_text(encoding="utf-8") for name in ("especificacao-c3a-1", "contratos-c3a-1"))
MARK = "consumer-of-the-test"
SINCE = {"workflow.plan.check@1"}  # what never was a command, and is not of that document: its own is in docs/specs/1.5.0
ADDED = {"workflow.plan@1": {"base"}}  # to what was of 1.4.0, by 1.5.0 (D-VP-9): none of them is required
ASKED = {"workflow.context@1": "stages"}  # an input of 1.5.0, and what it alone brings to ``now`` (D-ET-1, D-ET-2): both are optional
ASSURED = {"workflow.status@1": {"pending[].target", "pending[].resource"}}  # what 1.4.0 told and did not promise (D-P1-9): required


def rows(text, name):
    table = text.split(f"<!-- c3a:{name}:start -->")[1].split(f"<!-- c3a:{name}:end -->")[0]
    return [[cell.strip() for cell in line.strip("|").split(" | ")] for line in table.strip().splitlines()[2:]]


class Desk(Room):
    """The library, asked for a consumer that has everything, unless something else is said."""

    def __init__(self, path, capsys):
        super().__init__(path, capsys)
        self.judged, self.ran = [], []
        self.declares({"coordinator": EVERY})

    def declares(self, consumers, profile="documents", **config):
        super().declares(consumers, profile, **{"planning": "documents.planning@1", **config})

    def serve(self, host=None, profile="documents", consumer="coordinator", **more):
        return Host(runtimes=[host or self.host], profile=profile, consumer=consumer, config_dir=self.path,
                    state_dir=self.path / "state", **more)

    def ask(self, name, value=None, *, execute=None, host=None, profile="documents", consumer="coordinator"):  # type: ignore[override]
        """By the command line and by the client. Of what records, only the first."""
        execute = name in CAPABILITIES and CAPABILITIES[name].kind == LOCAL if execute is None else execute
        self.code, answer = self.call(name, value, allows=None, execute=execute, host=host, profile=profile, consumer=consumer)
        if not execute:
            judged, ran = len(self.judged), len(self.ran)
            assert Client(self.serve(host, profile, consumer).service).invoke(name, value or {}) == answer
            del self.judged[judged:], self.ran[ran:]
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


# --- D-CG-2 and 3 · for which consumer it is asked --------------------------------------------------------------------------------

@pytest.mark.parametrize("profile, consumer, config, why", [
    (None, "a", None, "NO_PROFILE"), (None, None, None, "NO_PROFILE"), ("documents", None, None, "NO_CONSUMER"), ("absent", None, None, "NO_CONSUMER"),
    ("absent", "a", None, "PROFILE_UNREADABLE"), ("documents", "b", None, "UNKNOWN_CONSUMER"), ("documents", "A", None, "UNKNOWN_CONSUMER"),
    ("documents", "a", {}, "UNKNOWN_CONSUMER"), ("documents", "a", {"consumers": {"a": {"capabilities": []}}}, "CONSUMERS_INVALID"),
    ("documents", "a", {"consumers": {"a": {"capabilities": ["workflow.status@1"]}}, "roles": {"a": {"actions": ["status"]}}}, "ROLE_ACTIONS"),
    ("documents", "a", None, None)])
def test_d_cg_2_whoami_says_the_consumer_or_the_first_reason_that_applies(desk, profile, consumer, config, why):
    desk.declares({"a": ["workflow.status@1"]})
    if config is not None:
        file = desk.path / "profiles/documents.json"
        told = json.loads(file.read_text(encoding="utf-8"))
        told["config"]["operations"] = config
        file.write_text(json.dumps(told), encoding="utf-8")
    told = desk.ask("host.whoami@1", profile=profile, consumer=consumer)["result"]
    assert told == {"recognized": why is None, "why": why, "consumer": None if why else "a", "profile": None if why else "documents",
                    "assurance": "unknown" if why else "declared"}
    assert why is None or desk.err.startswith(f"{why}") and desk.err.count("\n") == 1
    if why:
        assert codes(desk.ask("workflow.status@1", profile=profile, consumer=consumer)) == ["UNKNOWN_CAPABILITY"]
        seen = {c["id"] for c in desk.ask("reflect.list@1", profile=profile, consumer=consumer)["result"]["capabilities"]}
        assert {n for n in seen if not n.startswith(("reflect.", "compose."))} == {"host.whoami@1", "host.diagnose@1", "planning.verify@1"}
    assert not desk.judged and not desk.ran and not (desk.path / "state").exists()


def test_d_cg_2_nothing_else_says_the_consumer(desk, monkeypatch):
    """Neither the environment, nor the only one that there is, nor the name of the profile, nor the value."""
    desk.declares({"documents": EVERY})
    for name in ("SAWE_CONSUMER", "CONSUMER", "OPENCODE_SESSION_ID", "USER"):
        monkeypatch.setenv(name, "documents")
    assert desk.ask("host.whoami@1", consumer=None)["result"]["why"] == "NO_CONSUMER"
    assert codes(desk.ask("workflow.next@1", {"target": "report"}, consumer=None)) == ["UNKNOWN_CAPABILITY"]
    for name in ("reflect.list@1", "host.whoami@1"):
        assert codes(desk.ask(name, {"consumer": "documents"}, consumer=None)) == ["INVALID_INPUT"]


def test_cg_01_what_is_not_listed_is_as_what_does_not_exist(desk):
    """In the answer, in what is said beside it, and in what was read to answer."""
    desk.declares({"coordinator": ["workflow.status@1"], "other": EVERY})
    real, read = capabilities.Composition.resolve, []

    def resolve(self, *given):
        read.append(1)
        return real(self, *given)

    def told(name, **more):
        read.clear()
        answer = desk.call(name, {"target": "report"}, allows=None, **more)
        return json.dumps(answer).replace(name, "NAME"), desk.err, len(read)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(capabilities.Composition, "resolve", resolve)
        for more in ({}, {"execute": True}, {"consumer": None}, {"consumer": "maintainer"}, {"profile": None}, {"profile": "absent"}):
            absent = told("workflow.nosuch@1", **more)
            for name in ("workflow.next@1", "workflow.plan@1", "workflow.dispatch@1", "workflow.close@1"):
                assert told(name, **{"execute": False, **more}) == absent, (name, more)


def test_the_name_of_a_consumer_is_told_only_by_whoami(desk):
    submitted = desk.submitted()
    desk.declares({MARK: EVERY})
    for name, value in (("reflect.list@1", {}), ("workflow.status@1", {}), ("workflow.context@1", {"target": "report"}), ("profile.show@1", {"name": "documents"}),
                        ("host.doctor@1", {}), ("workflow.operation@1", {"operation": submitted})):
        assert MARK not in json.dumps(desk.ask(name, value, consumer=MARK)) + desk.err, name
    assert desk.ask("host.whoami@1", consumer=MARK)["result"]["consumer"] == MARK


def test_no_text_says_that_the_name_proves_anything():
    said = [*WHY, *ADVICE.values(), capabilities.USAGE, *(c.description for c in CARDS.values())]
    assert not [w for w in said if any(x in w.lower() for x in ("you are", "authenticat", "identity", "agent"))]


# --- 6 · the names, the types and the grammar ------------------------------------------------------------------------------------

def test_c3a_07_each_name_was_one_command_and_the_document_says_the_same():
    offered = {n: of for n, of in CAPABILITIES.items() if of.kind != SENSITIVE and n not in SINCE}
    assert {name.strip("`"): action.strip("`") for name, action, _ in rows(SPEC, "names")} == {name: command for command, name in NAMES.items()}
    assert {name.strip("`"): kind.strip("`") for name, _, kind in rows(SPEC, "names")} == {n: of.kind for n, of in offered.items()}
    assert set(CARDS) == {*offered, *SINCE}
    inventory = (ROOT / "docs/specs/sep-0005/inventario.md").read_text(encoding="utf-8")
    assert all(f"`{name}`" in inventory for name in {*CAPABILITIES} - SINCE)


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
        assert kind.startswith(f"`{CAPABILITIES[name].kind}`") and ("neutra" in kind) == (name == "planning.verify@1")
        if name != "planning.verify@1":
            told = {n.rstrip("?"): not n.endswith("?") for n in re.findall(r"`([^`]+)`", takes)}
            taken = fields(card.takes)
            assert name not in ASKED or taken.pop(ASKED[name]) is False, name
            assert taken == told and card.extended == ("domínio" in takes) and not problem(dict(card.example), card.takes)
            assert card.takes["additionalProperties"] is False
        given, added = fields(capabilities._open(card.gives)), ADDED.get(name, set())
        if name in ASKED:
            inside = capabilities._open(card.gives)["properties"]["now"]
            assert ASKED[name] in inside["properties"] and ASKED[name] not in inside["required"]
            given = {n: needed for n, needed in given.items() if not n.startswith(f"now.{ASKED[name]}.")}
        assert all(given.pop(n) for n in ASSURED.get(name, ())), name
        assert {n for n in given if n.split(".")[0] not in added} == set(re.findall(r"`([^`]+)`", gives)) - {"ok"}, name
        assert added <= {n.split(".")[0] for n in given} and not added & set(capabilities._open(card.gives)["required"])
        if name in shown:
            binding, provider = shown[name]
            seen += 1
            assert binding.neutral is (name == "planning.verify@1") and binding.effect == CAPABILITIES[name].kind
            assert provider.types.get(binding.descriptor["inputType"]) or name == "planning.verify@1"
    assert seen == 13
    assert "documents-demo.workflow.register.input@1" in capabilities._mediated(desk.serve()).types


def test_the_catalog_is_small_and_a_sensitive_one_is_not_there(desk):
    listed = json.dumps(desk.ask("reflect.list@1"))
    assert len(listed.encode()) <= 4096
    for name in ("workflow.dispatch@1", "workflow.close@1", "workflow.recover@1", "workflow.step@1", "workflow.check@1", "workflow.propose@1", "no.such@1"):
        answer = desk.ask(name)
        assert codes(answer) == ["UNKNOWN_CAPABILITY"] and desk.err.startswith("UNKNOWN_CAPABILITY: See host.whoami@1")


PLAN = json.dumps({"target": "report"})
AS = ("--profile", "documents", "--consumer", "coordinator")


@pytest.mark.parametrize("words, code, said", [  # said: a status or a code; None: it is not of the grammar
    (["reflect.list@1", "{}"], 0, "ok"), (["--mode", "observe", "reflect.list@1", "{}"], 0, "ok"),
    (["--mode", "execute", *AS, "workflow.track@1", '{"operation":"no"}'], 1, "UNKNOWN_OPERATION"),
    ([*AS, "workflow.context@1", "--format", "human", PLAN], 0, "human"), ([*AS, "workflow.plan@1", "--help"], 0, "human"),
    ([*AS, "workflow.track@1", '{"operation":"no"}'], 2, "EXECUTE_REQUIRED"), ([*AS, "--mode", "execute", "workflow.context@1", PLAN], 0, "ok"),
    (["--consumer", "coordinator", "--profile", "documents", "workflow.context@1", PLAN], 0, "ok"),
    (["--consumer", "coordinator", "reflect.list@1", "{}"], 0, "ok"),
    *((words, 1, None) for words in (
        ["--consumer", "a", "--consumer", "b", "reflect.list@1", "{}"], ["--consumer=a", "reflect.list@1", "{}"], ["--consumer", "reflect.list@1", "{}"],
        *(["--consumer", wrong, "reflect.list@1", "{}"] for wrong in ("", " ", "*", "a b", "../a", "-a", ".a", "a\n", "a@1")),
        ["reflect.list@1", "--consumer", "a", "{}"], ["--role", "a", "reflect.list@1", "{}"],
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
    assert capabilities.main(words, runtimes=[desk.host], config_dir=desk.path, state_dir=desk.path / "state") == code
    out, err = desk.capsys.readouterr()
    if said is None:
        assert not out and "usage: sawe" in err
    elif said != "human":
        assert said in (json.loads(out)["status"], *codes(json.loads(out)))
    assert out or said is None


def test_the_value_may_come_by_the_input(desk, monkeypatch):
    for words, text, said in ((["reflect.list@1"], "{}", "ok"), ([*AS, "workflow.context@1"], PLAN, "ok")):
        monkeypatch.setattr(sys, "stdin", io.StringIO(text))
        capabilities.main(words, runtimes=[desk.host], config_dir=desk.path, state_dir=desk.path / "state")
        assert json.loads(desk.capsys.readouterr().out)["status"] == said
    monkeypatch.setattr(sys, "stdin", io.StringIO("{}"))
    assert capabilities.main(["reflect.list@1", "{}"], runtimes=[desk.host]) == 1 and not desk.capsys.readouterr().out


def test_c3a_27_a_format_asks_nothing_again_and_a_value_is_only_a_result(desk):
    def run(*words):
        return capabilities.main([*AS, *words], runtimes=[desk.host], config_dir=desk.path, state_dir=desk.path / "state")
    assert run("workflow.context@1", "--format", "human", PLAN) == 0 and desk.ran == ["workflow.context@1"]
    desk.capsys.readouterr()
    assert run("domain.list@1", "--value", "{}") == 0 and json.loads(desk.capsys.readouterr().out) == {"domains": ["documents-demo"]}
    assert run("workflow.plan@1", "--value", json.dumps({"target": "report", "max_depth": 1})) == 1
    out, err = desk.capsys.readouterr()
    assert not out and '"unknown"' in err


# --- 7.1 · one gate (C3A-10 to 12 and 25) ------------------------------------------------------------------------------------------

def asked_for(desk, operation):
    values = {"domain.show@1": {"name": "documents-demo"}, "profile.show@1": {"name": "documents"},
              "planning.verify@1": CARDS["planning.verify@1"].example,
              "workflow.plan@1": {"target": "report", "ir": True},
              "workflow.plan.check@1": {"target": "report", "steps": [{"action": "extract"}]}, **dict.fromkeys(("workflow.operation@1", TRACK), {"operation": operation}),
              **dict.fromkeys(("workflow.context@1", "workflow.next@1"), {"target": "report"})}
    served = {b.descriptor["id"] for b in capabilities._mediated(desk.serve()).bindings}
    values["workflow.register@1"] = {"target": "report", "dispatch": "e1", "purpose": "extract_structure"}
    return {n: values.get(n, {}) for n in sorted(served)}


def test_c3a_10_everything_that_is_not_neutral_goes_once_by_the_gate(desk):
    operation = desk.submitted()
    demo.run(desk.document, "extract_structure", "e1")  # somebody else ran it
    everything = asked_for(desk, operation)
    assert {"workflow.track@1", "workflow.next@1", "workflow.plan@1"} <= set(everything)
    assert "workflow.associate@1" not in everything and "workflow.reconcile@1" not in everything  # this domain has none
    for name, value in everything.items():
        before = desk.recorded
        desk.judged.clear(), desk.ran.clear()
        desk.policy.reasons = ("NO_WAY",)
        answer = desk.ask(name, value)
        assert (answer["status"], codes(answer), desk.code) == ("denied", ["NO_WAY"], 2) and not desk.ran and len(desk.judged) == 1, name
        assert desk.recorded == before
        desk.judged.clear()
        desk.policy.reasons = ()
        answer = desk.ask(name, value)
        assert answer["status"] in ("ok", "observed", "blocked", "unknown"), (name, answer)
        assert "IMPLEMENTATION_FAILED" not in codes(answer) and (CAPABILITIES[name].kind == LOCAL or desk.recorded == before), name
        assert desk.judged == desk.ran == [name], name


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
    file = desk.path / "domains/documents-demo/policies/consumer.rego"
    if policy == "absent":
        file.unlink()
    else:
        file.write_text("no rego" if policy == "broken" else 'package sawe.consumer\ndecision := {"allow": true, "reasons": ["X"]}')
    for name, value in asked_for(desk, "x").items():
        if "operation" not in value:
            answer = desk.ask(name, value)
            assert (answer["status"], codes(answer)) == ("denied", ["POLICY_UNAVAILABLE"]), name
    assert not (desk.path / "state").exists()


@needs_opa
def test_c3a_21_the_policy_of_the_example_lets_the_coordinator_work(tmp_path, capsys):
    desk = Desk(tmp_path, capsys)
    assert desk.ask("workflow.next@1", {"target": "report"})["status"] == "ok"
    assert desk.ask("workflow.track@1", {"operation": desk.submitted()})["result"]["state"] == "committed"


def test_c3a_25_a_yes_of_the_ctk_is_not_one_of_the_gate(desk, monkeypatch):
    host = desk.serve()
    shown = {b.descriptor["id"]: b.descriptor for b in capabilities._mediated(host).bindings}["workflow.next@1"]
    monkeypatch.setattr(mediation, "_read", lambda *_: pytest.fail("the journal was read"))
    port = capabilities._Mediation(host)
    assert port.visible(host.context, shown) and port.decide(host.context, shown, {}) == () and not desk.judged
    other = {**shown, "effects": {"class": QUERY}}
    assert [one["code"] for one in port.decide(host.context, other, {})] == ["CONTEXT_INSUFFICIENT"]
    assert port.decide(desk.serve().context, shown, {})  # it is of another call


def test_a_consumer_sees_only_what_is_listed_for_it(desk):
    desk.declares({"coordinator": ["workflow.status@1"]})
    listed = {c["id"] for c in desk.ask("reflect.list@1")["result"]["capabilities"]}
    assert {n for n in listed if n in CAPABILITIES} == {"workflow.status@1", "planning.verify@1"}
    absent = desk.ask("workflow.nosuch@1")
    for name in ("workflow.next@1", "workflow.plan@1"):
        assert {**desk.ask(name, {"target": "report"}), "capability": absent["capability"]} == absent
        assert codes(desk.ask("reflect.describe@1", {"capability": name})) == ["UNKNOWN_CAPABILITY"]
    assert not desk.judged and not (desk.path / "state").exists()


# --- 5.3 · what a call may reach (C3A-24) ------------------------------------------------------------------------------------------

@pytest.fixture
def two(desk):
    """The operation of ``documents``, and one of ``secret-profile`` over the same document. The consumer is asked for only of the first."""
    mine = desk.submitted()
    desk.declares({"coordinator": EVERY}, "secret-profile")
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
                "workflow.next@1", "workflow.context@1", "workflow.plan@1"))):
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
    for name in ("workflow.next@1", "workflow.context@1", "workflow.plan@1", "workflow.operation@1", "profile.list@1", "domain.list@1",
                 "host.doctor@1", "profile.show@1", "domain.show@1"):
        text = json.dumps(two.ask(name, asked_for(two, two.mine)[name])) + two.err
        assert "secret" not in text and str(two.path) not in text.replace("source.txt", ""), name
    for name, key, kept in (("workflow.next@1", "operations", {"operation_id", "capability", "state"}), ("workflow.context@1", "operations", {"id", "capability", "recorded_state"})):
        other, = of("op_other", two.ask(name, {"target": "report"})["result"][key])
        assert set(other) == kept
    assert two.ask("profile.list@1")["result"] == {"profiles": ["documents"]}
    assert all(set(c) == {"check", "ok"} for c in (two.ask("host.doctor@1").get("result") or two.ask("host.doctor@1")["details"])["checks"])


def test_p1_15_each_pending_operation_tells_its_target_and_what_it_holds(two):
    def pending():
        answer = two.ask("workflow.status@1")
        assert answer["status"] == "ok", answer
        one, = answer["result"]["pending"]
        return one["target"], one["resource"]
    first = pending()
    assert first[0] == "report"
    with sqlite3.connect(two.path / "state/journal.db") as db:
        db.execute("update operations set resource='here/place/x' where operation_id=?", (two.mine,))
    assert pending() == ("report", "here/place/x")
    for same in ("report", "here/place/x"):  # somebody else gave the same name to something of theirs
        with sqlite3.connect(two.path / "state/journal.db") as db:
            db.execute("update operations set dispatch_id=? where operation_id='op_other'", (same,))
        assert pending() == ("report", "here/place/x")
    with sqlite3.connect(two.path / "state/journal.db") as db:
        db.execute("update operations set resource=null where operation_id=?", (two.mine,))
    assert pending() == ("report", None)


def test_p1_15_an_answer_without_what_is_assured_is_not_of_the_type():
    one = {"operation_id": "op_1", "state": "submitted", "target": "report", "resource": None}
    schema = capabilities._open(CARDS["workflow.status@1"].gives)
    def told(row):
        return problem({"journal": {}, "pending": [row], "pending_elsewhere": 0}, schema)
    assert not told(one) and not told({**one, "resource": "here/place/x"})
    assert all(told({k: v for k, v in one.items() if k != gone}) for gone in ("target", "resource")) and told({**one, "target": None})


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
    return Fails()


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

        def record_facts(self, *args):
            if times and case == "it fails between":
                boom()
            return super().record_facts(*args)
    if case == "it is refused":
        evaluate = desk.policy.evaluate
        desk.policy.evaluate = lambda *a: evaluate(*a) if not times else Decision(False, ("NOT_NOW",))
    answer = desk.ask("workflow.track@1", {"operation": operation}, host=Host_(desk.tools))
    told = (answer["status"], codes(answer), answer.get("details"))
    first = {"prepared": True, "operation": {"owner": "sawe", "id": operation, "observe": "workflow.operation@1"}}
    assert told == {"it ends": ("ok", [], None), "it is refused": ("denied", ["NOT_NOW"], first),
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

    def register(self, journal, profile, target, dispatch, purpose, *, mediated):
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
    host = Registers()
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


def test_c3a_29_a_plan_goes_into_its_verification(desk):
    made = compose(step("plan", "workflow.plan@1"), step("verify", "planning.verify@1"), input_type="workflow.plan.input@1",
                   output_type="planning.verify.output@1", limits={"maxCalls": 2, "timeoutMs": 60_000})
    demo.extract(desk.document, "a")
    answer = desk.ask("compose.run@1", {"composition": made.to_definition(), "input": {"target": "report", "ir": True, "goal": "validated"}})
    assert (answer["status"], answer["result"]["status"]) == ("ok", "verified")
    plan = desk.ask("workflow.plan@1", {"target": "report", "ir": True, "goal": "validated"})["result"]
    alone = dict(profile=None, consumer=None)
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
                                ("record_facts", "workflow.track@1", {"operation": operation}), ("own_target", "workflow.next@1", {"target": "report"})):
        answer = desk.ask(name, value, host=failing(desk, method, before=boom))
        assert (answer["status"], codes(answer)) == ("error", ["REQUEST_FAILED"]) and "secret-text" not in json.dumps(answer) + desk.err, method
        assert "Traceback" not in desk.err and desk.err.count("\n") == 1
    with monkeypatch.context() as patch:
        patch.setattr(capabilities.Composition, "resolve", boom)
        assert "secret-text" not in json.dumps(desk.ask("host.whoami@1")) + desk.err
        assert desk.err.startswith("PROFILE_UNREADABLE (RuntimeError): ") and desk.err.count("\n") == 1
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
        "a": {"ok": 1, "why_withheld": True}, "profile": "p", "model": {"detail": "kept"}, "ids": ["k"], "resources": [{"id": "k"}],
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
    known = {n: of.kind for n, of in CAPABILITIES.items()}
    for code, text in ADVICE.items():
        named = [n for n in known if n in text]
        assert all(known[n] == QUERY for n in named), code
    assert all(ADVICE[c].startswith("Do not repeat it") for c in ("AFTER_RECORD", "IMPLEMENTATION_FAILED"))
    assert set(WHY) <= set(ADVICE)


@pytest.mark.parametrize("reasons, kind, status, told", [
    (["UNKNOWN_OPERATION"], LOCAL, "error", ["UNKNOWN_OPERATION"]), (["NOT_ADMITTED"], LOCAL, "refused", ["NOT_ADMITTED"]),
    (["NOT_MEDIATED"], QUERY, "refused", ["NOT_MEDIATED"]), (["STATE_UNKNOWN"], LOCAL, "unknown", ["STATE_UNKNOWN"]),
    (["CHANGED_MEANWHILE"], LOCAL, "unknown", ["CHANGED_MEANWHILE"]), (["POLICY_UNAVAILABLE"], QUERY, "denied", ["POLICY_UNAVAILABLE"]),
    (["A", "B"], LOCAL, "denied", ["A", "B"]), (["UNKNOWN_CAPABILITY"], QUERY, "error", ["UNKNOWN_CAPABILITY"])])
def test_c3a_14_each_refusal_of_the_gate_has_its_outcome(reasons, kind, status, told):
    outcome = capabilities._refused({"reasons": reasons, "prepared": True, "state": "submitted", "unmet": ["x"], "machine": "m"}, kind)
    assert (outcome.status, [r["code"] for r in outcome.reasons]) == (status, told)
    assert outcome.details == ({"prepared": True, "state": "submitted", "unmet": ["x"]} if kind == LOCAL else ...)


@pytest.mark.parametrize("make, answer, status", [
    *((capabilities._planned, {"status": s, "reasons": [{"code": "c"}]}, o) for s, o in (
        ("unsolvable_in_model", "blocked"), ("search_limit", "unknown"), ("abstain", "unknown"), ("invalid_model", "error"), ("new", "unknown"))),
    (capabilities._examined, {"checks": [{"check": "a", "ok": False}]}, "blocked")])
def test_c3a_14_an_answer_of_today_that_is_no_result_is_never_ok(make, answer, status):
    assert make(answer).status == status


def test_a_runtime_without_what_a_capability_needs_does_not_have_it(desk):
    def served(**changes):
        host = type("Less", (demo.DocumentsHost,), changes)()
        return {b.descriptor["id"] for b in capabilities._mediated(desk.serve(host)).bindings}
    every = served()
    assert every - served(own_target=None) == {n for n in every if "target" in CARDS[n].takes["properties"]}
    assert every - served(record_machine=None) == {"workflow.track@1"}
    # One that cannot say that the work had to be recorded first is not asked by name.
    assert every - served(register=lambda *_: None) == every - served(register=None) == {"workflow.register@1"}


def test_an_answer_that_is_not_of_its_type_is_no_result(desk):
    assert codes(desk.ask("workflow.context@1", {"target": "report"}, host=failing(desk, "context", answer={"domain": 1}))) == ["IMPLEMENTATION_FAILED"]
    assert not desk.err
