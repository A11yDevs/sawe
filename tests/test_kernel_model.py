"""Q2-08, Q2-09 and Q2-14 (SEP-0003): the model of ``kernel_model`` keeps IQ-01 to IQ-05, IQ-07 and IQ-08, each of its
guards is needed, and what has to be possible is."""
from __future__ import annotations

from functools import cache

import pytest

import kernel_model as M
from sawe.qualification import APPROVED, VIOLATED, explore


@cache
def explored(out=frozenset()):
    return explore(M.State(), M.moves(M.GUARDS - out), M.INVARIANTS)


def broken(*out):
    return {v["invariant"]: " ".join(v["events"]) for v in explored(frozenset(out))[0].violations}


def test_q2_08_the_model_keeps_its_invariants():
    found, states = explored()
    assert found.status == APPROVED and not found.violations
    assert (found.counts["states"], found.counts["transitions"]) == (4144, 22966)
    assert max(s.generation for s in states) == 3 and max(len(s.calls) for s in states) == 2


NEEDED = {  # guard -> what breaks without it, and the first of the shortest ways
    "begin_generation": (M.BEGINS, "A.reserve B.close B.reopen A.begin"),
    "release_generation": (M.RELEASES, "A.reserve A.refuse B.close B.reopen A.release"),
    "release_attempt": (M.CLOSED, "A.reserve A.refuse B.take B.begin A.release"),
    "begin_attempt": (M.TWICE, "A.reserve A.begin B.take B.begin"),
    "begin_resource": (M.TAKEN, "A.reserve R.adopt A.begin"),
    "reopen_resource": (M.TAKEN, "A.reserve B.close R.reserve B.reopen"),
    "reserve_resource": (M.TAKEN, "R.reserve A.reserve"),
    "revision": (M.STALE, "A.reserve A.begin A.uncertain A.read B.observe A.settle"),
    "receipt": (M.UNPROVEN, "A.reserve A.begin A.uncertain"),
    "one_call": (M.CALLS, "A.reserve A.begin A.submitted A.call B.call")}
SECOND = {  # guard -> the first one, and what breaks only without both
    "last_attempt": ("revision", M.ANOTHER), "reopen_attempt": ("release_attempt", M.OUTCOME)}


@pytest.mark.parametrize("guard", NEEDED)
def test_q2_08_without_a_guard_the_way_that_breaks_it_is_found(guard):
    invariant, way = NEEDED[guard]
    assert explored(frozenset({guard}))[0].status == VIOLATED
    assert broken(guard)[invariant] == way


@pytest.mark.parametrize("guard", SECOND)
def test_q2_08_a_second_guard_is_needed_when_the_first_one_is_not_there(guard):
    first, invariant = SECOND[guard]
    assert not broken(guard) and invariant not in broken(first)
    assert invariant in broken(first, guard)


def test_q2_08_every_guard_has_its_test():
    """``another_if_unsent`` only keeps out what is admissible, so no invariant sees it: Q2-09 does."""
    assert NEEDED.keys() | SECOND.keys() | {"another_if_unsent"} == M.GUARDS and not broken("another_if_unsent")


POSSIBLE = {
    "an attempt begins in the last generation": lambda s: s.generation == 3 and s.attempts[-1:] == ("started",),
    "its receipt is recorded": lambda s: s.generation == 3 and s.operation == "submitted",
    "another call after one that was not sent": lambda s: s.calls == ("unsent", "answered")}


def recovers(states):
    """What a person gets to by recovering the receipt of an attempt that was uncertain."""
    known = set(states)
    return [after for s in states if s.operation == "uncertain" for event, after in M.moves()(s)
            if event.endswith(".recover") and after in known and after.operation == after.attempts[-1] == "submitted"]


def test_q2_09_what_has_to_be_possible_is():
    states = explored()[1]
    assert [name for name, so in POSSIBLE.items() if not any(map(so, states))] == [] and recovers(states)


def test_q2_09_a_model_that_refuses_what_is_admissible_is_not_whole():
    states = explored(frozenset({"another_if_unsent"}))[1]
    assert [name for name, so in POSSIBLE.items() if not any(map(so, states))] == ["another call after one that was not sent"]
    nothing = explore(M.State(), lambda s: [], M.INVARIANTS)  # it breaks nothing, and does nothing
    assert nothing[0].status == APPROVED and not any(so(s) for so in POSSIBLE.values() for s in nothing[1]) and not recovers(nothing[1])


def test_q2_14_a_domain_that_repeats_an_uncertain_attempt_is_found():
    """MQ-13, IQ-10: a domain may add an event of its own, and what the kernel guarantees is asked of it all the same."""
    def with_a_domain(s):
        yield from M.moves()(s)
        if s.operation == "uncertain":
            yield "D.retry", s._replace(operation="intended", attempts=(*s.attempts, "started"))
    found, _ = explore(M.State(), with_a_domain, M.INVARIANTS)
    assert found.status == VIOLATED
    assert {v["invariant"]: v["events"] for v in found.violations}[M.TWICE] == ("A.reserve", "A.begin", "A.uncertain", "D.retry")
