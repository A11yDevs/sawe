"""What two actors and one rival may do to one operation of the kernel (SEP-0003, Q2-08): its generation, its attempts, its
calls and its resource. It is written from IQ-01 to IQ-08 of the SEP, and not from ``Journal``: ``test_kernel_steps`` and
``test_kernel_orders`` are what put the two next to each other. Each event is one transaction, or one reading.

``moves(guards)`` without one of ``GUARDS`` is the model without that check: what it was for has to be found broken."""
from __future__ import annotations

from typing import Any, Callable, Iterable, Mapping, NamedTuple

BEGUN = ("started", "uncertain")  # an attempt that may have had its effect
HOLDS = ("intended", "submitted", "uncertain")  # an operation that keeps its resource
GUARDS = frozenset({
    "begin_generation", "begin_attempt", "begin_resource", "release_generation", "release_attempt", "reopen_attempt",
    "reopen_resource", "reserve_resource", "revision", "last_attempt", "receipt", "one_call", "another_if_unsent"})


class Actor(NamedTuple):
    at: str = "idle"  # idle, held (it is checking), closing, started, reader (a person who decides), caller
    generation: int = 0  # the one it reserved, reopened or took
    mine: int = -1  # its attempt, or its call: never the last one there is
    fresh: bool = False  # nothing was recorded of the operation since it read it: all that a revision says


class State(NamedTuple):
    operation: str | None = None
    generation: int = 0
    attempts: tuple[str, ...] = ()
    calls: tuple[str, ...] = ()
    rival: bool = False  # another operation holds the resource
    actors: tuple[Actor, ...] = (Actor(), Actor())
    broken: frozenset[str] = frozenset()  # what a step did that must not be done, for the invariants of a step


PROJECTED = State._fields[:5]  # what the file of the journal has


def projected(s: State) -> tuple[Any, ...]:
    return s[:len(PROJECTED)]


def moves(guards: frozenset[str] = GUARDS, generations: int = 3, calls: int = 2) -> Callable[[State], Iterable[tuple[str, State]]]:
    def of(s: State) -> Iterable[tuple[str, State]]:
        for n in range(len(s.actors)):
            yield from _actor(s, n, guards, generations, calls)
        if s.rival:
            yield "R.end", s._replace(rival=False)
        elif s.operation in HOLDS:
            yield "R.reserve_refused", s
            yield "R.adopt", s._replace(rival=True)  # it already happened: it is recorded, and not refused
        else:
            yield "R.reserve", s._replace(rival=True)
    return of


def _actor(s: State, n: int, guards: frozenset[str], generations: int, calls: int) -> Iterable[tuple[str, State]]:
    a, last = s.actors[n], len(s.attempts) - 1
    begun = bool(s.attempts) and s.attempts[-1] in BEGUN
    old = a.generation != s.generation

    def to(event: str, who: Actor = Actor(), *, wrote: bool = True, breaks: Mapping[str, bool] | None = None, **change: Any):
        """``breaks``: {what must not be done: whether this step does it}."""
        actors = [who if i == n else b._replace(fresh=b.fresh and not wrote) for i, b in enumerate(s.actors)]
        done = {name for name, so in (breaks or {}).items() if so}
        return f"{'AB'[n]}.{event}", s._replace(actors=tuple(actors), broken=s.broken | done, **change)

    def now(items: tuple[str, ...], value: str) -> tuple[str, ...]:
        return (*items[:a.mine], value, *items[a.mine + 1:])
    if a.at == "idle" and s.operation is None:
        if s.rival and "reserve_resource" in guards:
            yield to("reserve_refused", wrote=False)
        else:
            yield to("reserve", Actor("held", 1), operation="intended", generation=1, breaks={TAKEN: s.rival})
    elif a.at == "idle":
        if s.operation == "intended":
            yield to("take", Actor("held", s.generation), wrote=False)
            if not begun:
                yield to("close", operation="not_committed")
        if s.operation == "uncertain":
            yield to("read", Actor("reader", mine=last, fresh=True), wrote=False)
        yield to("observe")  # it changes the revision, and nothing else (CQ-06)
        if s.operation == "not_committed" and s.generation < generations and not (
                "reopen_attempt" in guards and "started" in s.attempts):
            if s.rival and "reopen_resource" in guards:
                yield to("reopen_refused", wrote=False)
            else:
                yield to("reopen", Actor("held", s.generation + 1), operation="intended", generation=s.generation + 1,
                         breaks={TAKEN: s.rival})
        if s.operation == "submitted":
            yield to("complete", operation="worker_completed")
        if s.operation in ("submitted", "worker_completed"):
            if "one_call" in guards and any(c != "unsent" or "another_if_unsent" not in guards for c in s.calls):
                yield to("call_known", wrote=False)
            elif len(s.calls) < calls:
                yield to("call", Actor("caller", mine=len(s.calls)), calls=(*s.calls, "begun"))
    elif a.at == "held":
        yield to("refuse", a._replace(at="closing"), wrote=False)
        if (s.operation != "intended" or ("begin_attempt" in guards and begun) or ("begin_generation" in guards and old)
                or ("begin_resource" in guards and s.rival)):
            yield to("begin_refused", a._replace(at="closing"), wrote=False)
        else:
            yield to("begin", Actor("started", a.generation, last + 1), attempts=(*s.attempts, "started"),
                     breaks={BEGINS: old, TAKEN: s.rival})
    elif a.at == "closing":
        if s.operation != "intended" or ("release_attempt" in guards and begun) or ("release_generation" in guards and old):
            yield to("release_refused", wrote=False)
        else:
            yield to("release", operation="not_committed", breaks={RELEASES: old})
    elif a.at == "started" and s.operation == "intended":
        for outcome in ("submitted", "not_committed", "uncertain"):
            lost = outcome == "uncertain" and "receipt" not in guards  # a doubt told as a success
            yield to(outcome, operation="submitted" if lost else outcome, attempts=now(s.attempts, outcome), breaks={OUTCOME: old})
    elif a.at == "reader":
        for event, operation, attempt in (("settle", "not_committed", "not_committed"), ("give_up", "abandoned", "uncertain"),
                                          ("recover", "submitted", "submitted")):
            if s.operation != "uncertain" or ("revision" in guards and not a.fresh) or ("last_attempt" in guards and a.mine != last):
                yield to(event + "_refused", wrote=False)
            else:
                yield to(event, operation=operation, attempts=now(s.attempts, attempt),
                         breaks={STALE: not a.fresh, ANOTHER: a.mine != last})
    elif a.at == "caller":
        for outcome in ("answered", "doubt", "unsent"):
            yield to("call_" + outcome, calls=now(s.calls, outcome))


# What a step must not do, and what must not be so in any state.
ANOTHER = "IQ-01 a decision is of the last attempt"
BEGINS = "IQ-03 an attempt is of the generation it was checked for"
RELEASES = "IQ-03 a reservation is closed only by whoever has its generation"
OUTCOME = "IQ-03 an outcome is recorded in the generation of its attempt"
TAKEN = "IQ-04 what another one holds is not taken"
STALE = "IQ-05 nothing was recorded between the reading and the decision"
TWICE = "IQ-02 no second effect while one may have happened"
CLOSED = "IQ-04 what may have begun is not closed"
UNPROVEN = "IQ-07 no success without a receipt"
CALLS = "IQ-08 one call that may have been sent"
INVARIANTS: dict[str, Callable[[State], bool]] = {
    **{name: lambda s, name=name: name not in s.broken for name in (ANOTHER, BEGINS, RELEASES, OUTCOME, TAKEN, STALE)},
    TWICE: lambda s: sum(a in (*BEGUN, "submitted") for a in s.attempts) <= 1,
    CLOSED: lambda s: not (s.operation == "not_committed" and any(a in BEGUN for a in s.attempts)),
    UNPROVEN: lambda s: s.operation not in ("submitted", "worker_completed") or "submitted" in s.attempts,
    CALLS: lambda s: sum(c != "unsent" for c in s.calls) <= 1}
