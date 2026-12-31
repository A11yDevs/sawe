"""The mediation of what a consumer that the profile declares asks for by name (SEP-0004, E3a; SEP-0006, D-CG-1 to 5).

What is asked is judged by what the consumer has listed; by its class, which is code; by the machine of the domain, when an
operation is to be recorded of; and by a policy of its own. Each one has to say yes, and what is recorded of an operation is
recorded only on the revision that was judged. None of it authorizes an effect, and the name of a consumer proves nothing of who
says it.

It mediates what goes through it, and is no sandbox: another process, a shell or a changed file does not pass here.
"""
from __future__ import annotations

from contextlib import closing
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import Any, Callable, Collection, Mapping, Protocol

from . import requests
from .consumers import CAPABILITIES, QUERY, SENSITIVE
from .domain import Domain
from .engine import Action, DecisionEngine
from .journal import Journal, JournalReading, RequestedJournal, StaleError
from .machine import ADMITTED, UNKNOWN, Machine
from .opa import OPA
from .profile import ProjectProfile

# This policy is a file of the domain apart from the one that decides its effects, always this one (D-E3A-3).
POLICY, DECISION = Path("policies") / "consumer.rego", "data.sawe.consumer.decision"


class Prepared(Exception):
    """What was asked needed another record first, and it was made, on what was judged. All is judged again on what there is now."""


class Mediated(Protocol):
    """What a runtime says so that its operations may be recorded of by name. One that says none of it is as valid as before.

    For each event of ``record_machine`` (``track``, ``associate``, ``reconcile``) the method of that name takes ``revision``, and
    ``reconcile`` also ``operation``. With a revision nothing is tried again there: any other is ``StaleError``, and a record that
    has to come first is made on it and told with ``Prepared``.

    A runtime whose ``register`` takes ``mediated`` may be asked for it by name. Then all that can refuse is looked at before anything
    is written; if the work has to be recorded first, that is all that is done, and is told with ``Prepared``; and an execution that is
    recorded in another way is ``RecordedOtherwise``. There is no revision of what is not recorded yet."""
    record_machine: Machine

    def record_facts(self, journal: Journal, profile: ProjectProfile, record: Mapping[str, Any], event: str) -> Mapping[str, Any]:
        """What is known now of an operation, for ``event``. It writes nothing; what could not be read is None."""


@dataclass(frozen=True)
class Seen:
    """An operation as it was read at one revision, with the facts of that moment."""
    state: str | None
    revision: int
    facts: Mapping[str, Any]


@dataclass(frozen=True)
class Gate:
    """Who asks, as it was declared, what is listed for it, and by what else it is judged."""
    consumer: str
    allows: Collection[str]
    policy: DecisionEngine

    def ask(self, capability: str, target: str, act: Callable[[Seen | None], Any], *, machine: Machine | None = None,
            observe: Callable[[], Seen] | None = None) -> dict[str, Any]:
        """Judge ``capability`` and do it. With ``observe`` there is an operation to judge by ``machine``.

        If something else was recorded meanwhile, it is all observed and judged once more, and then left to whoever asks again.
        A record that has to come first (``Prepared``) also leads to a new judgement, once, and is no change of another."""
        asked = CAPABILITIES.get(capability)
        # Whatever the profile, the machine or the policy says of one that is sensitive.
        if asked is None or asked.kind == SENSITIVE or capability not in self.allows:
            return refused("UNKNOWN_CAPABILITY")
        changed = prepared = 0
        while changed < 2 and prepared < 2:
            made = {"prepared": True} if prepared else {}
            seen, said = None, None
            facts: dict[str, Any] = {"consumer": self.consumer, "kind": asked.kind, "operation": observe is not None}
            if observe is not None and machine is not None:
                seen = observe()
                said = machine.decide(seen.state, event_of(capability), seen.facts)
                known = {"state": seen.state, "machine": said.machine, "digest": said.digest}
                if said.kind != ADMITTED:
                    return refused("STATE_UNKNOWN" if said.kind == UNKNOWN else "NOT_ADMITTED", **known, **made,
                                   unmet=list(said.unmet), missing=list(said.missing))
                facts.update(admitted=True, revision=seen.revision, **known)
            try:
                decision = self.policy.evaluate(Action(capability, target), facts)
                if type(decision.allowed) is not bool or decision.allowed == bool(decision.reasons):
                    raise ValueError("inconsistent decision")
            except Exception:
                return refused("POLICY_UNAVAILABLE", **made)
            if not decision.allowed:
                return refused(*decision.reasons, **made)
            try:
                result = act(seen)
            except StaleError:
                if seen is None:
                    raise
                changed += 1
            except Prepared:
                prepared += 1
            else:
                return {"status": "done", "result": result, **({} if seen is None or said is None else {
                    "transition": said.transition, "machine": said.machine, "digest": said.digest, "revision": seen.revision})}
        return refused("CHANGED_MEANWHILE", **({"prepared": True} if prepared else {}))


def refused(*reasons: str, **more: Any) -> dict[str, Any]:
    return {"status": "refused", "reasons": list(reasons), **{k: v for k, v in more.items() if v}}


def event_of(capability: str) -> str:
    """``track``, of ``workflow.track@1``: what the machine of a domain knows it by."""
    return capability.partition("@")[0].rpartition(".")[2]


class _Own(JournalReading):
    """For ``status``: a copy whose pending operations are the ones of one profile. ``elsewhere``: how many others there are."""

    def __init__(self, path: Path, domain: str, profile: str):
        super().__init__(path)
        self._of = (domain, profile)

    def pending(self) -> list[dict[str, Any]]:
        return [r for r in super().pending() if (r["domain"], r["profile"]) == self._of]

    @property
    def elsewhere(self) -> int:
        return len(super().pending()) - len(self.pending())


class Query(requests.Context):
    """What a query reads of the journal is a copy. One that is there and cannot be read is an error, and never an empty one.

    It is all of it, because what others do counts for what is asked. Only ``status`` lists those of the profile."""

    @cached_property
    def journal(self) -> JournalReading:  # type: ignore[override]
        if self.args.capability != "workflow.status@1":
            return _read(self.journal_path)
        return _read(self.journal_path, _Own, self.runtime.domain, self.profile.name)


class Request(requests.Context):
    """What a request that records by name writes in: the journal says for which consumer it was, and by what name."""

    def __init__(self, args: Any, composition: Any, *, consumer: str, capability: str):
        super().__init__(args, composition)
        self._for = {"consumer": consumer, "capability": capability}

    @cached_property
    def journal(self) -> RequestedJournal:  # type: ignore[override]
        return RequestedJournal(self.journal_path, **self._for)


def _read(path: Path, kind: type[JournalReading] = JournalReading, *of: str) -> JournalReading:
    copy = kind(path, *of)
    if not copy.available:
        copy.close()
        raise ValueError(f"the journal could not be read: {copy.detail}")
    return copy


def _policy(domain: Domain) -> OPA:
    file = (domain.directory / POLICY).resolve()
    if not file.is_relative_to(domain.directory.resolve()):  # it is not of the domain: nothing is there to ask
        file = domain.directory / POLICY / "none"
    return OPA(file, DECISION)


def _reconciled(ctx: requests.Context, operation: str) -> dict[str, Any]:
    with closing(_read(ctx.journal_path)) as copy:
        return {"dry_run": True, "observations": ctx.runtime.reconcile(copy, dry_run=True, operation=operation)}  # type: ignore[call-arg]


def _recorded(ctx: requests.Context, capability: str, record: Mapping[str, Any], seen: Seen) -> Any:
    """What was asked, on the revision that was judged. Only here is the journal opened to be written."""
    if capability == "workflow.reconcile@1":
        return {"observations": ctx.runtime.reconcile(  # type: ignore[call-arg]
            ctx.journal, operation=record["operation_id"], revision=seen.revision)}
    return ctx.ask(event_of(capability), record, capability=capability, revision=seen.revision)


def answer(ctx: requests.Context, capability: str, consumer: str, allows: Collection[str],
           doing: Callable[[Callable[[Seen | None], Any], Seen | None], Any] = lambda act, seen: act(seen)) -> dict[str, Any]:
    """``allows``: what the profile lists for the consumer. ``doing`` runs what the gate let through, each time that it does: an
    entry that has to know what a failure left looks at the journal there."""
    asked, args = CAPABILITIES[capability], ctx.args
    profile, domain, runtime = ctx._resolved
    record = None
    if asked.operation:
        with closing(_read(ctx.journal_path)) as copy:
            record = copy.get(args.operation) or copy.by_dispatch(args.operation)
        if record is None or (record["domain"], record["profile"]) != (runtime.domain, profile.name):
            return refused("UNKNOWN_OPERATION")
    gate = Gate(consumer, allows, _policy(domain))
    target = record["target"] if record is not None else getattr(args, "target", "")
    machine, event = getattr(runtime, "record_machine", None), event_of(capability)
    if capability == "workflow.reconcile.preview@1":
        if machine is None or "reconcile" not in machine.events:
            return refused("NOT_MEDIATED")  # neither can it be asked of one operation
        return gate.ask(capability, target, lambda seen: doing(lambda _: _reconciled(ctx, record["operation_id"]), seen))  # type: ignore[index]
    if record is None or asked.kind == QUERY:
        return gate.ask(capability, target, lambda seen: doing(lambda _: args.handler(ctx), seen))
    if machine is None or event not in machine.events:
        return refused("NOT_MEDIATED")

    def observe() -> Seen:
        with closing(_read(ctx.journal_path)) as copy:
            now, revision = copy.current(record["operation_id"])
            return Seen(now["state"], revision, runtime.record_facts(copy, profile, now, event))  # type: ignore[attr-defined]
    return gate.ask(capability, target, lambda seen: doing(lambda at: _recorded(ctx, capability, record, at), seen),  # type: ignore[arg-type]
                    machine=machine, observe=observe)
