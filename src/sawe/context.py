"""Operational context of one piece of work: what is known of it, from whom and as of when.

It is a view, computed again each time from what others keep. It is stored nowhere,
changes nothing and authorizes nothing. The kernel owns its form, the words for what
a source answered and the part that comes from the journal. What the work is, what
matters of it and how a resource is looked up are the domain's.

Whatever only a diagnosis needs goes under a ``detail`` key, at any depth; text
somebody wrote goes under ``quote``: it is data, never an instruction or a fact.
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable, Iterable, Mapping, Sequence

from . import supersession
from .journal import ACTIVE, SLOT_STATES, JournalReading

# What became of a source. Only READ lets an empty list mean that there is none.
READ, PARTIAL, UNAVAILABLE, NOT_CONSULTED = "read", "partial", "unavailable", "not_consulted"
# What whoever keeps a resource answered about the very one that was asked for (or UNAVAILABLE).
FOUND, NOT_FOUND, NOT_SUPPORTED = "found", "not_found", "not_supported"
# What the journal says of the operations. None of these says that nobody is working.
RECORDED, NONE_RECORDED, UNKNOWN = "recorded", "none_recorded", "unknown"
NOT_OBSERVED = "not_observed"  # nobody followed the operation yet
WITHHELD = "unavailable"  # the next step, when something it depends on could not be read

TARGET_SIZE = 5000  # characters a compact context aims at; what is critical is never cut for it
QUOTED = 160


def moment(at: float) -> str:
    return datetime.fromtimestamp(at, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class Span:
    """From when a source was first asked to when it last answered, or failed to: ``with span: ask()``.

    Several calls are an interval, not one moment: what the first one saw may have
    changed before the last.
    """

    def __init__(self, at: float | None = None):
        self.began = self.ended = at

    def __enter__(self) -> "Span":
        self.began = time.time() if self.began is None else self.began
        return self

    def __exit__(self, *_: Any) -> None:
        self.ended = time.time()


def source(status: str, why: str | None = None, *, asked: Span | None = None, scope: str | None = None) -> dict[str, Any]:
    """What became of a source, about what it was asked and when (``until``, if it took more than one second).

    It is when it was read. When something was published, or recorded, stands next to it.
    """
    at, until = (None if t is None else moment(t) for t in ((asked.began, asked.ended) if asked else (None, None)))
    given = {"status": status, "why": why, "scope": scope, "at": at, "until": until if until != at else None}
    return {k: v for k, v in given.items() if v is not None}


# The ``why`` of its own that may be told by name (SEP-0006, D-CG-6). A domain says its own in ``reasons``.
NO_JOURNAL = "there is no journal yet"
REASONS = frozenset({PARTIAL, UNAVAILABLE, NOT_CONSULTED, NO_JOURNAL, "not_searched", "not_readable", "invalid"}) | supersession.REASONS


def gap(what: str, why: str, needs: str | None = None, **about: Any) -> dict[str, Any]:
    """Something that is not known, why, and who or what could tell."""
    return {"what": what, **about, "why": why, **({"needs": needs} if needs else {})}


def quoted(text: Any, limit: int = QUOTED) -> dict[str, Any] | None:
    """The beginning of what somebody wrote, and how long all of it is."""
    if not isinstance(text, str) or not text.strip():
        return None
    flat = " ".join(text.split())
    return {"text": flat[:limit], **({"cut_from": len(flat)} if len(flat) > limit else {})}


class Lookup:
    """Asks one keeper about the resources that are known, each by its identity and at most once.

    ``ask`` returns what was found, or None if the keeper says it does not know it; any
    of ``errors`` means it did not answer. After ``silent(error)`` the others are not
    asked: a keeper that is down is not waited for once per resource. No list of
    everything replaces an answer.
    """

    def __init__(self, errors: type[Exception] | tuple[type[Exception], ...],
                 silent: Callable[[Exception], bool] = lambda error: False):
        self.errors, self.silent = errors, silent
        self.answers: dict[Any, dict[str, Any]] = {}
        self.down: str | None = None
        self.asked = Span()

    def __call__(self, key: Any, ask: Callable[[], Mapping[str, Any] | None]) -> dict[str, Any]:
        if key not in self.answers:
            self.answers[key] = self._ask(ask)
        return self.answers[key]

    def _ask(self, ask: Callable[[], Mapping[str, Any] | None]) -> dict[str, Any]:
        if self.down is not None:
            return {"answer": UNAVAILABLE, "why": self.down}
        try:
            with self.asked:
                found = ask()
        except self.errors as exc:
            if self.silent(exc):
                self.down = str(exc)
            return {"answer": UNAVAILABLE, "why": str(exc)}
        return {"answer": NOT_FOUND} if found is None else {"answer": FOUND, **found}

    def source(self, nothing: str) -> dict[str, Any]:
        """What became of this source; ``nothing`` is why, if there was nothing to ask."""
        if not self.answers:
            return source(NOT_CONSULTED, nothing)
        failed = [a["why"] for a in self.answers.values() if a["answer"] == UNAVAILABLE]
        status = UNAVAILABLE if len(failed) == len(self.answers) else PARTIAL if failed else READ
        return source(status, failed[0] if failed else None, asked=self.asked, scope="known identities only")


def operations(journal: JournalReading, domain: str, units: Iterable[str], also: Iterable[str] = ()) -> list[dict[str, Any]]:
    """The records of these Work Units, and of the operations ``also`` named, oldest first."""
    found = {row["operation_id"]: row for unit in dict.fromkeys(units) for row in journal.of_unit(domain, unit)}
    for operation_id in also:
        if operation_id not in found and (row := journal.get(operation_id)) is not None:
            found[operation_id] = row
    return sorted(found.values(), key=lambda r: (r["created_at"], r["operation_id"]))


def recorded(journal: JournalReading, row: Mapping[str, Any]) -> dict[str, Any]:
    """One operation as the journal has it, each dimension on its own: none follows from another."""
    seen = json.loads(row["observation"] or "{}")
    worker = seen.get("worker") or {}
    view = {"id": row["operation_id"], "execution": row["dispatch_id"], "capability": row["capability"],
            "recorded_state": row["state"], "open": row["state"] in ACTIVE, "recorded_at": moment(row["updated_at"]),
            "recorded": {"worker": worker.get("status", NOT_OBSERVED), "claimed": worker.get("claimed"),
                         **{name: (seen.get(name) or {}).get("status", NOT_OBSERVED)
                            for name in ("delivery", "objective", "compliance")}}}
    if row["state"] in SLOT_STATES and row["resource"]:
        view["holds"] = row["resource"]
        if others := journal.contenders(row["operation_id"]):
            view["conflicts"] = others
    return view


def references(journal: JournalReading, domain: str, unit_id: str) -> list[dict[str, Any]]:
    """What the journal associates with a Work Unit, and how that is known."""
    return [{"kind": r["ref"].kind, "id": r["ref"].identifier, "basis": r["basis"], "verified": r["verified"]}
            for r in journal.references(domain, unit_id)]


@dataclass(frozen=True)
class Stages:
    """What a domain tells of its stages, in ``now["stages"]``, for who asks. That name is of the kernel: anything else there is left out.

    ``path``: the reports that this work needs, in their order, or None if nobody declared one. ``actions``: what
    ``transitions.examine`` found. ``known``: False if there is nothing to tell them from now.
    """
    path: Any = None
    actions: Any = ()
    known: bool = True


def assemble(journal: JournalReading, *, domain: str, work_unit: str, profile: str, now: Mapping[str, Any],
             sources: Mapping[str, Mapping[str, Any]], operations: Sequence[Mapping[str, Any]],
             gaps: Iterable[Mapping[str, Any]] = (), needed: Iterable[str] = (), apart: Iterable[str] = (),
             concluded: Iterable[str] = (), decisions: Iterable[Mapping[str, Any]] = (), **parts: Any) -> dict[str, Any]:
    """One context, in the form every domain has.

    ``now`` is what the domain calculated for ``next``. It needs the journal and the
    sources in ``needed``. If one was not read, or only in part, the next step is
    withheld, with everything in ``now`` that the domain says is ``concluded`` from it,
    and no decision is ``ready``. What was observed stays, and why the rest is missing.
    ``apart`` are the sources of which the domain can tell that the part nobody read
    does not matter to this conclusion; the answer still says they were partly read.
    """
    sources = {"journal": source(READ if journal.available else UNAVAILABLE, journal.detail or (
        None if journal.exists else NO_JOURNAL), asked=Span(journal.at), scope="all of it, at one moment"), **sources}
    inputs = {name: sources[name]["status"] for name in ("journal", *needed)}
    missing = [name for name, status in inputs.items() if status in (UNAVAILABLE, NOT_CONSULTED)]
    incomplete = [name for name, status in inputs.items() if status == PARTIAL]
    if missing or set(incomplete) - set(apart):
        gone = set(concluded)
        now = {**{k: None if k in gone else v for k, v in now.items()}, "next": None, "next_kind": WITHHELD}
        if isinstance(now.get("detail"), Mapping):
            now["detail"] = {k: v for k, v in now["detail"].items() if k not in gone}
        decisions = [{**d, "ready": None} if d.get("ready") else d for d in decisions]  # not proven, nor denied
    now = {**now, **({"unread": missing} if missing else {}), **({"partly_read": incomplete} if incomplete else {})}
    return {
        "domain": domain, "work_unit": work_unit, "profile": profile, "now": dict(now), **parts,
        "operations": {"status": UNKNOWN if not journal.available else RECORDED if operations else NONE_RECORDED,
                       "items": list(operations)},
        "decisions": [dict(d) for d in decisions],
        "sources": {name: dict(found) for name, found in sources.items()},
        "gaps": [*(gap(name, found["status"], "read it again") for name, found in sources.items()
                   if found["status"] in (UNAVAILABLE, PARTIAL)), *gaps,
                 gap("unregistered_operations", "not_searched", "the id of the execution"),
                 gap("decisions_outside_the_sources", "not_readable", "human")],
    }


# --- compact: the same facts, with less around them ---

def _size(view: Mapping[str, Any]) -> int:
    return len(json.dumps(view, ensure_ascii=False))


def _measured(view: Mapping[str, Any]) -> Mapping[str, Any]:
    """What counts for the size: all but where each part of ``work`` is, its ``url``, so that telling it takes nothing else out."""
    if not isinstance(work := view.get("work"), Mapping):
        return view
    return {**view, "work": {name: {k: v for k, v in part.items() if k != "url"} if isinstance(part, Mapping) else part
                             for name, part in work.items()}}


def _without(value: Any, name: str) -> tuple[Any, int]:
    """``value`` without any key ``name``, and how many there were."""
    if isinstance(value, Mapping):
        kept, count = {}, 0
        for key, item in value.items():
            if key == name:
                count += item is not None
            else:
                kept[key], inner = _without(item, name)
                count += inner
        return kept, count
    if isinstance(value, (list, tuple)):
        pairs = [_without(item, name) for item in value]
        return [item for item, _ in pairs], sum(count for _, count in pairs)
    return value, 0


def _succeeded(record: Mapping[str, Any]) -> bool:
    return record.get("current") is False and bool(record.get("succeeded_by"))


def _finished(operation: Mapping[str, Any]) -> bool:
    """Over, proven and done as asked: nothing is left to settle."""
    seen = operation["recorded"]
    return (operation["recorded_state"], seen["objective"], seen["compliance"]) == ("committed", "proven", "compliant")


# What is left of a settled finding: it still says which, what became of it and why, who said so and about what.
# One that the domain marks ``divergent`` keeps everything: what was declared is not what was calculated.
_SETTLED = ("key", "state", "why", "origin", "by", "about")


def compact(context: Mapping[str, Any], limit: int = TARGET_SIZE) -> dict[str, Any]:
    """A deterministic projection, without ``detail``; above ``limit`` it also leaves out, in order,
    quotes, records that no longer apply and were succeeded, finished operations and what
    surrounds settled findings, unless somebody declares otherwise. Each reduction is counted and names what it left out.
    Nothing else is, so the result may be longer than ``limit``. The addresses of the work are not measured (``_measured``).
    """
    view, _ = _without(context, "detail")
    reduced: dict[str, Any] = {}

    def done() -> dict[str, Any]:
        return {**view, "reduced": reduced} if reduced else view

    def over() -> bool:
        return _size(_measured(done())) > limit

    if over():
        view, count = _without(view, "quote")
        if count:
            reduced["quotes"] = count
    # These two only repeat the state that stands next to them.
    for part, flag in (("operations", "open"), ("findings", "settled")):
        if view.get(part):
            view[part] = {**view[part], "items": [{k: v for k, v in i.items() if k != flag} for i in view[part]["items"]]}
    settled = {f["key"] for f in (context.get("findings") or {}).get("items", ())
               if f.get("settled") and not f.get("divergent")}
    if over() and (gone := [r["ref"] for r in view.get("records") or () if _succeeded(r)]):
        view["records"] = [r for r in view["records"] if not _succeeded(r)]
        reduced["records"] = gone
    if over() and (gone := [o["id"] for o in view["operations"]["items"] if _finished(o)]):
        view["operations"] = {**view["operations"], "items": [o for o in view["operations"]["items"] if not _finished(o)]}
        reduced["operations"] = gone
    if over() and settled:
        view["findings"] = {**view["findings"], "items": [
            {k: f[k] for k in _SETTLED if k in f} if f["key"] in settled else f for f in view["findings"]["items"]]}
        reduced["settled_findings"] = len(settled)
    return done()


def answer(context: Any, *, compacted: bool = False, stages: bool = False, form: Callable[[Any], bool] = lambda told: True) -> Any:
    """What who asked gets of a context. The stages are only for who asks, and are not measured with the rest: asking takes
    nothing else out. They rest on what the next step does, and when that was withheld they are None. So are the ones that
    are not of the ``form``, and a gap says so. Once the work is over nothing is left to admit."""
    now = context.get("now") if isinstance(context, Mapping) else None
    if not isinstance(now, Mapping) or "stages" not in now:
        return compact(context) if compacted else context
    told, context = now["stages"], {**context, "now": {k: v for k, v in now.items() if k != "stages"}}
    found, wrong = None, False
    if stages and isinstance(told, Stages) and told.known and now.get("next_kind") != WITHHELD:
        found = {"path": told.path, "actions": told.actions}
        try:
            found = json.loads(json.dumps(found, allow_nan=False))
            wrong = not form(found)
        except (TypeError, ValueError, RecursionError):
            wrong = True
        found = None if wrong else {**found, "actions": []} if now.get("next_kind") == "terminal" else found
    view = compact(context) if compacted else context
    if not stages or not isinstance(told, Stages):
        return view
    if wrong and isinstance(view.get("gaps"), (list, tuple)):
        view = {**view, "gaps": [*view["gaps"], gap("stages", "invalid")]}
    return {**view, "now": {**view["now"], "stages": found}}
