"""The entry of a role that coordinates and its mediation (SEP-0004, E3a), over the example of documents.

What it asks of the domain of software is in ``test_role_software.py``, and of its model in ``test_mediation_formal.py``."""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sqlite3
from contextlib import closing
from itertools import count
from pathlib import Path
from types import SimpleNamespace

import pytest

from sawe import cli, role
from sawe.composition import Composition
from sawe.journal import Journal, JournalReading, StaleError
from sawe.machine import ADMITTED, REFUSED, UNKNOWN
from sawe.qualification import APPROVED, VIOLATED, interleave
from sawe.role import ACTIONS, FORBIDDEN, LOCAL, NOT_OFFERED, QUERY, SENSITIVE, Gate, Prepared, Seen
from sawe_orca.dispatch_pilot import GuidedRuntime
from sawe_orca.runtime import OrcaRuntime
from test_documents import Library, demo, needs_opa
from test_kernel_orders import Gated

EVERY = tuple(a for a in ACTIONS if ACTIONS[a].kind != SENSITIVE)
TRACK = "operation track"


class Room(Library):
    """The library, as a role that coordinates asks of it."""

    def allowed(self, allows, **more):
        """The profile gives these actions to the role that coordinates."""
        file = self.path / "profiles/documents.json"
        told = json.loads(file.read_text(encoding="utf-8"))
        told["config"]["operations"] = {"roles": {"coordinator": {"actions": list(allows), **more}}}
        file.write_text(json.dumps(told), encoding="utf-8")

    def ask(self, *words, allows=EVERY, host=None, name="coordinator", profile="documents", **given):
        self.allowed(allows)
        code = role.main(["--role", name, "--profile", profile, *words], config_dir=self.path,
                         state_dir=self.path / "state", runtimes=[host or self.host], **given)
        return code, json.loads(self.capsys.readouterr().out)

    def submitted(self, capability="extract_structure"):
        execution = self.do(capability, track=False)["receipt"]["execution"]
        return self.journal.by_dispatch(execution)["operation_id"]

    def cut(self, operation):
        """As if whoever started it was cut off before the receipt."""
        with sqlite3.connect(self.path / "state/journal.db") as db:
            db.execute("update operations set state='intended', receipt=null, dispatch_id=null where operation_id=?", (operation,))
            db.execute("update attempts set state='started' where operation_id=?", (operation,))

    @property
    def log(self):
        return max((self.document / "executions").glob("*.json"), key=lambda p: p.stat().st_mtime_ns)

    @property
    def recorded(self):
        """Everything that the journal says, or None if there is none."""
        path = self.path / "state/journal.db"
        if not path.exists():
            return None
        with closing(sqlite3.connect(path)) as db:
            return hashlib.sha256("\n".join(db.iterdump()).encode()).hexdigest()


@pytest.fixture
def room(tmp_path, capsys):
    return Room(tmp_path, capsys)


class Says:
    """A policy that answers what it is told to, and remembers what it was asked."""

    def __init__(self, allowed=True, reasons=()):
        self.answer, self.asked = SimpleNamespace(allowed=allowed, reasons=reasons), []

    def evaluate(self, action, facts):
        self.asked.append((action, dict(facts)))
        if isinstance(self.answer.allowed, Exception):
            raise self.answer.allowed
        return self.answer


def gate(policy=None, allows=EVERY, agent=lambda: None):
    return Gate("coordinator", allows, policy or Says(), agent)


# --- E3A-02 and E3A-03 · what is asked, and its class ---------------------------------------------------------------------

def commands():
    """Every command of the command line, with its parser, whatever the domain."""
    found = {}
    for runtime in (OrcaRuntime(orca=object(), github=object()), GuidedRuntime(orca=object(), github=object()), demo.DocumentsHost()):
        def walk(parser, name=()):
            inner = [a for a in parser._actions if isinstance(a, argparse._SubParsersAction)]
            for action in inner:
                for word, sub in action.choices.items():
                    walk(sub, (*name, word))
            if not inner:
                found.setdefault(" ".join(name), []).append((runtime, parser))
        walk(cli._parser(Composition([runtime], (), cli.COMMANDS), runtime))
    return found


def test_e3a_03_every_command_has_a_class_or_is_not_offered():
    found = set(commands())
    assert found == {a for a in ACTIONS if a != "reconcile --dry-run"} | set(NOT_OFFERED)
    assert {a: ACTIONS[a].kind for a in ACTIONS} == {
        **dict.fromkeys(("status", "doctor", "check", "context", "plan", "step", "reconcile --dry-run", "domain list", "domain show",
                         "profile list", "profile show", "model verify", "operation show"), QUERY),
        **dict.fromkeys(("next", "operation register", "operation track", "operation associate", "reconcile"), LOCAL),
        **dict.fromkeys(("dispatch", "operation close", "operation recover"), SENSITIVE)}


def test_e3a_02_every_option_of_the_command_line_was_decided_on():
    """A new option of ``sawe`` does not go in by itself, and somebody has to say whether it does."""
    for name, those in commands().items():
        if name in NOT_OFFERED or ACTIONS[name].kind == SENSITIVE:
            continue
        for runtime, parser in those:
            taken = {*ACTIONS[name].options, *runtime.role_options.get(name, ())}
            assert not taken & {*FORBIDDEN}, name
            apart = {"-h", "--help", *FORBIDDEN, *(["--profile"] if ACTIONS[name].profile else []), *(["--dry-run"] if name == "reconcile" else [])}
            options = {o for a in parser._actions for o in a.option_strings}
            assert options - apart == taken & options, (name, options - apart - taken)
        assert {*ACTIONS[name].options} <= options, name


def test_e3a_02_what_the_entry_does_not_take_is_refused_before_anything_is_read(room, monkeypatch):
    monkeypatch.setattr(cli.ConfigLayout, "profile", lambda *_: pytest.fail("a profile was looked for"))
    before = {"action": None, "role": None, "status": "error", "type": "UsageError", "message": "not an invocation of this entry",
              "note": "Nothing was evaluated."}
    for option in FORBIDDEN:
        for words in (["next", "report", option], ["next", "report", option, "MARK"], ["next", "report", f"{option}=MARK"],
                      [option, "MARK", "next", "report"], ["status", option], ["dispatch", "report", option]):
            assert room.ask(*words) == (1, before), words  # the profile was not read, so nobody knows of the role
    for words in (["next", "--", "report"], ["--", "next", "report"], ["next", "report", "--compac"], ["next", "MARK", "MARK"], ["next"],
                  ["status", "--profile", "MARK"], ["next", "report", "--profile=MARK"], ["context", "report", "--help"], ["next", "-h"],
                  ["reconcile"], ["reconcile", "--dry-run"], ["reconcile", "a", "b"], ["plan", "report", "--max-depth", "MARK"],
                  ["plan", "report", "--compact"], ["operation", "track", "a", "b"]):
        code, out = room.ask(*words)
        assert (code, out["type"]) == (1, "UsageError") and "MARK" not in json.dumps(out), words
    for argv in ([], ["next", "report"], ["--role", "coordinator", "next", "report"], ["--role", "coordinator", "--profile", "documents"],
                 ["--role", "coordinator", "--role", "coordinator", "next", "report"], ["--role", "--profile", "--profile", "p", "status"],
                 ["--role=coordinator", "--profile", "p", "x", "status"], ["next", "report", "--role", "coordinator"]):
        assert role.main(argv, config_dir=room.path, state_dir=room.path / "state", runtimes=[room.host]) == 1
        assert json.loads(room.capsys.readouterr().out) == before, argv
    assert room.recorded is None


def test_e3a_03_what_is_for_a_person_is_never_of_a_role(room, monkeypatch):
    monkeypatch.setattr(cli.ConfigLayout, "profile", lambda *_: pytest.fail("a profile was looked for"))
    for words, command in ((("dispatch", "MARK"), "sawe dispatch TARGET --profile NAME --live"),
                           (("operation", "close", "MARK", "--reason", "MARK"), "sawe operation close OPERATION --profile NAME --reason TEXT"),
                           (("operation", "recover", "MARK"), "sawe operation recover OPERATION --profile NAME")):
        code, out = room.ask(*words)
        assert (code, out) == (2, {"action": " ".join(words[:-1] if words[0] == "dispatch" else words[:2]), "role": None,
                                   "status": "refused", "reasons": ["HUMAN_ONLY"], "command": command})
    policy = Says()
    for action in ("dispatch", "operation close", "operation recover"):  # neither by who calls the mediation itself
        assert gate(policy).ask(action, "t", lambda _: pytest.fail("done"))["reasons"] == ["HUMAN_ONLY"]
    assert policy.asked == [] and room.recorded is None


def test_e3a_03_what_has_no_class_and_what_is_not_of_the_role(room, monkeypatch):
    found = cli.ConfigLayout.profile
    monkeypatch.setattr(cli.ConfigLayout, "profile", lambda *_: pytest.fail("a profile was looked for"))
    for words in (["demo", "MARK"], ["worker", "permissions", "log"], ["document", "export", "MARK"], ["operation", "MARK"], ["MARK"]):
        assert room.ask(*words) == (2, {"action": None, "role": None, "status": "refused", "reasons": ["UNKNOWN_ACTION"]})
    monkeypatch.setattr(cli.ConfigLayout, "profile", found)
    assert room.ask("status", allows=("next",))[1]["reasons"] == ["NOT_OF_ROLE"]
    assert room.ask("status", name="MARK") == (2, {"action": "status", "role": None, "status": "refused", "reasons": ["NOT_OF_ROLE"]})
    assert gate().ask("other", "t", lambda _: 1)["reasons"] == ["UNKNOWN_ACTION"]
    assert gate(allows=()).ask("status", "t", lambda _: 1)["reasons"] == ["NOT_OF_ROLE"]


# --- E3A-04, E3A-05 and E3A-22 · what a query reads ------------------------------------------------------------------------

QUERIES = {"status": (), "doctor": (), "check": ("report", "--capability", "extract_structure"), "context": ("report", "--compact"),
           "plan": ("report", "--bindings"), "step": ("report", "--max-depth", "3"), "domain list": (), "domain show": ("documents-demo",),
           "profile list": (), "profile show": ("documents",), "model verify": ("MODEL",), "operation show": ("OPERATION",)}
WRITTEN = {"check": ("check", "report", "--profile", "documents", "--capability", "extract_structure"),
           "context": ("context", "report", "--profile", "documents", "--compact"), "plan": ("plan", "report", "--profile", "documents", "--bindings"),
           "step": ("step", "report", "--profile", "documents", "--max-depth", "3")}


def stable(result):
    """Without what tells the moment it was read."""
    return json.loads(json.dumps(result), object_hook=lambda o: {k: v for k, v in o.items() if k not in ("at", "asked_at", "read_at", "from", "until")})


@needs_opa
@pytest.mark.parametrize("there", [False, True])
def test_e3a_04_a_query_answers_as_the_command_line_and_records_nothing(room, there):
    asked = dict(QUERIES)
    operation = room.submitted() if there else asked.pop("operation show") and None
    file = room.path / "profiles/documents.json"
    profile = json.loads(file.read_text())
    profile["config"]["planning"] = "{id}@{version}".format(**demo.PLANNING)
    file.write_text(json.dumps(profile))
    model = room.path / "model.json"
    model.write_text(json.dumps(room.run("plan", "report", "--profile", "documents", "--ir", "--pddl")))
    before = room.recorded
    assert (before is not None) == there
    for action, given in asked.items():
        given = [{"MODEL": str(model), "OPERATION": operation}.get(g, g) for g in given]
        code, out = room.ask(*action.split(), *given)
        assert (code, out["status"], out["action"], out["role"], out["agent"]) == (0 if (action, there) != ("check", True) else 2, "done",
                                                                                  action, "coordinator", "unknown"), out
        assert out["journal"] == {"exists": there, "available": True}, action
        assert room.recorded == before, action
        if there:  # the command line may create it, and then says the same
            result = out["result"]
            if action == "status":
                assert result.pop("pending_elsewhere") == 0
            told = room.run(*WRITTEN.get(action, (*action.split(), *given)), code=code)
            assert stable(result) == stable(told), action
            assert room.recorded == before, action
    assert there or not (room.path / "state").exists()


@needs_opa
def test_e3a_05_a_journal_that_cannot_be_read_is_an_error_and_not_an_empty_one(room):
    operation = room.submitted()
    file = room.path / "state/journal.db"
    for extra in file.parent.glob("journal.db-*"):
        extra.unlink()
    file.write_bytes(b"no journal" * 500)
    for words in (["status"], ["check", "report", "--capability", "extract_structure"], ["operation", "show", operation],
                  ["operation", "track", operation]):
        code, out = room.ask(*words)
        assert (code, out["status"]) == (1, "error") and "could not be read" in out["message"], out
        assert out["action"] == " ".join(words[:2] if words[0] == "operation" else words[:1])
    code, out = room.ask("doctor")  # it is what checks it
    assert code == 1 and {"exists": True, "available": False} == out["journal"]
    code, out = room.ask("context", "report")  # it says so of itself
    assert code == 0 and out["journal"]["available"] is False
    assert file.read_bytes() == b"no journal" * 500


@needs_opa
def test_e3a_22_only_the_operations_of_the_profile_are_seen(room):
    mine = room.submitted()
    journal = room.journal
    for n, (domain, profile) in enumerate((("documents-demo", "other"), ("another", "documents"), ("another", "other"))):
        journal.reserve(operation_key=f"k{n}", capability="extract_structure", target="report", parameters={}, profile=profile,
                        unit=None, executor="x", expectation=None)
        with journal.transaction() as db:
            db.execute("update operations set domain=? where operation_key=?", (domain, f"k{n}"))
    others = [r["operation_id"] for r in journal.pending() if r["operation_id"] != mine]
    before = room.recorded
    result = room.ask("status")[1]["result"]
    assert [r["operation_id"] for r in result["pending"]] == [mine] and result["pending_elsewhere"] == len(others) == 3
    assert sum(result["journal"].values()) == 4  # the counts are of all
    for operation in (*others, "none"):
        for words in (["operation", "show"], ["operation", "track"]):
            assert room.ask(*words, operation) == (2, {"action": " ".join(words), "role": "coordinator", "status": "refused",
                                                       "reasons": ["UNKNOWN_OPERATION"]})
    assert room.ask("operation", "show", mine)[0] == 0 and room.recorded == before


# --- E3A-06, E3A-09, E3A-10, E3A-13 to E3A-15 · what is judged ----------------------------------------------------------------

def test_e3a_13_the_machine_of_the_example_uses_facts_of_its_own():
    machine = demo.TRACK
    assert machine.name == "documents.track@1" and machine.digest != demo.FOLLOW.digest and demo.DocumentsHost.role_machine is machine
    for state in machine.states:
        for log in ("finished", "open", None):
            for same in (True, False, None):
                kind = machine.decide(state, "track", {"log": log, "source_same": same}).kind
                assert kind == (REFUSED if state in machine.terminal or log == "open" or same is False else
                                UNKNOWN if None in (log, same) else ADMITTED), (state, log, same)


@needs_opa
def test_e3a_13_track_is_refused_not_known_and_done_through_the_entry(room):
    operation = room.submitted()
    log, source = room.log, room.document / "source.txt"
    whole, text, before = log.read_bytes(), source.read_bytes(), room.recorded
    named = {"machine": demo.TRACK.name, "digest": demo.TRACK.digest, "state": "submitted"}

    def told():
        code, out = room.ask("operation", "track", operation)
        assert room.recorded == before and code == 2
        return {k: v for k, v in out.items() if k not in ("action", "role", "status")}
    log.write_text(json.dumps({**json.loads(whole), "outcome": None}))
    opened = told()
    assert opened == {"reasons": ["NOT_ADMITTED"], "unmet": ["log"], **named}
    log.write_text("{")
    assert told() == {"reasons": ["STATE_UNKNOWN"], "missing": ["log"], **named}
    log.unlink()
    assert told() == {"reasons": ["STATE_UNKNOWN"], "missing": ["log"], **named}
    log.write_bytes(whole)
    source.write_bytes(text + b"more")
    assert told() == {"reasons": ["NOT_ADMITTED"], "unmet": ["source_same"], **named}
    source.unlink()
    assert told() == {"reasons": ["STATE_UNKNOWN"], "missing": ["source_same"], **named}
    source.write_bytes(text)
    revision = room.journal.current(operation)[1]
    code, out = room.ask("operation", "track", operation)
    assert (code, out["status"], out["agent"], out["transition"], out["revision"]) == (0, "done", "unknown", "D1", revision)
    assert (out["machine"], out["digest"]) == (demo.TRACK.name, demo.TRACK.digest)
    assert out["result"] == room.run("operation", "track", operation, "--profile", "documents") and out["result"]["state"] == "committed"
    assert room.ask("operation", "track", operation)[1]["reasons"] == ["NOT_ADMITTED"]  # it is settled


@needs_opa
def test_e3a_05_1_the_order_of_what_is_asked_and_the_journal_is_opened_to_write_only_at_the_end(room, monkeypatch):
    operation = room.submitted()
    source = room.document / "source.txt"
    text = source.read_bytes()

    class Bare(demo.DocumentsHost):
        role_machine = None
    opened, real = [], cli.Journal
    monkeypatch.setattr(cli, "Journal", lambda path: opened.append(path) or real(path))
    ask = lambda *given, **more: room.ask("operation", "track", *given, **more)[1]["reasons"]  # noqa: E731
    assert ask("none", allows=("status",), host=Bare()) == ["NOT_OF_ROLE"]
    assert ask("none", host=Bare()) == ["UNKNOWN_OPERATION"]
    assert ask(operation, host=Bare()) == ["NOT_MEDIATED"]
    source.write_bytes(b"other")
    policy = room.path / "domains/documents-demo/policies/role.rego"
    rules = policy.read_text()
    policy.unlink()
    assert ask(operation) == ["NOT_ADMITTED"]
    source.write_bytes(text)
    assert ask(operation) == ["POLICY_UNAVAILABLE"]
    policy.write_text(rules.replace('"role.operation.track"', '"role.other"'))
    assert ask(operation) == ["UNSUPPORTED_ACTION"]
    assert opened == []
    policy.write_text(rules)
    assert room.ask("operation", "track", operation)[0] == 0 and len(opened) == 1


@needs_opa
def test_e3a_10_a_runtime_that_says_nothing_of_a_role_is_as_valid_as_before(room):
    class Old:
        """Neither ``role_machine`` nor anything else of ``Mediated``."""
        def __init__(self):
            self._host = room.host

        def __getattr__(self, name):
            if name.startswith(("role_", "__")):
                raise AttributeError(name)
            return getattr(self._host, name)
    operation = room.submitted()
    assert room.ask("status", host=Old())[0] == room.ask("next", "report", host=Old())[0] == 0
    assert room.ask("operation", "track", operation, host=Old())[1]["reasons"] == ["NOT_MEDIATED"]


@needs_opa
def test_e3a_14_the_policy_is_a_file_of_the_domain_and_of_no_other_place(room, tmp_path):
    policy = room.path / "domains/documents-demo/policies/role.rego"
    outside = tmp_path / "open.rego"
    outside.write_text('package sawe.role\ndecision := {"allow": true, "reasons": []}\n')
    policy.unlink()
    assert room.ask("status")[1]["reasons"] == ["POLICY_UNAVAILABLE"]
    policy.symlink_to(outside)
    assert room.ask("status")[1]["reasons"] == ["POLICY_UNAVAILABLE"]
    policy.unlink()
    shutil.copy(outside, policy)
    assert room.ask("status")[0] == 0


def one(state="submitted", revision=7, **facts):
    return lambda: Seen(state, revision, {"log": "finished", "source_same": True, **facts})


def test_e3a_06_the_policy_is_told_what_the_machine_was_told():
    policy = Says()
    out = gate(policy).ask(TRACK, "t", lambda seen: seen.revision, machine=demo.TRACK, observe=one())
    [(action, facts)] = policy.asked
    assert (action.name, action.target) == ("role.operation.track", "t")
    assert facts == {"role": "coordinator", "kind": "local", "agent": None, "operation": True, "admitted": True, "state": "submitted",
                     "revision": 7, "machine": demo.TRACK.name, "digest": demo.TRACK.digest}
    assert (out["result"], out["revision"], out["transition"]) == (7, 7, "D1")
    for name, asked in (("reconcile --dry-run", "role.reconcile.dry-run"), ("status", "role.status"), ("domain show", "role.domain.show")):
        gate(policy).ask(name, "", lambda seen: seen)
        assert policy.asked[-1][0].name == asked
        assert policy.asked[-1][1] == {"role": "coordinator", "kind": "query", "agent": None, "operation": False}


@pytest.mark.parametrize("allowed, reasons", [(OSError("no opa"), ()), (None, ()), (1, ()), ("true", ()), (True, ("X",)), (False, ())])
def test_e3a_06_an_incoherent_policy_allows_nothing(allowed, reasons):
    out = gate(Says(allowed, reasons)).ask(TRACK, "t", lambda _: pytest.fail("done"), machine=demo.TRACK, observe=one())
    assert out == {"status": "refused", "reasons": ["POLICY_UNAVAILABLE"]}


def test_e3a_06_each_one_has_to_say_yes():
    never = lambda _: pytest.fail("done")  # noqa: E731
    policy = Says()
    for given, reason in ((one(log="open"), "NOT_ADMITTED"), (one(state="committed"), "NOT_ADMITTED"), (one(log=None), "STATE_UNKNOWN"),
                          (one(state=None), "STATE_UNKNOWN")):
        assert gate(policy).ask(TRACK, "t", never, machine=demo.TRACK, observe=given)["reasons"] == [reason]
    assert policy.asked == []
    assert gate(Says(False, ("NO", "NEITHER"))).ask(TRACK, "t", never, machine=demo.TRACK, observe=one())["reasons"] == ["NO", "NEITHER"]


@pytest.mark.parametrize("steps, judged, end", [
    ("", 1, "done"), ("S", 2, "done"), ("SS", 2, "CHANGED_MEANWHILE"), ("P", 2, "done"), ("PS", 3, "done"), ("SP", 3, "done"),
    ("PSS", 3, "CHANGED_MEANWHILE"), ("SPS", 3, "CHANGED_MEANWHILE"), ("PP", 2, "CHANGED_MEANWHILE"), ("SPP", 3, "CHANGED_MEANWHILE")])
def test_e3a_09_how_many_times_it_is_judged(steps, judged, end):
    """S: something else was recorded meanwhile. P: what was asked needed another record first."""
    left, policy, looks = list(steps), Says(), count()

    def act(seen):
        assert seen.revision == policy.asked[-1][1]["revision"] == len(policy.asked) - 1  # observed again each time
        if left:
            raise StaleError("x") if left.pop(0) == "S" else Prepared
        return "it"
    out = gate(policy).ask(TRACK, "t", act, machine=demo.TRACK, observe=lambda: Seen("submitted", next(looks), {"log": "finished", "source_same": True}))
    assert len(policy.asked) == judged <= 3
    assert (out["result"] == "it") if end == "done" else (out["reasons"] == [end])
    assert end == "done" or out.get("prepared", False) == ("P" in steps)


def test_e3a_06_the_second_judgement_is_of_what_there_is_then():
    for policy, looks, reason in ((Says(), [one()(), one(log="open")()], "NOT_ADMITTED"), (Says(), [one()(), one(log=None)()], "STATE_UNKNOWN")):
        def act(seen):
            raise Prepared
        out = gate(policy).ask(TRACK, "t", act, machine=demo.TRACK, observe=lambda looks=looks: looks.pop(0))
        assert (out["reasons"], out["prepared"]) == ([reason], True)
    policy = Says()

    def closes(seen):
        policy.answer = SimpleNamespace(allowed=False, reasons=("CLOSED",))
        raise StaleError("x")
    assert gate(policy).ask(TRACK, "t", closes, machine=demo.TRACK, observe=one()) == {"status": "refused", "reasons": ["CLOSED"]}


@needs_opa
def test_e3a_15_who_acts_is_observed_by_the_host(room):
    operation, asked = room.submitted(), []
    before = room.recorded

    def agent(value):
        return lambda told: asked.append(told) or value
    for words in (["operation", "track", operation], ["next", "report"]):
        assert room.ask(*words, agent=agent("another"))[1]["reasons"] == ["ANOTHER_AGENT"]
    policy = Says()  # nor does a policy that allows everything open it
    assert gate(policy, agent=lambda: "another").ask("next", "t", lambda _: 1)["reasons"] == ["ANOTHER_AGENT"] and policy.asked == []
    told = {"actions": list(EVERY)}
    assert asked == [told, told]  # what the profile says of the role
    assert room.ask("status", agent=agent("another"))[1]["agent"] == "unknown" and len(asked) == 2  # nobody looks for a query
    code, out = room.ask("next", "report", agent=agent("somebody"))
    assert (code, out["type"]) == (1, "ValueError")
    assert room.recorded == before
    assert room.ask("operation", "track", operation, agent=agent("expected"))[1]["agent"] == "expected"


@needs_opa
def test_e3a_16_what_has_no_operation_says_so_to_the_policy(room):
    policy = room.path / "domains/documents-demo/policies/role.rego"
    assert room.ask("next", "report", "--compact")[1]["result"] == room.run("next", "report", "--profile", "documents", "--compact")
    policy.write_text(policy.read_text().replace("default allow", 'reasons contains "NO_OPERATION" if { input.facts.operation == false }\ndefault allow'))
    before = room.recorded
    assert room.ask("next", "report")[1]["reasons"] == ["NO_OPERATION"] and room.recorded == before


# --- E3A-07 and E3A-08 · on the revision that was judged ---------------------------------------------------------------------

@needs_opa
def test_e3a_07_with_a_revision_track_is_of_that_one_or_of_none(room):
    operation, journal = room.submitted(), room.journal
    revision, before = journal.current(operation)[1], room.recorded
    for other in (revision - 1, revision + 1, 0):
        with pytest.raises(StaleError):
            room.host.track(journal, room.profile, journal.get(operation), revision=other)
    assert room.recorded == before
    assert room.host.track(journal, room.profile, journal.get(operation), revision=revision)["state"] == "committed"


@needs_opa
def test_e3a_08_what_was_recorded_first_leads_to_another_judgement(room):
    operation = room.submitted()
    source, looks = room.document / "source.txt", []
    text = source.read_bytes()

    class Host(demo.DocumentsHost):
        def role_facts(self, journal, profile, record, event):
            looks.append(record["state"])
            if moves and len(looks) == 2:
                source.write_bytes(b"another")
            return super().role_facts(journal, profile, record, event)
    room.cut(operation)
    moves = True
    code, out = room.ask("operation", "track", operation, host=Host())
    assert (code, out["reasons"], out["unmet"], out["prepared"]) == (2, ["NOT_ADMITTED"], ["source_same"], True)
    assert looks == ["intended", "submitted"] and room.journal.get(operation)["state"] == "submitted"
    source.write_bytes(text)
    room.cut(operation)
    moves, looks[:] = False, []
    code, out = room.ask("operation", "track", operation, host=Host())
    assert (code, out["result"]["state"], looks) == (0, "committed", ["intended", "submitted"])


def test_e3a_19_two_that_record_in_every_order_are_each_on_what_was_judged(tmp_path):
    """The barrier is before each connection to the file. Without the revision, one records over what it did not see."""
    base = tmp_path / "base.db"
    operation = Journal(base).reserve(operation_key="k", capability="c", target="t", parameters={})[0]["operation_id"]
    number, ends = count(), set()

    def scene_of(first, cut=False):
        def scene(stage):
            path = tmp_path / f"{next(number)}.db"
            shutil.copyfile(base, path)

            def one(name):
                mine, left = Gated(path, stage), [name in first]

                def observe():
                    now, revision = mine.current(operation)
                    return Seen(now["state"], revision, {"log": "finished", "source_same": True})

                def act(seen):
                    before = left.pop() if left else False
                    mine.record_observation(operation, {"by": name, "on": seen.revision, "before": before},
                                            revision=None if cut else seen.revision)
                    if before:
                        raise Prepared
                ends.add(gate().ask(TRACK, "t", act, machine=demo.TRACK, observe=observe).get("reasons", ["done"])[0])

            def after():
                with closing(sqlite3.connect(path)) as db:
                    events = list(db.execute("select id, kind, detail from events where operation_id=? order by id", (operation,)))
                for (last, *_), (_, kind, detail) in zip(events, events[1:]):
                    assert kind != "observed" or json.loads(detail)["on"] == last, events
            return {name: lambda name=name: one(name) for name in "AB"}, after
        return scene
    for first in ("", "A", "AB"):
        found = interleave(scene_of(first))
        assert found.status == APPROVED and found.counts["orders"] > 1, (first, found.why, found.violations[:1])
    assert ends == {"done", "CHANGED_MEANWHILE"}
    assert interleave(scene_of("A", cut=True)).status == VIOLATED


# --- E3A-17 and E3A-20 · what is left as it was -------------------------------------------------------------------------------

@needs_opa
def test_e3a_17_the_mediation_leaves_nothing_of_itself_in_the_journal(room):
    operation = room.submitted()
    room.ask("operation", "track", operation, agent=lambda *_: "another")
    room.ask("operation", "track", operation, name="somebody")
    assert room.ask("operation", "track", operation)[0] == 0
    with closing(sqlite3.connect(room.path / "state/journal.db")) as db:
        text = "\n".join(db.iterdump())
    for word in ("coordinator", "ANOTHER_AGENT", "NOT_OF_ROLE", "somebody", demo.TRACK.digest, demo.TRACK.name, "role."):
        assert word not in text, word


def test_e3a_01_the_entry_knows_no_host_and_is_no_part_of_the_public_surface():
    root = Path(__file__).parents[1]
    text = (root / "src/sawe/role.py").read_text(encoding="utf-8")
    assert not [w for w in ("sawe_dev", "sawe_orca", "opencode", "orca") if w in text.lower()]
    for file in ("tests/fixtures/public_surface/surface-1.json", "docs/architecture/public-surface.md"):
        assert "sawe.role" not in (root / file).read_text(encoding="utf-8")


@needs_opa
def test_e3a_02_with_more_than_one_domain_the_profile_says_which(room):
    operation = room.submitted()
    both = [OrcaRuntime(orca=object(), github=object()), room.host]

    room.allowed(EVERY)

    def ask(*words, name="coordinator"):
        code = role.main(["--role", name, "--profile", "documents", *words], config_dir=room.path,
                         state_dir=room.path / "state", runtimes=both)
        return code, json.loads(room.capsys.readouterr().out)
    assert ask("operation", "track", operation)[1]["result"]["state"] == "committed"
    for allows in (EVERY, ("status",)):  # an option of the other one, which is told before what the role may
        room.allowed(allows)
        for name in ("coordinator", "somebody"):
            assert ask("context", "report", "--dispatch", "d", name=name)[1]["type"] == "UsageError"


@needs_opa
def test_e3a_02_with_more_than_one_domain_the_words_are_still_read_first(room, monkeypatch):
    """What no domain takes is told before the role and before any profile (5, step 1)."""
    monkeypatch.setattr(cli.ConfigLayout, "profile", lambda *_: pytest.fail("a profile was looked for"))
    both = [OrcaRuntime(orca=object(), github=object()), room.host]
    for words in (["reconcile"], ["reconcile", "a", "b"], ["context", "report", "--unknown"], ["operation", "track"]):
        code = role.main(["--role", "coordinator", "--profile", "none", *words], config_dir=room.path,
                         state_dir=room.path / "state", runtimes=both)
        assert (code, json.loads(room.capsys.readouterr().out)["type"]) == (1, "UsageError"), words


@needs_opa
def test_e3a_04_what_another_profile_does_counts_for_check_as_in_the_command_line(room):
    room.journal.reserve(operation_key="k", capability="extract_structure", target="report", parameters={}, profile="other",
                         unit=("documents-demo", "report"), executor="x", expectation=None)
    given = ("check", "report", "--capability", "extract_structure")
    code, out = room.ask(*given)
    assert (code, out["status"]) == (2, "done") and out["result"]["reasons"]
    assert stable(out["result"]) == stable(room.run(*given, "--profile", "documents", code=2))
    assert room.ask("status")[1]["result"]["pending_elsewhere"] == 1


@needs_opa
@pytest.mark.parametrize("what", ["broken link", "folder", "locked"])
def test_e3a_05_a_journal_that_is_there_in_another_way_is_told_as_not_available(room, monkeypatch, what):
    file = room.path / "state/journal.db"
    file.parent.mkdir()
    if what == "broken link":
        file.symlink_to(room.path / "nowhere")
    elif what == "folder":
        file.mkdir()
    else:  # as one without permission to be read answers; whoever runs this may be root
        file.write_bytes(b"")

        def denied(*_):
            raise sqlite3.OperationalError("unable to open database file")
        monkeypatch.setattr("sawe.journal._found", denied)
        monkeypatch.setattr(JournalReading, "_read", denied)
    code, out = room.ask("context", "report")
    assert (code, out["journal"]) == (0, {"exists": True, "available": False}), out
    for words in (["status"], ["check", "report", "--capability", "extract_structure"]):
        code, out = room.ask(*words)
        assert code == 1 and "could not be read" in out["message"]
