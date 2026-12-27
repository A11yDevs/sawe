"""Q2-01 to Q2-07A (SEP-0003): what ``explore`` and ``interleave`` find, and what they do not approve, on small scenes."""
from __future__ import annotations

import collections
import inspect
import json
import os
import subprocess
import sys
import threading
import types
from pathlib import Path
from typing import NamedTuple

import pytest

from sawe import qualification
from sawe.qualification import APPROVED, INCONCLUSIVE, VIOLATED, Report, Stage, digest, explore, interleave

ALWAYS = {"always": lambda s: True}


def graph(steps):
    """``{state: [(event, next state)]}`` as a function."""
    return lambda s: steps.get(s, [])


def counting(up_to):
    return lambda n: [("more", n + 1)] if n < up_to else []


# --- Q2-01 · every state once, and the shortest way ---------------------------------------------------------------------

def test_q2_01_each_state_is_visited_once_the_nearest_first_and_always_in_the_same_order():
    asked = []

    def moves(s):
        asked.append(s)
        return graph({"a": [("x", "b"), ("y", "c")], "b": [("x", "d")], "c": [("x", "d"), ("y", "a")], "d": [("x", "d")]})(s)
    found, states = explore("a", moves, ALWAYS)
    assert states == asked == ["a", "b", "c", "d"]
    assert (found.status, found.violations, found.why) == (APPROVED, (), None)
    assert (found.counts["states"], found.counts["transitions"]) == (4, 6)


def test_q2_01_each_invariant_that_breaks_has_one_of_the_shortest_sequences():
    steps = {"a": [("long", "b"), ("short", "c")], "b": [("on", "d")], "c": [("end", "bad")], "d": [("on", "bad"), ("out", "worse")]}
    found, states = explore("a", graph(steps), {"no bad": lambda s: s != "bad", "no worse": lambda s: s != "worse",
                                                "no a": lambda s: s != "a", "fine": lambda s: True})
    assert found.status == VIOLATED and found.why is None and len(states) == 6
    assert {v["invariant"]: (v["events"], v["state"]) for v in found.violations} == {
        "no a": ((), "a"), "no bad": (("short", "end"), "bad"), "no worse": (("long", "on", "out"), "worse")}


# --- Q2-02 · which states are the same ----------------------------------------------------------------------------------

class Pair(NamedTuple):
    x: object
    y: object


Other = collections.namedtuple("Pair", "x y")  # another class, though it has the same name


@pytest.mark.parametrize("inside", [lambda v: v, lambda v: (v,), lambda v: frozenset({v}), lambda v: Pair((v,), frozenset({(v,)}))],
                         ids=["alone", "in a tuple", "in a set", "deeper"])
def test_q2_02_states_that_python_takes_for_one_are_all_visited(inside):
    values = [inside(v) for v in (False, 0, None, "", True, 1)]
    moves = lambda s: [(str(n), v) for n, v in enumerate(values)] if s == "start" else []  # noqa: E731
    found, states = explore("start", moves, ALWAYS)
    assert found.counts["states"] == len(states) == 7 and list(map(repr, states[1:])) == list(map(repr, values))
    for n, bad in enumerate(values):
        found, _ = explore("start", moves, {"never": lambda s: s is not bad})
        assert found.status == VIOLATED and found.violations[0]["events"] == (str(n),)


def test_q2_02_a_tuple_and_two_classes_with_the_same_values_are_three_states():
    values = [(1, 2), Pair(1, 2), Other(1, 2), frozenset({1, 2})]
    assert values[0] == values[1] == values[2]
    found, states = explore("start", lambda s: [("to", v) for v in values] if s == "start" else [], ALWAYS)
    assert [type(s) for s in states] == [str, tuple, Pair, Other, frozenset]


class Longer(Pair):
    pass


class Text(str):
    pass


@pytest.mark.parametrize("value", [1.0, float("nan"), [1], {"a": 1}, {1}, b"a", object(), Longer(1, 2), Text("a"), ("a", [1])],
                         ids=lambda v: type(v).__name__)
def test_q2_02_what_is_not_a_value_of_a_state_is_refused(value):
    for made in (lambda: explore(value, lambda s: [], ALWAYS), lambda: explore("a", lambda s: [("to", value)], ALWAYS)):
        with pytest.raises(TypeError, match="cannot be in a state"):
            made()


def test_q2_02_a_text_that_is_no_text_is_refused():
    for made in (lambda: explore("\ud800", lambda s: [], ALWAYS), lambda: explore("a", lambda s: [("to", ("\ud800",))], ALWAYS),
                 lambda: explore("a", lambda s: [("\ud800", "a")], ALWAYS), lambda: explore("a", lambda s: [], {"\ud800": bool})):
        with pytest.raises(UnicodeEncodeError):
            made()


# --- Q2-03 · every order ------------------------------------------------------------------------------------------------

def walker(stage, name, many, seen=lambda name: None):
    def act():
        for n in range(many):
            stage.gate(str(n))
            seen(name)
    return act


def scene_of(*, after=lambda: None, **many):
    return lambda stage: ({name: walker(stage, name, n) for name, n in many.items()}, after)


def test_q2_03_every_order_is_run_and_only_once():
    seen = []

    def scene(stage):
        seen.append([])
        return {name: walker(stage, name, n, seen[-1].append) for name, n in (("A", 3), ("B", 4))}, lambda: None
    found = interleave(scene)
    assert (found.status, found.violations, found.why) == (APPROVED, (), None)
    assert (found.counts["orders"], found.counts["steps"]) == (35, 35 * 7)
    assert len(seen) == len(set(map(tuple, seen))) == 35 and {(o.count("A"), o.count("B")) for o in seen} == {(3, 4)}


def test_q2_03_it_looks_after_each_step_and_tells_the_order_that_breaks_it():
    def scene(stage):
        seen = []

        def after():
            assert seen != ["B", "A"], "B came first"
        return {name: walker(stage, name, 1, seen.append) for name in "AB"}, after
    found = interleave(scene)
    assert found.status == VIOLATED and found.counts["orders"] == 2
    [wrong] = found.violations
    assert wrong["order"] == ("B.0", "A.0") and wrong["broken"].startswith("B came first")


# --- Q2-04 · the limits -------------------------------------------------------------------------------------------------

class Clock:
    """Nothing waits: the time is what the test says."""

    def __init__(self, monkeypatch):
        self.now = 1000.0
        monkeypatch.setattr(qualification, "monotonic", lambda: self.now)


def test_q2_04_the_limits_there_are_when_nobody_says():
    assert explore("a", lambda s: [], ALWAYS)[0].counts["limits"] == {
        "states": 100_000, "transitions": 1_000_000, "events": 50, "seconds": 120}
    assert interleave(scene_of(A=1)).counts["limits"] == {"orders": 5_000, "step": 30, "seconds": 120}


@pytest.mark.parametrize("name, enough, why", [
    ("states", 11, "more than 10 states"), ("transitions", 10, "more than 9 transitions"), ("events", 10, "more than 9 events")])
def test_q2_04_a_limit_of_the_search_is_no_approval(name, enough, why):
    assert explore(0, counting(10), ALWAYS, **{name: enough})[0].status == APPROVED
    found, _ = explore(0, counting(10), ALWAYS, **{name: enough - 1})
    assert (found.status, found.why, found.identity) == (INCONCLUSIVE, why, None)
    found, _ = explore(0, counting(10), {"not 2": lambda n: n != 2}, **{name: enough - 1})  # what was found is not lost
    assert (found.status, found.why, found.identity) == (VIOLATED, why, None)
    assert found.violations == ({"invariant": "not 2", "events": ("more", "more"), "state": 2},)


def test_q2_04_a_search_without_end_ends():
    def always_more(n):
        while True:
            yield "again", n
    assert explore(0, always_more, ALWAYS, transitions=100)[0].why == "more than 100 transitions"
    assert explore(0, lambda n: [("more", n + 1)], ALWAYS)[0].why == "more than 50 events"


@pytest.mark.parametrize("slow", ["the moves", "a move that is the last", "the invariants"])
def test_q2_04_the_time_of_the_search_is_a_limit_too(monkeypatch, slow):
    clock = Clock(monkeypatch)

    def moves(n):
        clock.now += {"the moves": 6, "a move that is the last": 11 * (n == 3)}.get(slow, 0)
        return counting(3)(n)

    def holds(n):
        clock.now += 6 * (slow == "the invariants")
        return n != 1
    found, _ = explore(0, moves, {"not 1": holds}, seconds=10)
    assert (found.status, found.why, len(found.violations)) == (VIOLATED, "more than 10 seconds", 1)
    clock.now = 1000.0
    assert explore(0, moves, {"any": lambda n: holds(n) or True}, seconds=10)[0].status == INCONCLUSIVE
    assert explore(0, moves, {"any": lambda n: holds(n) or True}, seconds=100)[0].status == APPROVED


def test_q2_04_a_limit_of_the_orders_is_no_approval():
    assert interleave(scene_of(A=3, B=4), orders=35).status == APPROVED
    found = interleave(scene_of(A=3, B=4), orders=34)
    assert (found.status, found.why, found.counts["orders"]) == (INCONCLUSIVE, "more than 34 orders", 34)


def test_q2_04_the_time_of_all_the_orders_is_a_limit_and_what_was_found_is_not_lost(monkeypatch):
    clock = Clock(monkeypatch)

    def scene(broken):
        def made(stage):
            def act():
                stage.gate("slow")
                clock.now += 6

            def after():
                assert not broken or clock.now < 1010, "late"
            return {"A": act}, after
        return made
    assert interleave(scene(False), seconds=10).status == APPROVED
    found = interleave(scene(False), seconds=5)
    assert (found.status, found.why) == (INCONCLUSIVE, "more than 5 seconds")
    clock.now = 1005.0
    found = interleave(scene(True), seconds=5)
    assert (found.status, found.why, len(found.violations)) == (VIOLATED, "more than 5 seconds", 1)


def test_q2_04_a_step_that_does_not_end_is_no_approval():
    free, here = threading.Event(), []

    def scene(stage):
        def act():
            here.append(threading.current_thread())
            stage.gate("one")
            free.wait()
            stage.gate("two")
        return {"A": act, "B": walker(stage, "B", 1)}, lambda: None
    found = interleave(scene, step=0.05)
    assert (found.status, found.why) == (INCONCLUSIVE, "A did not end its step in time; an actor did not end")
    free.set()
    here[0].join(10)
    assert not here[0].is_alive()  # at its next gate it leaves


# --- Q2-05 · what is no approval, and what is no violation ----------------------------------------------------------------

def test_q2_05_without_invariants_nothing_is_approved_and_the_states_are_told():
    found, states = explore(0, counting(3), {})
    assert (found.status, found.why, states) == (INCONCLUSIVE, "no invariant", [0, 1, 2, 3])


def raising(stage, error, *, gate=True):
    def act():
        if gate:
            stage.gate("one")
        raise error
    return act


@pytest.mark.parametrize("scene, why", [
    (lambda stage: ({}, lambda: None), "no actor"),
    (lambda stage: ({"A": walker(stage, "A", 1)}, None), "nothing looks after each step"),
    (lambda stage: ({"A": walker(stage, "A", 1), "B": lambda: None}, lambda: None), "B took no step"),
    (lambda stage: ({"A": raising(stage, OSError("disk")), "B": walker(stage, "B", 1)}, lambda: None), "A: OSError: disk"),
    (lambda stage: ({"A": raising(stage, OSError("disk"), gate=False)}, lambda: None), "A: OSError: disk"),
    (lambda stage: ({"A": raising(stage, SystemExit(1))}, lambda: None), "A: SystemExit: 1"),
    (lambda stage: ({"A": lambda: stage.gate(1)}, lambda: None), "A: TypeError: a step is a text"),
    (lambda stage: ({"A": walker(stage, "A", 1)}, lambda: 1 / 0), "ZeroDivisionError"),
    (lambda stage: raising(stage, OSError("disk"))(), "the scene: OSError: disk"),
    (lambda stage: raising(stage, AssertionError("not ready"))(), "the scene: AssertionError: not ready")],
    ids=["no actor", "nobody looks", "an idle actor", "an error of an actor", "before its first step", "an exit", "a step without a name",
         "an error of who looks", "an error of the scene", "a scene that is not ready"])
def test_q2_05_nothing_tried_and_a_broken_harness_are_neither_an_approval_nor_a_violation(scene, why):
    found = interleave(scene)
    assert found.status == INCONCLUSIVE and not found.violations and why in found.why


async def awaited():
    raise AssertionError("it never runs")


def generated():
    raise AssertionError("it never runs")
    yield


ANSWERS = pytest.mark.parametrize("answer, name", [
    (lambda: False, "bool"), (lambda: True, "bool"), (lambda: 0, "int"), (awaited, "coroutine"), (generated, "generator")],
    ids=["false", "true", "0", "a coroutine", "a generator"])


def kept(answer, said):
    """The same, and what it answered is kept, to be closed: nobody else runs it."""
    def answers():
        said.append(answer())
        return said[-1]
    return answers


def closed(said):
    assert len(said) == 1
    for one in said:
        if hasattr(one, "close"):
            one.close()


@ANSWERS
def test_r129_01_whoever_looks_and_answers_did_not_say_that_it_holds(answer, name):
    said = []
    found = interleave(lambda stage: ({"A": walker(stage, "A", 1)}, kept(answer, said)))
    closed(said)
    assert (found.status, found.violations) == (INCONCLUSIVE, ())
    assert found.why == f"what looks after each step answered with {name}, and it answers nothing"


@ANSWERS
def test_r129_01_an_actor_that_answers_did_not_do_all_that_it_does(answer, name):
    said = []

    def scene(stage):
        def act():
            stage.gate("one")
            return kept(answer, said)()
        return {"A": act, "B": walker(stage, "B", 1)}, lambda: None
    found = interleave(scene)
    closed(said)
    assert (found.status, found.violations) == (INCONCLUSIVE, ())
    assert found.why == f"A: TypeError: it answered with {name}, and an actor answers nothing"


def test_q2c_06_a_coroutine_that_was_answered_is_closed():
    looks, acts = awaited(), awaited()
    of_who_looks = interleave(lambda stage: ({"A": walker(stage, "A", 1)}, lambda: looks))

    def scene(stage):
        def act():
            stage.gate("one")
            return acts
        return {"A": act}, lambda: None
    of_an_actor = interleave(scene)
    assert [inspect.getcoroutinestate(one) for one in (looks, acts)] == [inspect.CORO_CLOSED] * 2
    assert of_who_looks.status == of_an_actor.status == INCONCLUSIVE


def test_q2c_06_a_coroutine_that_does_not_let_itself_be_closed_changes_no_verdict():
    @types.coroutine
    def once():
        yield

    async def refuses():
        try:
            await once()
        except GeneratorExit:
            raise AssertionError("not of the scene")
    begun = refuses()
    begun.send(None)
    found = interleave(lambda stage: ({"A": walker(stage, "A", 1)}, lambda: begun))
    assert (found.status, found.violations) == (INCONCLUSIVE, ()) and "answered with coroutine" in found.why


@pytest.mark.parametrize("gate, order", [(True, ("A.one",)), (False, ())])
def test_q2_05_an_actor_that_says_it_does_not_hold_is_a_violation_with_its_order(gate, order):
    found = interleave(lambda stage: ({"A": raising(stage, AssertionError("twice \ud800"), gate=gate), "B": walker(stage, "B", 1)}, lambda: None))
    assert (found.status, found.why, found.violations) == (VIOLATED, None, ({"order": order, "broken": "twice \\ud800"},))


@pytest.mark.parametrize("second", [{"A": 2, "C": 2}, {"A": 2}, {"A": 1, "B": 2}])
def test_q2_05_a_scene_that_is_not_always_the_same_is_no_approval(second):
    turn = iter([{"A": 2, "B": 2}] + [second] * 9)
    found = interleave(lambda stage: scene_of(**next(turn))(stage))
    assert found.status == INCONCLUSIVE and "not always the same" in found.why


def test_q2_05_a_step_with_another_name_is_another_scene():
    turn = iter(range(9))

    def scene(stage):
        name = str(next(turn))
        return {"A": lambda: stage.gate(name), "B": walker(stage, "B", 1)}, lambda: None
    assert "not always the same" in interleave(scene).why


def test_q2_05_whatever_the_search_calls_and_fails_is_an_error():
    def fails(*_):
        raise AssertionError("mine")
    for made in (lambda: explore(0, fails, ALWAYS), lambda: explore(0, counting(1), {"x": fails})):
        with pytest.raises(AssertionError, match="mine"):
            made()


# --- Q2-06 · what is not of the form ------------------------------------------------------------------------------------

ODD = [float("nan"), float("inf"), True, None, "9", {}, [], (), 0, -1]


@pytest.mark.parametrize("value", [*ODD, 1.5], ids=repr)
def test_q2_06_a_limit_that_counts_nothing_is_refused(value):
    for name in ("states", "transitions", "events"):
        with pytest.raises(ValueError, match=name):
            explore(0, counting(1), ALWAYS, **{name: value})
    with pytest.raises(ValueError, match="orders"):
        interleave(scene_of(A=1), orders=value)


@pytest.mark.parametrize("value", [*ODD, 10 ** 400], ids=lambda v: repr(v)[:9])
def test_q2_06_a_time_without_end_is_refused(value):
    with pytest.raises(ValueError, match="seconds"):
        explore(0, counting(1), ALWAYS, seconds=value)
    for name in ("step", "seconds"):
        with pytest.raises(ValueError, match=name):
            interleave(scene_of(A=1), **{name: value})


@pytest.mark.parametrize("given", [
    None, 1, True, float("nan"), "ab", b"ab", {"go": 1}, {("go", 1)}, frozenset({("go", 1)}), ("go", 1), ["go"], [("go",)],
    [("go", 1, 2)], [()], [None], [{"go": 1, "to": 2}], [(1, "go")], [(None, 1)], [Pair("go", 1)]], ids=repr)
def test_q2_06_what_is_not_a_list_of_events_and_states_is_refused(given):
    with pytest.raises(TypeError):
        explore(0, lambda s: given, ALWAYS)


@pytest.mark.parametrize("said", [None, 0, 1, "", "yes", float("nan"), [], {}, ()], ids=repr)
def test_q2_06_an_invariant_answers_true_or_false(said):
    with pytest.raises(TypeError, match="true or false"):
        explore(0, counting(1), {"x": lambda s: said})


@pytest.mark.parametrize("odd", [None, True, float("nan"), 1, "ab", ["ab"], (), [], {1: bool}, {None: bool}, {"x": None}, {"x": True}], ids=repr)
def test_q2_06_what_is_not_an_object_of_functions_is_refused(odd):
    with pytest.raises(TypeError):
        explore(0, counting(1), odd)
    with pytest.raises(TypeError):
        interleave(lambda stage: (odd, lambda: None))


@pytest.mark.parametrize("odd", [None, True, float("nan"), 1, "ab", {}, [], ()], ids=repr)
def test_q2_06_what_is_not_a_function_or_a_scene_is_refused(odd):
    for made in (lambda: explore(0, odd, ALWAYS), lambda: interleave(odd), lambda: interleave(lambda stage: odd)):
        with pytest.raises(TypeError):
            made()
    if odd is not None:  # that nobody looks is Q2-05
        with pytest.raises(TypeError):
            interleave(lambda stage: ({"A": walker(stage, "A", 1)}, odd))


# --- Q2-07 · nobody is left, and the identity ---------------------------------------------------------------------------

@pytest.mark.parametrize("end", ["the end", "a violation", "an error", "another scene"])
def test_q2_07_nobody_is_left_waiting_and_whoever_leaves_does_nothing_more(end):
    before, stages, opened = threading.active_count(), [], []

    def scene(stage):
        stages.append(stage)
        taken = []

        def act(name):
            for n in range(3):
                try:
                    stage.gate(str(n))
                except Exception:  # what the real one does with an error of its own does not keep it here
                    pass
                opened.append((len(stages), name))
                taken.append(name)

        def after():
            if taken == ["A", "B"]:
                assert end != "a violation"
                if end == "an error":
                    raise OSError
        names = "AC" if end == "another scene" and len(stages) > 1 else "AB"
        return {name: lambda name=name: act(name) for name in names}, after
    found = interleave(scene)
    assert found.status == {"the end": APPROVED, "a violation": VIOLATED}.get(end, INCONCLUSIVE)
    assert threading.active_count() == before and len(opened) == found.counts["steps"]


def test_q2_07_an_actor_that_does_not_leave_is_no_approval():
    free, here = threading.Event(), []

    def scene(stage):
        def act():
            here.append(threading.current_thread())
            try:
                stage.gate("one")
                stage.gate("two")
            except BaseException:
                free.wait()
        return {"A": act}, lambda: 1 / 0
    found = interleave(scene, step=0.05)
    assert found.status == INCONCLUSIVE and found.why.endswith("; an actor did not end")
    free.set()
    here[0].join(10)
    assert not here[0].is_alive()


@pytest.mark.parametrize("wrong, status, why", [
    (ZeroDivisionError("x"), INCONCLUSIVE, "what looks after each step: ZeroDivisionError: x"), (AssertionError("x"), VIOLATED, None)],
    ids=["an error", "a violation"])
def test_q2c_06_the_wait_for_whoever_leaves_is_not_the_time_of_the_orders(monkeypatch, wrong, status, why):
    clock = Clock(monkeypatch)

    def scene(late):
        def made(stage):
            def act():
                try:
                    stage.gate("one")
                    stage.gate("two")
                except BaseException:
                    clock.now += 6  # it takes long to leave

            def after():
                clock.now += 6 * late
                raise wrong
            return {"A": act}, after
        return made
    found = interleave(scene(False), seconds=5)
    assert (found.status, found.why) == (status, why)
    found = interleave(scene(True), seconds=5)  # the time was over before that wait: it is still told
    assert (found.status, found.why) == (status, "; ".join(filter(None, [why, "more than 5 seconds"])))


def test_q2_07_the_identity_is_of_the_graph_the_names_and_the_limits_that_count():
    steps = {"a": [("x", "b"), ("y", "c")], "b": [("x", "c")]}

    def identity(initial="a", steps=steps, invariants=ALWAYS, **limits):
        return explore(initial, graph(steps), invariants, **limits)[0].identity
    same = identity()
    assert len(same) == 64 and same == identity(invariants={"always": lambda s: s != "z"}, seconds=9)  # and not of their code
    others = [identity("b"), identity(steps={**steps, "b": [("z", "c")]}), identity(steps={**steps, "b": [("x", "a")]}),
              identity(steps={**steps, "a": steps["a"][::-1]}), identity(steps={**steps, "c": [("x", "c")]}), identity(steps={"a": steps["a"]}),
              identity(invariants={"other": bool}), identity(invariants={**ALWAYS, "other": bool}), identity(invariants={}),
              identity(states=9), identity(transitions=9), identity(events=9)]
    assert None not in others and len({same, *others}) == len(others) + 1
    assert identity(invariants={"never": lambda s: False}) is not None  # it was found broken, and searched to the end


# --- Q2-07A · how a state is written --------------------------------------------------------------------------------------

def test_q2_07a_a_violation_says_the_state_and_its_types():
    bad = Pair(frozenset({"b", "a", 0, None, (1, True)}), (Pair(0, "x"), False, ()))
    found, states = explore("start", lambda s: [("go", bad)] if s == "start" else [], {"never": lambda s: s == "start"})
    assert found.violations[0]["state"] == {"class": "Pair", "tuple": (
        {"set": ("a", "b", 0, None, {"tuple": (1, True)})},
        {"tuple": ({"class": "Pair", "tuple": (0, "x")}, False, {"tuple": ()})})}
    assert states[1] is bad  # the ones that are answered are the ones there were


def test_q2_07a_what_differs_only_in_a_type_has_another_identity():
    values = [False, 0, (0,), frozenset({0}), Pair(0, 0), (0, 0), "0", None]
    assert len({explore(v, lambda s: [], ALWAYS)[0].identity for v in values}) == len(values)
    twice = [explore("start", lambda s: [("x", Pair(0, 0)), ("y", last)] if s == "start" else [], ALWAYS)[0].identity
             for last in (Pair(0, 0), Other(0, 0))]
    assert twice[0] != twice[1]  # two states or one, though they are written the same


def test_q2_07a_the_identity_is_the_same_in_another_process():
    code = """
from typing import NamedTuple
from sawe.qualification import explore
class State(NamedTuple):
    names: frozenset
    more: tuple = ()
def moves(s):
    return [] if len(s.names) > 2 else [(n, State(s.names | {n}, (frozenset({n, "x", "y", "z"}),))) for n in ("one", "two", "three", "four")]
found, _ = explore(State(frozenset()), moves, {"few": lambda s: len(s.names) < 3})
import json
print(json.dumps([found.identity, found.violations[0]["events"], found.violations[0]["state"]["tuple"][0]["set"], list(frozenset("abcdefgh"))]))
"""
    src = str(Path(qualification.__file__).parents[2])
    told = [json.loads(subprocess.run([sys.executable, "-c", code], env={**os.environ, "PYTHONPATH": src, "PYTHONHASHSEED": seed},
                                      check=True, capture_output=True, text=True).stdout) for seed in ("1", "2")]
    assert told[0][:3] == told[1][:3] and told[0][3] != told[1][3]  # and the sets were in another order


def test_q2_07a_neither_the_result_nor_the_digest_takes_a_state_as_it_is():
    for value in (frozenset({1}), {"state": frozenset()}):
        with pytest.raises(TypeError):
            digest(value)
        with pytest.raises(TypeError):
            Report(VIOLATED, {}, [{"state": value}])
    assert isinstance(Stage(), Stage)
