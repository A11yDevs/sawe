"""Whether what an ended operation left without proof was proven by another one (SEP-0006, D-SEP6-10). Pure: nothing is recorded.

An operation is superseded by one of the same work that was asked the same, came later and whose evidence stands now.
The kernel compares what does not depend on a domain: states, verdicts, contracts, effects and dates. The domain is asked
only what its work means, and only its *yes* serves: no answer, or one that is not known, is never one.

The operation stays as it is, and stays in every calculation. What it no longer holds is for ``sawe.coordination.released``.
"""
from __future__ import annotations

import json
import math
from types import MappingProxyType
from typing import Any, Callable, Collection, Iterable, Mapping, Sequence

from .managed import PROVEN, SATISFIED, admitted
from .profile import ProfileError

Record = Mapping[str, Any]
# Why one that proved its own objective does not supersede. These are codes: they may be told by name.
ANOTHER_CONTRACT, CONTRACT_NOT_COMPARED = "another_contract", "contract_not_compared"
EFFECTS_NOT_PROVEN, ANOTHER_WORK, NOT_COVERED = "effects_not_proven", "another_work", "not_covered"
NOT_CURRENT_THEN, CONTRADICTED, NOT_READ = "not_current_then", "evidence_contradicted", "evidence_not_read"
ORDER_UNKNOWN, NOT_AFTER, KNOWN_LATE = "order_unknown", "not_after", "end_known_after_the_proof"
REASONS = frozenset({ANOTHER_CONTRACT, CONTRACT_NOT_COMPARED, EFFECTS_NOT_PROVEN, ANOTHER_WORK, NOT_COVERED, NOT_CURRENT_THEN,
                     CONTRADICTED, NOT_READ, ORDER_UNKNOWN, NOT_AFTER, KNOWN_LATE})
# What the domain answers of the two, in the order it is looked at: (question, why if no, why if it is not known). Whether the
# evidence stands comes before what is told by it (R203-01).
QUESTIONS = (("same_work", ANOTHER_WORK, ANOTHER_WORK), ("covers", NOT_COVERED, NOT_COVERED),
             ("stands", CONTRADICTED, NOT_READ), ("current_then", NOT_CURRENT_THEN, NOT_CURRENT_THEN))
# What an answer tells of an operation, and only if there is something to tell (``told``).
FIELDS = ("superseded_by", "releases", "not_superseded_by")


def _object(text: Any) -> dict[str, Any]:
    found = json.loads(text or "{}")
    return found if isinstance(found, dict) else {}


def _status(seen: Mapping[str, Any], name: str) -> Any:
    return (seen.get(name) or {}).get("status")


def _date(value: Any) -> float | None:
    try:
        return value if type(value) in (int, float) and math.isfinite(value) else None
    except OverflowError:  # an integer that no clock tells
        return None


def _over(record: Record) -> bool:
    """An ended operation that its own evidence would let anybody give up: only that one may be superseded."""
    seen = _object(record["observation"])
    return (record["state"] == "worker_completed" and all(record[k] for k in ("domain", "unit_id", "profile"))
            and bool(_status(seen, "worker")) and admitted("abandon", record["state"], seen)[1] is None)


def _proved(record: Record, ended: Record) -> bool:
    """Another operation of the same work, by its record, that is concluded and proved its own objective."""
    if (record["operation_id"] == ended["operation_id"] or record["state"] != "committed"
            or any(record[k] != ended[k] for k in ("domain", "unit_id", "profile", "capability"))):
        return False
    seen = _object(record["observation"])
    return tuple(_status(seen, k) for k in ("worker", "objective", "delivery")) == ("ended", PROVEN, "confirmed")


def known_ended(events: Iterable[Mapping[str, Any]]) -> float | None:
    """When the journal first had the end of the worker, of the times it was seen ended since without a break.

    Seen running since, or started again, its end is a new one."""
    at = None
    for event in events:
        if event["kind"] in ("attempt", "reopened"):
            at = None
        elif event["kind"] == "observed":
            ended = _status(_object(event["detail"]), "worker") == "ended"
            at = (event["at"] if at is None else at) if ended else None
    return at


def _asked(a: Record, b: Record, contracts: bool) -> str | None:
    """Why what the second proved is not all that was asked of the first, by their records alone."""
    first, second = (_object(r["expectation"]) for r in (a, b))
    bound = [r.get("contract") for r in (first, second)]
    if any(bound) and not contracts:
        return CONTRACT_NOT_COMPARED
    if any(bound) and not (all(bound) and all(bound[0].get(k) == bound[1].get(k) is not None for k in ("id", "version"))):
        return ANOTHER_CONTRACT
    effects, proven = first.get("effects"), (_object(b["observation"]).get("objective") or {}).get("effects") or {}
    return None if effects and all(proven.get(name) is True for name in effects) else EFFECTS_NOT_PROVEN


def _after(a: Record, b: Record, told: Mapping[str, Any], margin: float, ended: float | None, committed: float | None) -> str | None:
    """Why the second is not known to come after the first. By when they ran and what they did, never by when they were recorded.

    ``told``: ``began`` and ``ended`` of the first, ``other_began`` and ``other_delivered`` of the second. ``ended`` is what
    the executor dated: without it, it is when the journal knew. A date that is none, or an end before its start, is not known.
    """
    began, end = _date(told.get("began")), _date(told["ended"] if "ended" in told else ended)
    other, delivered = _date(told.get("other_began")), _date(told.get("other_delivered"))
    if None not in (other, delivered) and delivered + margin < other:  # type: ignore[operator]
        other = delivered = None
    if began is None or end is not None and end < began:
        return ORDER_UNKNOWN
    later = (None if other is None or a["executor"] != b["executor"] else other > began,  # of one clock only
             None if delivered is None else delivered > began + margin)
    if True not in later:
        return ORDER_UNKNOWN if None in later else NOT_AFTER
    if end is None or committed is None:
        return ORDER_UNKNOWN
    return KNOWN_LATE if end > committed else None


def superseded(ended: Iterable[Record], settled: Callable[[], Sequence[Record]],
               told: Callable[[Record, Record], Mapping[str, Any]], events: Callable[[str], Sequence[Mapping[str, Any]]], *,
               margin: float = 0, contracts: bool = True,
               holds: Mapping[str, Collection[str]] = MappingProxyType({}), resolves: Collection[str] = ()) -> dict[str, dict[str, Any]]:
    """By operation that ended: ``{"by": the one that supersedes it, "checks": its compliance}``, or ``{"not_by": [...]}`` with why
    each one that proved its own objective does not. One of which there is nothing to say is not there.

    ``settled``: the concluded operations of the work, asked for only if one may be superseded, as ``events`` of each only if it
    decides. ``told``: what the domain says of the two: ``QUESTIONS`` and the dates of ``_after``. ``margin``: seconds by which
    the clock of what is delivered may differ from the one of the executor. ``contracts``: whether this domain compares them.
    Of several that serve it is the first that was concluded of those that satisfied every check that holds the one that ended
    (``holds``, by operation) and that the profile says a substitute resolves (``resolves``); if none did, the first that was
    concluded. The order they were recorded in says nothing.
    """
    found: dict[str, dict[str, Any]] = {}
    others: Sequence[Record] | None = None
    for a in ended:
        if not _over(a):
            continue
        others = settled() if others is None else others
        looked = []
        for b in (b for b in others if _proved(b, a)):
            committed = _date(next((e["at"] for e in reversed(events(b["operation_id"])) if e["kind"] == "committed"), None))
            why = _asked(a, b, contracts)
            if why is None:
                said = told(a, b)
                why = next((unknown if said.get(name) is None else no for name, no, unknown in QUESTIONS
                            if said.get(name) is not True), None) or _after(
                                a, b, said, margin, None if "ended" in said else known_ended(events(a["operation_id"])), committed)
            looked.append((math.inf if committed is None else committed, b["operation_id"], why, b))
        looked.sort(key=lambda one: one[:2])
        serve = [{"by": name, "checks": (_object(b["observation"]).get("compliance") or {}).get("checks") or {}}
                 for _, name, why, b in looked if why is None]
        if serve:
            needed = [check for check in holds.get(a["operation_id"], ()) if check in resolves]
            found[a["operation_id"]] = next(
                (one for one in serve if all(one["checks"].get(check) == SATISFIED for check in needed)), serve[0])
        elif looked:
            found[a["operation_id"]] = {"not_by": [{"operation": name, "why": why} for _, name, why, _ in looked]}
    return found


def told(operation: str, relation: Mapping[str, Mapping[str, Any]], released: Mapping[str, Sequence[str]]) -> dict[str, Any]:
    """What an answer tells of one operation, in ``FIELDS``; nothing if there is nothing to say."""
    found = relation.get(operation)
    if found is None:
        return {}
    return ({"superseded_by": found["by"], "releases": list(released.get(operation, ()))} if "by" in found else
            {"not_superseded_by": [dict(one) for one in found["not_by"]]})


def resolved_by(value: Any, checks: Iterable[str], where: str) -> tuple[str, ...]:
    """The checks of compliance that a profile says the substitute resolves (D-SE-6): some of ``checks``, each once; absent, none."""
    if value is None:
        return ()
    if not isinstance(value, list) or not all(isinstance(one, str) for one in value) or len(set(value)) != len(value) or not (
            set(value) <= set(checks)):
        raise ProfileError(f"{where} must list, each once, some of: {', '.join(checks)}")
    return tuple(value)
