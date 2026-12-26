"""Whether what was decided holds (SEP-0003). Experimental: nothing that runs imports it.

``Table`` says what is expected of every combination of a few finite dimensions. ``compare`` puts what is expected next
to what was observed. Neither authorizes or starts anything. What was not looked at whole is ``inconclusive``, which is
no approval.
"""
from __future__ import annotations

import itertools
import json
import math
from dataclasses import dataclass, field
from hashlib import sha256
from types import MappingProxyType
from typing import Any, Iterable, Mapping, Sequence

__all__ = ["APPROVED", "INCONCLUSIVE", "VIOLATED", "Report", "Table", "compare", "digest"]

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
    identity: str | None = None  # of the table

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
