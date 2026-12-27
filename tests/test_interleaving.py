"""Q2-03 to Q2-07 and Q2C-06 (SEP-0003): what ``interleave`` finds, and what it does not approve, on small scenes."""
from __future__ import annotations

import inspect
import threading
import types

import pytest

from sawe import qualification
from sawe.qualification import APPROVED, INCONCLUSIVE, VIOLATED, interleave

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
    assert interleave(scene_of(A=1)).counts["limits"] == {"orders": 5_000, "step": 30, "seconds": 120}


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


# --- Q2-06 · what is not of the form ------------------------------------------------------------------------------------

ODD = [float("nan"), float("inf"), True, None, "9", {}, [], (), 0, -1]


@pytest.mark.parametrize("value", [*ODD, 1.5], ids=repr)
def test_q2_06_a_limit_that_counts_nothing_is_refused(value):
    with pytest.raises(ValueError, match="orders"):
        interleave(scene_of(A=1), orders=value)


@pytest.mark.parametrize("value", [*ODD, 10 ** 400], ids=lambda v: repr(v)[:9])
def test_q2_06_a_time_without_end_is_refused(value):
    for name in ("step", "seconds"):
        with pytest.raises(ValueError, match=name):
            interleave(scene_of(A=1), **{name: value})


@pytest.mark.parametrize("odd", [None, True, float("nan"), 1, "ab", ["ab"], (), [], {1: bool}, {None: bool}, {"x": None}, {"x": True}], ids=repr)
def test_q2_06_what_is_not_an_object_of_functions_is_refused(odd):
    with pytest.raises(TypeError):
        interleave(lambda stage: (odd, lambda: None))


@pytest.mark.parametrize("odd", [None, True, float("nan"), 1, "ab", {}, [], ()], ids=repr)
def test_q2_06_what_is_not_a_function_or_a_scene_is_refused(odd):
    for made in (lambda: interleave(odd), lambda: interleave(lambda stage: odd)):
        with pytest.raises(TypeError):
            made()
    if odd is not None:  # that nobody looks is Q2-05
        with pytest.raises(TypeError):
            interleave(lambda stage: ({"A": walker(stage, "A", 1)}, odd))


# --- Q2-07 · nobody is left ----------------------------------------------------------------------------------------------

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
