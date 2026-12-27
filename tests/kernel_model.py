"""A state of ``formal/Kernel.tla`` in Python, what of it the file of the journal has, and the invariants that are asked of
what the real one has (SEP-0003). What may happen is said only by the model in TLA+: no transition is written here.
``test_kernel_formal`` puts each invariant next to the one that TLC checks."""
from __future__ import annotations

from typing import Any, Callable, NamedTuple

BEGUN = ("started", "uncertain")  # an attempt that may have had its effect
HOLDS = ("intended", "submitted", "uncertain")  # an operation that keeps its resource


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
