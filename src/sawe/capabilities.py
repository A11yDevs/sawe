"""``sawe NAME@VERSION``: the queries and the local records of SAWE as capabilities of the CTK (SEP-0005; SEP-0006, D-CG-1 to 7).

Whoever asks says for which consumer of the profile it is. That name is a scope, and it proves nothing of who says it. The CTK shows
what the profile lists for that consumer, and checks types and intention. Then ``sawe.mediation`` judges, and is the only one that
does: that a capability is visible, or that ``decide`` has nothing against it, authorizes nothing. It mediates what comes by here,
and is no sandbox.

It is the only command line of SAWE (SEP-0006, D-SEP6-05): the commands of before 1.4.0 are gone, with no alias.
"""
from __future__ import annotations

import inspect
import json
import sys
from contextlib import closing
from dataclasses import dataclass
from functools import cached_property
from importlib import metadata
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Callable, Collection, Iterable, Mapping, NamedTuple, Sequence

from ctk import Binding, Outcome, Provider, Service, snapshot
from ctk.cli import main as command
from ctk.schema import problem

from . import consumers, context, mediation, planning, planning_ir, requests
from .composition import Composition, Runtime
from .consumers import CAPABILITIES, LOCAL, QUERY
from .domain import Domain
from .journal import JournalError, JournalReading, RecordedOtherwise, StaleError, attributed
from .layout import ConfigLayout, default_state_root
from .mediation import Prepared, Seen
from .profile import ProfileError, ProjectProfile

FAILURES = (Exception, SystemExit)
NEUTRAL, OBSERVE, DIAGNOSE = "planning.verify@1", "workflow.operation@1", "host.diagnose@1"
PROFILE = consumers.NAME

# --- the types ---

S, B, O, A, NUMBER = ({"type": kind} for kind in ("string", "boolean", "object", "array", "number"))
S_OR_NULL, B_OR_NULL, COUNT = {"type": ["string", "null"]}, {"type": ["boolean", "null"]}, {"type": "integer", "minimum": 1}


def _closed(required: str = "", **properties: Any) -> dict[str, Any]:
    return {"type": "object", "properties": properties, "required": required.split(), "additionalProperties": False}


def _open(fields: Mapping[str, Any]) -> dict[str, Any]:
    """An object with these fields, each by its path, as ``events[].at``. It may have others: domains add theirs.

    One whose name ends in ``?`` may be missing.
    """
    inner: dict[str, Any] = {}
    for path, schema in fields.items():
        first, _, rest = path.partition(".")
        if rest:
            inner.setdefault(first, {})[rest] = schema
        else:
            inner[first] = schema
    return {"type": "object", "required": [name.removesuffix("[]") for name in inner if name[-1] != "?"], "properties": {
        name.rstrip("?").removesuffix("[]"): {"type": "array", "items": _open(found)} if name.endswith("[]") else
        found if "type" in found and not isinstance(found["type"], dict) else _open(found) for name, found in inner.items()}}


class Card(NamedTuple):
    """What a capability takes and gives, as its card says (``contratos-c3a-1.md``). ``extended``: its domain may add fields."""
    description: str
    takes: Mapping[str, Any]
    gives: Mapping[str, Any]
    example: Mapping[str, Any]
    details: Mapping[str, Any] | None = None
    extended: bool = False


TARGET, NAMED, OF, EMPTY = {"target": S}, _closed("name", name=S), _closed("operation", operation=S), _closed()
# What a plan rests on. Null when nothing was read that one could start from.
BASE = {"type": ["object", "null"], "properties": {"sha256": S}, "required": ["sha256"]}
LIMITED = {"goal": S, "max_depth": COUNT, "max_states": COUNT}
PLAN = {"shadow": B, "domain": S, "work_unit": S_OR_NULL, "profile": S, "status": S, "reasons[].code": S, "comparison.result": S,
        "steps[].action": S, "steps[].capability": S_OR_NULL, "steps[].stage": S, "steps[].human_only": B, "steps[].expected_only": B,
        "steps[].predicted_only": B, "base?": BASE}  # ``planning.verify@1`` takes this too, also of a plan kept from before the base
# Without a capability or a purpose nothing is said of it; null says that the action declares none.
STEP = _closed("action", action=S, capability=S_OR_NULL, purpose=S_OR_NULL)
# What is said of a proposal that is not ``valid``: up to the step that ended it, if any was looked at.
JUDGED = {"status": S, "base": BASE, "reasons[].code": S, "steps[].action": S,
          "steps[].admitted": {"type": ["boolean", "null"]}}
CHECKS = {"checks[].check": S, "checks[].ok": B}
# Of 1.5.0, and optional: what 1.4.0 answered is still of this type, and what is not known is left out.
DIAGNOSED = {"version?": S, **CHECKS, "checks[].present?": B}
# Of 1.5.0, and only for who asks. The kernel owns this form, and a domain adds nothing to it (D-ET-13).
STAGES = {**_closed("path actions",
    path={"type": ["array", "null"], "items": _closed(
        "stage report missing", stage=S, report={"type": "string", "enum": ["current", "other", "none", "unknown"]}, missing=B_OR_NULL)},
    actions={"type": "array", "items": _closed(
        "action stage capability human_only admitted unmet because", action=S, stage=S, capability=S_OR_NULL, human_only=B, admitted=B_OR_NULL,
        unmet={"type": "array", "items": _closed("fact expected found", fact=S, expected=B, found=B_OR_NULL)},
        because={"type": "array", "items": _closed("reason certain", reason=S, certain=B)})}), "type": ["object", "null"]}
WORK, OPERATION = "EXAMPLE/REPO#1", {"operation": "op_1"}
RECORDING = "sawe.recording@1"
CARDS: Mapping[str, Card] = {
    "domain.list@1": Card("The domain of the profile.", EMPTY, {"domains": A}, {}),
    "domain.show@1": Card("The domain, and what it can do.", NAMED, {"name": S, "version": S, "capabilities": A}, {"name": "demo"}),
    "profile.list@1": Card("The profile in use.", EMPTY, {"profiles": A}, {}),
    "profile.show@1": Card("The profile, without its values.", NAMED, {"name": S, "domain": S, "config_keys": A}, {"name": "demo"}),
    "workflow.context@1": Card("What is known of one work.", _closed("target", **TARGET, compact=B, stages=B), {
        "domain": S, "work_unit": S, "profile": S, "now.next": S_OR_NULL, "now.next_kind": S, "now.stages?": STAGES, "snapshot": O, "sources": O, "gaps": A},
        {"target": WORK, "compact": True}, extended=True),
    OBSERVE: Card("One operation, and for which consumer each event was asked.", OF, {
        "operation_id": S, "state": S, "capability": S, "target": S, "profile": S_OR_NULL, "domain": S, "unit_id": S,
        "dispatch_id": S_OR_NULL, "events[].at": NUMBER, "events[].kind": S, "events[].by": {"type": ["object", "null"]}}, OPERATION),
    "workflow.status@1": Card("What is pending.", EMPTY, {
        "journal": O, "pending[].operation_id": S, "pending[].state": S, "pending[].target": S, "pending[].resource": S_OR_NULL,
        "pending_elsewhere": {"type": "integer"}}, {}),
    "host.doctor@1": Card("Whether the installation works.", EMPTY, CHECKS, {}, CHECKS),
    "workflow.reconcile.preview@1": Card("What a reconcile would record.", OF, {"observations": A}, OPERATION),
    "workflow.plan@1": Card("A plan in shadow mode.", _closed("target", **TARGET, **LIMITED, pddl=B, ir=B), PLAN,
                            {"target": WORK, "ir": True}, {"status": S}),
    "workflow.plan.check@1": Card("Whether proposed steps are admitted now. It authorizes nothing.", _closed(
        "target steps", **TARGET, steps={"type": "array", "items": STEP},
        goal=S, catalog=S, based_on={**S, "description": "base.sha256 of the plan or of the answer that they were thought on"}), {
        **{k: v for k, v in PLAN.items() if k not in ("comparison.result", "base?")}, "steps[].admitted": B, "base.sha256": S},
        {"target": WORK, "steps": [{"action": "validate"}]}, JUDGED),
    "planning.verify@1": Card("Whether a plan has the model it says.", {}, {"status": S}, {
        "shadow": True, "domain": "demo", "work_unit": "report", "profile": "demo", "status": "abstain", "reasons": [], "steps": [],
        "comparison": {"result": "abstain"}}, {"status": S, "code": S}),
    "workflow.next@1": Card("Record a work and tell what is next. The record names no consumer.", _closed("target", **TARGET, compact=B), {
        "work_unit": S, "next": S, "next_kind": S}, {"target": WORK, "compact": True}),
    "workflow.register@1": Card("Record a dispatch already made.", _closed("target dispatch purpose", **TARGET, dispatch=S, purpose=S), {
        "created": B, "operation_id": S, "state": S, "target": S},
        {"target": WORK, "dispatch": "ctx_1", "purpose": "implementation"}, extended=True),
    "workflow.track@1": Card("Record what an operation did.", OF, {
        "operation_id": S, "state": S, "observation.worker.status": S, "observation.delivery.status": S,
        "observation.objective.status": S}, OPERATION),
    "workflow.associate@1": Card("Record what came out of one.", OF, {}, OPERATION, extended=True),
    "workflow.reconcile@1": Card("Record what its executor says.", OF, {"observations": A}, OPERATION)}
TYPES = {RECORDING: _closed("", prepared={"const": True}, recorded={"enum": ["seen", "unknown"]}, state=S_OR_NULL, unmet=A, missing=A,
                          operation=_closed("owner id observe", owner=S, id=S, observe=S)),
         "host.whoami.input@1": EMPTY, "host.whoami.output@1": _closed(
             "recognized why consumer profile assurance", recognized=B, why=S_OR_NULL, consumer=S_OR_NULL, profile=S_OR_NULL,
             assurance={"enum": ["declared", "unknown"]})}

# --- who asks ---

# Why no consumer was recognized, in the order in which it is decided.
WHY = ("NO_PROFILE", "NO_CONSUMER", "PROFILE_UNREADABLE", consumers.ROLE_ACTIONS, consumers.CONSUMERS,
       "PRESET_UNKNOWN", "PRESET_DOMAIN", "PRESET_INVALID", "OVERRIDE_NOT_OPEN", "PARAMETER_MISSING", "UNKNOWN_CONSUMER")


@dataclass(frozen=True)
class Caller:
    """The consumer that was declared, if the profile has it, and what is listed for it. It tells a scope, and not who asks."""
    consumer: str | None = None
    allows: frozenset[str] = frozenset()
    why: str | None = None


@dataclass(frozen=True)
class Context:
    """One call, the same for each step of a composition. The profile is not read before something depends on it, and then once."""
    profile: str | None
    find: Callable[[], Caller]

    @cached_property
    def caller(self) -> Caller:
        return self.find()


class _Outside(Exception):
    """What is named is not of the profile, or is not there: whoever asks is not told which."""


class Host:
    """What one process resolved: the profile, its domain, its policy and the folders, together, once."""

    def __init__(self, *, runtimes: Iterable[Runtime], profile: str | None = None,
                 consumer: str | None = None, config_dir: Path | None = None, state_dir: Path | None = None):
        self.composition = Composition(runtimes)
        self.layout = ConfigLayout() if config_dir is None else ConfigLayout(Path(config_dir))
        self.state_dir = default_state_root() if state_dir is None else Path(state_dir)
        self.profile, self.consumer = profile, consumer
        self._wrong = "PROFILE_UNREADABLE"  # why there is no ``resolved``, once it was looked for
        # For a process that answers one capability that the consumer has: only that one is registered, and its answer is the same. The others cost time.
        self.only: str | None = None
        self.raised: str | None = None  # the class of the last failure, and nothing else of it
        self.context = Context(profile, self._declared)

    @cached_property
    def resolved(self) -> tuple[ProjectProfile, Domain, Runtime] | None:
        if self.profile is None or not PROFILE.fullmatch(self.profile):
            return None
        try:
            return self.composition.resolve(self.layout.profile(self.profile), self.layout.domains_dir)
        except FAILURES as exc:
            self.failed(exc)
            self._wrong = getattr(exc, "code", None) if isinstance(exc, ProfileError) else None  # type: ignore[assignment]
            self._wrong = self._wrong or "PROFILE_UNREADABLE"
            return None

    def _declared(self) -> Caller:
        if self.profile is None:
            return Caller(why="NO_PROFILE")
        if self.consumer is None:
            return Caller(why="NO_CONSUMER")
        if self.resolved is None:
            return Caller(why=self._wrong)
        listed = consumers.declared(self.resolved[0].config).get(self.consumer)
        return Caller(why="UNKNOWN_CONSUMER") if listed is None else Caller(self.consumer, listed)

    def failed(self, exc: BaseException | None) -> None:
        """Its class, if it is of SAWE or of Python. Its text may have a credential, a path or something of another profile."""
        kind = type(exc)
        if exc is not None and (of := kind.__module__.partition(".")[0]) and (
                of.startswith("sawe") or of == "builtins" or of in sys.stdlib_module_names):
            self.raised = kind.__name__

    @cached_property
    def service(self) -> Service:
        # What is neutral needs no profile: if only that is asked for, none is chosen. Without a consumer nothing else is there.
        providers = [_neutral(self), *([] if self.only in (NEUTRAL, DIAGNOSE) or self.context.caller.consumer is None else [_mediated(self)])]
        for provider in providers:
            for binding in provider.bindings:
                if not binding.neutral and type(binding.run) is not _Judged:
                    raise ValueError(f"{binding.descriptor.get('id')} does not go by the gate")
        return Service(providers, mediation=_Mediation(self), context=lambda: self.context, offers=(QUERY, LOCAL),
                       diagnose=lambda name, what, exc: self.failed(exc))


class _Mediation:
    """What the CTK asks. A yes of either is no authorization: only the gate gives one."""

    def __init__(self, host: Host):
        self._host = host

    def visible(self, context: Any, descriptor: Mapping[str, Any]) -> bool:
        return descriptor["id"] in context.caller.allows

    def decide(self, context: Any, descriptor: Mapping[str, Any], value: Any) -> tuple[Mapping[str, Any], ...]:
        host = self._host
        good = (context is host.context and context.caller.consumer is not None and host.resolved is not None
                and CAPABILITIES[descriptor["id"]].kind == descriptor["effects"]["class"])
        return () if good else ({"code": "CONTEXT_INSUFFICIENT", "message": "This call is of no consumer of the profile"},)


# --- what each one does ---

def _shown(name: str, card: Card, kind: str, prefix: str = "", **more: Any) -> dict[str, Any]:
    base, version = name.split("@")
    return {"id": name, "descriptorVersion": 1, "description": card.description, "effects": {"class": kind},
            "inputType": f"{prefix}{base}.input@{version}", "outputType": f"{base}.output@{version}", **more}


def _version() -> dict[str, str]:
    """The version of the package that is installed; nothing if it has no metadata, as when it runs from its source."""
    try:
        found = metadata.version("sawe-engine")
    except (metadata.PackageNotFoundError, KeyError):
        return {}
    return {"version": found} if found else {}


def _neutral(host: Host) -> Provider:
    """What says nothing of the state that is managed."""
    def whoami(value: Any, call: Any) -> dict[str, Any]:
        caller = Caller(why="NO_PROFILE") if call.context is None else call.context.caller
        known = caller.consumer is not None
        return {"recognized": known, "why": caller.why, "consumer": caller.consumer, "profile": call.context.profile if known else None,
                "assurance": "declared" if known else "unknown"}

    def verify(value: Any, call: Any) -> Any:
        found = planning_ir.verify(value)
        if found["status"] == "verified":
            return found
        code = found.get("code") or "NOT_VERIFIED"
        return Outcome("unknown" if found["status"] == "incomplete" else "refused", reasons=({"code": code},), details={**found, "code": code})

    def diagnose(value: Any, call: Any) -> Any:
        return _examined({**_version(), "checks": json.loads(requests.as_json(requests.installation(
            host.composition, host.layout, Path(host.state_dir).expanduser() / "journal.db")))})
    card, checked = CARDS[NEUTRAL], Card("What is wrong in what is installed and configured, and why. It needs no profile.", {}, {}, {})
    types, bindings = {**TYPES, "host.diagnose.input@1": EMPTY, "host.diagnose.output@1": _open(DIAGNOSED),
                       "host.diagnose.details@1": _open(DIAGNOSED)}, [
        Binding(_shown(DIAGNOSE, checked, QUERY, examples=[{}], detailsType="host.diagnose.details@1"), QUERY, diagnose, neutral=True),
        Binding(_shown("host.whoami@1", Card("Which consumer was declared.", {}, {}, {}), QUERY, examples=[{}]), QUERY, whoami, neutral=True)]
    if host.only in (None, NEUTRAL, "workflow.plan@1"):  # what one gives is what the other takes
        types |= {"workflow.plan.output@1": _open(PLAN), "planning.verify.output@1": _open(card.gives),
                  "planning.verify.details@1": _open(card.details or {})}
        shown = _shown(NEUTRAL, card, QUERY, examples=[card.example], detailsType="planning.verify.details@1")
        bindings.append(Binding({**shown, "inputType": "workflow.plan.output@1"}, QUERY, verify, neutral=True))
    return Provider("sawe", types, tuple(bindings))


class _Apart(JournalReading):
    """For ``context``: of an operation of another profile, only its id, its state and its capability are there to be read. So its
    domain neither tells the rest nor asks its executor or anybody else about it."""

    def __init__(self, path: Path, domain: str, profile: str):
        super().__init__(path)
        self._of = (domain, profile)

    def _own(self, row: dict[str, Any]) -> bool:
        return (row["domain"], row["profile"]) == self._of

    def _told(self, row: dict[str, Any]) -> dict[str, Any]:
        return row if self._own(row) else {**row, "dispatch_id": None, "resource": None, "origin": None, "expectation": "{}", "observation": "{}"}

    def of_unit(self, domain: str, unit_id: str) -> list[dict[str, Any]]:
        return [self._told(row) for row in super().of_unit(domain, unit_id)]

    def get(self, operation_id: str) -> dict[str, Any] | None:
        row = super().get(operation_id)
        return None if row is None else self._told(row)

    def attempts(self, operation_id: str) -> list[dict[str, Any]]:
        row = super().get(operation_id)
        return super().attempts(operation_id) if row is not None and self._own(row) else []


def _context(ctx: requests.Context) -> Mapping[str, Any]:
    with closing(_Apart(ctx.journal_path, ctx.runtime.domain, ctx.profile.name)) as journal:
        result = ctx.ask("context", ctx.args.target, capability="workflow.context@1", journal=journal)
    return context.answer(result, compacted=ctx.args.compact, stages=ctx.args.stages, form=lambda told: problem(told, STAGES) is None)


def _register(ctx: requests.Context) -> Mapping[str, Any]:
    """In two steps, each judged: the work, if it has to be recorded first, and then the execution."""
    return ctx.ask("register", ctx.args.target, ctx.args.dispatch, ctx.args.purpose, capability="workflow.register@1", mediated=True)


HANDLERS: Mapping[str, Callable[[requests.Context], Any]] = {
    "domain.list@1": requests.domains, "domain.show@1": requests.domain, "profile.list@1": requests.profiles, "profile.show@1": requests.profile,
    "workflow.context@1": _context, "workflow.operation@1": requests.operation, "workflow.status@1": requests.status,
    "host.doctor@1": requests.doctor, "workflow.plan@1": requests.plan, "workflow.plan.check@1": requests.check,
    "workflow.next@1": requests.next_of, "workflow.register@1": _register}
# What the runtime has to have. One that lacks it does not have the capability.
NEEDS = {"workflow.context@1": ("context",), "workflow.plan@1": ("plan",), "workflow.plan.check@1": ("plan",),
         "workflow.next@1": ("next", "compact"),
         "workflow.register@1": ("register",), "workflow.track@1": ("track", "record_facts"),
         "workflow.associate@1": ("associate", "record_facts"), "workflow.reconcile@1": ("reconcile", "record_facts"),
         "workflow.reconcile.preview@1": ("reconcile",)}


def _serves(runtime: Any, name: str, card: Card) -> bool:
    event, machine = mediation.event_of(name), getattr(runtime, "record_machine", None)
    return (all(callable(getattr(runtime, needed, None)) for needed in NEEDS.get(name, ()))
            and ("target" not in card.takes["properties"] or callable(getattr(runtime, "own_target", None)))
            and (event not in ("track", "associate", "reconcile") or machine is not None and event in machine.events)
            and (event != "preview" or machine is not None and "reconcile" in machine.events)
            and (name != "workflow.register@1" or "mediated" in inspect.signature(runtime.register).parameters)
            and (name != "workflow.plan.check@1" or "proposed" in inspect.signature(runtime.plan).parameters)
            and (name != "workflow.reconcile.preview@1" or getattr(runtime, "supports_dry_run", False) is True))


def _mediated(host: Host) -> Provider:
    """The ones that are not neutral, for the domain of the profile. Nothing else makes one, and each goes by the gate."""
    runtime: Any = host.resolved[2]  # type: ignore[index]
    types, bindings = {}, []
    for name, card in CARDS.items():
        kind = CAPABILITIES[name].kind
        if name == NEUTRAL or host.only not in (None, name) or kind not in (QUERY, LOCAL) or not _serves(runtime, name, card):
            continue
        base, takes, example, more = name.split("@")[0], card.takes, dict(card.example), {}
        if card.extended:
            added = getattr(runtime, "inputs", {}).get(name, {})
            takes = _closed(" ".join([*takes["required"], *added.get("required", ())]), **takes["properties"], **added.get("properties", {}))
            example |= added.get("example", {})
        if kind == LOCAL:
            more["detailsType"] = RECORDING
        elif card.details is not None:
            more["detailsType"] = f"{base}.details@1"
            types[more["detailsType"]] = _open(card.details)
        shown = _shown(name, card, kind, f"{runtime.domain}." if card.extended else "", examples=[example], **more)
        types[shown["inputType"]] = takes
        if name != "workflow.plan@1":  # that one is also what ``planning.verify@1`` takes
            types[shown["outputType"]] = _open(card.gives)
        bindings.append(Binding(shown, kind, _Judged(host, name, kind, _open(card.gives))))
    return Provider(runtime.domain, types, tuple(bindings))


class _Mine(mediation._Own):
    """For ``status``: also what is counted is only of the profile."""

    def summary(self) -> dict[str, int]:
        found: dict[str, int] = {}
        for row in self.every():
            if (row["domain"], row["profile"]) == self._of:
                found[row["state"]] = found.get(row["state"], 0) + 1
        return found


class _Query(mediation.Query):
    @cached_property
    def journal(self) -> JournalReading:  # type: ignore[override]
        kind, of = (_Mine, (self.runtime.domain, self.profile.name)) if self.args.capability == "workflow.status@1" else (JournalReading, ())
        return mediation._read(self.journal_path, kind, *of)


class _Judged:
    """What answers a name: its scope, then the gate, then what may be told of the answer."""

    def __init__(self, host: Host, name: str, kind: str, gives: Mapping[str, Any]):
        self._host, self._name, self._kind, self._gives = host, name, kind, gives

    def __call__(self, value: Mapping[str, Any], call: Any) -> Any:
        host, caller, watch = self._host, call.context.caller, None
        try:
            profile, domain, runtime = host.resolved  # type: ignore[misc]
            args = self._scoped(value, profile, domain, runtime)
            ctx = _Query(args, host.composition) if self._kind == QUERY else mediation.Request(
                args, host.composition, consumer=caller.consumer, capability=self._name)
            ctx._resolved = host.resolved  # type: ignore[misc, assignment]
            if self._kind == LOCAL:
                watch = _Watch(ctx.journal_path, (runtime.domain, profile.name), value.get("target"), args.operation, value.get("dispatch"))
            said = mediation.answer(ctx, self._name, caller.consumer, caller.allows,
                                    **({} if watch is None else {"doing": watch.doing}))
            if said["status"] != "done":
                return _refused(said, self._kind, args.operation)
            told = json.loads(requests.as_json(self._told(ctx, said["result"])))
            if watch is not None and (wrong := problem(snapshot(told), self._gives)):
                raise ValueError(f"not of its type, at {wrong.path}")
            return OUTCOMES.get(self._name, lambda told: told)(told)
        except _Outside as exc:
            return _error(exc.args[0])
        except RecordedOtherwise as exc:
            return watch.otherwise(exc.operation_id)  # type: ignore[union-attr]
        except FAILURES as exc:
            # A dispatch that is of another profile and one that is not there have to end the same, also in what is said of it.
            if self._name != "workflow.register@1":
                host.failed(exc)
            return _error("REQUEST_FAILED") if watch is None else watch.after()

    def _scoped(self, value: Mapping[str, Any], profile: ProjectProfile, domain: Domain, runtime: Any) -> SimpleNamespace:
        """The arguments of the request, once everything that they name is of the profile. Nothing was asked of anybody yet."""
        host, given = self._host, dict(value)
        if "name" in given:
            of_profile = self._name == "profile.show@1"
            if given["name"] != (host.profile if of_profile else domain.name):
                raise _Outside("NOT_FOUND")
            given["name"] = host.profile if of_profile else str(domain.directory)
        mine, journal = (runtime.domain, profile.name), Path(host.state_dir).expanduser() / "journal.db"
        if "operation" in given:
            with closing(mediation._read(journal)) as copy:
                record = _found(copy, given["operation"])
            if record is None or (record["domain"], record["profile"]) != mine:
                raise _Outside("UNKNOWN_OPERATION")
            given["operation"] = record["operation_id"]
        if "target" in given:
            try:
                runtime.own_target(profile, given["target"])
            except ValueError:
                raise _Outside("REQUEST_FAILED") from None
        if "dispatch" in given:
            with closing(mediation._read(journal)) as copy:
                try:
                    record = copy.by_dispatch(given["dispatch"])
                except JournalError:  # of more than one executor: it names none
                    raise _Outside("REQUEST_FAILED") from None
            if record is not None and (record["domain"], record["profile"]) != mine:
                raise _Outside("REQUEST_FAILED")
        return SimpleNamespace(**{
            "operation": None, "compact": False, "stages": False, "goal": None, "max_depth": planning.Limits.max_depth,
            "max_states": planning.Limits.max_states, "pddl": False, "ir": False, **given, "capability": self._name,
            "handler": HANDLERS.get(self._name), "profile": host.profile, "config_dir": host.layout.root, "state_dir": host.state_dir})

    def _told(self, ctx: requests.Context, result: Any) -> Any:
        """What may be told of the answer. A query may have read the whole installation; the profile sees its own part."""
        host = self._host
        profile, domain, runtime = host.resolved  # type: ignore[misc]
        if self._name in ("domain.list@1", "profile.list@1"):
            return {"domains": [domain.name]} if self._name == "domain.list@1" else {"profiles": [host.profile]}
        if self._name == "domain.show@1":
            return result
        if self._name == "profile.show@1":
            return {"name": host.profile, "domain": result["domain"], "config_keys": result["config_keys"]}
        if self._name == "host.doctor@1":
            of_domain = [f"domain:{n}" for n in host.layout.list_domains() if host.layout.domain(n).resolve() == domain.directory.resolve()]
            mine = (f"profile:{host.profile}", *of_domain)
            return {"checks": [{"check": c["check"], "ok": c["ok"]} for c in result["checks"]
                               if c["check"] in mine or c["check"].startswith(f"profile:{host.profile}:") or not c["check"].startswith(("profile:", "domain:"))]}
        if self._name == "workflow.status@1":
            result = {"journal": result["journal"], "pending": result["pending"],
                      "pending_elsewhere": ctx.journal.elsewhere}  # type: ignore[attr-defined]
        if self._name == "workflow.operation@1":
            result = {**result, "events": [{**event, "by": by} for event, by in zip(result["events"], attributed(result["events"]))]}
        with closing(mediation._read(ctx.journal_path)) as copy:
            rows = {row["operation_id"]: row for row in copy.every()}
            elsewhere = {*copy.profiles(), *host.layout.list_profiles()} - {profile.name}
        mine = (runtime.domain, profile.name)
        others = {i: row for i, row in rows.items() if (row["domain"], row["profile"]) != mine}
        hides = getattr(runtime, "hidden", lambda row: ())

        def names(some: Iterable[Mapping[str, Any]]) -> set[Any]:
            return {x for row in some for x in (row["dispatch_id"], *hides(row)) if x}
        own = [row for i, row in rows.items() if i not in others]
        # Where its own work is, and what it holds, is always told, also if somebody else gave that name to something of theirs.
        hidden = names(others.values()) - names(own) - {row[k] for row in own for k in ("target", "resource")}
        return _cleaned(result, others, hidden, elsewhere, context.REASONS | getattr(runtime, "reasons", frozenset()))


# What an answer says in the words of whoever failed. A text of somebody else may have anything in it.
SAID = frozenset({"detail", "error", "notes", "unread"})
WITHHELD = "why_withheld"  # true beside what had a reason that is no code of the domain: there is one, and it is not told
WHOLE = frozenset({"model", "pddl"})  # a digest is of each of them, as it is
OF_ANOTHER = ("operation_id", "id", "state", "recorded_state", "capability")


def _reason(why: Any, known: Collection[str]) -> tuple[Any, bool]:
    """(what may be told of a reason, whether some of it was withheld): only the codes that the domain has for one (D-CG-6)."""
    if isinstance(why, (list, tuple)):
        told = [one for one in why if isinstance(one, str) and one in known]
        withheld = len(told) != len(why)
        return told if told or not withheld else None, withheld
    # A report may have more than one, as ``role_mismatch,pr``.
    if why is None or isinstance(why, str) and (why in known or set(why.split(",")) <= set(known)):
        return why, False
    return None, True


def _cleaned(value: Any, others: Mapping[str, Any], hidden: set[Any], elsewhere: set[str], reasons: Collection[str] = ()) -> Any:
    """An answer without the text of a failure and, of an operation of another profile, with its id, its state and its capability only.
    What is said about one is left out, also under its id, unless it is a reason of the answer: that has its code too.
    ``elsewhere``: the other profiles, by name, because a check may be called ``profile`` too."""
    def its(one: Mapping[str, Any]) -> bool:
        return any(isinstance(one.get(k), str) and one[k] in others for k in ("operation_id", "id"))
    def about(one: Any) -> bool:
        return isinstance(one, Mapping) and isinstance(one.get("operation"), str) and one["operation"] in others
    if isinstance(value, Mapping):
        if about(value):
            return {k: value[k] for k in ("code", "operation", *OF_ANOTHER[2:]) if k in value}
        if its(value):
            return {k: value[k] for k in OF_ANOTHER if k in value}
        told, withheld = {}, False
        for k, v in value.items():
            if k == "why":
                v, withheld = _reason(v, reasons)
                if v is not None or not withheld:
                    told[k] = v
            elif k not in SAID and k not in others and not (isinstance(v, str) and (v in hidden or k == "profile" and v in elsewhere)):
                told[k] = v if k in WHOLE else _cleaned(v, others, hidden, elsewhere, reasons)
        return {**told, WITHHELD: True} if withheld else told
    if isinstance(value, (list, tuple)):
        return [_cleaned(one, others, hidden, elsewhere, reasons) for one in value if not (isinstance(one, str) and one in hidden) and not (
            about(one) and "code" not in one) and not (
            isinstance(one, Mapping) and not its(one) and any(isinstance(v, str) and v in hidden for v in one.values()))]
    return value


def _found(copy: JournalReading, name: str) -> dict[str, Any] | None:
    try:
        return copy.get(name) or copy.by_dispatch(name)
    except JournalError:  # of more than one executor: it names none
        return None


# --- how each answer ends ---

def _error(code: str, **more: Any) -> Outcome:
    return Outcome("error", reasons=({"code": code},), **more)


REFUSALS = {**dict.fromkeys(("UNKNOWN_CAPABILITY", "UNKNOWN_OPERATION", "NOT_FOUND", "REQUEST_FAILED"), "error"),
            **dict.fromkeys(("NOT_ADMITTED", "NOT_MEDIATED"), "refused"), **dict.fromkeys(("STATE_UNKNOWN", "CHANGED_MEANWHILE"), "unknown")}


def _observe(operation: str) -> dict[str, str]:
    return {"owner": "sawe", "id": operation, "observe": OBSERVE}


def _refused(said: Mapping[str, Any], kind: str, operation: str | None = None) -> Outcome:
    """A refusal of the gate keeps what it is, also after a record that came first. What the gate did not say itself is of the policy."""
    reasons = [str(code) for code in said["reasons"]]
    status = REFUSALS.get(reasons[0], "denied") if len(reasons) == 1 else "denied"
    details = {k: said[k] for k in ("prepared", "state", "unmet", "missing") if k in said} if kind == LOCAL else {}
    if "prepared" in details and operation is not None:
        details["operation"] = _observe(operation)
    return Outcome(status, reasons=tuple({"code": code} for code in reasons), **({"details": details} if details else {}))


def _codes(reasons: Iterable[Any]) -> tuple[dict[str, str], ...]:
    return tuple({"code": str(one["code"] if isinstance(one, Mapping) else one)} for one in reasons)


def _planned(told: Mapping[str, Any]) -> Any:
    status = {"plan_found": "ok", "goal_satisfied": "ok", "unsolvable_in_model": "blocked", "invalid_model": "error"}.get(told["status"], "unknown")
    if status == "ok":
        return told
    return _error("INVALID_MODEL", details=told) if status == "error" else Outcome(status, reasons=_codes(told.get("reasons", ())), details=told)


def _checked(told: Mapping[str, Any]) -> Any:
    """Only ``valid`` is ``ok``: who looks at nothing but how it ended takes no refusal for a yes."""
    if told["status"] == "valid":
        return told
    if told["status"] == "invalid_model":
        return _error("INVALID_MODEL", details=told)
    status = {"invalid_proposal": "refused", "limit": "refused", "inadmissible": "blocked"}.get(told["status"], "unknown")
    return Outcome(status, reasons=_codes(told["reasons"]), details=told)


def _examined(told: Mapping[str, Any]) -> Any:
    return told if all(c["ok"] for c in told["checks"]) else Outcome("blocked", reasons=({"code": "CHECK_FAILED"},), details=told)


OUTCOMES: Mapping[str, Callable[[Any], Any]] = {"workflow.plan@1": _planned, "workflow.plan.check@1": _checked, "host.doctor@1": _examined}


class _Marks(NamedTuple):
    whole: Any  # changes with anything that is recorded, of whoever it is
    own: Any  # and this, only with what is of the operation that was asked for


class _Watch:
    """What the journal said right before a record was tried, to tell what is known if it fails (7.4). It tries nothing again."""

    def __init__(self, path: Path, mine: tuple[str, str], target: str | None, operation: str | None, dispatch: str | None):
        self._path, self._mine, self._target, self._operation, self._dispatch = path, mine, target, operation, dispatch
        self._before: _Marks | None = None
        self._ran = self._prepared = False

    def _look(self) -> _Marks:
        with closing(mediation._read(self._path)) as copy:
            if self._operation is not None:
                own: Any = copy.current(self._operation)[1]
            else:
                row = None if self._dispatch is None else copy.by_dispatch(self._dispatch)
                own = row["operation_id"] if row and (row["domain"], row["profile"], row["target"]) == (*self._mine, self._target) else None
            return _Marks(copy.marks(), own)

    def _now(self) -> _Marks | None:
        try:
            return self._look()
        except FAILURES:
            return None

    def doing(self, act: Callable[[Seen | None], Any], seen: Seen | None) -> Any:
        self._before = self._look()  # if it cannot be read, nothing is tried
        self._ran = True
        try:
            return act(seen)
        except Prepared:
            self._prepared, self._before = True, self._now()
            raise
        except StaleError:
            if seen is not None:  # nothing was recorded, and what changed is not of this request
                self._before = self._now()
            raise

    def otherwise(self, operation: str) -> Outcome:
        """The execution is recorded in another way, and it was looked at before anything of it was written."""
        with closing(mediation._read(self._path)) as copy:
            row = copy.get(operation)
        if row is None or (row["domain"], row["profile"]) != self._mine:  # somebody else has it since: as one that is not there
            return self.after()
        return Outcome("refused", reasons=({"code": OTHERWISE},), details={
            **({"prepared": True} if self._prepared else {}), "operation": _observe(operation)})

    def after(self) -> Outcome:
        """What can be said of a record that failed. An error only if nothing at all changed."""
        made: dict[str, Any] = {"prepared": True} if self._prepared else {}
        named = self._operation
        if self._ran:
            now = self._now()
            if now is None or self._before is None:
                made["recorded"] = "unknown"
            elif now.own != self._before.own:
                made["recorded"], named = "seen", named or now.own
            elif now.whole != self._before.whole:
                made["recorded"] = "unknown"
        if not made:
            return _error("REQUEST_FAILED")
        return Outcome("uncertain", reasons=({"code": "AFTER_RECORD"},), details=made, **(
            {} if named is None else {"operation": _observe(named)}))


# --- the command line ---

LOOK, OTHERWISE = "Observe it again before asking for it", "RECORDED_OTHERWISE"
# One fixed line for each code, with what to do next. Nothing that records is ever told to be run.
ADVICE = {
    "UNKNOWN_CAPABILITY": "See host.whoami@1 and reflect.list@1",
    "INVALID_INPUT": "See its type with reflect.describe@1", "EXECUTE_REQUIRED": "What records needs --mode execute before its name",
    "POLICY_UNAVAILABLE": "Check policies/consumer.rego of the domain, and that opa is installed",
    "NOT_ADMITTED": LOOK, "STATE_UNKNOWN": LOOK, "CHANGED_MEANWHILE": LOOK, "REQUEST_FAILED": LOOK,
    **dict.fromkeys(("AFTER_RECORD", "IMPLEMENTATION_FAILED"), f"Do not repeat it: it may have been recorded. Observe the operation with {OBSERVE}"
                    " or, if the consumer has it, see workflow.reconcile.preview@1"),
    OTHERWISE: "That execution is already recorded with another purpose, target or findings, and nothing changed. Observe it with"
               f" {OBSERVE}",
    (OTHERWISE, "prepared"): "That execution is already recorded with another purpose, target or findings, and was not changed. The work was"
                             f" recorded before this was known. Observe the operation with {OBSERVE}",
    "NO_PROFILE": "Give --profile NAME before the name", "NO_CONSUMER": "Give --consumer NAME before the name, one that the profile declares",
    "PROFILE_UNREADABLE": "The profile or its domain could not be read. See host.diagnose@1",
    "ROLE_ACTIONS": "In the profile, move roles.NAME.actions to operations.consumers.NAME.capabilities, by names as workflow.context@1",
    "CONSUMERS_INVALID": "See operations.consumers in the profile, and what host.diagnose@1 says of it: none of them is taken",
    "PRESET_UNKNOWN": "The profile names a preset that this host does not offer. See host.diagnose@1, and the presets of the domain",
    "PRESET_DOMAIN": "The preset named by the profile is of another domain. Use one offered for this domain",
    "PRESET_INVALID": "A preset offered by the host is not of the form, or is offered twice. See host.diagnose@1",
    "OVERRIDE_NOT_OPEN": "A profile with a preset gives only the points that the preset opens. See host.diagnose@1",
    "PARAMETER_MISSING": "The profile does not give a point that the preset requires. See host.diagnose@1",
    "UNKNOWN_CONSUMER": "The profile declares no consumer of that name"}
USAGE = "usage: sawe [--profile NAME] [--consumer NAME] [--mode observe|execute] NAME@VERSION [--value] [--format json|human] [JSON]"


def _front(argv: Sequence[str]) -> tuple[str | None, str | None, bool, list[str]]:
    """The profile, the consumer, whether the execution is asked for, and what is left to the CTK. ``ValueError``: it is not of the grammar."""
    words, found = ["--help" if word == "-h" else word for word in argv], {}
    while words and words[0].startswith("-") and words[0] != "--help":
        option = words.pop(0)
        if option in ("--config-dir", "--state-dir"):
            raise ValueError(f"{option} is gone: the folders are those of XDG_CONFIG_HOME and XDG_STATE_HOME")
        if option not in ("--profile", "--consumer", "--mode") or option in found or not words:
            raise ValueError("before the name go --profile NAME, --consumer NAME and --mode observe|execute, each once")
        found[option] = words.pop(0)
    if not words or "@" not in words[0] and words != ["--help"]:
        raise ValueError("a name with its version is expected, as workflow.status@1. The commands of before 1.4.0 are gone")
    if any(o in found and not PROFILE.fullmatch(found[o]) for o in ("--profile", "--consumer")) or found.get("--mode", "observe") not in (
            "observe", "execute"):
        raise ValueError("that is no name of a profile or of a consumer, or no mode")
    return found.get("--profile"), found.get("--consumer"), found.get("--mode") == "execute", words


class _Listened:
    """The service, made when the words were found to be of the grammar: before that nothing is read. It keeps what was answered."""

    def __init__(self, host: Host):
        self._host, self.answer = host, {}  # type: ignore[var-annotated]

    def invoke(self, name: str, value: Any, *, execute: bool = False) -> dict[str, Any]:
        # A reflection or a composition needs every one. One that this consumer does not have is looked for as one that does not exist.
        self._host.only = name if name in (NEUTRAL, DIAGNOSE) or name in CAPABILITIES and name in self._host.context.caller.allows else None
        self.answer = self._host.service.invoke(name, value, execute=execute)
        return self.answer


def main(argv: Sequence[str], *, runtimes: Iterable[Runtime],
         config_dir: Path | None = None, state_dir: Path | None = None) -> int:
    """Answer ``sawe [context] NAME@VERSION ...``. The folders are of the host, or those of XDG: there is no option for them."""
    try:
        profile, consumer, execute, words = _front(argv)
    except ValueError as exc:
        print(f"{exc}\n{USAGE}\nTry --help, or NAME@VERSION --help", file=sys.stderr)
        return 1
    host = Host(runtimes=runtimes, profile=profile, consumer=consumer,
                config_dir=config_dir, state_dir=state_dir)
    listened = _Listened(host)
    code = command(listened, words, execute=execute, prog=USAGE.removeprefix("usage: ").partition(" NAME@")[0])  # type: ignore[arg-type]
    told = listened.answer
    codes = [one["code"] for one in (*told.get("reasons", ()), *([told["error"]] if "error" in told else ()))]
    if told.get("capability") == "host.whoami@1" and told["status"] == "ok" and told["result"]["why"]:
        codes = [told["result"]["why"]]
    for one in dict.fromkeys(codes):
        if one in ADVICE and not (one == "IMPLEMENTATION_FAILED" and told["status"] != "uncertain"):
            failed = f" ({host.raised})" if host.raised and one in ("REQUEST_FAILED", "AFTER_RECORD", "PROFILE_UNREADABLE", "IMPLEMENTATION_FAILED") else ""
            first = "prepared" if (told.get("details") or {}).get("prepared") else None
            print(f"{one}{failed}: {ADVICE.get((one, first), ADVICE[one])}.", file=sys.stderr)
    return code
