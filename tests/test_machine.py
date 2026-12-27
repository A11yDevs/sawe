"""The extended state machine of the kernel (SEP-0004, E2-01 to E2-03 and E2-08): what is one, and what it answers.

What each owner decides with its own is for ``test_follow``."""
from __future__ import annotations

import itertools
import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

from sawe import machine
from sawe.machine import ADMITTED, REFUSED, UNKNOWN, Machine, MachineError, parse

ROOT = Path(__file__).parents[1]
FORM = Draft202012Validator(json.loads((ROOT / "tests/fixtures/machines/machine.schema.json").read_text(encoding="utf-8")))
MACHINES = [ROOT / "src/sawe_orca/machines/follow.jsonc", ROOT / "examples/documents/machines/follow.jsonc"]


def base(**change):
    return {"schema": "sawe.machine@1", "id": "t", "version": 1, "states": ["a", "b"], "terminal": ["b"], "events": ["go", "stop"],
            "facts": {"x": [True, False], "y": ["m", "n"], "z": ["p", "q", "r"]}, "transitions": [
                {"id": "T1", "event": "go", "from": ["a"], "to": "b", "when": {"x": [True]}, "effects": ["tell"]},
                {"id": "T2", "event": "go", "from": ["a"], "when": {"x": [False], "y": ["m"], "z": ["p", "q"]}}], **change}


T1, T2 = base()["transitions"]


def only(**change):
    """The document with one transition, changed."""
    return {"transitions": [{**T1, **change}]}


# --- what it answers (E2-01) ----------------------------------------------------------------------------------------------

@pytest.mark.parametrize("facts, kind, code, unmet, missing", [
    ({"x": True}, ADMITTED, "admitted", (), ()),
    ({"x": False, "y": "m", "z": "q"}, ADMITTED, "admitted", (), ()),
    ({"x": False, "y": "n", "z": "p"}, REFUSED, "guard", ("x", "y"), ()),
    # T1 is excluded by x, and T2 by y: that z is not known changes nothing.
    ({"x": False, "y": "n"}, REFUSED, "guard", ("x", "y"), ()),
    ({"x": False, "y": "n", "z": None}, REFUSED, "guard", ("x", "y"), ()),
    ({"x": False, "y": "m"}, UNKNOWN, "facts_unknown", ("x",), ("z",)),
    # T2 is excluded: only what T1 lacks is missing.
    ({"y": "n"}, UNKNOWN, "facts_unknown", ("y",), ("x",)),
    ({}, UNKNOWN, "facts_unknown", (), ("x", "y", "z")),
    ({"x": None, "y": None, "z": None}, UNKNOWN, "facts_unknown", (), ("x", "y", "z"))])
def test_each_answer_says_why(facts, kind, code, unmet, missing):
    said = Machine(base()).decide("a", "go", facts)
    assert (said.kind, said.code, said.unmet, said.missing) == (kind, code, unmet, missing)


def test_an_admitted_one_names_its_transition():
    m = Machine(base())
    one, other = m.decide("a", "go", {"x": True}), m.decide("a", "go", {"x": False, "y": "m", "z": "p"})
    assert (one.transition, one.to, one.effects, one.machine, one.digest, one.state, one.event) == (
        "T1", "b", ("tell",), "t@1", m.digest, "a", "go")
    assert (other.transition, other.to, other.effects) == ("T2", None, ())  # it declares neither


def test_what_has_no_transition_is_refused_and_a_state_that_is_not_known_is_not():
    m = Machine(base())
    assert [(d.kind, d.code) for d in (m.decide("b", "go", {"x": True}), m.decide("a", "stop", {}), m.decide(None, "go", {"x": True}))] == [
        (REFUSED, "terminal"), (REFUSED, "no_transition"), (UNKNOWN, "state_unknown")]


def test_the_answer_is_what_every_completion_of_the_facts_says():
    """An oracle of another kind: refused if no value of what is missing would admit it, and unknown if some would."""
    told = base()
    m, turned = Machine(told), Machine({**told, "transitions": told["transitions"][::-1]})
    names, values = list(told["facts"]), list(told["facts"].values())

    def holds(facts):
        return [t["id"] for t in told["transitions"] if all(facts[k] in v for k, v in t["when"].items())]
    kinds = set()
    for given in itertools.product(*([*v, None] for v in values)):
        facts = dict(zip(names, given))
        whole = [dict(zip(names, full)) for full in itertools.product(*([g] if g is not None else v for g, v in zip(given, values)))]
        now = [t["id"] for t in told["transitions"] if all(facts[k] is not None and facts[k] in v for k, v in t["when"].items())]
        expected = ADMITTED if now else UNKNOWN if any(map(holds, whole)) else REFUSED
        said, other = m.decide("a", "go", facts), turned.decide("a", "go", facts)
        assert (said.kind, [said.transition]) == (expected, now or [None]), facts
        assert (said.transition, said.code, said.unmet, said.missing) == (other.transition, other.code, other.unmet, other.missing)
        assert said == m.decide("a", "go", {k: v for k, v in facts.items() if v is not None})  # absent and None are one
        kinds.add(expected)
    assert kinds == {ADMITTED, REFUSED, UNKNOWN}


@pytest.mark.parametrize("state, event, facts", [
    ("a", "other", {}), ("z", "go", {}), ("a", None, {}), ("a", ["go"], {}), (["a"], "go", {}), (False, "go", {}), ("a", "go", {"w": True}),
    ("a", "go", {"w": None}), ("a", "go", {"x": 1}), ("a", "go", {"x": 0}), ("a", "go", {"x": "true"}), ("a", "go", {"y": "k"}),
    ("a", "go", {"y": False}), ("a", "go", {"y": ""}), ("a", "go", {"y": ["m"]}), ("a", "go", {"y": "z" * 5000}), ("z" * 5000, "go", {})])
def test_what_it_does_not_have_is_an_error_and_no_answer(state, event, facts):
    with pytest.raises(MachineError) as told:
        Machine(base()).decide(state, event, facts)
    assert len(str(told.value)) < 300


# --- what is a machine (E2-01, E2-03) --------------------------------------------------------------------------------------

@pytest.mark.parametrize("change, where", [
    ({"transitions": [T1, {**T2, "when": {"y": ["m"]}}]}, "transitions: no fact tells T1 and T2 apart"),
    ({"transitions": [T1, {**T2, "when": {"x": [True, False]}}]}, "transitions: no fact"),
    ({"transitions": [{**T1, "when": {}}, T2]}, "transitions: no fact"),
    ({"transitions": [T1, {**T2, "id": "T1"}]}, "transitions: an id twice"),
    (only(event="other"), "transitions[0].event"), (only(to="c"), "transitions[0].to"), (only(**{"from": ["c"]}), "transitions[0].from"),
    (only(**{"from": ["b"]}), "transitions[0].from: nothing leaves"), (only(**{"from": ["a", "b"]}), "transitions[0].from: nothing leaves"),
    (only(when={"w": [True]}), "transitions[0].when"), (only(when={"y": ["k"]}), "transitions[0].when.y"),
    (only(when={"y": [True]}), "transitions[0].when.y"), (only(when={"x": ["m"]}), "transitions[0].when.x"),
    ({"terminal": ["c"]}, "terminal")])
def test_what_is_of_the_form_and_does_not_hold_together_is_refused_whole(change, where):
    told = base(**change)
    assert FORM.is_valid(told)  # so it is not for the schema to see
    with pytest.raises(MachineError) as why:
        Machine(told)
    assert str(why.value).startswith(where)


@pytest.mark.parametrize("change", [{"facts": {1: [True, False]}}, {"facts": {None: ["m", "n"]}}, {1: 1}, only(when={1: [True]})])
def test_a_document_that_was_not_read_from_a_file_is_refused_alike(change):
    """In Python a key may be of any type, and in JSON it is a text."""
    with pytest.raises(MachineError):
        Machine({**base(), **change})


def test_two_transitions_of_other_states_or_of_other_events_never_meet():
    same = {"when": {}, "event": "go"}
    Machine(base(states=["a", "b", "c"], transitions=[{"id": "A", "from": ["a"], **same}, {"id": "C", "from": ["c"], **same}]))
    Machine(base(transitions=[{"id": "A", "from": ["a"], **same}, {"id": "B", "from": ["a"], **same, "event": "stop"}]))
    with pytest.raises(MachineError):
        Machine(base(states=["a", "b", "c"], transitions=[{"id": "A", "from": ["a", "c"], **same}, {"id": "C", "from": ["c"], **same}]))


@pytest.mark.parametrize("raw, why", [
    (b'{"a": 1,\n"a": 2}', "a key twice"), (b"\n[NaN]", "line 2"), (b"[-Infinity]", "line 1"), (b"[1.5]", "line 1"), (b"[1e9]", "line 1"),
    (b"[-1]", "line 1"), (b"[1234567890]", "line 1"), (b"/* one */\n\n/* no end", "line 3"), (b"[1,]", "line 1"), (b"[1 // no end", "line 1"),
    (b'["no end', "line 1"), (b"{'a': 1}", "line 1"), (b"[] []", "line 1"), (b"", "line 1"), (b"\xff", "utf-8"), (b"\xef\xbb\xbf[]", "BOM"),
    (b"[" * 17 + b"]" * 17, "more than 16 levels"), (b" " * (64 * 1024 - 1) + b"[]", "more than 65536 bytes"), (b"[/ 1]", "line 1"),
    (b'{"' + b"z" * 5000 + b'": 1, "' + b"z" * 5000 + b'": 2}', "a key twice"), (b"[" + b"9" * 5000 + b"]", "line 1")])
def test_the_reader_is_strict_and_says_where(raw, why):
    with pytest.raises(MachineError) as told:
        parse(raw)
    assert why in str(told.value) and len(str(told.value)) < 300


def test_the_reader_takes_comments_and_the_limits_themselves():
    assert parse(b'{"a": "// no /* comment", /* one\n "b": 1 */ "c": [true, null, 999999999]} // [') == {
        "a": "// no /* comment", "c": [True, None, 999999999]}
    assert parse(b"[" * 16 + b"]" * 16) and parse(b" " * (64 * 1024 - 2) + b"[]") == []


def test_what_cannot_be_read_is_an_error_that_names_the_file(tmp_path):
    (tmp_path / "bad.jsonc").write_text("{}")
    for name in ("bad.jsonc", "none.jsonc"):
        with pytest.raises(MachineError, match=name):
            Machine.load(tmp_path / name)


def test_the_digest_is_of_what_it_says_and_not_of_how_it_is_written():
    def turned(value):
        return {k: turned(v) for k, v in reversed(value.items())} if isinstance(value, dict) else (
            [turned(v) for v in value] if isinstance(value, list) else value)
    one = Machine(base()).digest
    again = json.dumps(turned(base()), indent=3).replace("{", "{ // a comment\n", 1)
    assert again.index('"transitions"') < again.index('"schema"') and Machine(parse(again.encode())).digest == one
    others = [base(version=2), base(id="u"), base(terminal=["a"], transitions=[{**T1, "from": ["b"]}]), base(events=["go", "end"]),
              base(transitions=[T1, {**T2, "when": {**T2["when"], "z": ["p"]}}]), base(transitions=[T1, {**T2, "effects": ["tell"]}]),
              base(transitions=[T1, {**T2, "to": "a"}]), base(facts={**base()["facts"], "w": ["m", "n"]})]
    assert len({one, *(Machine(o).digest for o in others)}) == len(others) + 1


# --- the schema and the reader agree on the form (E2-02, E2-08) -----------------------------------------------------------

def many(prefix, n):
    return [f"{prefix}{i}" for i in range(n)]


def apart(n):
    """``n`` transitions of which no two meet: each is of a state and an event of its own."""
    return {"states": [*many("s", 31), "b"], "events": many("e", 8), "transitions": [
        {"id": f"T{i}", "event": f"e{i // 31}", "from": [f"s{i % 31}"], "when": {}} for i in range(n)]}


def forms():
    """(whether it is of the form, what changes): one thing at a time, in a document that is good."""
    no_name = ("", "A", "1", "_a", "a\n", "\na", "a b", "a-b", "é", "a" * 65, 1, True, None, ["a"], "z" * 5000)
    for bad in no_name:
        yield from ((False, {"states": ["a", "b", bad]}), (False, {"terminal": [bad]}), (False, {"events": ["go", bad]}),
                    (False, {"facts": {"x": [True, False], "y": ["m", bad]}}), (False, only(effects=[bad])), (False, only(event=bad)),
                    (False, only(to=bad)), (False, only(**{"from": [bad]})), (False, only(when={"y": ["m", bad]})) if bad is not True else (
                        False, only(when={"y": []})))
        if isinstance(bad, str):
            yield from ((False, {"facts": {"x": [True, False], bad: ["m", "n"]}}), (False, only(when={bad: ["m"]})))
    for bad in ("", "a\n", "\na", "a b", "1a", ".a", "a/b", "é", "a" * 65, 1, None, ["a"], {}, "z" * 5000):
        yield from ((False, {"id": bad}), (False, only(id=bad)))
    for bad in ([], None, False, True, 0, "", "a", {}, ["a", "a"]):
        yield from ((False, only(effects=bad)), (False, only(**{"from": bad})), (False, {"states": bad}), (False, {"terminal": bad}),
                    (False, {"events": bad}))
        if bad != {}:
            yield from ((False, only(when=bad)), (False, {"facts": bad}))
        yield False, {"transitions": bad}
    for bad in ([], [True, True], ["m", "m"], None, "m", True, 0, {}, [1], [0], [None], [["m"]], [{}]):
        yield False, only(when={"x" if bad == [True, True] else "y": bad})
    for bad in ([], [True], [False, True], [True, True], [1, 0], [1, 2], ["m"], ["m", "m"], [True, "m"], None, "x", True, {}, [None, None]):
        yield False, {"facts": {"x": [True, False], "y": bad}}
    for bad in (0, -1, True, None, "1", 10 ** 9):
        yield False, {"version": bad}
    for bad in ("sawe.machine@9", "sawe.machine@1\n", "", None, 1):
        yield False, {"schema": bad}
    yield from ((False, {"more": 1}), (False, only(run="os.system")), (False, only(**{"unless": {}})))
    for key in base():
        yield False, {key: ...}
    for key in ("id", "event", "from", "when"):
        yield False, only(**{key: ...})
    # What is at each limit, and one more.
    facts = {"x": [True, False]}
    for good, more in ((True, 0), (False, 1)):
        yield from ((good, {"states": ["a", "b", *many("s", 30 + more)]}), (good, {"events": ["go", *many("e", 31 + more)]}),
                    (good, {"facts": {**facts, **{n: ["m", "n"] for n in many("f", 31 + more)}}, **only()}),
                    (good, {"facts": {**facts, "y": many("v", 16 + more)}, **only()}), (good, only(effects=many("e", 8 + more))),
                    (good, apart(128 + more)), (good, {"id": "a" * (64 + more)}), (good, only(id="a" * (64 + more))),
                    (good, {"version": 999_999_999 + more}), (good, {"events": ["go", "a" * (64 + more)], **only()}))
    yield from ((True, {}), (True, {"id": "sawe.a-B_1"}), (True, only(id="S-1.a")), (True, only(when={"x": [True, False]})), (True, only(when={})),
                (True, only(when={"y": ["n", "m"]})), (True, only(to="a")), (True, {"facts": {}, **only(when={})}))


def without(value):
    """``...`` takes the key out."""
    if isinstance(value, dict):
        return {k: without(v) for k, v in value.items() if v is not ...}
    return [without(v) for v in value] if isinstance(value, list) else value


def test_the_schema_and_the_reader_agree_on_the_form():
    seen = {True: 0, False: 0}
    for good, change in forms():
        told = without(base(**change))
        assert FORM.is_valid(told) is good, change
        raw = json.dumps(told).encode()
        if good:
            Machine(parse(raw))
        else:
            with pytest.raises(MachineError) as why:
                Machine(parse(raw))
                pytest.fail(f"it was read: {change!r}")
            assert len(str(why.value)) < 300, change
        seen[good] += 1
    assert seen[True] == 18 and seen[False] > 250


@pytest.mark.parametrize("path", MACHINES, ids=lambda p: p.parts[-3])
def test_each_machine_there_is_has_the_form(path):
    assert list(FORM.iter_errors(parse(path.read_bytes()))) == [] and Machine.load(path).transitions


def test_the_limits_are_the_ones_of_the_specification():
    assert (machine.BYTES, machine.LEVELS) == (64 * 1024, 16)
    assert machine.LIMITS == {"states": 32, "events": 32, "facts": 32, "values": 16, "transitions": 128, "effects": 8}


def test_nothing_of_a_machine_is_kept_from_the_document_that_it_was_made_of():
    told = base()
    m = Machine(told)
    told["transitions"][0]["when"]["x"].append(False)
    told["facts"]["x"].clear()
    assert m.decide("a", "go", {"x": False, "y": "n"}).kind == REFUSED and m.decide("a", "go", {"x": True}).kind == ADMITTED
