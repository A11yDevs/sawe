"""A small extended state machine: whether an event is admitted in a state, given facts that may not be known (SEP-0004).

A machine is data, in strict JSONC: states, facts with the values they may have, events and transitions. A transition is
guarded by a conjunction: each fact it names has one of the values it lists. Nothing of a machine is run, and it neither
authorizes nor records anything. It does not keep the state either: whoever asks reads it from the journal.

A fact that is absent or ``None`` is not known, and never satisfies nor breaks a guard. Two transitions of one event and
one state have to exclude each other by some fact, or the whole machine is refused when it is read: there is no
precedence, and the order of the file changes no answer.

The format is internal. Whoever owns a machine names its file in code, in the folder ``machines`` next to it."""
from __future__ import annotations

import hashlib
import itertools
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence

SCHEMA = "sawe.machine@1"
ADMITTED, REFUSED, UNKNOWN = "admitted", "refused", "unknown"
BYTES, LEVELS = 64 * 1024, 16
LIMITS = {"states": 32, "events": 32, "facts": 32, "values": 16, "transitions": 128, "effects": 8}
# A text, a comment, one that does not end, a number, or what opens or closes a level. What is in a text or in a comment is
# nothing else. A text that does not end goes to the end of the file, and is for ``json`` to refuse.
_TOKEN = re.compile(r'"(?:[^"\\]|\\.)*"?|//[^\r\n]*|/\*.*?\*/|/\*|-?[0-9][0-9.eE+-]*|-?Infinity|NaN|[\[{\]}]', re.S)
_NAME = re.compile(r"[a-z][a-z0-9_]{0,63}")
_ID = re.compile(r"[A-Za-z][A-Za-z0-9._-]{0,63}")


class MachineError(ValueError):
    """It is no machine, or it was asked about what it does not have. It is never an answer."""


@dataclass(frozen=True)
class Decision:
    """``admitted``, with the transition; ``refused``, with the facts that do not serve; or ``unknown``, with those that are
    missing. ``digest`` says which machine answered, and not that it is right nor that anything was authorized."""
    kind: str
    machine: str
    digest: str
    state: str | None
    event: str
    code: str
    transition: str | None = None
    to: str | None = None  # None also when the transition declares no destination
    effects: tuple[str, ...] = ()
    unmet: tuple[str, ...] = ()
    missing: tuple[str, ...] = ()


@dataclass(frozen=True)
class _Transition:
    id: str
    event: str
    origins: tuple[str, ...]
    when: Mapping[str, tuple[Any, ...]]
    to: str | None
    effects: tuple[str, ...]


def _short(value: Any) -> str:
    return ascii(value)[:80]


def _in(value: Any, values: Sequence[Any]) -> bool:
    return any(type(value) is type(v) and value == v for v in values)  # in Python, False == 0


def parse(raw: bytes) -> Any:
    """Strict JSON with ``//`` and ``/* */``, in UTF-8: no key twice, and no number but a whole one of up to nine digits."""
    if len(raw) > BYTES:
        raise MachineError(f"more than {BYTES} bytes")
    level = 0

    def seen(found: re.Match[str]) -> str:
        nonlocal level
        token, why = found[0], None
        if token == "/*":
            why = "a comment that does not end"
        elif token[0] == "/":
            return re.sub(r"[^\r\n]", " ", token)  # an error after it still says the right line
        elif token in "[{":
            level += 1
            why = f"more than {LEVELS} levels" if level > LEVELS else None
        elif token in "]}":
            level -= 1
        elif token[0] != '"' and not re.fullmatch(r"[0-9]{1,9}", token):
            why = f"not a whole number of up to nine digits: {token[:20]}"
        if why:
            raise MachineError(f"line {found.string.count(chr(10), 0, found.start()) + 1}: {why}")
        return token

    def once(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        made: dict[str, Any] = {}
        for name, value in pairs:
            if name in made:
                raise MachineError(f"an object has a key twice: {_short(name)}")
            made[name] = value
        return made
    try:
        return json.loads(_TOKEN.sub(seen, raw.decode("utf-8")), object_pairs_hook=once)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise MachineError(str(exc)) from None


def _object(value: Any, where: str, need: set[str], may: frozenset[str] = frozenset()) -> Mapping[str, Any]:
    if not isinstance(value, dict) or not need <= set(value) <= need | may:
        raise MachineError(f"{where}: an object with {', '.join(sorted(need))}"
                           + (f", that may have {', '.join(sorted(may))}" if may else ""))
    return value


def _names(value: Any, where: str, limit: int, declared: Sequence[str] | None = None) -> tuple[str, ...]:
    if not isinstance(value, list) or not 1 <= len(value) <= limit or not all(
            isinstance(v, str) and _NAME.fullmatch(v) for v in value) or len(set(value)) != len(value):
        raise MachineError(f"{where}: a list of 1 to {limit} different names")
    if declared is not None and not set(value) <= set(declared):
        raise MachineError(f"{where}: a name that is not declared")
    return tuple(value)


def _identity(value: Any, where: str) -> str:
    if not isinstance(value, str) or not _ID.fullmatch(value):
        raise MachineError(f"{where}: a letter, and then up to 63 letters, digits, '.', '_' or '-'")
    return value


def _facts(value: Any) -> dict[str, tuple[Any, ...]]:
    if not isinstance(value, dict) or len(value) > LIMITS["facts"] or not all(
            isinstance(name, str) and _NAME.fullmatch(name) for name in value):
        raise MachineError(f"facts: an object with up to {LIMITS['facts']} names")
    found: dict[str, tuple[Any, ...]] = {}
    for name, values in value.items():
        if isinstance(values, list) and len(values) == 2 and values[0] is True and values[1] is False:
            found[name] = (True, False)
        elif len(_names(values, f"facts.{name}", LIMITS["values"])) > 1:
            found[name] = tuple(values)
        else:
            raise MachineError(f"facts.{name}: [true, false], or 2 names or more")
    return found


def _excluded(a: _Transition, b: _Transition) -> bool:
    """Whether some fact tells them apart: it cannot have a value that both ask for."""
    return any(not any(_in(v, b.when[name]) for v in a.when[name]) for name in a.when.keys() & b.when.keys())


class Machine:
    """What a document says, whole and checked. It never changes, and keeps nothing of what it is asked."""

    def __init__(self, told: Any):
        d = _object(told, "a machine", {"schema", "id", "version", "states", "terminal", "facts", "events", "transitions"})
        if d["schema"] != SCHEMA:
            raise MachineError(f"schema: {SCHEMA}")
        if type(d["version"]) is not int or not 1 <= d["version"] <= 999_999_999:
            raise MachineError("version: a whole number, 1 or more, of up to nine digits")
        self.name = f"{_identity(d['id'], 'id')}@{d['version']}"
        self.states = _names(d["states"], "states", LIMITS["states"])
        self.terminal = _names(d["terminal"], "terminal", LIMITS["states"], self.states)
        self.events = _names(d["events"], "events", LIMITS["events"])
        self.facts = _facts(d["facts"])
        if not isinstance(d["transitions"], list) or not 1 <= len(d["transitions"]) <= LIMITS["transitions"]:
            raise MachineError(f"transitions: a list of 1 to {LIMITS['transitions']}")
        self.transitions = tuple(self._transition(t, f"transitions[{n}]") for n, t in enumerate(d["transitions"]))
        if len({t.id for t in self.transitions}) != len(self.transitions):
            raise MachineError("transitions: an id twice")
        for a, b in itertools.combinations(self.transitions, 2):
            if a.event == b.event and set(a.origins) & set(b.origins) and not _excluded(a, b):
                raise MachineError(f"transitions: no fact tells {a.id} and {b.id} apart, and both could be admitted")
        # Of what was read, and not of how it was written: neither a comment nor the order of the keys changes it.
        self.digest = hashlib.sha256(json.dumps(d, sort_keys=True, separators=(",", ":")).encode()).hexdigest()

    def _transition(self, told: Any, where: str) -> _Transition:
        t = _object(told, where, {"id", "event", "from", "when"}, frozenset({"to", "effects"}))
        if not _in(t["event"], self.events):
            raise MachineError(f"{where}.event: an event that is declared")
        if "to" in t and not _in(t["to"], self.states):
            raise MachineError(f"{where}.to: a state that is declared")
        origins = _names(t["from"], f"{where}.from", LIMITS["states"], self.states)
        if set(origins) & set(self.terminal):
            raise MachineError(f"{where}.from: nothing leaves a terminal state")
        if not isinstance(t["when"], dict) or not t["when"].keys() <= self.facts.keys():
            raise MachineError(f"{where}.when: an object of facts that are declared")
        for name, values in t["when"].items():
            if not isinstance(values, list) or not values or not all(_in(v, self.facts[name]) for v in values) or (
                    len(set(values)) != len(values)):
                raise MachineError(f"{where}.when.{name}: a list of different values of that fact")
        return _Transition(_identity(t["id"], f"{where}.id"), t["event"], origins,
                           {name: tuple(values) for name, values in t["when"].items()}, t.get("to"),
                           _names(t["effects"], f"{where}.effects", LIMITS["effects"]) if "effects" in t else ())

    @classmethod
    def load(cls, path: Path) -> Machine:
        try:
            return cls(parse(path.read_bytes()))
        except (MachineError, OSError) as exc:
            raise MachineError(f"{path.name}: {exc}") from None

    def decide(self, state: str | None, event: str, facts: Mapping[str, Any]) -> Decision:
        """Whether ``event`` is admitted in ``state``. A state that is ``None`` is not known either."""
        if not _in(event, self.events):
            raise MachineError(f"{self.name} has no event {_short(event)}")
        if state is not None and not _in(state, self.states):
            raise MachineError(f"{self.name} has no state {_short(state)}")
        for name, value in facts.items():
            if name not in self.facts or not (value is None or _in(value, self.facts[name])):
                raise MachineError(f"{self.name} has no fact {_short(name)} that is {_short(value)}")

        def said(kind: str, code: str, **more: Any) -> Decision:
            return Decision(kind, self.name, self.digest, state, event, code, **more)
        if state is None:
            return said(UNKNOWN, "state_unknown")
        unmet: set[str] = set()
        missing: set[str] = set()
        candidates = [t for t in self.transitions if t.event == event and state in t.origins]
        for t in candidates:
            unknown = {name for name in t.when if facts.get(name) is None}
            wrong = {name for name, values in t.when.items() if name not in unknown and not _in(facts[name], values)}
            if not unknown and not wrong:  # the only one: the others are excluded by some fact
                return said(ADMITTED, "admitted", transition=t.id, to=t.to, effects=t.effects)
            unmet |= wrong
            if not wrong:  # one that is already excluded waits for nothing
                missing |= unknown
        if missing:
            return said(UNKNOWN, "facts_unknown", unmet=tuple(sorted(unmet)), missing=tuple(sorted(missing)))
        code = "guard" if candidates else "terminal" if state in self.terminal else "no_transition"
        return said(REFUSED, code, unmet=tuple(sorted(unmet)))
