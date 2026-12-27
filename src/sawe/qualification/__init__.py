"""Whether what was decided holds (SEP-0003). Experimental: nothing that runs imports it.

``Table`` says what is expected of every combination of a few finite dimensions. ``compare`` puts what is expected next
to what was observed. ``explore`` goes through every state that a model may get to, and ``interleave`` through every order
of the steps of real actors. None of them authorizes or starts anything. What was not looked at whole is
``inconclusive``, which is no approval.
"""
from __future__ import annotations

import inspect
import itertools
import json
import math
import threading
from collections.abc import Set
from contextlib import suppress
from dataclasses import dataclass, field
from hashlib import sha256
from time import monotonic
from types import MappingProxyType
from typing import Any, Callable, Iterable, Mapping, Sequence

__all__ = ["APPROVED", "INCONCLUSIVE", "VIOLATED", "Report", "Stage", "Table", "compare", "digest", "explore", "interleave"]

APPROVED, VIOLATED, INCONCLUSIVE = "approved", "violated", "inconclusive"


def _kept(value: Any) -> Any:
    """The same, copied whole, and that nobody changes any more. What cannot be kept so is refused."""
    if isinstance(value, Mapping):
        if not all(isinstance(k, str) for k in value):  # as JSON, 1 and "1" would be the same key
            raise TypeError("a key that is not a text")
        return MappingProxyType({_kept(k): _kept(v) for k, v in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(map(_kept, value))
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError(f"{value} is no value of JSON")
    if isinstance(value, str):
        value.encode()  # half of a surrogate pair is no text: an error
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    raise TypeError(f"{type(value).__name__} is no value of a table nor of a case")


_encoded = json.JSONEncoder(sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False, default=dict).encode


def _said(value: Any) -> str:
    """As JSON, where ``false`` is not 0: in Python they are equal. Of what was kept, so ``dict`` is only of a mapping."""
    return _encoded(value)


def digest(value: Any) -> str:
    return sha256(_said(_kept(value)).encode()).hexdigest()


@dataclass(frozen=True)
class Report:
    status: str
    counts: Mapping[str, Any]
    violations: Sequence[Mapping[str, Any]] = ()
    why: str | None = None  # of an inconclusive one
    identity: str | None = None  # of the table, or of the graph

    def __post_init__(self) -> None:
        for name in ("counts", "violations"):
            object.__setattr__(self, name, _kept(getattr(self, name)))


def _lists(value: Any, what: str) -> Mapping[str, Sequence[Any]]:
    """``{dimension: [values]}``, of what was kept. A text is no list of its letters."""
    if not isinstance(value, Mapping) or not all(isinstance(values, tuple) for values in value.values()):
        raise TypeError(f"{what} is not a list of values for each dimension")
    return value


@dataclass(frozen=True)
class Table:
    """Rows ``{"id", "when": {dimension: [values]}, ...}`` over ``dims``. Each combination is of exactly one row or, with
    ``first``, of the first one that has it. What it is given is copied: what it decides and its identity are of the same
    rows, whatever is done later to those."""
    dims: Mapping[str, Sequence[Any]]
    rows: Sequence[Mapping[str, Any]]
    first: bool = False
    identity: str = field(init=False)
    _values: Mapping[str, frozenset[str]] = field(init=False, repr=False, compare=False)
    _when: Sequence[Mapping[str, frozenset[str]]] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        def said(lists: Mapping[str, Sequence[Any]]) -> Mapping[str, frozenset[str]]:
            return MappingProxyType({k: frozenset(map(_said, values)) for k, values in lists.items()})
        dims, rows = _lists(_kept(self.dims), "dims"), _kept(self.rows)
        if type(self.first) is not bool or not isinstance(rows, tuple) or not all(
                isinstance(r, Mapping) and isinstance(r.get("id"), str) for r in rows):
            raise TypeError("a table is of a list of rows, each with a text as its id, and first is true or false")
        for name, value in (("dims", dims), ("rows", rows), ("identity", digest([dims, rows, self.first])),
                            ("_values", said(dims)), ("_when", tuple(said(_lists(r.get("when"), f"when of {r['id']}")) for r in rows))):
            object.__setattr__(self, name, value)

    def combinations(self) -> Iterable[dict[str, Any]]:
        return (dict(zip(self.dims, values)) for values in itertools.product(*self.dims.values()))

    def _matching(self, case: Mapping[str, Any]) -> list[Mapping[str, Any]]:
        said = {k: _said(_kept(v)) for k, v in case.items()}
        if said.keys() != self.dims.keys() or not all(v in self._values[k] for k, v in said.items()):
            raise ValueError(f"{dict(case)} is not a combination of the table")
        found = (r for r, when in zip(self.rows, self._when) if all(said[k] in values for k, values in when.items()))
        return list(itertools.islice(found, 1) if self.first else found)

    def row(self, case: Mapping[str, Any]) -> Mapping[str, Any]:
        """The one row of ``case``. That there is none, or more than one, is an error."""
        found = self._matching(case)
        if len(found) != 1:
            raise ValueError(f"{dict(case)} is in {[r['id'] for r in found]}")
        return found[0]

    def check(self, limit: int = 100_000) -> Report:
        """A gap, an overlap, a row that nothing reaches, or one that names what the table does not have. Of more than
        ``limit`` combinations, none is looked at: what is wrong in the rows by themselves is still told."""
        if type(limit) is not int:  # no number is more than nan
            raise TypeError(f"the limit is a whole number of combinations, not {limit!r}")
        wrong: list[dict[str, Any]] = [{"kind": "dimension", "dimension": k} for k, values in self.dims.items()
                                       if not values or len(self._values[k]) != len(values)]
        hits: dict[str, int] = {}
        for r, when in zip(self.rows, self._when):
            if r["id"] in hits:
                wrong.append({"kind": "repeated_id", "row": r["id"]})
            hits[r["id"]] = 0
            wrong += [{"kind": "unknown", "row": r["id"], "dimension": k} for k, values in when.items()
                      if not values <= self._values.get(k, frozenset()) or k not in self.dims]
            if any(k in self.dims and not values for k, values in when.items()):  # whatever the limit
                wrong.append({"kind": "unreachable", "row": r["id"]})
        size = math.prod(map(len, self.dims.values()))
        if wrong:  # the combinations of such a table mean nothing: they are not counted
            return Report(VIOLATED, {"combinations": size}, wrong, identity=self.identity)
        if size > limit:
            return Report(INCONCLUSIVE, {"combinations": size, "limit": limit}, why=f"more than {limit} combinations",
                          identity=self.identity)
        for case in self.combinations():
            found = [r["id"] for r in self._matching(case)]
            if len(found) != 1:
                wrong.append({"kind": "overlap" if found else "gap", "case": case, "rows": found})
            for name in found:
                hits[name] += 1
        wrong += [{"kind": "unreachable", "row": name} for name, n in hits.items() if not n]
        return Report(VIOLATED if wrong else APPROVED, {"combinations": size, "by_row": hits}, wrong, identity=self.identity)


def _pairs(given: Iterable[Any]) -> Iterable[tuple[Any, Any]]:
    """Each (case, answer), kept. A mapping would give its keys and a text its letters: neither is one."""
    if isinstance(given, Mapping):
        raise TypeError("an object is not a list of (case, answer)")
    for pair in map(_kept, given):
        if not isinstance(pair, tuple) or len(pair) != 2:
            raise TypeError(f"not a pair of a case and its answer: {pair!r}")
        yield pair


def compare(expected: Iterable[tuple[Any, Any]], observed: Iterable[tuple[Any, Any]]) -> Report:
    """(case, answer) of each. ``expected`` has every case there has to be, once; ``observed``, one answer to each of
    them and to no other. It approves those cases: that they are all there are is for ``Table.check`` to say."""
    due: dict[str, tuple[Any, Any]] = {}
    given: dict[str, tuple[Any, list[Any]]] = {}
    total, wrong = 0, []
    for case, answer in _pairs(expected):
        total += 1
        if _said(case) in due:
            wrong.append({"kind": "expected_twice", "case": case})
        due[_said(case)] = case, answer
    for case, answer in _pairs(observed):
        given.setdefault(_said(case), (case, []))[1].append(answer)
    for name, (case, answer) in due.items():
        got = given.pop(name, (case, []))[1]
        if len(got) != 1 or _said(got[0]) != _said(answer):
            kind = "different" if len(got) == 1 else "repeated" if got else "missing"
            wrong.append({"kind": kind, "case": case, "expected": answer, "observed": got})
    wrong += [{"kind": "stranger", "case": case, "observed": got} for case, got in given.values()]
    return Report(VIOLATED if wrong else APPROVED if total else INCONCLUSIVE, {"cases": total}, wrong,
                  None if wrong or total else "no case")


def _limits(counts: Mapping[str, Any], times: Mapping[str, Any]) -> Mapping[str, Any]:
    for name, limit in counts.items():
        if type(limit) is not int or limit < 1:
            raise ValueError(f"{name} is a whole number, 1 or more, and not {limit!r}")
    for name, limit in times.items():
        if type(limit) not in (int, float) or not 0 < limit <= threading.TIMEOUT_MAX:  # nor nan, which is in no range
            raise ValueError(f"{name} is a number of seconds that ends, more than 0, and not {limit!r}")
    return {**counts, **times}


def _text(value: Any, what: str) -> str:
    if not isinstance(value, str):
        raise TypeError(f"{what} is a text, and not {value!r}")
    value.encode()
    return value


def _key(state: Any) -> Any:
    """What makes a state the one it is, with the type of each value: in Python ``(False,)`` and ``(0,)`` are equal."""
    kind = type(state)
    if kind is tuple or (kind.__bases__ == (tuple,) and hasattr(kind, "_fields")):
        return kind, tuple(map(_key, state))
    if kind is frozenset:
        return kind, frozenset(map(_key, state))
    if kind is str:
        state.encode()
    elif state is not None and kind not in (bool, int):
        raise TypeError(f"{kind.__name__} cannot be in a state")
    return kind, state


def _written(state: Any) -> Any:
    """A state (``_key`` took it) as JSON, the same in every process: a set has no order of its own."""
    if isinstance(state, frozenset):
        return {"set": sorted(map(_written, state), key=_said)}
    if isinstance(state, tuple):
        return {"tuple": [_written(v) for v in state], **({} if type(state) is tuple else {"class": type(state).__name__})}
    return state


def explore(initial: Any, moves: Callable[[Any], Iterable[tuple[str, Any]]], invariants: Mapping[str, Callable[[Any], bool]],
            *, states: int = 100_000, transitions: int = 1_000_000, events: int = 50, seconds: float = 120
            ) -> tuple[Report, list[Any]]:
    """Every state that ``moves`` (state -> each (event, next state), always in one order) gets to, once and the nearest
    first, and those states. Each invariant that does not hold comes with one of the shortest sequences that break it.
    ``identity`` is of the whole graph, not of the code of the invariants; a search that was cut has none. The time is
    looked at between two transitions: one that does not end is not stopped."""
    limits = _limits({"states": states, "transitions": transitions, "events": events}, {"seconds": seconds})
    if not isinstance(invariants, Mapping) or not all(map(callable, invariants.values())):
        raise TypeError("the invariants are an object of functions, by name")
    holds, begun = {_text(name, "the name of an invariant"): f for name, f in invariants.items()}, monotonic()
    number, found, came = {_key(initial): 0}, [initial], [(0, "", 0)]  # from which state, by which event, how far
    steps: list[tuple[int, str, int]] = []
    broken: dict[str, dict[str, Any]] = {}

    def look(at: int) -> None:
        for name, function in holds.items():
            if name in broken:
                continue
            if type(held := function(found[at])) is not bool:
                raise TypeError(f"{name} answers true or false, and not {held!r}")
            if not held:
                path, back = [], at
                while back:
                    back, event, _ = came[back]
                    path.append(event)
                broken[name] = {"invariant": name, "events": path[::-1], "state": _written(found[at])}

    def search() -> str | None:
        """Why it was cut, or None."""
        look(0)
        for at, state in enumerate(found):  # which grows meanwhile
            given = moves(state)
            if isinstance(given, (str, bytes, Mapping, Set)):  # a set has no order
                raise TypeError(f"not a list of (event, state): {given!r}")
            for step in given:
                if type(step) not in (tuple, list) or len(step) != 2:
                    raise TypeError(f"not a pair of an event and a state: {step!r}")
                event, key = _text(step[0], "an event"), _key(step[1])
                if len(steps) == transitions:
                    return f"more than {transitions} transitions"
                if key not in number:
                    if came[at][2] == events:
                        return f"more than {events} events"
                    if len(found) == states:
                        return f"more than {states} states"
                    number[key] = len(found)
                    found.append(step[1])
                    came.append((at, event, came[at][2] + 1))
                    look(number[key])
                steps.append((at, event, number[key]))
                if monotonic() - begun > seconds:
                    return f"more than {seconds} seconds"
            if monotonic() - begun > seconds:
                return f"more than {seconds} seconds"
        return None
    cut = search()
    whole = None if cut else _encoded([list(map(_written, found)), steps, sorted(holds), [states, transitions, events]])
    return Report(VIOLATED if broken else INCONCLUSIVE if cut or not holds else APPROVED,
                  {"states": len(found), "transitions": len(steps), "limits": limits}, list(broken.values()),
                  cut or (None if holds else "no invariant"), None if cut else digest(whole)), found


def _answered(said: Any) -> bool:
    """Whether it answered something. A coroutine is closed, because nobody will wait for it: how that ends says nothing."""
    if inspect.iscoroutine(said):
        with suppress(Exception):
            said.close()
    return said is not None


class _Over(BaseException):
    """The order ended: whoever still waits for its turn leaves. No ``except Exception`` keeps it."""


class _Fault(Exception):
    """Of the harness, which says nothing of what is being looked at."""


@dataclass(eq=False)
class _Actor:
    act: Callable[[], Any]
    go: threading.Semaphore = field(default_factory=lambda: threading.Semaphore(0))
    came: threading.Semaphore = field(default_factory=lambda: threading.Semaphore(0))
    at: str | None = None  # the step it is about to take; None once it ended
    error: BaseException | None = None


class Stage:
    """The actors of one order. Each calls ``gate`` right before each of its steps, and waits there for its turn. Only the
    thread of the actor itself waits: a step that it takes in another thread is not seen, and is in no order."""

    def __init__(self) -> None:
        self._mine, self._over = threading.local(), False
        self._threads: list[threading.Thread] = []
        self._actors: dict[str, _Actor] = {}
        self._taken: list[tuple[str, Mapping[str, str]]] = []  # who, and the step that each one could take

    def gate(self, step: str) -> None:
        actor = getattr(self._mine, "actor", None)
        if actor is None:  # whoever looks from outside is not stopped
            return
        _text(step, "a step")
        if not self._over:
            actor.at = step
            actor.came.release()
            actor.go.acquire()
        if self._over:
            raise _Over

    def _run(self, actor: _Actor) -> None:
        self._mine.actor = actor
        try:
            if _answered(said := actor.act()):  # as a coroutine, whose body did not run
                raise TypeError(f"it answered with {type(said).__name__}, and an actor answers nothing")
        except BaseException as exc:  # told by whoever waits for it
            actor.error = exc
        actor.at = None
        actor.came.release()

    def _wait(self, name: str, left: Callable[[], float]) -> None:
        """Until it is at its next gate, or ended."""
        actor = self._actors[name]
        if not actor.came.acquire(timeout=max(0, left())):
            raise _Fault(f"{name} did not end its step in time")
        if isinstance(actor.error, AssertionError):
            raise actor.error
        if actor.error is not None:
            raise _Fault(f"{name}: {type(actor.error).__name__}: {actor.error}")

    def _play(self, actors: Mapping[str, Callable[[], Any]], after: Callable[[], Any],
              prefix: Sequence[tuple[str, Mapping[str, str]]], left: Callable[[], float]) -> None:
        """As ``prefix`` says, and then always the first one that can."""
        for name, act in actors.items():
            actor = self._actors[name] = _Actor(act)
            thread = threading.Thread(target=self._run, args=(actor,), daemon=True)
            thread.start()
            self._threads.append(thread)
            self._wait(name, left)
            if actor.at is None:
                raise _Fault(f"{name} took no step")
        while True:
            can = {name: a.at for name, a in self._actors.items() if a.at is not None}
            who, could = prefix[len(self._taken)] if len(self._taken) < len(prefix) else (next(iter(can), None), can)
            if could != can:
                raise _Fault(f"the scene is not always the same: {dict(could)} could go on, and now {can}")
            if who is None:
                return
            self._taken.append((who, can))
            self._actors[who].go.release()
            self._wait(who, left)
            if _answered(said := after()):  # nor True: that it holds is said in one way only
                raise _Fault(f"what looks after each step answered with {type(said).__name__}, and it answers nothing")

    def _end(self, seconds: float) -> bool:
        """Whoever waits at its gate leaves it, before what comes after. Whether nobody is left."""
        self._over = True
        for actor in self._actors.values():
            actor.go.release()
        until = monotonic() + seconds
        for thread in self._threads:
            thread.join(max(0, until - monotonic()))
        return not any(thread.is_alive() for thread in self._threads)


def interleave(scene: Callable[[Stage], tuple[Mapping[str, Callable[[], Any]], Callable[[], Any] | None]], *,
               orders: int = 5_000, step: float = 30, seconds: float = 120) -> Report:
    """Every order of the steps of the actors of ``scene``, each from the beginning, up to the first one that breaks what
    has to hold. ``scene`` makes everything anew: the actors, by name, and what looks after each step. Either of them says
    with ``AssertionError`` that it does not hold, and answers nothing: any other error, and any answer, is of the harness,
    and approves nothing. The steps that
    an order repeats of another one have to be the same: what only chance changes after them is not seen. ``orders`` and
    ``steps`` count what was run, also of an order that did not get to its end."""
    limits, begun = _limits({"orders": orders}, {"step": step, "seconds": seconds}), monotonic()
    if not callable(scene):
        raise TypeError("a scene is a function of its stage")
    pending: list[list[tuple[str, Mapping[str, str]]]] = [[]]
    done = steps = 0

    def left() -> float:
        return begun + seconds - monotonic()

    def told(status: str, why: str | None = None, wrong: Sequence[Any] = ()) -> Report:
        return Report(status, {"orders": done, "steps": steps, "limits": limits}, wrong, why)
    while pending:
        if done == orders:
            return told(INCONCLUSIVE, f"more than {orders} orders")
        prefix, stage, wrong, why = pending.pop(), Stage(), [], []
        try:
            made = scene(stage)
        except Exception as exc:  # it only prepares: nothing was tried yet
            return told(INCONCLUSIVE, f"the scene: {type(exc).__name__}: {exc}")
        if type(made) not in (tuple, list) or len(made) != 2 or not isinstance(made[0], Mapping) or not all(
                map(callable, made[0].values())) or not (made[1] is None or callable(made[1])):
            raise TypeError("a scene answers with its actors, functions by name, and with what looks after each step")
        actors, after = {_text(name, "the name of an actor"): act for name, act in made[0].items()}, made[1]
        if not actors or after is None:
            return told(INCONCLUSIVE, "nothing looks after each step" if actors else "no actor")
        try:
            stage._play(actors, after, prefix, lambda: min(step, left()))
        except AssertionError as exc:
            said = str(exc).encode(errors="backslashreplace").decode()
            wrong = [{"order": [f"{who}.{can[who]}" for who, can in stage._taken], "broken": said}]
        except Exception as exc:
            why = [str(exc) if isinstance(exc, _Fault) else f"what looks after each step: {type(exc).__name__}: {exc}"]
        finally:
            late = left() < 0  # before the wait for whoever did not leave, which is not of the order
            gone = stage._end(step)
        taken = stage._taken
        done, steps = done + 1, steps + len(taken)
        why += [f"more than {seconds} seconds"] * late + ["an actor did not end"] * (not gone)
        if wrong or why:
            return told(VIOLATED if wrong else INCONCLUSIVE, "; ".join(why) or None, wrong)
        for n in range(len(prefix), len(taken)):
            who, can = taken[n]
            pending += [[*taken[:n], (other, can)] for other in can if other != who]
    return told(APPROVED)
