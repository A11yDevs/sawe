"""The consumers of a profile and the mediation of what they ask (SEP-0006, D-CG-1 to 5; SEP-0004, E3a), over the example of documents.

What it asks of the domain of software is in ``test_consumers_software.py``, of its model in ``test_mediation_formal.py``, and the
grammar, the types and what is told of a failure in ``test_capabilities.py``."""
from __future__ import annotations

import hashlib
import json
import shutil
import sqlite3
from contextlib import closing
from itertools import count
from types import SimpleNamespace

import pytest

from sawe import capabilities
from sawe.consumers import CAPABILITIES, LOCAL, QUERY, SENSITIVE, Invalid, declared
from sawe.journal import Journal, JournalReading, StaleError
from sawe.machine import ADMITTED, REFUSED, UNKNOWN
from sawe.mediation import Gate, Prepared, Seen
from sawe.profile import ProfileError, load_profile
from sawe.qualification import APPROVED, VIOLATED, interleave
from sawe_orca.runtime import OrcaRuntime
from test_documents import Library, demo, needs_opa
from test_kernel_orders import Gated

EVERY = tuple(name for name, of in CAPABILITIES.items() if of.kind != SENSITIVE)
TRACK = "workflow.track@1"


def codes(answer):
    return [one["code"] for one in (*answer.get("reasons", ()), *([answer["error"]] if "error" in answer else ()))]


class Room(Library):
    """The library, asked by name for a consumer that its profile declares."""

    def declares(self, consumers, profile="documents", **config):
        """The profile gives each consumer these capabilities."""
        file = self.path / f"profiles/{profile}.json"
        told = json.loads((self.path / "profiles/documents.json").read_text(encoding="utf-8"))
        told["name"] = profile
        told["config"] |= config
        told["config"]["operations"] = {"consumers": {n: {"capabilities": list(c)} for n, c in consumers.items()}}
        file.write_text(json.dumps(told), encoding="utf-8")

    def call(self, name, value=None, *, allows=EVERY, execute=None, host=None, runtimes=None, consumer="coordinator", profile="documents"):
        """(how the process ends, its answer). What records is asked to be executed, unless it is said that it is not."""
        if allows is not None:
            self.declares({"coordinator": allows})
        execute = CAPABILITIES[name].kind == LOCAL if execute is None and name in CAPABILITIES else execute
        code = capabilities.main([*(["--profile", profile] if profile else []), *(["--consumer", consumer] if consumer else []),
                                  *(["--mode", "execute"] if execute else []), name, json.dumps(value or {})],
                                 runtimes=runtimes or [host or self.host], config_dir=self.path, state_dir=self.path / "state")
        out, self.err = self.capsys.readouterr()
        return code, json.loads(out)

    def submitted(self, capability="extract_structure"):
        execution = self.dispatched(capability, track=False)["execution"]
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


def gate(policy=None, allows=EVERY):
    return Gate("coordinator", allows, policy or Says())


# --- D-CG-1 and CG-02 · what a profile declares -----------------------------------------------------------------------------------

def config(**consumers):
    return {"operations": {"consumers": {name.replace("_", "-"): given for name, given in consumers.items()}}}


def listed(*names):
    return {"capabilities": list(names)}


def test_a_consumer_has_the_capabilities_that_the_profile_lists():
    assert declared(config(coordinator=listed("workflow.status@1", TRACK), panel=listed("workflow.context@1"))) == {
        "coordinator": {"workflow.status@1", TRACK}, "panel": {"workflow.context@1"}}
    for none in ({}, {"operations": None}, {"operations": []}, {"operations": {}}, {"operations": {"consumers": {}}},
                 {"operations": {"roles": {"developer": {"capability": "x", "profiles": ["d"]}}}}, {"operations": {"roles": []}}):
        assert declared(none) == {}


WRONG = {
    "empty": listed(), "repeated": listed(TRACK, TRACK), "not known": listed("workflow.nosuch@1"), "without a version": listed("workflow.track"),
    "the name of an action of before": listed("operation track"), "of another version": listed("workflow.track@2"),
    "neutral of the CTK": listed("reflect.list@1"), "sensitive": listed("workflow.dispatch@1"), "sensitive, close": listed("workflow.close@1"),
    "sensitive, recover": listed("workflow.recover@1"), "another key": {**listed(TRACK), "profiles": ["x"]}, "no list": {"capabilities": TRACK},
    "not texts": {"capabilities": [1]}, "a list that has a list": {"capabilities": [[TRACK]]}, "nothing": {}, "null": None, "a text": "x", "a list": [TRACK]}


@pytest.mark.parametrize("given", WRONG.values(), ids=WRONG)
def test_cg_02_one_that_is_wrong_makes_every_consumer_of_the_profile_unknown(room, given):
    with pytest.raises(Invalid) as found:
        declared(config(coordinator=listed("workflow.status@1"), other=given))
    assert found.value.code == "CONSUMERS_INVALID" and "other" in str(found.value)
    file = room.path / "profiles/documents.json"
    told = json.loads(file.read_text(encoding="utf-8"))
    told["config"]["operations"] = config(coordinator=listed("workflow.status@1"), other=given)["operations"]
    file.write_text(json.dumps(told), encoding="utf-8")
    with pytest.raises(ProfileError, match="other") as wrong:
        load_profile(file)
    assert wrong.value.code == "CONSUMERS_INVALID"
    for name in ("coordinator", "other"):
        assert room.call("host.whoami@1", allows=None, consumer=name)[1]["result"] == {
            "recognized": False, "why": "CONSUMERS_INVALID", "consumer": None, "profile": None, "assurance": "unknown"}
        assert codes(room.call("workflow.status@1", allows=None, consumer=name)[1]) == ["UNKNOWN_CAPABILITY"]


@pytest.mark.parametrize("name", ["", " ", "a b", "*", "../a", "-a", ".a", "a\n"])
def test_cg_02_a_name_that_could_not_be_asked_with_is_wrong(name):
    with pytest.raises(Invalid, match="not a name"):
        declared({"operations": {"consumers": {name: listed(TRACK)}}})
    with pytest.raises(Invalid, match="must be an object"):
        declared({"operations": {"consumers": [name]}})


def test_the_actions_of_a_role_are_an_error_that_says_where_the_list_is_now(room):
    file = room.path / "profiles/documents.json"
    told = json.loads(file.read_text(encoding="utf-8"))
    told["config"]["operations"]["roles"] = {"coordinator": {"actions": ["status"]}}
    file.write_text(json.dumps(told), encoding="utf-8")
    with pytest.raises(ProfileError, match=r"role coordinator: .*operations\.consumers\.NAME\.capabilities") as wrong:
        load_profile(file)
    assert wrong.value.code == "ROLE_ACTIONS"
    assert room.call("host.whoami@1", allows=None)[1]["result"]["why"] == "ROLE_ACTIONS" and "operations.consumers.NAME.capabilities" in room.err
    out = room.run("next", "report", "--profile", "documents", code=1)  # and the commands say so too
    assert out["type"] == "ProfileError" and "operations.consumers.NAME.capabilities" in out["message"] and room.recorded is None


def test_the_consumers_change_nothing_that_a_command_says(room):
    file = room.path / "profiles/documents.json"
    told = json.loads(file.read_text(encoding="utf-8"))
    assert set(declared(told["config"])) == {"coordinator", "panel"}  # the example has them
    told["config"]["planning"] = "{id}@{version}".format(**demo.PLANNING)
    without = {**told, "config": {k: v for k, v in told["config"].items() if k != "operations"}}

    def say(profile, *asked):
        file.write_text(json.dumps(profile))
        return [stable(room.run(*words, "--profile", "documents")) for words in asked]
    reads = (("context", "report"), ("plan", "report", "--ir"))
    assert say(told, *reads) == say(without, *reads)
    assert say(told, ("next", "report")) == say(without, ("next", "report"))  # last, because it records


def test_the_class_of_each_capability_is_only_here():
    assert {name: of.kind for name, of in CAPABILITIES.items()} == {
        **dict.fromkeys(("domain.list@1", "domain.show@1", "profile.list@1", "profile.show@1", "workflow.context@1", "workflow.operation@1",
                         "workflow.status@1", "host.doctor@1", "workflow.reconcile.preview@1", "workflow.plan@1", "workflow.plan.check@1",
                         "planning.verify@1"), QUERY),
        **dict.fromkeys(("workflow.next@1", "workflow.register@1", TRACK, "workflow.associate@1", "workflow.reconcile@1"), LOCAL),
        **dict.fromkeys(("workflow.dispatch@1", "workflow.close@1", "workflow.recover@1"), SENSITIVE)}
    assert {name for name, of in CAPABILITIES.items() if of.operation} == {
        "workflow.operation@1", "workflow.reconcile.preview@1", TRACK, "workflow.associate@1", "workflow.reconcile@1"}
    policy = Says()
    for name in ("workflow.dispatch@1", "workflow.close@1", "workflow.recover@1", "workflow.nosuch@1", "", "status"):  # also by who calls the gate itself
        assert gate(policy, (*EVERY, name)).ask(name, "t", lambda _: pytest.fail("done"))["reasons"] == ["UNKNOWN_CAPABILITY"]
    assert gate(policy, ()).ask("workflow.status@1", "t", lambda _: pytest.fail("done"))["reasons"] == ["UNKNOWN_CAPABILITY"]
    assert policy.asked == []


# --- E3A-05 and CG-08 · what a query reads ------------------------------------------------------------------------------------------

def stable(result):
    """Without what tells the moment it was read."""
    return json.loads(json.dumps(result), object_hook=lambda o: {k: v for k, v in o.items() if k not in ("at", "asked_at", "read_at", "from", "until")})


ASKED = {"status": ("workflow.status@1", {}), "next": ("workflow.next@1", {"target": "report"})}


@needs_opa
def test_e3a_05_a_journal_that_cannot_be_read_is_an_error_and_not_an_empty_one(room):
    operation = room.submitted()
    file = room.path / "state/journal.db"
    for extra in file.parent.glob("journal.db-*"):
        extra.unlink()
    file.write_bytes(b"no journal" * 500)
    for name, value in (*ASKED.values(), ("workflow.operation@1", {"operation": operation}), (TRACK, {"operation": operation})):
        code, out = room.call(name, value)
        assert (code, codes(out)) == (1, ["REQUEST_FAILED"]), out
    assert codes(room.call("host.doctor@1")[1]) == ["CHECK_FAILED"]  # it is what checks it
    code, out = room.call("workflow.context@1", {"target": "report"})  # it says so of itself
    assert (code, codes(out)) == (1, ["REQUEST_FAILED"])
    assert file.read_bytes() == b"no journal" * 500


@needs_opa
def test_cg_08_only_the_operations_of_the_profile_are_seen(room):
    mine = room.submitted()
    journal = room.journal
    for n, (domain, profile) in enumerate((("documents-demo", "other"), ("another", "documents"), ("another", "other"))):
        journal.reserve(operation_key=f"k{n}", capability="extract_structure", target="report", parameters={}, profile=profile,
                        unit=None, executor="x", expectation=None)
        with journal.transaction() as db:
            db.execute("update operations set domain=? where operation_key=?", (domain, f"k{n}"))
    others = [r["operation_id"] for r in journal.pending() if r["operation_id"] != mine]
    before = room.recorded
    result = room.call("workflow.status@1")[1]["result"]
    assert [r["operation_id"] for r in result["pending"]] == [mine] and result["pending_elsewhere"] == len(others) == 3
    for operation in (*others, "none"):
        for name in ("workflow.operation@1", TRACK):
            code, out = room.call(name, {"operation": operation})
            assert (code, codes(out)) == (1, ["UNKNOWN_OPERATION"]), (name, operation)
    assert room.call("workflow.operation@1", {"operation": mine})[0] == 0 and room.recorded == before


@needs_opa
@pytest.mark.parametrize("what", ["broken link", "folder", "locked"])
def test_e3a_05_a_journal_that_is_there_in_another_way_is_not_an_empty_one(room, monkeypatch, what):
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
    for name, value in ASKED.values():
        code, out = room.call(name, value)
        assert (code, codes(out)) == (1, ["REQUEST_FAILED"])


# --- E3A-06, E3A-09, E3A-10, E3A-13 and E3A-14 · what is judged ---------------------------------------------------------------------

def test_e3a_13_the_machine_of_the_example_uses_facts_of_its_own():
    machine = demo.TRACK
    assert machine.name == "documents.track@1" and demo.DocumentsHost.record_machine is machine
    for state in machine.states:
        for log in ("finished", "open", None):
            for same in (True, False, None):
                kind = machine.decide(state, "track", {"log": log, "source_same": same}).kind
                assert kind == (REFUSED if state in machine.terminal or log == "open" or same is False else
                                UNKNOWN if None in (log, same) else ADMITTED), (state, log, same)


@needs_opa
def test_e3a_13_track_is_refused_not_known_and_done_by_name(room):
    operation = room.submitted()
    log, source = room.log, room.document / "source.txt"
    whole, text, before = log.read_bytes(), source.read_bytes(), room.recorded

    def told():
        code, out = room.call(TRACK, {"operation": operation})
        assert room.recorded == before and code == {"refused": 2, "unknown": 1}[out["status"]]
        return out["status"], codes(out), out["details"]
    log.write_text(json.dumps({**json.loads(whole), "outcome": None}))
    assert told() == ("refused", ["NOT_ADMITTED"], {"state": "submitted", "unmet": ["log"]})
    log.write_text("{")
    assert told() == ("unknown", ["STATE_UNKNOWN"], {"state": "submitted", "missing": ["log"]})
    log.unlink()
    assert told() == ("unknown", ["STATE_UNKNOWN"], {"state": "submitted", "missing": ["log"]})
    log.write_bytes(whole)
    source.write_bytes(text + b"more")
    assert told() == ("refused", ["NOT_ADMITTED"], {"state": "submitted", "unmet": ["source_same"]})
    source.unlink()
    assert told() == ("unknown", ["STATE_UNKNOWN"], {"state": "submitted", "missing": ["source_same"]})
    source.write_bytes(text)
    code, out = room.call(TRACK, {"operation": operation})
    assert (code, out["status"], out["result"]["state"]) == (0, "ok", "committed")
    assert out["result"] == room.run("operation", "track", operation, "--profile", "documents")
    assert codes(room.call(TRACK, {"operation": operation})[1]) == ["NOT_ADMITTED"]  # it is settled


@needs_opa
def test_e3a_05_1_the_order_of_what_is_asked_and_the_journal_is_opened_to_write_only_at_the_end(room, monkeypatch):
    operation = room.submitted()
    source = room.document / "source.txt"
    text = source.read_bytes()
    before = room.recorded

    class Bare(demo.DocumentsHost):
        record_machine = None

    def ask(named, **more):
        said = codes(room.call(TRACK, {"operation": named}, **more)[1])
        assert room.recorded == before
        return said
    assert ask("none", allows=("workflow.status@1",)) == ["UNKNOWN_CAPABILITY"] == ask(operation, host=Bare())
    assert ask("none") == ["UNKNOWN_OPERATION"]
    source.write_bytes(b"other")
    policy = room.path / "domains/documents-demo/policies/consumer.rego"
    rules = policy.read_text()
    policy.unlink()
    assert ask(operation) == ["NOT_ADMITTED"]
    source.write_bytes(text)
    assert ask(operation) == ["POLICY_UNAVAILABLE"]
    policy.write_text(rules.replace('of_an_operation := {"workflow.track@1"}', 'of_an_operation := {"workflow.other@1"}'))
    assert ask(operation) == ["UNSUPPORTED_CAPABILITY"]
    policy.write_text(rules)
    assert room.call(TRACK, {"operation": operation})[0] == 0


@needs_opa
def test_e3a_10_a_runtime_that_says_nothing_of_a_record_is_as_valid_as_before(room):
    class Old(demo.DocumentsHost):
        """What it does not say, it does not offer. The rest is there."""
        record_machine = record_facts = None
    operation = room.submitted()
    assert room.call("workflow.status@1", host=Old())[0] == room.call("workflow.next@1", {"target": "report"}, host=Old())[0] == 0
    assert codes(room.call(TRACK, {"operation": operation}, host=Old())[1]) == ["UNKNOWN_CAPABILITY"]


@needs_opa
def test_e3a_14_the_policy_is_a_file_of_the_domain_and_of_no_other_place(room, tmp_path):
    policy = room.path / "domains/documents-demo/policies/consumer.rego"
    outside = tmp_path / "open.rego"
    outside.write_text('package sawe.consumer\ndecision := {"allow": true, "reasons": []}\n')
    policy.unlink()
    assert codes(room.call("workflow.status@1")[1]) == ["POLICY_UNAVAILABLE"]
    policy.symlink_to(outside)
    assert codes(room.call("workflow.status@1")[1]) == ["POLICY_UNAVAILABLE"]
    policy.unlink()
    shutil.copy(outside, policy)
    assert room.call("workflow.status@1")[0] == 0


@needs_opa
def test_the_panel_of_the_example_may_ask_why_a_tool_is_missing(room):
    code, out = room.call("host.doctor@1", allows=None, consumer="panel")
    assert code == 0 and out["result"]["checks"], out
    (room.path / "state").mkdir(exist_ok=True)
    (room.path / "state/journal.db").write_bytes(b"no journal" * 500)
    code, out = room.call("host.doctor@1", allows=None, consumer="panel")
    assert (code, out["status"], codes(out)) == (1, "blocked", ["CHECK_FAILED"])
    assert [c["check"] for c in out["details"]["checks"] if not c["ok"]] == ["journal"]
    # Without the policy, or without opa, this too is denied: whoever asks learns it from the code, and not from a check.
    (room.path / "domains/documents-demo/policies/consumer.rego").unlink()
    assert codes(room.call("host.doctor@1", allows=None, consumer="panel")[1]) == ["POLICY_UNAVAILABLE"]


@needs_opa
def test_d_cg_5_the_policy_closes_what_the_profile_opened_and_opens_nothing(room):
    room.declares({"panel": EVERY})
    before = room.recorded
    code, out = room.call("workflow.next@1", {"target": "report"}, allows=None, consumer="panel")
    assert (code, out["status"], codes(out), room.recorded) == (2, "denied", ["ONLY_READS"], before)
    assert room.call("workflow.status@1", allows=None, consumer="panel")[0] == 0
    policy = room.path / "domains/documents-demo/policies/consumer.rego"
    policy.write_text('package sawe.consumer\ndecision := {"allow": true, "reasons": []}\n')
    for name in ("workflow.next@1", "workflow.dispatch@1"):
        assert codes(room.call(name, {"target": "report"}, allows=("workflow.status@1",))[1]) == ["UNKNOWN_CAPABILITY"]
    assert room.recorded == before


def one(state="submitted", revision=7, **facts):
    return lambda: Seen(state, revision, {"log": "finished", "source_same": True, **facts})


def test_e3a_06_the_policy_is_told_what_the_machine_was_told():
    policy = Says()
    out = gate(policy).ask(TRACK, "t", lambda seen: seen.revision, machine=demo.TRACK, observe=one())
    [(action, facts)] = policy.asked
    assert (action.name, action.target) == (TRACK, "t")
    assert facts == {"consumer": "coordinator", "kind": "local", "operation": True, "admitted": True, "state": "submitted",
                     "revision": 7, "machine": demo.TRACK.name, "digest": demo.TRACK.digest}
    assert (out["result"], out["revision"], out["transition"]) == (7, 7, "D1")
    for name in ("workflow.reconcile.preview@1", "workflow.status@1"):
        gate(policy).ask(name, "", lambda seen: seen)
        assert (policy.asked[-1][0].name, policy.asked[-1][1]) == (name, {"consumer": "coordinator", "kind": "query", "operation": False})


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
def test_e3a_16_what_has_no_operation_says_so_to_the_policy(room):
    policy = room.path / "domains/documents-demo/policies/consumer.rego"
    assert room.call("workflow.next@1", {"target": "report", "compact": True})[0] == 0
    policy.write_text(policy.read_text().replace("default allow", 'reasons contains "NO_OPERATION" if { input.facts.operation == false }\ndefault allow'))
    before = room.recorded
    assert codes(room.call("workflow.next@1", {"target": "report"})[1]) == ["NO_OPERATION"] and room.recorded == before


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
        def record_facts(self, journal, profile, record, event):
            looks.append(record["state"])
            if moves and len(looks) == 2:
                source.write_bytes(b"another")
            return super().record_facts(journal, profile, record, event)
    room.cut(operation)
    moves = True
    code, out = room.call(TRACK, {"operation": operation}, host=Host())
    assert (code, codes(out), out["details"]["unmet"], out["details"]["prepared"]) == (2, ["NOT_ADMITTED"], ["source_same"], True)
    assert looks == ["intended", "submitted"] and room.journal.get(operation)["state"] == "submitted"
    source.write_bytes(text)
    room.cut(operation)
    moves, looks[:] = False, []
    code, out = room.call(TRACK, {"operation": operation}, host=Host())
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


@needs_opa
def test_with_more_than_one_domain_the_profile_says_which(room):
    operation = room.submitted()
    both = [OrcaRuntime(orca=object(), github=object()), room.host]
    assert room.call(TRACK, {"operation": operation}, runtimes=both)[1]["result"]["state"] == "committed"
    assert codes(room.call("workflow.reconcile@1", {"operation": operation}, runtimes=both)[1]) == ["UNKNOWN_CAPABILITY"]  # it is of the other one
